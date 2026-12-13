"""Run a workflow from the command line.

  python run.py workflows/card_update.yaml
  python run.py workflows/card_update.yaml --set bot=down            # Saga rollback
  python run.py workflows/card_update.yaml --set notify_channel=broken # ignored failure
  python run.py workflows/answer.yaml --set "question=How do I get the canteen card?"
  python run.py --reset          # restore demo data (state/cards.json)
  python run.py --list-steps     # show all plugins
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
from datetime import date
from pathlib import Path

from engine import Engine, WorkflowError, load_workflow
from knowledge.llm import make_llm
from knowledge.store import CardStore
from plugins import build_registry

ROOT = Path(__file__).parent
SEED = ROOT / "data" / "cards_seed.json"
STATE = ROOT / "state"


def prepare_state(reset: bool) -> Path:
    """Create state/cards.json from the seed (or restore it with --reset)."""
    STATE.mkdir(exist_ok=True)
    cards_file = STATE / "cards.json"
    if reset or not cards_file.exists():
        shutil.copy(SEED, cards_file)
        for old in ["index.json", "bot_live.json", *[p.name for p in STATE.glob("notifications_*.log")]]:
            (STATE / old).unlink(missing_ok=True)
        print(f"Demo data restored -> {cards_file}")
    return cards_file


def build_services(cards_file: Path, flaky_ai: int = 0) -> dict:
    """Domain objects the plugins need. The engine only passes them through."""
    return {"store": CardStore(cards_file), "llm": make_llm(flaky_ai), "state_dir": STATE}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Tiny AI workflow engine demo")
    parser.add_argument("workflow", nargs="?", help="path to a workflow YAML file")
    parser.add_argument("--set", action="append", default=[], metavar="KEY=VALUE", help="override an input")
    parser.add_argument("--reset", action="store_true", help="restore demo cards before the run")
    parser.add_argument("--flaky-ai", type=int, default=0, metavar="N", help="stub AI fails the first N calls")
    parser.add_argument("--list-steps", action="store_true", help="list registered step plugins")
    args = parser.parse_args(argv)

    registry = build_registry()
    if args.list_steps:
        for name in registry.names():
            plugin = registry.get(name)
            undo = "  [has undo]" if plugin.compensate else ""
            print(f"{name:<22} {plugin.description}{undo}")
        return 0

    cards_file = prepare_state(args.reset)
    if not args.workflow:
        return 0

    try:
        workflow = load_workflow(args.workflow, registry)
    except WorkflowError as error:
        print(f"Invalid workflow: {error}")
        return 2

    inputs = dict(item.split("=", 1) for item in args.set)
    if "today" in workflow.inputs and not inputs.get("today") and not workflow.inputs["today"]:
        inputs["today"] = date.today().isoformat()

    services = build_services(cards_file, args.flaky_ai)
    print(f"Running '{workflow.name}' with {services['llm'].name} AI\n")
    result = Engine(registry, services).run(workflow, inputs)

    log_path = STATE / "runs" / f"{workflow.name}_{result.run_id}.json"
    result.log.save(log_path, result.status, {**workflow.inputs, **inputs})
    print(f"\nStatus: {result.status}")
    if result.error:
        print(f"Failed step: {result.failed_step} -> {result.error}")
    final = [o for o in result.outputs.values() if isinstance(o, dict) and "reply" in o]
    if final:
        print("Bot reply:", final[-1]["reply"])
    print(f"Run log: {log_path.relative_to(ROOT)}")
    return 0 if result.ok else 1


if __name__ == "__main__":
    sys.exit(main())

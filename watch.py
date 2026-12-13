"""Trigger: check every official page in sources.yaml, now or every N minutes.

  python watch.py                 # check all sources once
  python watch.py --every 60      # check every 60 minutes (Ctrl+C to stop)

For each source it runs workflows/card_update.yaml. If the page did not change,
the run ends early. A failure in one source does not stop the others.
In a real system this loop would be a scheduler (cron, Windows Task Scheduler,
or a worker process).
"""

from __future__ import annotations

import argparse
import sys
import time
from datetime import date, datetime
from pathlib import Path

import yaml

from engine import Engine, load_workflow
from plugins import build_registry
from run import ROOT, STATE, build_services, prepare_state


def load_sources(path: Path) -> list[dict]:
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    sources = data.get("sources") or []
    for item in sources:
        if not item.get("card_id") or not item.get("page"):
            raise SystemExit(f"Each source needs card_id and page: {item}")
    return sources


def check_all(sources: list[dict], workflow_path: Path, echo: bool = False) -> list[tuple[str, str]]:
    """Run the workflow once per source. Return (card_id, status) pairs."""
    registry = build_registry()
    workflow = load_workflow(workflow_path, registry)
    services = build_services(prepare_state(reset=False))
    engine = Engine(registry, services, echo=echo)
    results = []
    for source in sources:
        inputs = {"card_id": source["card_id"], "source_page": source["page"], "today": date.today().isoformat()}
        result = engine.run(workflow, inputs)
        result.log.save(STATE / "runs" / f"{workflow.name}_{result.run_id}.json", result.status, inputs)
        changed = not result.log.events_of("ended_early")
        note = result.error or ("updated" if changed and result.ok else "no change")
        print(f"  {source['card_id']:<30} {result.status:<24} {note}")
        results.append((source["card_id"], result.status))
    return results


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Check official pages and update cards")
    parser.add_argument("--every", type=float, default=0, metavar="MINUTES", help="repeat every N minutes")
    parser.add_argument("--sources", default=str(ROOT / "sources.yaml"))
    parser.add_argument("--workflow", default=str(ROOT / "workflows" / "card_update.yaml"))
    parser.add_argument("--verbose", action="store_true", help="print the full run log")
    args = parser.parse_args(argv)

    sources = load_sources(Path(args.sources))
    while True:
        print(f"[{datetime.now():%Y-%m-%d %H:%M}] checking {len(sources)} sources")
        check_all(sources, Path(args.workflow), echo=args.verbose)
        if args.every <= 0:
            return 0
        time.sleep(args.every * 60)


if __name__ == "__main__":
    sys.exit(main())

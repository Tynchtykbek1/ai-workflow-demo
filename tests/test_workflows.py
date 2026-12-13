"""End-to-end: the real YAML workflows on a temporary copy of the demo data."""

import json
import shutil
import tempfile
import unittest
from pathlib import Path

from engine import Engine, load_workflow
from knowledge.llm import StubLLM
from knowledge.store import CardStore
from plugins import build_registry

ROOT = Path(__file__).resolve().parent.parent
CARD = "ersu_scholarship_deadline"


class WorkflowTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)
        shutil.copy(ROOT / "data" / "cards_seed.json", self.tmp / "cards.json")
        self.registry = build_registry()

    def run_flow(self, name, flaky=0, **inputs):
        services = {"store": CardStore(self.tmp / "cards.json"), "llm": StubLLM(flaky), "state_dir": self.tmp}
        workflow = load_workflow(ROOT / "workflows" / name, self.registry)
        inputs.setdefault("today", "2026-12-13")
        if "source_page" in workflow.inputs:
            inputs.setdefault("source_page", str(ROOT / "data" / "sources" / "ersu_scholarship.txt"))
        return Engine(self.registry, services, sleep=lambda s: None, echo=False).run(workflow, inputs)

    def states(self):
        cards = json.loads((self.tmp / "cards.json").read_text())["cards"]
        return {(c["version"], c["state"]) for c in cards if c["intent_id"] == CARD}

    def test_update_success_publishes_v2(self):
        result = self.run_flow("card_update.yaml", flaky=1)  # first AI call fails, retry fixes it
        self.assertTrue(result.ok)
        self.assertEqual(self.states(), {(1, "stale"), (2, "active")})
        self.assertEqual(json.loads((self.tmp / "bot_live.json").read_text())[CARD], 2)

    def test_second_run_ends_early(self):
        self.run_flow("card_update.yaml")
        result = self.run_flow("card_update.yaml")
        self.assertTrue(result.ok)
        self.assertEqual(len(result.log.events_of("ended_early")), 1)

    def test_bot_down_rolls_back_to_v1(self):
        result = self.run_flow("card_update.yaml", bot="down")
        self.assertEqual(result.status, "failed_and_compensated")
        self.assertEqual(self.states(), {(1, "active")})  # draft v2 deleted, v1 active again
        self.assertFalse((self.tmp / "index.json").exists())  # index restored (it did not exist)

    def test_bad_link_is_blocked(self):
        page = str(ROOT / "data" / "sources" / "ersu_scholarship_bad_link.txt")
        result = self.run_flow("card_update.yaml", source_page=page)
        self.assertEqual(result.failed_step, "check_links")
        self.assertEqual(self.states(), {(1, "active")})

    def test_moderator_reject(self):
        result = self.run_flow("card_update.yaml", moderator_decision="reject")
        self.assertEqual(result.failed_step, "approve")
        self.assertEqual(self.states(), {(1, "active")})

    def test_answer_and_refuse(self):
        answer = self.run_flow("answer.yaml", question="When is the ERSU scholarship deadline?")
        self.assertEqual(answer.outputs["reply"]["card_id"], CARD)
        self.assertIn("outdated", answer.outputs["reply"]["reply"])  # v1 expired on 2026-11-30
        refuse = self.run_flow("answer.yaml", question="Where can I buy a bike?")
        self.assertIn("Sorry", refuse.outputs["refuse"]["reply"])


if __name__ == "__main__":
    unittest.main()

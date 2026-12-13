"""Engine tests with tiny fake plugins. No domain code here: the engine is generic."""

import unittest

from engine import Engine, Registry, StepError, TransientError, WorkflowError, parse_workflow


def make_registry(calls):
    """Fake plugins that write what happened into `calls`."""
    registry = Registry()

    def ok(ctx, name="x"):
        calls.append(f"run {name}")
        return {"name": name}

    def undo(ctx, output, **params):
        calls.append(f"undo {output['name']}")

    def flaky(ctx, fail_times):
        if ctx.attempt <= fail_times:
            raise TransientError("temporary")
        return {"attempt": ctx.attempt}

    def broken(ctx):
        raise StepError("permanent")

    registry.add("ok", ok, compensate=undo)
    registry.add("flaky", flaky)
    registry.add("broken", broken)
    return registry


def run(steps, calls=None, inputs=None):
    calls = [] if calls is None else calls
    registry = make_registry(calls)
    workflow = parse_workflow({"name": "t", "inputs": inputs or {}, "steps": steps}, registry)
    return Engine(registry, sleep=lambda s: None, echo=False).run(workflow), calls


class ValidationTest(unittest.TestCase):
    def test_unknown_plugin_is_rejected_before_run(self):
        with self.assertRaisesRegex(WorkflowError, "unknown plugin"):
            parse_workflow({"name": "t", "steps": [{"id": "a", "uses": "nope"}]}, make_registry([]))

    def test_reference_to_later_step_is_rejected(self):
        steps = [{"id": "a", "uses": "ok", "with": {"name": "${steps.b.name}"}}, {"id": "b", "uses": "ok"}]
        with self.assertRaisesRegex(WorkflowError, "later step"):
            parse_workflow({"name": "t", "steps": steps}, make_registry([]))

    def test_duplicate_id_is_rejected(self):
        steps = [{"id": "a", "uses": "ok"}, {"id": "a", "uses": "ok"}]
        with self.assertRaisesRegex(WorkflowError, "Duplicate"):
            parse_workflow({"name": "t", "steps": steps}, make_registry([]))


class RunTest(unittest.TestCase):
    def test_outputs_flow_to_next_step(self):
        result, calls = run([
            {"id": "a", "uses": "ok", "with": {"name": "${inputs.who}"}},
            {"id": "b", "uses": "ok", "with": {"name": "hi ${steps.a.name}"}},
        ], inputs={"who": "Tom"})
        self.assertTrue(result.ok)
        self.assertEqual(calls, ["run Tom", "run hi Tom"])

    def test_retry_then_success(self):
        result, _ = run([{"id": "f", "uses": "flaky", "with": {"fail_times": 2},
                          "retry": {"max_attempts": 3}}])
        self.assertTrue(result.ok)
        self.assertEqual(result.outputs["f"], {"attempt": 3})
        self.assertEqual(len(result.log.events_of("retry")), 2)

    def test_retry_gives_up(self):
        result, _ = run([{"id": "f", "uses": "flaky", "with": {"fail_times": 5},
                          "retry": {"max_attempts": 2}}])
        self.assertFalse(result.ok)
        self.assertEqual(result.failed_step, "f")

    def test_permanent_error_is_not_retried(self):
        result, _ = run([{"id": "b", "uses": "broken", "retry": {"max_attempts": 5}}])
        self.assertEqual(len(result.log.events_of("started")), 1)

    def test_saga_undoes_in_reverse_order(self):
        result, calls = run([
            {"id": "a", "uses": "ok", "with": {"name": "A"}},
            {"id": "b", "uses": "ok", "with": {"name": "B"}},
            {"id": "c", "uses": "broken"},
        ])
        self.assertEqual(result.status, "failed_and_compensated")
        self.assertEqual(calls, ["run A", "run B", "undo B", "undo A"])

    def test_continue_policy_ignores_failure(self):
        result, calls = run([
            {"id": "c", "uses": "broken", "on_failure": "continue"},
            {"id": "a", "uses": "ok", "with": {"name": "A"}},
        ])
        self.assertTrue(result.ok)
        self.assertEqual(calls, ["run A"])

    def test_when_and_end_if(self):
        result, calls = run([
            {"id": "a", "uses": "ok", "with": {"name": "A"}, "when": "${inputs.flag}"},
            {"id": "b", "uses": "ok", "with": {"name": "B"}, "end_if": "not ${inputs.flag}"},
            {"id": "c", "uses": "ok", "with": {"name": "C"}},
        ], inputs={"flag": False})
        self.assertTrue(result.ok)
        self.assertEqual(calls, ["run B"])


if __name__ == "__main__":
    unittest.main()

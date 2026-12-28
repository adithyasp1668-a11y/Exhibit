import unittest
from unittest.mock import patch
from uuid import uuid4

import manage as m


class ManagerTests(unittest.TestCase):
    def setUp(self):
        self.key = str(uuid4())
        self.plan = dict(id=self.key, scenario="F08", duration=60, revision="rev", phase="pending",
                         preview_expires="soon", events=[], active=False, expired=False)
        for name, result in [("journal", self.plan), ("execute", None), ("preflight", "rev")]:
            p = patch.object(m.guard, name, return_value=result)
            setattr(self, name, p.start())
            self.addCleanup(p.stop)
        p = patch("builtins.print")
        p.start()
        self.addCleanup(p.stop)

    def test_preview_never_reserves(self):
        for name in m.SCENARIOS:
            m.preview(name)
        self.journal.assert_not_called()
        self.execute.assert_not_called()

    def test_piped_input_cannot_approve(self):
        with patch.object(m.sys.stdin, "isatty", return_value=False), self.assertRaises(SystemExit):
            m.run("F08")
        self.journal.assert_not_called()

    def test_expired_or_incorrect_consent(self):
        with patch.object(m.sys.stdin, "isatty", return_value=True), patch.object(
                m.sys.stdout, "isatty", return_value=True), patch("builtins.input", return_value="YES"):
            with self.assertRaises(SystemExit):
                m.consent("APPROVE")
            with patch.object(m.time, "monotonic", side_effect=[0, 180]), self.assertRaises(SystemExit):
                m.consent("YES")

    def test_cancel_after_reservation(self):
        with patch.object(m, "consent", side_effect=[None, SystemExit()]), self.assertRaises(SystemExit):
            m.run("F08")
        self.execute.assert_not_called()

    def test_modified_plan_refused(self):
        self.plan["duration"] = 61
        with patch.object(m, "consent"), self.assertRaises(SystemExit):
            m.run("F08")
        self.execute.assert_not_called()

    def test_unclear_response_never_repeats(self):
        self.execute.side_effect = TimeoutError()
        with patch.object(m, "consent") as consent, self.assertRaisesRegex(SystemExit, "Do not repeat"):
            m.run("F08")
        consent.assert_called_with("APPROVE F08 " + self.key)
        self.execute.assert_called_once_with(self.key, 60)

    def test_disposable_scenarios_are_pinned(self):
        with patch.object(m, "consent"), patch.object(m.subprocess, "run") as command:
            for name in m.ISOLATED:
                m.run(name)
                args = command.call_args.args[0]
                self.assertIn("faults/rehearsal/run.py", args)
                self.assertEqual(args[args.index("--cases") + 1], name)
        self.journal.assert_not_called()
        self.execute.assert_not_called()


if __name__ == "__main__":
    unittest.main()

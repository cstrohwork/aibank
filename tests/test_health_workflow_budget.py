import re
import unittest
from pathlib import Path


WORKFLOW = (
    Path(__file__).resolve().parents[1]
    / ".github"
    / "workflows"
    / "capitalsignal-health.yml"
)


class HealthWorkflowBudgetTests(unittest.TestCase):
    def test_health_job_retains_bounded_execution_headroom(self):
        text = WORKFLOW.read_text(encoding="utf-8")
        timeout = re.search(
            r"(?m)^    timeout-minutes: \$\{\{ github\.event_name == 'pull_request' "
            r"&& (\d+) \|\| (\d+) \}\}$",
            text,
        )
        self.assertIsNotNone(timeout)
        pr_minutes, other_minutes = map(int, timeout.groups())
        self.assertGreaterEqual(pr_minutes, 15)
        self.assertLessEqual(pr_minutes, 20)
        self.assertEqual(other_minutes, 10)

    def test_health_report_and_serialization_safeguards_remain(self):
        text = WORKFLOW.read_text(encoding="utf-8")
        self.assertIn(
            "group: ${{ github.event_name == 'pull_request' && "
            "format('capitalsignal-health-pr-{0}', github.event.pull_request.number) "
            "|| 'capitalsignal-health' }}",
            text,
        )
        self.assertRegex(text, r"(?m)^\s*cancel-in-progress:\s*false\s*$")
        self.assertIn("python -m unittest discover -s tests -v", text)
        self.assertIn("node --test tests/atlas-core.test.cjs", text)
        self.assertIn("if-no-files-found: error", text)
        self.assertGreaterEqual(text.count("if: always()"), 3)


if __name__ == "__main__":
    unittest.main()

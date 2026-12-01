import csv
import io
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from tck_report import load_reports, render_csv, render_markdown, status


class ReportTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)

    def write(self, provider, name, *, tests, failures=0, errors=0, skipped=0, file=None):
        folder = self.root / "runners" / f"runner-{provider}" / "target" / "surefire-reports"
        folder.mkdir(parents=True, exist_ok=True)
        (folder / (file or f"TEST-{name}.xml")).write_text(
            f'<testsuite name="{name}" tests="{tests}" failures="{failures}" '
            f'errors="{errors}" skipped="{skipped}"/>', encoding="utf-8"
        )

    def test_counts_and_differences(self):
        self.write("liberty", "tck.Sample", tests=4, failures=1, skipped=1)
        self.write("glassfish", "tck.Sample", tests=4)
        self.write("wildfly", "tck.Sample", tests=4, errors=1)
        reports = load_reports(self.root)
        rows = list(csv.DictReader(io.StringIO(render_csv(reports))))
        self.assertEqual(rows[0]["Open Liberty pass"], "2")
        self.assertEqual(rows[0]["WildFly error"], "1")
        self.assertEqual(rows[0]["Comparison"], "Different")
        self.assertIn("**Different**", render_markdown(reports))

    def test_absence_is_not_zero_and_files_aggregate(self):
        self.write("liberty", "tck.Sample", tests=2)
        self.write("liberty", "tck.Sample", tests=3, file="TEST-repeated.xml")
        reports = load_reports(self.root)
        row = next(csv.DictReader(io.StringIO(render_csv(reports))))
        self.assertEqual(row["Open Liberty pass"], "5")
        self.assertEqual(row["GlassFish pass"], "")
        self.assertEqual(row["Comparison"], "Missing data")

    def test_invalid_counts_raise_with_file(self):
        self.write("liberty", "tck.Bad", tests=1, failures=2)
        with self.assertRaisesRegex(ValueError, r"TEST-tck\.Bad\.xml"):
            load_reports(self.root)

    def test_cli_requires_at_least_one_report(self):
        command = [sys.executable, str(Path(__file__).with_name("tck_report.py")),
                   "--root", str(self.root)]
        missing = subprocess.run(command, capture_output=True, text=True)
        self.assertEqual(missing.returncode, 2)
        self.assertIn("No Surefire reports", missing.stderr)
        self.write("liberty", "tck.Sample", tests=2)
        result = subprocess.run(command + ["--format", "csv"], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("tck.Sample", result.stdout)

    def test_status_notices_differences_with_missing_data(self):
        self.assertEqual(status([(1, 0, 0, 0), (0, 1, 0, 0), None]),
                         "Different; missing data")
        self.assertEqual(status([(1, 0, 0, 0)] * 3), "Same")

#!/usr/bin/env python3
"""Compare local Surefire reports across the Jakarta Data TCK runners."""

import argparse
import csv
import io
import sys
from html import escape
from pathlib import Path
from xml.etree import ElementTree

PROVIDERS = {
    "liberty": "Open Liberty",
    "glassfish": "GlassFish",
    "wildfly": "WildFly",
}
FIELDS = ("pass", "fail", "error", "skip")


def read_report(path):
    try:
        suite = ElementTree.parse(path).getroot()
        name = suite.get("name")
        if suite.tag != "testsuite" or not name:
            raise ValueError("expected a named Surefire testsuite")
        total = int(suite.attrib["tests"])
        failed, errors, skipped = (
            int(suite.get(field, "0")) for field in ("failures", "errors", "skipped")
        )
        passed = total - failed - errors - skipped
        counts = (passed, failed, errors, skipped)
        if min(counts) < 0:
            raise ValueError("invalid test counts")
        return name, counts
    except (ElementTree.ParseError, KeyError, OSError, ValueError) as exc:
        raise ValueError(f"{path}: {exc}") from exc


def load_reports(root):
    reports = {}
    for provider in PROVIDERS:
        folder = root / "runners" / f"runner-{provider}" / "target" / "surefire-reports"
        for path in sorted(folder.glob("TEST-*.xml")):
            name, counts = read_report(path)
            by_provider = reports.setdefault(name, {})
            previous = by_provider.get(provider, (0, 0, 0, 0))
            by_provider[provider] = tuple(a + b for a, b in zip(previous, counts))
    return reports


def status(counts):
    observed = {count for count in counts if count is not None}
    different = len(observed) > 1
    if None in counts:
        return "Different; missing data" if different else "Missing data"
    return "Different" if different else "Same"


def comparison_rows(reports):
    for name, by_provider in sorted(reports.items()):
        counts = [by_provider.get(provider) for provider in PROVIDERS]
        yield name, counts, status(counts)


def render_csv(reports):
    output = io.StringIO()
    writer = csv.writer(output, lineterminator="\n")
    writer.writerow([
        "Test class",
        *(f"{provider} {field}" for provider in PROVIDERS.values() for field in FIELDS),
        "Comparison",
    ])
    for name, counts, comparison in comparison_rows(reports):
        values = [v for count in counts for v in (count if count is not None else ("",) * 4)]
        writer.writerow([name, *values, comparison])
    return output.getvalue()


def render_markdown(reports):
    lines = [
        "# Jakarta Data TCK comparison",
        "",
        "Counts are pass / fail / error / skip. A dash means no report for that class.",
        "",
        "| Test class | " + " | ".join(PROVIDERS.values()) + " | Comparison |",
        "| --- | " + " | ".join(["---:"] * len(PROVIDERS)) + " | --- |",
    ]
    for name, counts, comparison in comparison_rows(reports):
        values = [" / ".join(map(str, count)) if count is not None else "—" for count in counts]
        label = f"**{comparison}**" if comparison.startswith("Different") else comparison
        safe_name = escape(name).replace("|", "&#124;").replace("\n", " ")
        lines.append("| " + " | ".join([safe_name, *values, label]) + " |")
    return "\n".join(lines) + "\n"


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1],
                        help="repository root containing runners/ (default: this checkout)")
    parser.add_argument("--format", choices=("markdown", "csv"), default="markdown")
    args = parser.parse_args(argv)
    try:
        reports = load_reports(args.root)
        if not reports:
            raise ValueError(f"No Surefire reports under {args.root / 'runners'}")
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2
    print((render_csv if args.format == "csv" else render_markdown)(reports), end="")
    return 0


if __name__ == "__main__":
    sys.exit(main())

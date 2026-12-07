"""Test regular expressions against sample cases and flag risky patterns.

Cases file format (one case per line, fields separated by a tab):
    PATTERN<TAB>INPUT<TAB>expected
where expected is "match" or "nomatch". Lines starting with # are
comments and blank lines are skipped. With --pattern, the cases file
holds INPUT<TAB>expected instead and the pattern comes from the flag.

Rules:
  RX001 error    pattern does not compile (re.error message is shown)
  RX002 error    a case's actual result differs from its expected result
  RX003 warning  nested quantifier, e.g. (a+)+ or (\\w+)+ -- a
                 catastrophic-backtracking risk. Detected with a regex
                 over the pattern text, so it is a heuristic: it cannot
                 tell an escaped parenthesis from a real group, or a
                 quantifier inside a character class from one outside it.
  RX004 warning  pattern starts with greedy .* or .+ (likely slow and
                 over-matching). A lazy .*? / .+? does not warn.
  RX005 info     pattern has no anchors (^ / $ / \\A / \\z) and is used
                 with search semantics. Noted only, never fails a run.
  RX006 warning  a case input matched, but the match is an empty string.

Exit codes: 0 all cases pass and no warnings, 2 a case failed or a
warning was raised, 1 usage error (missing file, malformed case line,
unknown flag). --format json prints the same report as JSON.
"""

from __future__ import annotations

import argparse
import json
import pathlib
import re
import sys

FLAG_MAP = {"i": re.IGNORECASE, "m": re.MULTILINE, "s": re.DOTALL, "x": re.VERBOSE}

# A quantified group followed by a quantifier: (a+)+, (a*)*, (a+)*,
# (\w+)+, (a{2,4})+. Heuristic -- see the module docstring.
NESTED_QUANT_RE = re.compile(r"\([^()]*([+*?]|\{\d+(,\d*)?\})[^()]*\)[+*?]")

# Greedy .* or .+ at the start, optionally after a ^ or \A anchor.
# The (?!\?) keeps lazy .*? / .+? out of it.
GREEDY_PREFIX_RE = re.compile(r"^(?:\^|\\A)?(?:\.\*|\.\+)(?!\?)")


class Parser(argparse.ArgumentParser):
    """ArgumentParser that exits 1, not 2, on a usage error."""

    def error(self, message: str) -> None:  # noqa: D102
        self.print_usage(sys.stderr)
        print(f"{self.prog}: error: {message}", file=sys.stderr)
        raise SystemExit(1)


def parse_flags(spec: str) -> int:
    """Turn a flag string like "im" into a re flag value."""
    flags = 0
    for ch in spec:
        if ch not in FLAG_MAP:
            raise ValueError(f"unknown flag {ch!r} (use i, m, s, x)")
        flags |= FLAG_MAP[ch]
    return flags


def has_nested_quantifier(pattern: str) -> bool:
    """True when a quantified group is itself quantified, e.g. (a+)+."""
    return NESTED_QUANT_RE.search(pattern) is not None


def has_greedy_prefix(pattern: str) -> bool:
    """True when the pattern starts with greedy .* or .+."""
    return GREEDY_PREFIX_RE.match(pattern) is not None


def has_anchor(pattern: str) -> bool:
    """True when the pattern contains ^, $, \\A, \\Z or \\z as an anchor.

    A ^ inside a character class ([^a]) is not an anchor, and neither
    is an escaped \\$ -- the scan skips class contents and escapes.
    """
    in_class = False
    i = 0
    while i < len(pattern):
        ch = pattern[i]
        if ch == "\\":
            nxt = pattern[i + 1] if i + 1 < len(pattern) else ""
            if not in_class and nxt in "AzZ":
                return True
            i += 2
            continue
        if ch == "[" and not in_class:
            in_class = True
            i += 1
            # A leading ^ or ] just after [ is literal, not the class
            # opener's negation or its close.
            if i < len(pattern) and pattern[i] == "^":
                i += 1
            if i < len(pattern) and pattern[i] == "]":
                i += 1
            continue
        if ch == "]" and in_class:
            in_class = False
            i += 1
            continue
        if not in_class and ch in "^$":
            return True
        i += 1
    return False


def pattern_issues(pattern: str) -> list[dict]:
    """RX003 / RX004 / RX005 for one pattern, in rule order."""
    issues = []
    if has_nested_quantifier(pattern):
        issues.append(
            {
                "code": "RX003",
                "level": "warning",
                "message": (
                    "nested quantifier (e.g. (a+)+) -- catastrophic-"
                    "backtracking risk; heuristic, see SKILL.md"
                ),
            }
        )
    if has_greedy_prefix(pattern):
        issues.append(
            {
                "code": "RX004",
                "level": "warning",
                "message": (
                    "pattern starts with greedy .* or .+ -- likely slow "
                    "and over-matching"
                ),
            }
        )
    if not has_anchor(pattern):
        issues.append(
            {
                "code": "RX005",
                "level": "info",
                "message": (
                    "pattern has no anchors (^ / $ / \\A / \\z); "
                    "search semantics apply"
                ),
            }
        )
    return issues


def parse_cases_text(text: str, pattern: str | None) -> list[dict]:
    """Parse a cases file. With pattern set, lines are INPUT<TAB>expected."""
    cases: list[dict] = []
    for lineno, raw in enumerate(text.splitlines(), start=1):
        if not raw.strip() or raw.lstrip().startswith("#"):
            continue
        fields = raw.split("\t")
        if pattern is None:
            if len(fields) != 3:
                raise ValueError(
                    f"line {lineno}: expected PATTERN<TAB>INPUT<TAB>expected, "
                    f"got {len(fields)} field(s)"
                )
            pat, inp, expected = fields
        else:
            if len(fields) != 2:
                raise ValueError(
                    f"line {lineno}: expected INPUT<TAB>expected, "
                    f"got {len(fields)} field(s)"
                )
            pat, inp, expected = pattern, fields[0], fields[1]
        if expected not in ("match", "nomatch"):
            raise ValueError(
                f"line {lineno}: expected must be 'match' or 'nomatch', "
                f"got {expected!r}"
            )
        cases.append({"pattern": pat, "input": inp, "expected": expected})
    return cases


def run_cases(cases: list[dict], flags: int) -> tuple[list[dict], list[dict]]:
    """Run every case. Returns (per-case results, issues)."""
    compiled: dict[str, object] = {}
    seen: list[str] = []
    for case in cases:
        pat = case["pattern"]
        if pat not in compiled:
            try:
                compiled[pat] = re.compile(pat, flags)
            except re.error as exc:
                compiled[pat] = exc
            seen.append(pat)

    issues: list[dict] = []
    for pat in seen:
        if isinstance(compiled[pat], re.error):
            continue  # RX001 is reported per case below
        for issue in pattern_issues(pat):
            issues.append({**issue, "pattern": pat, "case": None})

    results: list[dict] = []
    for index, case in enumerate(cases, start=1):
        pat = case["pattern"]
        comp = compiled[pat]
        result = {
            "index": index,
            "pattern": pat,
            "input": case["input"],
            "expected": case["expected"],
            "actual": None,
            "ok": False,
        }
        if isinstance(comp, re.error):
            issues.append(
                {
                    "code": "RX001",
                    "level": "error",
                    "message": f"pattern does not compile: {comp}",
                    "pattern": pat,
                    "case": index,
                }
            )
            result["actual"] = "error"
            results.append(result)
            continue
        found = comp.search(case["input"])
        actual = "match" if found else "nomatch"
        result["actual"] = actual
        result["ok"] = actual == case["expected"]
        if not result["ok"]:
            issues.append(
                {
                    "code": "RX002",
                    "level": "error",
                    "message": (
                        f"case {index}: expected {case['expected']}, "
                        f"got {actual}"
                    ),
                    "pattern": pat,
                    "case": index,
                }
            )
        elif found is not None and found.group() == "":
            issues.append(
                {
                    "code": "RX006",
                    "level": "warning",
                    "message": f"case {index}: pattern matched an empty string",
                    "pattern": pat,
                    "case": index,
                }
            )
        results.append(result)
    return results, issues


def build_text(results: list[dict], issues: list[dict]) -> str:
    """Text report: pattern issues, per-case PASS/FAIL, summary."""
    lines: list[str] = []
    for issue in issues:
        if issue["case"] is None:
            lines.append(f"{issue['code']} {issue['level']}: {issue['message']}")
    for result in results:
        status = "PASS" if result["ok"] else "FAIL"
        line = (
            f"{status} {result['index']}: {result['pattern']!r} on "
            f"{result['input']!r} -> {result['actual']} "
            f"(expected {result['expected']})"
        )
        case_issues = [i for i in issues if i["case"] == result["index"]]
        if any(i["code"] == "RX002" for i in case_issues):
            line += " [RX002]"
        if any(i["code"] == "RX001" for i in case_issues):
            line += " [RX001]"
        lines.append(line)
        for issue in case_issues:
            if issue["code"] in ("RX001", "RX006"):
                lines.append(
                    f"{issue['code']} {issue['level']}: {issue['message']}"
                )
    passed = sum(1 for r in results if r["ok"])
    failed = len(results) - passed
    lines.append(f"{passed} passed, {failed} failed")
    warnings = sum(1 for i in issues if i["level"] == "warning")
    if warnings:
        lines.append(f"{warnings} warning(s)")
    return "\n".join(lines)


def build_json(
    results: list[dict], issues: list[dict], pattern: str | None
) -> dict:
    """JSON report with the same content as the text report."""
    passed = sum(1 for r in results if r["ok"])
    failed = len(results) - passed
    payload: dict = {
        "ok": failed == 0
        and not any(i["level"] in ("warning", "error") for i in issues),
        "passed": passed,
        "failed": failed,
        "cases": [
            {
                "index": r["index"],
                "pattern": r["pattern"],
                "input": r["input"],
                "expected": r["expected"],
                "actual": r["actual"],
                "ok": r["ok"],
            }
            for r in results
        ],
        "issues": issues,
    }
    if pattern is not None:
        payload["pattern"] = pattern
    return payload


def report_exit_code(results: list[dict], issues: list[dict]) -> int:
    """0 when every case passes and nothing warns, else 2."""
    failed = sum(1 for r in results if not r["ok"])
    bad = sum(1 for i in issues if i["level"] in ("warning", "error"))
    return 2 if (failed or bad) else 0


def emit(results: list[dict], issues: list[dict], fmt: str, pattern: str | None) -> int:
    """Print the report in the requested format and return the exit code."""
    if fmt == "json":
        print(json.dumps(build_json(results, issues, pattern), indent=2))
    else:
        print(build_text(results, issues))
    return report_exit_code(results, issues)


def main(argv: list[str] | None = None) -> int:
    parser = Parser(
        prog="regex-test",
        description="Test regular expressions against sample cases.",
    )
    parser.add_argument(
        "cases",
        nargs="?",
        metavar="CASES-FILE",
        help="cases file: PATTERN<TAB>INPUT<TAB>expected per line",
    )
    parser.add_argument(
        "--pattern",
        default=None,
        metavar="PATTERN",
        help="test one pattern; the cases file then holds INPUT<TAB>expected",
    )
    parser.add_argument(
        "--cases-file",
        dest="cases_file",
        default=None,
        metavar="FILE",
        help="cases file (same as the positional argument)",
    )
    parser.add_argument(
        "--flags",
        default="",
        metavar="LETTERS",
        help="regex flags as letters: i (ignore case), m (multiline), "
        "s (dot matches newline), x (verbose)",
    )
    parser.add_argument(
        "--format", choices=["text", "json"], default="text",
        help="report format (default: text)",
    )
    args = parser.parse_args(argv)

    try:
        flags = parse_flags(args.flags)
    except ValueError as exc:
        print(f"regex-test: {exc}", file=sys.stderr)
        return 1

    if args.cases_file and args.cases:
        print(
            "regex-test: give the cases file once, as a positional "
            "argument or --cases-file",
            file=sys.stderr,
        )
        return 1
    cases_path = args.cases_file or args.cases
    if not cases_path:
        print("regex-test: no cases file given", file=sys.stderr)
        return 1
    path = pathlib.Path(cases_path)
    if not path.is_file():
        print(f"regex-test: not a file: {path}", file=sys.stderr)
        return 1
    try:
        text = path.read_text()
    except OSError as exc:
        print(f"regex-test: cannot read {path}: {exc}", file=sys.stderr)
        return 1
    try:
        cases = parse_cases_text(text, args.pattern)
    except ValueError as exc:
        print(f"regex-test: {exc}", file=sys.stderr)
        return 1
    if not cases:
        print(f"regex-test: no cases found in {path}", file=sys.stderr)
        return 1

    # In --pattern mode, compile once up front so a bad pattern is a
    # single RX001 instead of one per case.
    if args.pattern is not None:
        try:
            re.compile(args.pattern, flags)
        except re.error as exc:
            issues = [
                {
                    "code": "RX001",
                    "level": "error",
                    "message": f"pattern does not compile: {exc}",
                    "pattern": args.pattern,
                    "case": None,
                }
            ]
            return emit([], issues, args.format, args.pattern)

    results, issues = run_cases(cases, flags)
    return emit(results, issues, args.format, args.pattern)


if __name__ == "__main__":
    raise SystemExit(main())

"""Tests for regex-test: detectors, rules RX001-RX006, flags, JSON, exit codes."""

import json
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

from regex_test import (  # noqa: E402
    has_anchor,
    has_greedy_prefix,
    has_nested_quantifier,
    parse_flags,
    run_cases,
)

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "regex_test.py"


def run_cli(argv):
    return subprocess.run(
        [sys.executable, str(SCRIPT), *argv],
        capture_output=True,
        text=True,
    )


def write_cases(tmp_path, text, name="cases.tsv"):
    path = tmp_path / name
    path.write_text(text)
    return path


# --- detectors (function level) ---


def test_nested_quantifier_examples():
    for pattern in ("(a+)+", "(a*)*", "(a+)*", r"(\w+)+", "(a{2,4})+"):
        assert has_nested_quantifier(pattern) is True, pattern


def test_nested_quantifier_negative():
    for pattern in ("(ab)+", "a+", "(a|b)+", "(a+)", "a*b", r"\d+"):
        assert has_nested_quantifier(pattern) is False, pattern


def test_greedy_prefix_positive():
    for pattern in (".*foo", ".+foo", "^.*foo", r"\A.+bar", ".*", ".+"):
        assert has_greedy_prefix(pattern) is True, pattern


def test_greedy_prefix_negative():
    for pattern in (".*?foo", ".+?foo", "foo.*bar", "[.*]foo", "a.*b"):
        assert has_greedy_prefix(pattern) is False, pattern


def test_has_anchor_positive():
    for pattern in ("^abc", "abc$", r"\Aabc", r"abc\Z", r"\Aabc\z", "^a|b$"):
        assert has_anchor(pattern) is True, pattern


def test_has_anchor_negative():
    # ^ inside a character class and an escaped \$ are not anchors.
    for pattern in ("abc", "[^a]+", r"a\$b"):
        assert has_anchor(pattern) is False, pattern


def test_parse_flags():
    assert parse_flags("im") == re.IGNORECASE | re.MULTILINE
    assert parse_flags("") == 0
    assert parse_flags("sx") == re.DOTALL | re.VERBOSE


def test_parse_flags_unknown_letter():
    try:
        parse_flags("z")
    except ValueError as exc:
        assert "unknown flag" in str(exc)
    else:
        raise AssertionError("expected ValueError")


def test_flags_multiline_function_level():
    cases = [{"pattern": "^b", "input": "a\nb", "expected": "match"}]
    results, _ = run_cases(cases, re.MULTILINE)
    assert results[0]["ok"] is True
    results, _ = run_cases(cases, 0)
    assert results[0]["ok"] is False


def test_flags_dotall_function_level():
    cases = [{"pattern": "a.b", "input": "a\nb", "expected": "match"}]
    results, _ = run_cases(cases, re.DOTALL)
    assert results[0]["ok"] is True
    results, _ = run_cases(cases, 0)
    assert results[0]["ok"] is False


# --- CLI: happy path and RX002 ---


def test_all_pass_exit_zero_and_summary(tmp_path):
    path = write_cases(tmp_path, "^abc$\tabc\tmatch\n^abc$\txyz\tnomatch\n")
    result = run_cli([str(path)])
    assert result.returncode == 0
    assert "PASS 1:" in result.stdout
    assert "PASS 2:" in result.stdout
    assert "2 passed, 0 failed" in result.stdout


def test_rx002_expected_match_got_nomatch(tmp_path):
    path = write_cases(tmp_path, "^abc$\txyz\tmatch\n")
    result = run_cli([str(path)])
    assert result.returncode == 2
    assert "FAIL 1:" in result.stdout
    assert "[RX002]" in result.stdout
    assert "0 passed, 1 failed" in result.stdout


def test_rx002_expected_nomatch_got_match(tmp_path):
    path = write_cases(tmp_path, "^abc$\tabc\tnomatch\n")
    result = run_cli([str(path)])
    assert result.returncode == 2
    assert "FAIL 1:" in result.stdout
    assert "[RX002]" in result.stdout


def test_summary_line_counts(tmp_path):
    path = write_cases(
        tmp_path, "^a$\ta\tmatch\n^b$\ta\tmatch\n^c$\tc\tmatch\n"
    )
    result = run_cli([str(path)])
    assert result.returncode == 2
    assert "2 passed, 1 failed" in result.stdout


def test_comments_and_blank_lines_skipped(tmp_path):
    path = write_cases(
        tmp_path, "# a comment\n\n^abc$\tabc\tmatch\n\n# another\n"
    )
    result = run_cli([str(path)])
    assert result.returncode == 0
    assert "1 passed, 0 failed" in result.stdout


# --- CLI: RX001 ---


def test_rx001_invalid_pattern_in_cases_file(tmp_path):
    path = write_cases(tmp_path, "(a\taaa\tmatch\n")
    result = run_cli([str(path)])
    assert result.returncode == 2
    assert "RX001 error:" in result.stdout
    assert "unterminated" in result.stdout
    assert "FAIL 1:" in result.stdout
    assert "0 passed, 1 failed" in result.stdout


def test_rx001_pattern_mode_single_report(tmp_path):
    path = write_cases(tmp_path, "aaa\tmatch\n")
    result = run_cli(["--pattern", "(a", "--cases-file", str(path)])
    assert result.returncode == 2
    assert "RX001 error:" in result.stdout
    assert result.stdout.count("RX001") == 1
    assert "0 passed, 0 failed" in result.stdout


def test_rx001_other_cases_still_run(tmp_path):
    path = write_cases(tmp_path, "(a\taaa\tmatch\n^abc$\tabc\tmatch\n")
    result = run_cli([str(path)])
    assert result.returncode == 2
    assert "FAIL 1:" in result.stdout
    assert "PASS 2:" in result.stdout
    assert "1 passed, 1 failed" in result.stdout


# --- CLI: RX003 ---


def test_rx003_nested_quantifier_warns_but_cases_pass(tmp_path):
    path = write_cases(tmp_path, "(a+)+\taaa\tmatch\n")
    result = run_cli([str(path)])
    assert result.returncode == 2  # warning fails the run
    assert "RX003 warning:" in result.stdout
    assert "PASS 1:" in result.stdout
    assert "1 passed, 0 failed" in result.stdout
    assert "1 warning(s)" in result.stdout


def test_rx003_word_class_nested(tmp_path):
    path = write_cases(tmp_path, "(\\w+)+\tabc\tmatch\n")
    result = run_cli([str(path)])
    assert result.returncode == 2
    assert "RX003 warning:" in result.stdout


def test_rx003_no_warning_for_plain_group(tmp_path):
    path = write_cases(tmp_path, "(ab)+\tabab\tmatch\n")
    result = run_cli([str(path)])
    assert result.returncode == 0
    assert "RX003" not in result.stdout


# --- CLI: RX004 ---


def test_rx004_greedy_prefix_warns(tmp_path):
    path = write_cases(tmp_path, ".*foo\txfoo\tmatch\n")
    result = run_cli([str(path)])
    assert result.returncode == 2
    assert "RX004 warning:" in result.stdout
    assert "PASS 1:" in result.stdout


def test_rx004_greedy_plus_after_anchor(tmp_path):
    path = write_cases(tmp_path, "^.+bar\txbar\tmatch\n")
    result = run_cli([str(path)])
    assert "RX004 warning:" in result.stdout


def test_rx004_lazy_prefix_no_warning(tmp_path):
    path = write_cases(tmp_path, ".*?foo\txfoo\tmatch\n")
    result = run_cli([str(path)])
    assert result.returncode == 0
    assert "RX004" not in result.stdout


def test_rx004_mid_pattern_no_warning(tmp_path):
    path = write_cases(tmp_path, "^foo.*bar$\tfooxxbar\tmatch\n")
    result = run_cli([str(path)])
    assert result.returncode == 0
    assert "RX004" not in result.stdout


# --- CLI: RX005 ---


def test_rx005_info_does_not_fail_run(tmp_path):
    path = write_cases(tmp_path, "abc\txabcx\tmatch\n")
    result = run_cli([str(path)])
    assert result.returncode == 0
    assert "RX005 info:" in result.stdout
    assert "1 passed, 0 failed" in result.stdout


def test_rx005_no_info_when_anchored(tmp_path):
    path = write_cases(tmp_path, "^abc$\tabc\tmatch\n")
    result = run_cli([str(path)])
    assert result.returncode == 0
    assert "RX005" not in result.stdout


# --- CLI: RX006 ---


def test_rx006_empty_match_warns(tmp_path):
    path = write_cases(tmp_path, "a*\tbbb\tmatch\n")
    result = run_cli([str(path)])
    assert result.returncode == 2
    assert "PASS 1:" in result.stdout  # it did match, just empty
    assert "RX006 warning:" in result.stdout
    assert "empty string" in result.stdout


def test_rx006_no_warning_for_nonempty_match(tmp_path):
    path = write_cases(tmp_path, "a+\taaa\tmatch\n")
    result = run_cli([str(path)])
    assert result.returncode == 0
    assert "RX006" not in result.stdout


# --- CLI: --pattern mode and flags ---


def test_pattern_mode_two_field_cases(tmp_path):
    path = write_cases(tmp_path, "abc\tmatch\nxyz\tnomatch\n")
    result = run_cli(["--pattern", "^abc$", "--cases-file", str(path)])
    assert result.returncode == 0
    assert "2 passed, 0 failed" in result.stdout


def test_pattern_mode_positional_cases_file(tmp_path):
    path = write_cases(tmp_path, "abc\tmatch\n")
    result = run_cli(["--pattern", "^abc$", str(path)])
    assert result.returncode == 0
    assert "1 passed, 0 failed" in result.stdout


def test_flags_case_insensitive(tmp_path):
    path = write_cases(tmp_path, "ABC\tmatch\n")
    result = run_cli(["--pattern", "abc", "--flags", "i", "--cases-file", str(path)])
    assert result.returncode == 0
    assert "PASS 1:" in result.stdout


def test_flags_case_sensitive_by_default(tmp_path):
    path = write_cases(tmp_path, "ABC\tmatch\n")
    result = run_cli(["--pattern", "abc", "--cases-file", str(path)])
    assert result.returncode == 2
    assert "FAIL 1:" in result.stdout


# --- CLI: JSON ---


def test_json_output_failing_run(tmp_path):
    path = write_cases(tmp_path, "abc\tabc\tmatch\nabc\txyz\tmatch\n")
    result = run_cli([str(path), "--format", "json"])
    assert result.returncode == 2
    payload = json.loads(result.stdout)
    assert payload["ok"] is False
    assert payload["passed"] == 1
    assert payload["failed"] == 1
    assert payload["cases"][0]["actual"] == "match"
    assert payload["cases"][1]["actual"] == "nomatch"
    assert any(i["code"] == "RX002" for i in payload["issues"])
    assert any(i["code"] == "RX005" for i in payload["issues"])


def test_json_output_clean_run(tmp_path):
    path = write_cases(tmp_path, "^abc$\tabc\tmatch\n")
    result = run_cli([str(path), "--format", "json"])
    assert result.returncode == 0
    payload = json.loads(result.stdout)
    assert payload == {
        "ok": True,
        "passed": 1,
        "failed": 0,
        "cases": [
            {
                "index": 1,
                "pattern": "^abc$",
                "input": "abc",
                "expected": "match",
                "actual": "match",
                "ok": True,
            }
        ],
        "issues": [],
    }


def test_json_pattern_mode_includes_pattern(tmp_path):
    path = write_cases(tmp_path, "abc\tmatch\n")
    result = run_cli(
        ["--pattern", "^abc$", "--cases-file", str(path), "--format", "json"]
    )
    payload = json.loads(result.stdout)
    assert payload["pattern"] == "^abc$"
    assert payload["ok"] is True


# --- CLI: usage errors (exit 1) ---


def test_missing_file_exits_one(tmp_path):
    result = run_cli([str(tmp_path / "nope.tsv")])
    assert result.returncode == 1
    assert "not a file" in result.stderr


def test_no_cases_file_exits_one():
    result = run_cli([])
    assert result.returncode == 1


def test_malformed_line_exits_one(tmp_path):
    path = write_cases(tmp_path, "^abc$\tabc\n")
    result = run_cli([str(path)])
    assert result.returncode == 1
    assert "line 1" in result.stderr


def test_bad_expected_exits_one(tmp_path):
    path = write_cases(tmp_path, "^abc$\tabc\tmaybe\n")
    result = run_cli([str(path)])
    assert result.returncode == 1
    assert "match" in result.stderr


def test_empty_file_exits_one(tmp_path):
    path = write_cases(tmp_path, "# only a comment\n\n")
    result = run_cli([str(path)])
    assert result.returncode == 1
    assert "no cases" in result.stderr


def test_unknown_flag_exits_one(tmp_path):
    path = write_cases(tmp_path, "abc\tmatch\n")
    result = run_cli(["--pattern", "abc", "--flags", "z", "--cases-file", str(path)])
    assert result.returncode == 1
    assert "unknown flag" in result.stderr


def test_two_cases_files_exits_one(tmp_path):
    path = write_cases(tmp_path, "abc\tmatch\n")
    result = run_cli(["--pattern", "abc", "--cases-file", str(path), str(path)])
    assert result.returncode == 1

---
name: regex-test
description: Test regular expressions against sample cases and flag risky patterns before they ship, with per-case PASS/FAIL, exit codes, and JSON output. Works in Claude Code, Codex, and Gemini CLI as a skill, and in ChatGPT or Gemini chat as a pasted playbook. Use when a regex keeps surprising you, before pasting a pattern into code, or when a pattern is slow on long inputs.
---

# Test regular expressions against cases

A regex that looks right and a regex that is right are different
things, and the difference only shows up on the input you did not
think of. This skill makes the difference visible before the
pattern ships: write the cases first, run them, and fix the
pattern until every case passes and nothing warns.

## When to use it

- A regex keeps surprising you on real input.
- Before pasting a pattern into code.
- A pattern is slow on long inputs and you suspect backtracking.
- Reviewing a regex someone else wrote.

## How it works

### 1. Write the cases first

One case per line, tab-separated: pattern, input, expected result.

```tsv
^[a-z]+	hello	match
^[a-z]+	hello1	nomatch
^[a-z]+		nomatch
```

Lines starting with `#` are comments; blank lines are skipped.
Expected is `match` or `nomatch`. The cases are the spec: if a
case is missing, the behaviour it covers is untested.

To test one pattern against many inputs, put the pattern on the
command line and use two-field cases instead:

```bash
python scripts/regex_test.py --pattern '^[a-z]+$' --cases-file cases.tsv
```

The cases file then holds `INPUT<TAB>expected` per line. Flags go
with `--flags`: `i` ignore case, `m` multiline, `s` dot matches
newline, `x` verbose. Matching uses search semantics: the pattern
may match anywhere in the input unless it is anchored.

### 2. Run

```bash
python scripts/regex_test.py cases.tsv
python scripts/regex_test.py cases.tsv --format json
```

Output is one PASS/FAIL line per case and a summary line:

```text
PASS 1: '^[a-z]+' on 'hello' -> match (expected match)
FAIL 2: '^[a-z]+' on 'hello1' -> match (expected nomatch) [RX002]
PASS 3: '^[a-z]+' on '' -> nomatch (expected nomatch)
2 passed, 1 failed
```

Exit codes: `0` every case passes and nothing warns, `2` a case
fails or a warning was raised, `1` usage error (missing file,
malformed case line, unknown flag). Warnings fail the run on
purpose: a passing case set with a risky pattern is not a pass.

### 3. Fix the pattern, not the cases

A failing case means the pattern is wrong, or the case is. Change
one of them deliberately, never both at once to make the run
green. When the fix is a narrower pattern, add the input that
caught it as a new case first, watch it fail, then fix the
pattern and watch it pass.

## The five checks

Answer these before a regex ships:

1. Does every case pass? (Run the checker -- do not eyeball it.)
2. Does the pattern compile? (RX001 -- a typo is not a pattern.)
3. Is there a nested quantifier? (RX003 -- `(a+)+` and friends.)
4. Does it start with greedy `.*` or `.+`? (RX004 -- anchor it or
   make it lazy.)
5. Does it match empty strings it should not? (RX006 -- `a*`
   matches everywhere, including where there is no `a`.)

## Rules

- RX001 error: pattern does not compile. The `re.error` message
  is shown; fix the syntax, not the cases.
- RX002 error: a case's actual result differs from its expected
  result.
- RX003 warning: nested quantifier, e.g. `(a+)+`, `(a*)*`,
  `(a+)*`, `(\w+)+` -- catastrophic-backtracking risk. This is a
  heuristic: the check reads the pattern text with a regex, so it
  cannot tell an escaped parenthesis from a real group, or a
  quantifier inside a character class from one outside it. Treat a
  warning as "look at this group", not as proof of slowness, and
  confirm a real slowdown by timing the pattern on a long input.
- RX004 warning: the pattern starts with greedy `.*` or `.+`.
  Anchor the match or make the prefix lazy (`.*?`).
- RX005 info: the pattern has no anchors (`^` / `$` / `\A` /
  `\z`) and is used with search semantics. Noted only; it never
  fails a run. (On Python older than 3.14, `\z` does not compile;
  use `\Z` there.)
- RX006 warning: a case matched, but the match is an empty
  string. Usually the pattern can match nothing (`a*`, `(x)?`)
  and the case should say what a real match looks like.

## Scripts

- `scripts/regex_test.py` -- stdlib-only case runner, exit
  `0`/`2`/`1`, `--format json`, `--flags imsx`.

Runs on Python 3.9+ with no dependencies. Tests live in `tests/`
and use pytest.

## Using this skill outside Claude Code

The skill is plain Markdown plus one standalone script, so it works
anywhere:

- **Claude Code:** copy this directory to `~/.claude/skills/regex-test/`
- **Codex:** copy it to `~/.codex/skills/regex-test/`
- **Gemini CLI:** copy it to `~/.gemini/skills/regex-test/`
- **ChatGPT / Gemini chat:** paste this file into a Custom GPT's or a
  Gem's instructions (or attach it and say "follow this skill"), then
  run the script in a terminal.

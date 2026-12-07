# agent-skill-regex-test

A portable agent skill for testing regular expressions against
sample cases and flagging risky patterns before they ship. It works
in Claude Code, Codex, and Gemini CLI as a skill, and in ChatGPT or
Gemini chat as a pasted playbook.

A regex that looks right and a regex that is right are different
things, and the difference only shows up on the input you did not
think of. Write the cases first, run them, and fix the pattern
until every case passes and nothing warns.

## Install

```bash
git clone https://github.com/Gamttae/agent-skill-regex-test.git
```

Then copy the directory into your agent's skills folder (same `SKILL.md`
format works in all of them):

| Tool | Skills folder |
| --- | --- |
| Claude Code | `~/.claude/skills/regex-test` |
| Codex | `~/.codex/skills/regex-test` |
| Gemini CLI | `~/.gemini/skills/regex-test` |
| ChatGPT / Gemini chat | paste `SKILL.md` into a Custom GPT's or Gem's instructions, or attach it and say "follow this skill" |

`SKILL.md` at the repo root is the skill; `scripts/` holds its tool.

## Use the script directly

No Claude needed — the script is plain Python 3.9+, zero dependencies.

```bash
python scripts/regex_test.py cases.tsv
python scripts/regex_test.py --pattern '^abc$' --cases-file cases.tsv
python scripts/regex_test.py cases.tsv --format json
```

A cases file holds one case per line, tab-separated:
`PATTERN<TAB>INPUT<TAB>expected`, where expected is `match` or
`nomatch`. Lines starting with `#` are comments; blank lines are
skipped. With `--pattern`, the cases file holds
`INPUT<TAB>expected` instead. Flags go with `--flags`: `i` ignore
case, `m` multiline, `s` dot matches newline, `x` verbose.

Output is one PASS/FAIL line per case plus a summary line
(`N passed, M failed`). Exit codes: `0` every case passes and
nothing warns, `2` a case fails or a warning was raised, `1` usage
error (missing file, malformed case line, unknown flag).
`--format json` prints the same report as JSON.

## Example: before and after

A first attempt at "is this an email address", written as a cases
file (`email-before.tsv`):

```tsv
.*@.*	alice@example.com	match
.*@.*	not-an-email	nomatch
.*@.*	@	match
```

```bash
$ python scripts/regex_test.py email-before.tsv
RX004 warning: pattern starts with greedy .* or .+ -- likely slow and over-matching
RX005 info: pattern has no anchors (^ / $ / \A / \z); search semantics apply
PASS 1: '.*@.*' on 'alice@example.com' -> match (expected match)
PASS 2: '.*@.*' on 'not-an-email' -> nomatch (expected nomatch)
PASS 3: '.*@.*' on '@' -> match (expected match)
3 passed, 0 failed
1 warning(s)
```

Every case passes, but the run still exits 2: the pattern is
unanchored, starts with a greedy `.*`, and happily accepts `@`
with nothing on either side. The cases pass; the pattern is still
wrong. The fix is a narrower, anchored pattern -- and the third
case's expectation changes with it, because `@` is not an email
(`email-after.tsv`):

```tsv
^[a-z0-9._%+-]+@[a-z0-9.-]+\.[a-z]{2,}$	alice@example.com	match
^[a-z0-9._%+-]+@[a-z0-9.-]+\.[a-z]{2,}$	not-an-email	nomatch
^[a-z0-9._%+-]+@[a-z0-9.-]+\.[a-z]{2,}$	@	nomatch
```

```bash
$ python scripts/regex_test.py email-after.tsv
PASS 1: '^[a-z0-9._%+-]+@[a-z0-9.-]+\\.[a-z]{2,}$' on 'alice@example.com' -> match (expected match)
PASS 2: '^[a-z0-9._%+-]+@[a-z0-9.-]+\\.[a-z]{2,}$' on 'not-an-email' -> nomatch (expected nomatch)
PASS 3: '^[a-z0-9._%+-]+@[a-z0-9.-]+\\.[a-z]{2,}$' on '@' -> nomatch (expected nomatch)
3 passed, 0 failed
```

Exits 0: every case passes and nothing warns. Both runs above are
the script's real output for those two files.

## Rules

- RX001 error: pattern does not compile. The `re.error` message
  is shown.
- RX002 error: a case's actual result (`match` / `nomatch`)
  differs from its expected result.
- RX003 warning: nested quantifier, e.g. `(a+)+`, `(a*)*`,
  `(a+)*`, `(\w+)+` -- catastrophic-backtracking risk. This is a
  heuristic: the check reads the pattern text with a regex, so it
  cannot tell an escaped parenthesis from a real group, or a
  quantifier inside a character class from one outside it. Treat
  it as "look at this group", not as proof of slowness.
- RX004 warning: the pattern starts with greedy `.*` or `.+`.
  A lazy `.*?` / `.+?` does not warn.
- RX005 info: the pattern has no anchors (`^` / `$` / `\A` /
  `\z`) and is used with search semantics. Noted only; it never
  fails a run. (On Python older than 3.14, `\z` does not compile;
  use `\Z` there.)
- RX006 warning: a case matched, but the match is an empty
  string.

## Development

Tests need pytest (`pip install pytest`); `python -m unittest` finds
0 tests because the suite is plain test functions, not unittest.TestCase classes.

```bash
python -m pytest          # 43 tests
```

## License

MIT

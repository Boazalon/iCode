# Verified source split and promotion

Date: 2026-11-29. The student requested closure of three live iCode runs and
promotion of their final source. Codex made no model or Respan request.

## Three-run evidence

All runs used `deepseek/deepseek-v3.2` and the same evolving workspace. They are
exploratory continuations, not one autonomous run or a controlled comparison.

| Published terminal log | Calls/limit | Outcome |
| --- | --- | --- |
| [deepseek-terminal-34U5AE](../published-logs/deepseek-terminal-34U5AE) | 8/8 | Created calculator.py with approval; automatic 30/0; call_limit; original source not yet refactored |
| [deepseek-continue-wuzAsS](../published-logs/deepseek-continue-wuzAsS) | 6/6 | Explicit 30/0; proposed patch cancelled; call_limit; no source edit |
| [deepseek-finish-pKdfbn](../published-logs/deepseek-finish-pKdfbn) | 5/6 | Approved source patch; automatic 30/0; model_finished; Verification passed |

The first request was a filename-free structural-refactoring request, but it
differs from the prepared request.txt. The actual three requests, original and
publication hashes, tool sequence, outcomes and trace IDs are retained in
[run-inventory.json](run-inventory.json) and the publication index. Later prompts
name source files; the last also prescribes the Python -I import-directory fix.
Therefore this sequence demonstrates tools/refactoring but is not evidence of
the complete M5 filename-free task succeeding in one run. The next combinations
task is prepared separately for that demonstration and future M7 comparison.

The second proposal also changed the final verbose print and omitted the
isolated-import fix. It was cancelled and is preserved as cancelled. No cancelled
patch was applied retrospectively. Normal tools-only terminal-LF normalization
occurred before both previews, as recorded in the original terminal output.

Original logs remain unchanged and ignored under logs/. Publication copies
replace only the absolute repository root with `<REPO_ROOT>`; the existing
credential redactor changed no additional text. CRLF and terminal control bytes
are retained. No raw tool-argument capture is available. The saved source diff
is reconstructed from verified baseline/final bytes, not an exact model reply.

Trace IDs in chronological order:
- `96e6603b7d4e49a9b6e20c6314641e85`
- `44ecfa5fcf3f418685f137f3db9aa61d`
- `7ac6c37b17e541e59696a2fee2998863` (reported successful by the student)

The CLI acknowledges ingestion in all three logs. No API query, dashboard
observation or screenshot was obtained during closure. The first log records
search_text invocations; search contents are not printed by the CLI and require
separate dashboard observation. Tokens, cost, wall-clock elapsed time and course
balance before/after are unavailable, not zero or inferred from call counts.

## Review and real Docker verification

[review.json](review.json) records exactly two non-test source files, unchanged
tests and all 55 protected inputs matching before promotion. The main() source
text is byte-for-byte unchanged. The factorial computation has an identical AST
except for its added docstring. calculator.py owns the reusable function;
factorial.py imports/reexports it and explicitly inserts its own resolved source
directory before the import, preserving the existing Python -I CLI tests.
The original verbose loop remains unchanged; no extra extraction was performed.

The existing isolated runner independently returned **30 passed, exit 0,
cleanup_ok=true** for both copies:
- [Verified candidate](candidate-docker-result.json), with stdout/stderr siblings.
- [Promoted main demo](promoted-docker-result.json), with stdout/stderr siblings.

Both runs used the existing pinned local image, --pull=never, no container
network or secrets, non-root user, read-only mounts/root, resource/output limits
and the fixed five-second test timeout. The actual HTTP transport was blocked
and dotenv was not loaded. No generated source was imported or executed on the
host. Both containers and their temporary report volumes were cleaned up.

## Authorized promotion

The student's request explicitly authorized copying the verified split to the
main demo. [promotion.json](promotion.json) records source hashes and file modes.
[original-main.factorial.txt](original-main.factorial.txt) preserves the exact old
bytes, including the original EOF. The verified candidate files are saved as
verified-calculator.py.txt and verified-factorial.py.txt, and remain untouched in
the experiment workspace. New calculator.py was published without overwriting an
existing target, followed by atomic replacement of the old CLI after a source
hash recheck. No source was regenerated or repaired by Codex.

All original tests still match the prepared manifest. The other 54 protected
files remain unchanged; only the explicitly authorized main source promotion
and addition occurred. Original experiment.json/README/preflight records describe
historical preparation and are not rewritten as if these live runs were already
known then. The original check_ready.py intentionally fails on this used workspace.

Commit, push, semantic search, acceptance-test comparison and final video are
not performed or claimed by this closure. The original logs and failed/cancelled
outcomes remain evidence for the student and final demonstration.

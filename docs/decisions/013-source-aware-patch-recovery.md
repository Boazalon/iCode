# 013: Return bounded authoritative recovery feedback after rejected patches

## Date
2026-11-29

## Status
Accepted by the student's explicit implementation request following the M2–M5
investigation. Source-aware recovery, historical regressions and a private local
capture option for the next experiment are authorized. API calls, commit, push,
demo/test/request changes and unrelated improvements are not authorized.
Implementation commit: none.

## Context
Saved M3 patches include context based on a previous rejected proposal rather
than the real source. M5 model patches failed context checks but were not saved.
Correct hand-authored control patches passed the unchanged editor and 44 Docker
tests on a disposable copy. read_file and JSON round trips preserve source bytes.
Generic numeric Git feedback does not show the authoritative unchanged context.

## Considered Options
| Option | Advantages | Disadvantages |
| --- | --- | --- |
| Add more general prompt rules | Small change | Does not identify the actual source state after rejection |
| Return bounded snapshot/version/EOF recovery data | Targets demonstrated state/context confusion; uses existing snapshots | Must check freshness and bound/protect source excerpts |
| Repair context automatically or relax matching | Can apply more edits | Can change intent; violates the approved strict edit boundary |

## Decision
- Keep read_file, the Unified Diff input format, Git check/apply/recount, manual
  approval, protected tests and model budget unchanged. Add recovery to rejected
  native apply_diff results with a known source snapshot; preserve old error codes,
  stages and sanitized messages when the snapshot is still current.
  Errors at/after the replacement boundary keep their existing result without
  recovery: publication may already have happened before cleanup/output failed.
  They must not receive a false no-change assertion.
- Explicitly state that this call applied no change. Identify the checked snapshot
  by SHA-256. Verify it using the existing FilePatch source/path checks immediately
  before returning feedback. Report freshness only as a check-time observation.
- If changed/unverifiable, discard the cached editor, require read_file and omit
  source/EOF excerpts. A previously observed source_changed remains stale even
  if bytes were restored. Never call an old snapshot the current source.
- If current, report exact LF/CRLF EOF facts and physical LF line count. On a
  recognized Git context failure for the validated target, select nearby complete
  snapshot lines. Bound context to 11 lines and 4 KiB serialized JSON. Do not
  strip/normalize spaces or line endings, clip a line or invent an EOF newline.
  Oversized or credential-bearing excerpts are omitted with an explicit reason,
  rather than redacted and mislabeled exact. Full recovery stays below 8 KiB.
- Tell the model to rebuild the diff from this source state, preserving whitespace
  and EOF markers; failed proposals are not file contents. This is feedback, never
  a second patch validator or an automatic repair/retry loop.
- Keep recovery source/version data out of the terminal observer and Respan by
  retaining their explicit projections. Only the model's ordinary tool result
  receives it. Update only related tools instructions and documentation.
- Provide an experiment-only launcher for the next combinations run. It captures
  exact decoded raw diff, its existing LF-normalized representation, read snapshot,
  hashes, stage and local Git stderr. Delegate to the original editor once without
  changing arguments, approvals, results or call budget. No permanent capture flag.
- Store capture files mode 600 in unique mode-700 directories under the existing
  ignored logs/ tree, outside model access. Limit attempts and total bytes; never
  truncate and claim exact capture. Capture failures cannot repeat/prevent an edit.
  The prepared launcher is single-use and checks the unchanged source/tests/request
  and the newly approved harness version, without rewriting old preparation records.

## Rationale
The model needs the actual source after rejection, not a more permissive editor.
Version/freshness checks protect against treating a stale snapshot as current.
Local exact capture supplies evidence for evaluating recovery in the next run,
while data minimization in Respan remains unchanged.

## Consequences
- No proof of improved model success until a later controlled live run. Offline
  tests verify bytes, safety, bounds, feedback delivery and deterministic recovery.
- Whole-line context limits may omit a very long/sensitive line; read_file remains
  available. Git-reported hunk location is an anchor, not an exact mismatch offset.
- Freshness checks are optimistic, not a lock against an external writer after
  the check. Existing publication checks remain authoritative.
- Raw captures are private local diagnostics, not publication copies. Capture can
  stop at its bounds without stopping normal tools; a warning makes the gap visible.
- The main demo, original tests, combinations request and historical logs remain
  unchanged. Older whole-file/diff modes do not gain recovery/capture behavior.

## Verification
The full 465-test harness suite passed with dotenv loading disabled, actual HTTP
blocked and OpenRouter/Respan/Docker mocked. Real Git operated on temporary
fixtures only. The 34 added tests cover historical M2/M3 patches, an EOF mutation
of a saved M5 manual control, exact bounded feedback, freshness invalidation,
next-request delivery, unchanged approvals/test protection/call limits and private
single-use capture. Post-publication errors never get a no-change assertion.
The original M5 failed model diffs remain unavailable, so they are not claimed
as replay fixtures. Frozen source/tests/request and unchanged editor bytes are
checked separately against the saved hashes. No live experiment was started.

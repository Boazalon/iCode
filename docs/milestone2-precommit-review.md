# Milestone 2 pre-commit review

Date: 2026-11-22. Status: prepared for student review; no staging, commit or push.

## Scope and evidence

The pending implementation adds redacted model-response diagnostics, a verified
prompt example and source/request delimiters, the negative-error comparison
scenario, and Git recount in the shared FilePatch check/application command.
Path checks, byte snapshots, temporary application, syntax validation, Preview,
explicit approval, permissions, atomic replacement and bounded calls remain.
No Milestone 3 feature is included. This final preparation changed documentation
only, not implementation or historical experiment artifacts.

The original `run-gj7a7sap` comparison still records successful whole-file editing
and a failed diff (`corrupt patch at line 16`); the original response and metrics
remain unchanged. The later `integration-filepatch-recount-jjdy9mbb` replay used
that exact saved AI response through improved FilePatch, paused for Preview and
explicit student approval, then applied only the approved message change to a
separate demo copy. All four Docker checks passed with full output and exit codes
saved. Its new model-call count, output tokens and API cost are zero. Historical
usage is referenced separately, not presented as new usage or a new comparison.

All previous failed and successful attempts remain in the experiment index.
Historical pre-approval review notes are preserved, with final outcomes in their
experiment/Docker records. Video recording and approval to save this version in
Git remain pending; no missing Milestone 2 implementation requirement was found.

## Verification

- Full unit command: `.venv/bin/python -B -m unittest discover -s tests -v`.
- Result: 109 tests passed in 1.427 seconds. Full log: `milestone2-precommit-tests.txt`.
- OpenRouter and Docker mocked in this run; real Git only on temporary fixtures.
- `git diff --check` passed. Git index has no staged files.
- All 104 implementation/demo/evidence files snapshotted before documentation
  preparation retained their hashes. An independent integration snapshot also
  confirmed 74 historical experiment artifacts unchanged (excluding editable README).
- Existing integration evidence includes 4/4 isolated Docker checks; no new API
  call or Docker execution was made during final preparation.

## Exact proposed commit scope

`milestone2-commit-files.txt` contains the complete 99-file allowlist, one exact
repository-relative path per line, including that list and this review. It is a
proposal, not a staging operation. Hidden `.icode-diagnostics-*` evidence is
explicitly listed. Only listed files should be staged after approval.

Saved baselines, candidates, original/redacted diffs, synthetic control patches,
JSON measurements, Docker outputs and local reproduction scripts are intentional
experiment evidence. Synthetic controls are labeled as controls, not AI output.
No disposable `.icode-patch-*` workspace, cache, virtual environment, `.env`,
assignment PDF or macOS metadata is proposed for Git.

Excluded existing untracked files (preserved on disk):

- `demo_workspace/.gitkeep`
- `docs/experiments/milestone1/factorial.incomplete.txt` (backup)
- `harness/test_runner.py` (unrelated empty future-feature placeholder)
- `tests/.gitkeep`

The original already-committed comparison `run-_ihg93of` has no changes and does
not need inclusion in the new commit.

## Sensitive-data review and limits

Reviewed the pending implementation diff and proposed file inventory. Scanned
proposed UTF-8 files for credential-shaped tokens, private-key headers, URL
credentials and literal long Bearer tokens without printing candidate values.
No unclassified credential finding was found; one recognized fake test placeholder
was present. `.env` contents were not read. No symlink or temporary patch directory
is in the allowlist. Pattern-based scanning cannot prove absence of every possible
secret; saved artifacts are intended redacted documentation, not API payload dumps.

Git recount improves tolerance of inaccurate hunk counts; Git and Python syntax
still cannot establish whether an edit is wanted. User review and behavioral
verification remain necessary. The documented source-check/replace race remains
unchanged.

## Proposed commit message

`Improve Milestone 2 diff reliability and preserve experiment evidence`

No API call, implementation change, commit or push was performed during this
final documentation/review step. Student authorization is required before Git
publication. No Milestone 3 work has begun.

# 003: Apply single-file unified diffs through Git on a temporary copy

## Date
2026-11-19

## Status
Accepted by the student. Implementation recorded in commit
`7a48644fddff1ef797a66b8e8fa6736d866a99eb` with the approved Milestone 2 work.

## Context
Milestone 2 requires a diff preview, detection of changes since the source was
read, and rejection of the entire patch on failure. This step is local only:
no OpenRouter integration, comparison experiment, or existing CLI changes.

## Considered Options
1. `git apply`: mature patch handling and `--check`, but requires the Git
   executable, a subprocess timeout, and explicit path restrictions.
2. A custom Python patch engine: no external process, but more parsing,
   matching, and partial-write edge cases to maintain.

## Decision
Add `FilePatch(workspace, filename)` in `harness/patch_editor.py`. Construction
captures the existing file's exact bytes before a diff is supplied to `apply`.
Only one existing regular `.py` file is allowed, with canonical relative paths
and no symlinks or hidden path components. Accept standard `a/` and `b/` unified
diff headers; reject other targets, multiple files, renames, copies, file
creation/deletion, binary patches, and mode changes. Conservative header checks
may reject unusual source lines that resemble diff file headers.

Display the diff and run `git apply --check` and then `git apply` on a disposable
copy inside the workspace, with a five-second timeout per subprocess. Use a
minimal environment and prevent discovery of the project's Git repository.
Do not use `--reject`, `--unsafe-paths`, `--index`, or shell execution.

After successful validation, require interactive `y` or `yes`; every other
answer cancels. Recheck the source bytes after approval, preserve its permission
bits, and replace it atomically using the patched copy on the same filesystem.
Errors raise clear exceptions; cancellation returns `False`, success `True`.
Temporary copies are removed on success, cancellation, and failure.

## Rationale
Git handles hunk matching; the harness controls the allowed target and protects
the original. Byte comparisons avoid relying on matching patch context alone.
A temporary copy and atomic replacement prevent partially applied patches.
The small component can later be called by the CLI without changing this step.

## Consequences
Tests use real local Git on temporary files, and mock user approval and process
failures. No generated Python is executed and no network or API keys are needed.
Applying a patch does not establish Python syntax or functional correctness;
those checks remain separate. Byte checks are optimistic concurrency protection,
not a lock against a concurrent writer in the final check/replace interval.
No Python dependencies are added. Subsequent CLI integration and reconstructed
Python syntax validation are documented in ADR 004; comparison metrics and the
live experiment are documented in ADR 005.

Implementation commit: `7a48644fddff1ef797a66b8e8fa6736d866a99eb`.

References: https://git-scm.com/docs/git-apply and
https://git-scm.com/docs/git#Documentation/git.txt-GITCEILINGDIRECTORIES

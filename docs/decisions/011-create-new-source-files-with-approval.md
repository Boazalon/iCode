# 011: Create new Python source files through a separate approved tool

## Date
2026-11-29

## Status
Accepted by the student's explicit request to implement `create_file` after a
focused review, provided no material blocker is found. Review found none.
Implementation and offline tests are authorized; API calls, commit, push and
demo expansion are not. Implementation commit: none.

## Context
M5 requires growing the existing demo across source files through iCode itself.
Discovery can find/read code, but apply_diff intentionally edits only an existing
Python file captured by read_file. It rejects new-file diffs. A separate creation
tool preserves that approved contract while allowing the later combinatorial
calculator demonstration. The instructor does not prescribe a creation-tool API.

## Considered Options
| Option | Advantages | Disadvantages |
| --- | --- | --- |
| Extend apply_diff with new-file patches | One write tool | Changes snapshot/existing-file semantics and broadens the validated patch engine |
| Add create_file(path, content) | Explicit create-only contract; independent validation; reuse loop/tests/tracing | One additional small tool; full content is needed for a new file |

## Decision
- Add the native tool `create_file` with exactly two string arguments: relative
  `path` and UTF-8 `content`. Restrict targets to permitted `.py` source paths,
  using the existing discovery exclusions plus the reserved tests-tree check.
  Hidden paths, traversal, aliases, secrets/dependencies/generated paths and
  symlink components are forbidden. Parent directories must already exist; no
  directory-creation capability is added. Empty files such as __init__.py are
  valid. Bound source size to 256 KiB and reject unsupported control characters.
- Parse Python syntax without importing/executing code. Show the existing
  credential-redacted style of Preview and require explicit y/yes approval.
  Cancellation, unavailable input and invalid syntax publish nothing.
- Reuse a small directory-opening helper extracted from discovery into
  Workspace. Open every directory component with O_NOFOLLOW and O_DIRECTORY.
  Reopen after approval; use an exclusive OS create (O_CREAT | O_EXCL) relative
  to that directory descriptor. Never truncate/replace a target. Any existing
  filesystem entry, including a dangling symlink or a target created during
  approval, prevents creation. Files are written as exact UTF-8 bytes with
  owner-only permissions. Failed writes attempt to remove only their own partial
  inode; a cleanup failure is reported explicitly. No transaction engine or
  temporary publishing infrastructure is introduced.
- Recheck the captured test baseline after manual approval before writing.
  Successful creation triggers the same full isolated suite as apply_diff,
  including on the last allowed model call. Return feedback on the original
  tool-call ID. Failure/unverified results retain the approved file for a later
  read_file/apply_diff repair. No rollback or extra model-call loop.
- Track file creation/cancellation separately from patch results in the final
  result and CLI. Invalidate previous verification before running new tests.
  Respan records create_file lifecycle and controlled test metrics with
  after_create_file as the trigger, never path/content/preview/raw arguments.
  Search tracing retains the separate ADR 010 exception.
- Leave FilePatch and WorkspaceTools.apply_diff unchanged. No dependency,
  semantic search, demo source or visible demo test is added by this task.

## Rationale
The student-selected separate tool is a small explicit extension of native
dispatch. An OS-level exclusive create provides the no-overwrite guarantee even
when the target appears while the user reviews the Preview. Existing verification
and tracing paths already supply the necessary feedback and failure behavior.

## Consequences
- New source can be created in the workspace root or existing packages only.
- A failed automatic suite can be expected between steps of a multi-file refactor;
  only the latest tested workspace fingerprint determines final verification.
- Syntax checking proves syntax only. Generated code runs only through the
  existing disposable, network-free, secret-free Docker runner.
- A write interrupted by a normal exception attempts cleanup; a hard process kill
  can leave a partial new file. An externally replaced path is never deleted by
  cleanup. Such failures need inspection rather than an overwrite retry.
- Existing conservative discovery filtering and non-sensitive-demo assumptions
  still apply. Preview filtering does not alter source bytes written to disk.
- Full M5 completion, a live model run and dashboard evidence remain separate.

## Verification
Implemented `harness/file_creator.py`, native schema/dispatch, automatic suite
feedback, separate creation/cancellation result flags and CLI summaries, and
metadata-only creation traces. The existing discovery directory opener was
extracted into Workspace and reused, keeping the same no-symlink behavior.

Executed all 431 harness tests (398 prior tests plus 33 new tests) successfully
with dotenv loading disabled and actual HTTP blocked. OpenRouter, Respan and
Docker execution are mocked; no live service/container run is claimed. Tests
cover exact UTF-8/CRLF/EOF and empty sources, owner-only permissions, no host
execution, canonical/hidden/excluded paths, protected tests, existing targets
including dangling symlinks/FIFOs/hardlinks, approval and last-moment create
races, parent-symlink swaps, strict arguments, size/encoding/syntax/control
validation, cancellation/EOF/interruption, test-baseline recheck after approval,
partial-write cleanup and preserving a concurrent replacement. The first run's
three failed-write tests exposed an overly broad os.fdopen mock affecting test
manifest reads; the fixture now leaves read mode untouched.

Mocked integration verifies automatic full-suite feedback on the original call
ID, last-budget creation with no extra model request, failed/unverified suites
retaining the file, normal read/diff repair, stale verification invalidation,
interrupted tests, duplicate-batch rejection, separate CLI publication flags,
linked metadata-only Respan spans and export-timeout isolation. The source
preview redacts configured fake keys without changing bytes on disk.

Reproduce the full offline suite:

```sh
PYTHON_DOTENV_DISABLED=1 .venv/bin/python -B - <<'PY'
import unittest
from unittest.mock import patch
with patch('dotenv.load_dotenv'), patch('requests.sessions.Session.send', side_effect=AssertionError('Network disabled')):
    result = unittest.TextTestRunner(verbosity=1).run(unittest.defaultTestLoader.discover('tests'))
raise SystemExit(not result.wasSuccessful())
PY
```

No change to FilePatch or WorkspaceTools.apply_diff, demo sources/tests or
existing experiment evidence. No API call, commit or push was performed.
Final review confirmed all 255 captured source/evidence file hashes unchanged
and the exact WorkspaceTools.apply_diff method text unchanged from HEAD.
`git diff --check` and whitespace checks on the new files passed.

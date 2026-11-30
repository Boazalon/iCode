# 010: Add bounded workspace discovery and filtered search evidence

## Date
2026-11-29

## Status
Accepted by the student on 2026-11-29, including automatic, bounded, filtered
search-result tracing. Implementation and offline verification are authorized.
API calls, commit and push are not authorized. Implementation commit: none.

## Context
Exercise 1, M5 requires listing files, reading line ranges and literal text
search returning path, line number and matching line. The initial prompt must
contain the developer request alone. The later demonstration must show a search
result supplied to the model in Respan. ADR 007 currently prohibits all source
content in traces, so this requirement needs a narrow approved exception.

The first implementation adds discovery only. It must preserve FilePatch
snapshots, approval, test protection, automatic isolated verification and the
model-call ceiling. The student has replaced the future RoutePlanner plan with
a combinatorial calculator extending the factorial demo. This supersedes ADR
008's future demo scope, not its historical evidence or delivered route-count
behavior. Demo design and implementation remain deferred.

## Considered Options
| Option | Advantages | Disadvantages |
| --- | --- | --- |
| Automatically trace a bounded, filtered search-result projection | Meets M5 without an extra setting; evidence belongs to the original tool call | Permitted source snippets leave the machine; filtering cannot identify every possible secret |
| Require a separate content-tracing setting for each run | Additional control over source export | Extra interface/configuration; demonstrations can omit required evidence |

For discovery, use the standard library and the existing canonical relative
path, workspace containment, hidden-path and no-symlink rules. An external grep
process adds platform/process handling; an index is premature before M6.

## Decision
- Add `list_files({})`, `read_lines({path, start_line, end_line})` and
  `search_text({query})` to native tools mode. Line numbers are one-based and
  inclusive; search is literal, case-sensitive, one hit per matching line.
- Put shared discovery filtering, safe reads and limits in
  `harness/discovery.py`. Allow only recognized text/source extensions. Exclude
  hidden paths, secrets/credential/personal-data names, Git, dependencies,
  build/output/cache directories, lock/generated files, links and special files.
  Apply the same policy to listing, direct range reads and searching.
- Bound traversal entries/depth, per-file and aggregate bytes, query/path/line
  lengths, returned rows and serialized result size. Report incomplete results
  with `truncated` and skipped-file counts; do not claim an exhaustive search.
  Sort visited names for reproducibility; do not follow directory symlinks.
- Discovery results filter configured credentials, recognizable credential
  formats, sensitive assignments and absolute local paths before clipping.
  They are navigation aids, never an edit snapshot. `read_file` and FilePatch
  continue to preserve exact source bytes and exclusively authorize edits.
- Narrowly supersede ADR 007 for successful `search_text` tool spans only:
  allow relative path, line number, a filtered matching-line excerpt and
  controlled truncation/count information. Do not export the query, prompts,
  `list_files`/`read_lines`/`read_file` content, diffs, raw arguments/results,
  test output or absolute personal paths. Apply an explicit field/type allowlist
  and a second filter at the trace boundary, with smaller per-span and per-run
  content budgets. Link results using the original tool-call ID and model span.
- The exported evidence means the result was returned to the model, not proof
  that the model understood it. A final-budget result may not reach another
  model request. Live ingestion/dashboard verification remains future work.
- Update tools instructions and README; add offline security, boundary and
  mocked multi-round regression tests. Keep transport/export failure handling,
  call counts, edit approval and test execution unchanged.

## Rationale
The small synchronous CLI needs navigable results rather than a new search
service. Shared filtering prevents direct-read bypasses. Smaller trace evidence
preserves useful M5 visibility while retaining metadata-only tracing elsewhere.
Automatic export is the student's explicitly approved choice.

## Consequences
- No new dependency, execution tool, file-creation ability or semantic index.
- Deny rules and extension allowlisting deliberately hide some legitimate files.
  Generated or sensitive data embedded in otherwise permitted files cannot be
  recognized perfectly; use a non-sensitive educational workspace. No universal
  secret-detection guarantee is made.
- Limits can produce partial results; the model must inspect truncation flags.
- Discovery is read-only and cannot replace exact source/version validation.
- The M5 multi-file demonstration, live Respan observation and final milestone
  completion are not claimed by this first component.

## Verification
Implementation adds CodeDiscovery, native definitions/dispatch, tools discovery
instructions and a separate allowlisted search trace projection. No existing
editor, test runner, test manifest or model budget mechanism was changed.

Discovery limits: 4096 tree entries, depth 16, 256 KiB/file, 2 MiB scanned text,
200 listed paths, 200 requested lines, 50 search hits, 500 characters/line,
240 characters/path, 200 characters/query and 12 KiB serialized output.
Trace evidence is smaller: five matches, 200 characters/excerpt, 2 KiB/search
and 8 KiB/run. `feedback_in_model_request` distinguishes later attempted model
requests from locally retained last-budget results. A trace failure never
repeats a search or changes tool/model outcomes.

Executed all 398 harness tests successfully (371 existing, 27 new) with dotenv
loading disabled and `requests.sessions.Session.send` blocked. Both OpenRouter
and Respan are mocked; no live service or Docker run is claimed. Coverage includes
literal matching, numbered UTF-8/CRLF ranges, exclusion/direct-read parity,
traversal and aliases, symlinks including a parent swap, hardlinks, FIFO files,
invalid UTF-8, file/scan/row/serialized-byte budgets, filtering before clipping,
and safe error reporting. The initial Unicode size-limit fixture exceeded the
independent per-file cap; its size was corrected to test the intended output cap.

A mocked five-call workflow lists, searches, reads a range, captures the exact
source, applies an explicitly approved patch and automatically verifies it with
the existing mocked isolated runner. Search feedback reaches the next model
request with the original call ID and linked trace evidence. Tests additionally
cover final-budget feedback, test-write protection, trace field allowlisting,
per-span/run caps, query/content omission and export timeout isolation.

Reproduce the offline suite without reading `.env` or allowing real HTTP:

```sh
PYTHON_DOTENV_DISABLED=1 .venv/bin/python -B - <<'PY'
import unittest
from unittest.mock import patch
with patch('dotenv.load_dotenv'), patch('requests.sessions.Session.send', side_effect=AssertionError('Network disabled')):
    result = unittest.TextTestRunner(verbosity=1).run(unittest.defaultTestLoader.discover('tests'))
raise SystemExit(not result.wasSuccessful())
PY
```

No demo/evidence files were changed; no API call, commit or push was performed.
The full M5 demonstration and live trace verification remain pending.

# 002: Send current file contents on each CLI invocation

## Date
2026-11-19

## Status
Accepted by the student. Implementation approved; no commit yet.

## Context
Milestone 1 requires creation of one runnable source file and a follow-up request
that returns the entire updated file. The model needs the current source to make
that change. The CLI currently sends only the user's request.

## Considered Options
1. One request per invocation, reading the current file each time: simple and
   uses the file on disk as context, but requires relaunching the CLI.
2. An interactive conversation loop: convenient for repeated requests, but adds
   session state and exit/error handling that Milestone 1 does not require.

## Decision
Keep one request per invocation. Read `factorial.py` through `Workspace.read_file`.
If it is missing, generate a new complete program. Otherwise send its full
contents with the new request and require the entire updated file, including
unchanged code. An empty existing file still follows the update path.

Add an optional `current_code` parameter to `generate_python_code`; existing
two-argument calls continue to create a new program. Preserve response and syntax
validation before writing. Treat only `FileNotFoundError` as a missing file;
other read errors stop the request. Keep the workspace interface unchanged.

## Rationale
This meets the instructor's whole-file follow-up requirement without conversation
history, new dependencies, diffs, or features from later milestones. Reopening
the file also includes manual edits made between invocations.

## Consequences
Each invocation makes at most one model call. Sending the full source increases
input size as the demo grows. Mocked CLI tests cover creation, modification and
preservation of the existing file on validation failure, without executing the
returned code. Functional verification of the demo remains a separate step.
Commit reference will be added after an approved commit.

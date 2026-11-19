# 001: Validate OpenRouter responses explicitly

## Date
2026-11-19

## Status
Accepted by the student. Implementation approved; no commit yet.

## Context
Milestone 1 needs a complete source file from each model request. HTTP success
does not guarantee a usable response, and syntactically valid Python can still
be truncated. The existing client assumes the response structure is correct.

## Considered Options
1. Explicit Python checks: no new dependency and easy to explain, but checks
   must be maintained manually.
2. A schema library such as Pydantic: useful for larger response contracts,
   but adds a dependency and complexity for this small response.

## Decision
Use explicit checks in `ask_model` without changing its interface. Reject invalid
JSON, API errors, malformed response structures, empty or non-string content,
and any `finish_reason` other than `stop`. Report `length` as truncation.
Keep the existing syntax check in `generate_python_code`.

On syntax failure, include a `repr` preview of at most 200 characters after
redacting the active OpenRouter key and recognizable credential patterns.
Redact syntax-error details too, escape control characters, and suppress the
original exception chain so its source text cannot bypass redaction. Include no
request headers or environment dump. Keep raising before any source file is
written. This diagnostic addition was approved by the student.

Use mocked HTTP responses and a fake API key in tests. Disable dotenv loading
during test imports so tests do not read local secrets or contact OpenRouter.

## Rationale
The response contract is small. Explicit checks provide clear failures without
new dependencies or retries, keeping this change within Milestone 1.

## Consequences
Invalid responses raise `RuntimeError` before the CLI writes a file. Successful
responses keep the same string return value. `stop` and valid Python syntax do
not prove functional correctness; known-input verification remains necessary.
Tool-call responses are deliberately unsupported by this generation path.
No additional model calls, automatic retries, or generated-code execution are
introduced. Commit reference will be recorded after an approved commit.
Preview filtering is a limited diagnostic safeguard, not a general detector of
private information. Use non-sensitive demo requests; unknown secret formats
or encoded secrets may not be recognized. No raw invalid response is saved.

# 021: Explain model-request failures using controlled CLI guidance

## Date
2026-12-01

## Status
Accepted under the student's explicit authorization for the focused M7 compliance
fix, conditional on independently reproducing the gap. The gap was reproduced
against 1a86bbc35b779d5afa965203a40492d4507b010a. Offline tests and Docker verification
are authorized; real inference, commit and push are not. Implementation commit: none.

## Context
Exercise 1, M7, page 4 requires: "If a model is unavailable or lacks tool support,
explain why and let the user choose another one."

The existing --model option already permits choosing another model. However,
three actual-CLI HTTP Mock reproductions (model unavailable 404, missing tools
endpoint 404 and provider unavailable 503) displayed only api_error with no
actionable explanation. The client retained an exception message, but the loop
discarded the cause. This was already recorded as a release limitation.

## Considered Options
| Option | Benefit | Risk/complexity |
| --- | --- | --- |
| Print the provider's error message | Little code | May expose sensitive text, control characters, headers or provider internals |
| Classify from HTTP status | Small mapping | 404 also covers routing/policy/capability failures; 503 alone does not establish the specific cause |
| Pass a controlled reason and render fixed CLI text | Safe actionable output, preserves the loop | Small conservative matcher and explicit unknown case |

## Decision
Use the third option. Only the native-tools error path derives a controlled
reason from a bounded top-level error.message. Match complete recognized message
forms, optionally followed by an OpenRouter routing documentation link. For a
message naming a model, require the requested model's exact identifier. Do not
ignore case in that identifier; prose may be matched without case sensitivity.
Do not
classify arbitrary routing/data-policy/region failures as model unavailability.
No status-only inference or unverified symbolic error-code taxonomy is added.

Reasons are model_unavailable, tools_unavailable, provider_unavailable and
unknown. A provider explanation concerns availability for this request now,
not a guarantee of recovery or proof of a model's inherent capabilities.
Unrecognized, contradictory, oversized or malformed messages stay unknown.

Attach the controlled reason to OpenRouterAPIError, pass only that field through
ToolLoopResult, and render fixed explanations plus guidance to select another
tool-capable model with the existing --model option. Keep exception str behavior
unchanged for existing legacy callers; never render str(exception) in this new
tools-mode output. If final test-integrity validation supersedes api_error, do
not attach or display model-error guidance for that different stop reason.

Keep api_error as the stop reason. Preserve HTTP-attempt increments, finally
accounting, exact usage costs, stop precedence, limits, telemetry and approved
edits. A valid final answer without tool calls remains model_finished; absence
of tool calls is not evidence of unsupported tools. No retry, fallback, menu,
capability lookup, provider pinning or additional HTTP request is introduced.

## Rationale
This fills the specific missing user explanation without reopening the milestone
or changing the already accepted comparison/Budget Guard design. Static text
eliminates the need to sanitize and echo an untrusted provider message. Unknown
causes remain unknown instead of becoming an invented diagnosis.

## Consequences
The recognizer is intentionally conservative. New provider wording may use the
generic explanation, which still provides --model guidance. It does not guarantee
that changing models fixes every unknown configuration/network/account failure.
Detailed upstream messages are not exported to the result or trace. Historical
experiment/demonstration evidence and release records remain byte-identical;
current documentation points to this correction separately.

Official references consulted read-only, with no inference:
- https://openrouter.ai/docs/api_reference/errors-and-debugging
- https://openrouter.ai/docs/guides/routing/provider-selection

## Verification and review

- Independently reproduced the three original failures before implementing the
  correction, using the real CLI/client/loop with HTTP mocks: one attempt each,
  api_error, no actionable guidance. The corrected CLI was exercised again for
  those three cases and an unknown error, with budget/cost coverage retained.
- All 591 Harness tests passed offline, including 24 new focused tests, zero
  failures/errors/skips. The HTTP transport was blocked and dotenv disabled.
- All 44 demo tests passed in the existing isolated Docker runner with the
  pinned local image, no network/secrets, read-only non-root execution and
  successful container/volume cleanup. No demo/runner source changed afterward.
- Focused Astra review first requested two precision fixes: do not generalize a
  single provider failure to all providers, and preserve model-ID case when
  matching. Both were implemented; a regression test covers model-ID case.
  Astra's final read-only code review found no remaining blocker. The root
  assistant ran the tests; Astra did not independently execute them.
- All 575 pre-recorded protected file hashes matched, including prior experiment
  artifacts, workspaces, acceptance test, Budget Guard demonstration and historic
  verification/release records. Editor, runner, budget and tracing code stayed
  unchanged. No real inference, commit or push was performed.

See [verification evidence](../verification/m7-api-error-guidance-2026-12-01/README.md).
The exact M7 conditional model-failure explanation/choice requirement is now
implemented and verified offline. A new live demonstration is not claimed.
Fresh install, video/submission preparation and other exercises remain outside
this task. Implementation commit: none, pending separate student approval.

## Publication addendum - 2026-12-02

The student subsequently approved publication of this focused correction.
Implementation commit: `6f2191151ac2011ed687db929194784e485fcff2`
(`fix: explain model availability and tool support errors`), published on `main`.
The earlier approval/verification statements above describe their original
checkpoint and remain unchanged.

A later [fresh-checkout verification](../verification/fresh-install-2026-12-02/README.md)
tested that exact remote commit on macOS ARM64 / CPython 3.14.7: 591 Harness tests,
44 isolated demo tests and real offline local semantic indexing/search passed.
Its original hashes and results are preserved; this addendum does not rerun or
extend those checks to other revisions/platforms. No new provider inference or
live demonstration of the conditional error path is claimed.

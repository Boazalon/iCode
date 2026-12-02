# Focused M7 model-error guidance verification

Date: 2026-12-01. Starting commit:
`1a86bbc35b779d5afa965203a40492d4507b010a`.
This is a working-tree correction, not a new comparison trial or a published
release. No commit or push has been made.

## Requirement and independent reproduction

Exercise 1, M7, page 4 of the local official assignment requires:
"If a model is unavailable or lacks tool support, explain why and let the user
choose another one."

The existing --model option supplies the choice. Before the correction, actual
CLI/client/loop execution against three HTTP mocks returned only api_error,
without explanation or model-selection guidance. Each made one HTTP attempt:

| Scenario | HTTP mock | Evidence |
| --- | --- | --- |
| Model unavailable | 404, No endpoints found for test/model. | [Before](reproduction-before.json), [corrected CLI](model_unavailable.cli.txt) |
| No tool-capable endpoint | 404, No endpoints found that support tool use. | [Before](reproduction-before.json), [corrected CLI](tools_unavailable.cli.txt) |
| Provider temporarily unavailable | 503, Provider is temporarily unavailable. | [Before](reproduction-before.json), [corrected CLI](provider_unavailable.cli.txt) |

The [after report](reproduction-after.json) includes these same cases and an
[unknown error](unknown.cli.txt). These use synthetic responses, authored inert
temporary workspaces and fake credentials. The real HTTP transport was blocked;
dotenv loading was disabled. No workspace code executed in these reproductions.
Temporary workspace paths were replaced with a fixed label in saved CLI output.
Synthetic costs in these examples are fixtures, not real expenditure.

## Minimal correction

The client recognizes bounded, complete forms of error.message and carries only
a controlled reason through the tools loop. Known forms produce model, tools
endpoint or provider guidance; unknown/malformed forms get a safe generic
explanation. HTTP status alone never determines the explanation. Named models
must match the requested identifier exactly, including case. Raw provider text,
headers, metadata and exception strings are not rendered in the new output.

All four error explanations retain `Stop reason: api_error` and include:

```text
Choose another tool-capable model with --model PROVIDER/MODEL and run the CLI again.
```

No request payload/routing change, retry, fallback, additional API request,
editor change or Budget Guard expansion was introduced. Legacy exception text
is retained for existing callers. Valid final answers without tool calls remain
model_finished. See [ADR 021](../../decisions/021-safe-model-error-guidance.md).

## Executed tests

| Verification | Result | Evidence |
| --- | --- | --- |
| Full Harness suite, offline HTTP mocks | 591 passed; zero failures, errors or skips | [Structured report and source hashes](harness-tests.json), [full test log](harness-tests.txt) |
| New focused cases (included above) | 24 passed | tests/test_model_error_guidance.py |
| Main demo, existing isolated Docker runner | 44/44 passed, exit 0, cleanup successful | [Docker report](demo-tests.json) |
| Protected historical artifacts/components | 575/575 hashes identical | [SHA256 manifest](protected-files.sha256.json), [verification result](reproduction-after.json) |

New tests cover the three known causes, status ambiguity, unknown and malformed
errors, routing constraints, case-sensitive model IDs, sensitive error/body/header
data, trace/result privacy, existing --model guidance, no retries or automatic
model changes, HTTP-attempt counts, exact Decimal failure costs, missing/invalid
and zero costs, once-only accounting across success/failure, error precedence
over call/budget limits, integrity-error precedence and valid no-tool completion.
The complete prior Budget Guard suite also passed unchanged.

The final Harness run took approximately 5.76 seconds. The Docker run took
approximately 4.93 seconds and used the existing locally available image:

```text
docker.io/library/python@sha256:9aaa474097d094040649f2162a627c0049b408f52138d980916788d80f04802f
demo source: e0e359eada3f788b129627a50325827d8ee2536c0891c4e3aa7dda4a2f1e9e94
demo tests:  612a82782a823c025fc7b364700dbd6a6d69122d355130c3f2b05a2cc6b71e13
```

The runner enforced no network, an empty environment, a non-root user, read-only
source/root filesystem, fixed resource limits and a 15-second timeout. Harness
tests ran on the host with HTTP mocked/blocked; demo code ran only in Docker.
Only CLI explanation and identifier-matching code changed after the Docker run;
the demo, tests and isolation runner did not change, so that result remains valid.

## Astra review

Astra reviewed the design and then the implementation read-only. Initial
feedback identified two precision issues: wording must not infer all providers
are unavailable from one provider's message, and model identifiers must retain
case-sensitive equality. Both were corrected, with a new regression test.
The final review confirmed both corrections and reported no remaining blocker
for this focused fix. It confirmed preserved accounting/stop reasons, valid
model_finished handling and fixed safe output plus model-selection guidance.
Astra did not rerun tests; the test evidence above was produced by the root
implementation assistant. An initial temporary Astra usage limit was resolved
before the implementation and final reviews completed.

## Preservation and limits

The protected manifest was captured before implementation and compared after
verification. It includes the main demo, prior experiments/workspaces, comparison
outcomes, held-out acceptance test, Budget Guard live demonstration, earlier
verification/release evidence and unrelated protected components. Tracked files
in those areas also had an empty diff against HEAD. No acceptance test was rerun,
and neither failed comparison product was repaired.

The exact M7 error-explanation/model-choice requirement is implemented and
verified offline. Unrecognized upstream wording intentionally stays generic;
this does not promise that choosing a different model resolves every possible
account, network or configuration failure. No real inference, live error-path
demonstration, fresh installation, video/submission creation, commit, push or
other-exercise work was performed. Pre-existing unrelated untracked files remain
untouched.

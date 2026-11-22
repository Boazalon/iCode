# iCode

Educational Python coding harness for Assignment 2, Exercise 1. Current scope:
Milestones 1–2. iCode calls OpenRouter directly and supports whole-file generation
and approved single-file Unified Diff edits. Milestone 3 is not implemented.

## Setup and use

Use Python 3.10 or later, Git, and a virtual environment with the packages in
`requirements.txt`. Configure `OPENROUTER_API_KEY` in the environment or a local
ignored `.env` file; never commit credentials. See `.env.example`.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -B -m harness.cli --model PROVIDER/MODEL --workspace demo_workspace --mode diff --diagnostics
```

The CLI command makes a real API call; use it only with an approved model/budget.
`whole-file` is the default mode and supports creating or replacing `factorial.py`.
`diff` requires an existing `factorial.py`; a missing file stops before an API call.
Keep experiments on separate copies to preserve the main demo.

## Milestone 2 edit flow

Capture source bytes → send that source and the request to the model → pass the
unchanged reply to `FilePatch` → validate target and source version →
`git apply --recount --check` → apply with `--recount` to a temporary copy →
validate Python syntax → show Preview → require explicit `y`/`yes` approval →
recheck source bytes → atomically replace the target.

Git recount computes hunk line counts from the diff body. iCode does not rewrite
the reply, repair code, retry model calls, or switch modes automatically. Wrong
context, unsafe targets, changed source and invalid Python still stop the edit.
Git and syntax checks do not establish logical correctness; inspect Preview and
test behavior separately. The patch engine never executes generated code.
Optional diagnostics save redacted response text and failure-stage/Git details;
display/documentation redaction does not alter the patch used for application.

## Evidence and verification

- [Experiment index](docs/experiments/milestone2/README.md): comparisons, failures,
  saved responses, usage and isolated Docker results.
- [Original GPT comparison](docs/experiments/milestone2/run-gj7a7sap/report.json):
  whole-file succeeded; diff failed with `corrupt patch at line 16`.
- [Later integration](docs/experiments/milestone2/integration-filepatch-recount-jjdy9mbb/experiment.json):
  replayed that exact response through improved `FilePatch`, with Preview and user
  approval; all four Docker checks passed. Zero new model calls. This does not
  replace or change the original comparison result.
- [ADR 004](docs/decisions/004-cli-diff-integration.md) and
  [ADR 005](docs/decisions/005-edit-comparison-and-optional-metrics.md) explain
  the design, diagnostics, prompt, comparison scenarios and limitations.

```sh
.venv/bin/python -B -m unittest discover -s tests -v
```

Current verification: 109 unit tests passed. Tests mock OpenRouter and Docker;
real Git is used only on temporary fixtures. Live generated-code checks run in
disposable Docker containers with no network or secrets and bounded resources.
Video recording and saving the approved final version in Git remain pending.

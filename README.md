# iCode

**A Python AI coding harness for supervised code changes in a selected workspace.**
An OpenRouter model discovers Python code through native tools, proposes edits
for review, and receives isolated test feedback for iterative repair.

iCode makes the execution side of a coding agent explicit: the harness validates
model requests, controls file access, asks for write approval and checks results.
The included demo is a factorial/combinations calculator that grew from one
source file into a multi-file CLI through the harness.

Developed with AI coding assistance as part of **Advanced Systems Development
Using AI, Assignment 2, Exercise 1 (2026-2027)**. The project emphasizes explicit
design decisions, reviewed changes and reproducible verification. It is an
educational project, not a production-ready agent.

## Key capabilities

- **Native tool calling:** eight workspace tools, validated arguments and matching
  call IDs, with bounded HTTP attempts and explicit stop reasons.
- **Reviewed edits:** unified diffs checked against captured source bytes, Git
  validation on a temporary copy, Python syntax checks and explicit approval.
- **Test-driven repair:** automatic full-suite tests after tools-mode writes,
  unchanged visible tests, structured failure feedback and disposable Docker execution.
- **Code discovery:** bounded file listing, line reads, literal search and
  incremental local semantic indexing with current source ranges.
- **Cost control and observability:** an optional reported-cost Budget Guard and
  filtered Respan traces using a separate credential.

## Tech stack

Python, standard-library `argparse` and `unittest`, `requests`, `python-dotenv`,
Git unified diffs, Docker, OpenRouter and optional Respan. Local semantic search
uses Sentence Transformers, PyTorch CPU and a pinned `all-MiniLM-L6-v2` snapshot.
ML dependencies are optional and loaded lazily; see the
[dependency files](requirements-semantic.txt) and [installation guide](docs/installation.md).

## Architecture overview

This abbreviated diagram shows tools mode:

```mermaid
flowchart TD
    CLI["CLI"] --> Loop["Tool Loop"]
    Loop <-->|via HTTP client| OpenRouter["OpenRouter"]
    Loop --> Tools["Native Tools"]
    Tools <-->|reads and approved writes| Workspace["Workspace"]
    Tools --> Index["Semantic Index - local CPU"]
    Workspace -->|filtered source| Index
    Tools --> Docker["Docker Test Runner"]
    Workspace -->|snapshot| Docker
    Docker -->|isolated test feedback| Loop
    Loop -->|reported costs| Budget["Budget Guard"]
    Budget -->|next-request decision| Loop
    Loop -.->|via filtered exporter| Respan["Respan"]
```

Tools read or update the selected Workspace; semantic search refreshes its local
index; the Docker Test Runner executes a snapshot and returns test feedback.
Budget Guard decides whether another model request may be sent. Respan receives
a separate filtered trace, independently of editing.

See the [architecture diagram, request flow and boundaries](docs/architecture.md).
Historical whole-file and diff modes retain their original behavior; they do
not provide the complete tools-mode approval and automatic-test lifecycle.

## Quick Start

The full installation was verified on **macOS ARM64, CPython 3.14.7**, with Git
and Docker available. Other platforms/Python versions were not independently
verified. **Recommended: use the same pinned dependency setup as that verified
installation.** Run from the repository root in a fresh environment:

```sh
python3.14 -m venv .venv
.venv/bin/python -m pip install --only-binary=:all: -r requirements-semantic.txt \
  -c docs/experiments/milestone6/local-embedding-smoke-2026-11-30/installed-packages.txt
.venv/bin/python -m pip check
PYTHON_DOTENV_DISABLED=1 .venv/bin/python -B -m harness.cli --help
```

The help command needs no API key and sends no model request. Complete the
[installation guide](docs/installation.md) for pinned local model preparation,
the offline semantic smoke test and Docker image. Dependencies alone do not
prepare those artifacts. The guide also describes a lighter base-only option,
which was not independently retested as a separate installation.
Do not rerun historical experiment scripts as installation steps.

## Usage

For an intentional live task, configure `OPENROUTER_API_KEY` locally using the
empty fields in [.env.example](.env.example); keep credentials out of Git.
Select the model explicitly with `--model`. Optional `RESPAN_API_KEY` enables
trace export. Check the course balance before and after a model experiment.

Use a new disposable demo copy, keeping the main demo and frozen baselines intact:

```sh
.venv/bin/python -B - <<'PYCODE'
from pathlib import Path
from shutil import copytree
Path('.icode-cache').mkdir(exist_ok=True)
copytree('demo_workspace', '.icode-cache/demo-session')
PYCODE
.venv/bin/python -B -m harness.cli --mode tools --model deepseek/deepseek-v3.2 --workspace .icode-cache/demo-session --max-model-calls 5 --max-cost-usd 0.05
```

`copytree` refuses an existing destination; choose a fresh name for another session.
**The CLI contacts OpenRouter after a nonempty request at `You >`.** The model ID
is from recorded runs, not a guarantee of current availability. A read-only
example request is: `Explain how the combinations command validates input; do not edit files.`
For edits, start Docker and prepare the pinned image as described in the guide.
Patches and new files require explicit `y`/`yes` approval. Generated code/tests
must run through the isolated runner; `python -I` alone is not a sandbox.

For a real editing example, the preserved
[multi-file run](docs/experiments/milestone5/combinations-lf-2026-11-30/closure-2026-11-30/README.md)
started from a pre-feature baseline and added combinations through two reviewed
source edits. Its recorded progression was **31/44 → 40/44 → 44/44** passing tests.
That feature is already present in the main demo. Inspect its filtered terminal
output without making a new model call:

```sh
cat docs/experiments/milestone5/combinations-lf-2026-11-30/closure-2026-11-30/published-logs/deepseek-lf-terminal-6qjwox.redacted.txt
```

## Testing and verification

[Fresh-install verification, 2026-12-02](docs/verification/fresh-install-2026-12-02/README.md)
checked commit `6f2191151ac2011ed687db929194784e485fcff2`:

| Check | Recorded result | Scope |
| --- | --- | --- |
| Harness | **591/591 passed** | Provider, Respan and Docker mocked; real Git on temporary fixtures |
| Demo | **44/44 passed** | Real disposable Docker, no network/secrets, non-root, read-only inputs and bounded resources |
| Semantic smoke | **Passed** | Real local CPU embeddings, current ranges, cached-vector reuse and cache reopening with sockets blocked |
| Installation | **Passed on tested platform** | Fresh remote clone, venv and model/cache directories; existing Docker daemon/image layers |

Run the [documented offline checks](docs/installation.md#offline-checks),
[semantic smoke](docs/installation.md#offline-semantic-smoke-test) and
[isolated demo suite](docs/installation.md#isolated-demo-tests) separately.
Counts describe those executed checks, not a code-coverage percentage. Historical
records retain their original revision/hashes. No CI is configured.

## Evaluation results

| Experiment | Observed result |
| --- | --- |
| [Whole-file versus diff](docs/experiments/milestone2/README.md) | Original successes and failed patches retained; later successful replays are labeled separately |
| [Controlled model comparison](docs/experiments/milestone7/model-comparison-2026-12-01/README.md) | DeepSeek V3.2 and GPT-4.1 mini each passed **40/44**, failed held-out acceptance and stopped at **12/12** calls |
| [Grep versus semantic search](docs/experiments/milestone6/grep-semantic-2026-11-30/README.md) | **Grep 3/4; semantic 2/4** on four frozen questions; refresh correctly updated shifted line ranges |

Both compared models changed only the mathematical component and omitted CLI
delegation. Neither delivered the requested feature. One trial per model, with
provider routing and human approval time, does not establish a general ranking.
The four-question lookup experiment does not demonstrate superior semantic accuracy.

<a id="m7-planning-budget-guard-not-implemented"></a>

## Budget Guard

Tools mode optionally accepts a positive finite `--max-cost-usd`. It accounts
usable reported costs once per HTTP attempt using exact `Decimal` values.
Reaching the threshold blocks the next request; unavailable costs block
continuation explicitly rather than being treated as zero.

**Budget Guard is not a hard billing cap.** Cost is learned after a call, which
can exceed the remaining threshold. A valid received tool batch, approved edits
and automatic tests are preserved; a natural final answer retains `model_finished`.
The independent model-call ceiling remains active. The guard is off by default
and rejected in whole-file/diff modes.

The [real demonstration](docs/experiments/budget-guard/demo-2026-12-01/README.md)
reported **$0.000589356** against **$0.0001**, then stopped at `budget_limit`
after **1/3** allowed calls. No edit occurred and the requested change was not
completed. See [ADR 020](docs/decisions/020-reported-cost-budget-guard.md) for
accounting, partial coverage and stop precedence.

## Known limitations

- Use non-sensitive Python workspaces. Filtering/redaction is heuristic; requested
  source content is sent to OpenRouter. Do not use the repository root as a workspace.
- Editing is approved per file; there is no multi-file transaction or automatic
  rollback. Freshness checks are optimistic and cannot lock out concurrent writers.
- Passing visible tests cannot guarantee task completion, as the acceptance failures show.
- Semantic search is bounded, Python-only and intended for a small workspace.
  Edited files are re-embedded in full; local ML work has no process-level timeout.
- Provider availability and error wording can change. Unrecognized errors receive
  generic guidance; there is no automatic retry or fallback model.
- Respan ingestion acknowledgement does not establish dashboard verification.
  Budget cost-field dashboard inspection remains unverified; buffered traces can
  be lost on abrupt termination.

## Documentation and academic record

- [Documentation index and milestone commits](docs/README.md)
- [Complete installation and commands](docs/installation.md)
- [Architecture and safety boundaries](docs/architecture.md)
- [21 architecture decision records](docs/decisions/)
- [Experiments and demonstrations](docs/README.md#experiments-and-demonstrations)
- [Video and submission checklist](docs/submission-exercise1.md)

The repository is public with the instructor's approval, and instructor access
is retained. All seven implementation milestones are complete; final video,
packaging and submission remain separate.
Historical commits, baselines, failed outcomes, traces and verification artifacts
are preserved for academic review.

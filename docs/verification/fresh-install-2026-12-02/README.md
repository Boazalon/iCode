# Fresh-checkout installation verification

Date: 2026-12-02 (Asia/Jerusalem).

**Result: PASS on the tested Mac ARM64 platform.** A new clone from GitHub
installed all documented dependencies and started iCode successfully. All
591 Harness tests and all 44 isolated demo tests passed. The pinned local
embedding model loaded and performed semantic indexing/search without network
access. No implementation or existing documentation was changed.

## Source and environment

| Item | Verified value |
| --- | --- |
| Repository | https://github.com/Boazalon/iCode |
| Branch | main |
| Expected and actual commit | `6f2191151ac2011ed687db929194784e485fcff2` |
| Clone | New remote clone in a separate temporary directory; clean before/after |
| OS | macOS 27.0.1, build 26A434 |
| Architecture | arm64 |
| Python | CPython 3.14.7, new venv, no system site packages |
| Git | 2.50.1 (Apple Git-155) |
| Docker client/server | 29.9.3 / 29.9.3; server linux/arm64 |
| Python packages | 51 installed; all 51 match the documented constraints |

Read local `AGENTS.md`, the official assignment's Exercise 1 and general
submission requirements, `README.md`, `docs/installation.md`, and
`docs/submission-exercise1.md`. The local instructor PDF and agent instructions
are intentionally excluded from Git; they were used only to define this audit.
Runtime source, dependency lists, examples, model manifest and tests came from
the new remote clone. No original untracked files were copied or used.

The verification process used an allowlisted environment with a new `HOME`,
`TMPDIR`, pip cache, XDG cache, Hugging Face cache and Docker client configuration.
`PIP_CONFIG_FILE=/dev/null`; no existing pip configuration, project venv, local
model snapshot or index was used. Dotenv loading was disabled. No real API keys
were inherited, read or copied. Exact settings are recorded in
[checkout.json](checkout.json); machine-specific paths are replaced with labels.

The system Python installation and existing Docker daemon were prerequisites.
The documented `docker pull` succeeded but reported the exact pinned image
already up to date. Docker layer download from an empty daemon was therefore
not independently demonstrated. Existing images, caches and environments were
not deleted or modified to force a cold download.

## Commands actually executed

The underlying commands below ran from the fresh repository root, after cloning.
Commands using stdin executed the linked scripts. The first three scripts were
extracted verbatim from the installation guide's here-documents. Other scripts
are additional verification checks, not missing installation dependencies or
changes to iCode. The wrapper supplied the clean environment and captured exit
codes; see [commands.jsonl](commands.jsonl) and the
[redacted wrapper](checks/run_step.redacted.py.txt).

```sh
git clone --branch main --single-branch https://github.com/Boazalon/iCode.git <verification-root>/repo
git rev-parse HEAD
git status --porcelain
python3.14 -m venv .venv
.venv/bin/python -m pip install --only-binary=:all: -r requirements-semantic.txt -c docs/experiments/milestone6/local-embedding-smoke-2026-11-30/installed-packages.txt
.venv/bin/python -m pip check
.venv/bin/python -B - < <verification-root>/scripts/model-download.py
.venv/bin/python -B -m harness.cli --help
.venv/bin/python -B - < <verification-root>/scripts/harness-tests.py
docker version --format '{{.Client.Version}} {{.Server.Version}} {{.Server.Os}}/{{.Server.Arch}}'
docker pull docker.io/library/python@sha256:9aaa474097d094040649f2162a627c0049b408f52138d980916788d80f04802f
.venv/bin/python -B - < <verification-root>/scripts/docker-tests.py
.venv/bin/python -B - < <verification-root>/scripts/versions.py
.venv/bin/python -B - < <verification-root>/scripts/cli-smoke.py
.venv/bin/python -B - < <verification-root>/scripts/semantic-smoke.py
.venv/bin/python -B - < <verification-root>/scripts/security-checks.py
git diff --exit-code
git status --porcelain
```

`<verification-root>` denotes the new temporary directory, not a literal shell
argument. Script copies are preserved under [checks/](checks/). The process also
recorded OS/tool versions and compared SHA-256 manifests of both working trees.
No dependency upgrade or additional dependency installation was performed.
The base-only installation alternative was not tested separately.

## Results and evidence

| Check | Actual result | Evidence |
| --- | --- | --- |
| Dependencies | Installation exit 0; all 51 package versions match constraints, including pip 26.2.1, requests 2.34.2, python-dotenv 1.2.4, sentence-transformers 6.3.0, torch 2.15.0, transformers 5.24.1 | [versions](versions.json), [install log](logs/install.log) |
| Compatibility | `No broken requirements found.`, exit 0 | [pip check](logs/pip-check.log) |
| Model preparation | Hugging Face public snapshot; all 10 SHA-256 hashes match; separate offline check also verifies all 10 sizes | [download script](checks/model-download.py), [download log](logs/model-download.log), [semantic check](semantic-smoke.json) |
| CLI help | Exit 0; `icode` usage, `iCode` description and all six documented options displayed | [help](logs/cli-help.log) |
| CLI startup | Real subprocess startup in whole-file, diff and tools modes; banner and selected model displayed; empty request exits without inference | [CLI checks](cli-smoke.json) |
| CLI arguments | Mode/diagnostics compatibility, call limit, cost limit and invalid values behave as documented | [CLI script](checks/cli-smoke.py), full Harness suite |
| Model selection | Two distinct model IDs propagated through real CLI/loop/client to mocked HTTP payloads; no actual HTTP request | [CLI checks](cli-smoke.json) |
| Harness suite | **591 run, 591 passed**, no failures/errors/skips reported; 6.736 seconds test time | [Harness log](logs/harness-tests.log) |
| Demo suite | **44 passed**, status passed, reason None; cleanup asserted successful | [Docker log](logs/docker-tests.log), [script](checks/docker-tests.py) |
| Local search | 5 Python files, 76 blocks; real CPU embedding, index creation, search and cache reopening passed | [semantic results](semantic-smoke.json) |
| Examples/secrets | Empty example key fields; no tracked secret env files or recognizable live credential patterns found | [security checks](security-checks.json) |
| Held-out test | Exists outside main demo and both comparison workspaces; traversal reads refused in all three | [security checks](security-checks.json) |
| Existing files | **605/605 tracked files unchanged** in original and clone; identical initial manifests; clone remains clean | [integrity](integrity.json), [hashes](tracked-file-hashes.json) |

The local embedding model was `sentence-transformers/all-MiniLM-L6-v2`, revision
`1110a243fdf4706b3f48f1d95db1a4f5529b4d41`. Preparation used the documented
`snapshot_download` from Hugging Face, with `token=False` and the manifest's
artifact allowlist. Offline loading used CPU, local Safetensors and no remote
code. A real embedding had dimension 384 and norm approximately 1.00000003.
Socket connection attempts were blocked during the semantic smoke test.

The independent smoke query was:
`Where is the number of combinations of k objects from n objects calculated?`
The first result was `calculator.py`, `combinations`, lines 20-42, score
approximately 0.6495. All returned ranges were checked against current source.
The next refresh reused all 76 vectors and embedded zero new blocks; reopening
the index returned the same matches. No historical four-question comparison
was rerun or rescored. This smoke check does not replace its accepted results.

Demo code ran only through the documented isolated Docker runner: pinned image,
`--pull=never`, network `none`, user `65534:65534`, read-only root/source,
capabilities dropped, no new privileges, bounded memory/CPU/PIDs, clean `env -i`
and a 15-second test timeout. The runner validates container isolation before
starting tests and checks source/test integrity afterward. Its successful
cleanup assertion confirms disposal of the test container/report volume.

The secret scan covers the current tracked tree using known token formats and
private-key markers; it is not a full-history audit or proof against arbitrary
secret formats. No matched secret text is emitted. `.env` was never read.
The tracked `.env.example` contains only empty fields. The acceptance test is at
`docs/experiments/milestone7/model-comparison-2026-12-01/held_out/test_acceptance.py`.

## Problems, documentation gaps and minimal proposed corrections

**No documented installation command failed after granting the task's required
network/Docker access. No missing dependency or installation workaround was
needed.** The following documentation issues do not block installation:

1. `README.md` near line 490 calls 465 tests the current verification and its
   closing line says no M6 work has started, despite the current release summary
   correctly describing all seven milestones and 591 tests. Minimal correction:
   label those paragraphs historical, or update the current-status wording and
   link to this report.
2. `docs/submission-exercise1.md` near lines 40 and 73 still records final fresh
   startup as not repeated, and its remaining-actions list includes this check.
   That was accurate for the earlier closure. Minimal correction: retain the
   historical statement with its date and link this successful final-commit
   verification as the subsequent result.
3. `docs/installation.md` documents model download/hash validation but has no
   executable real-embedding/index/search smoke command. README documents the
   Python API. The additional [semantic smoke script](checks/semantic-smoke.py)
   demonstrates the missing operational check. Minimal optional correction:
   link this check or document a short offline search example.

No proposed correction was applied. No architecture decision is required.

The first sandboxed `git clone` failed with `Could not resolve host: github.com`;
the same remote clone succeeded with the authorized network access. Initial
`docker version` failed with Docker socket permission denied; Docker version,
pull and isolated tests succeeded with the necessary local Docker access.
These are execution-environment restrictions, not repository installation
failures. An optional `ps` diagnostic was also sandbox-denied and was unnecessary.
Hugging Face's unauthenticated rate-limit warning and PyTorch's MacOS redirect
notice did not prevent download, CPU loading or search. No token or extra
package was added to suppress them.

## Scope and conclusion

The final GitHub commit is installable and locally runnable on the verified
macOS ARM64 / Python 3.14.7 environment, with the documented prerequisites.
Other operating systems/Python versions were not independently validated.
Provider inference, live Respan delivery and current provider model availability
were intentionally not exercised; offline HTTP mocks cover the CLI model/error
paths. No OpenRouter request or paid API call was made.

Only this report and its small filtered evidence were added to the original
project. The three original untracked files listed in `integrity.json` were
left untouched. Existing tracked source, frozen baselines and evidence retain
their bytes. No model weights, caches, vectors, secrets or environments are
included here. No commit, push, video, PDF, ZIP or Exercise 2 work was performed.

Interview takeaway: a fresh clone plus a fresh venv and caches checks whether
the declared inputs are sufficient; reusing a working development environment
can hide missing dependencies or unpublished files.

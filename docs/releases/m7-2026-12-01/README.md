# Model comparison and Budget Guard release closure

Date: 2026-12-01. The student accepted the comparison, implementation and real
Budget Guard demonstration, closed M7 and explicitly authorized focused staging,
commit `feat: add model comparison and budget guard`, and normal push to main.
No history rewrite, further inference, source repair or Exercise 2 work is part
of this release. The final chat records the actual commit ID and verified refs.

## Official M7 requirement check

The local instructor assignment's Exercise 1 item 7, its video checklist, and
general submission pages 10-11 were reviewed. The assignment permits two failed
comparison outcomes and a separate successful run for the two-file-edit video.

| Requirement | Evidence and outcome |
| --- | --- |
| Two tool-capable model families, user-selected model | DeepSeek V3.2 and GPT-4.1 mini through the existing --model CLI; public capability checks and actual tool usage |
| Same M5 task and clean starting revision | Frozen five-file baseline, request, visible test digest and current-at-the-time Harness in the comparison manifest; two independent initial copies |
| Same tools, visible tests and call ceiling | Unchanged twelve-attempt protocol, no guard during comparison, same isolated runner and 15-second suite timeout |
| Extra test prepared before both trials, inaccessible during runs | Frozen held_out/test_acceptance.py for combinations +52 +5, outside workspaces/prompts/indexes; hash matches definition |
| Isolated post-run evaluation | Four Docker suites: each delivered version 40/44 visible, each held-out test failed in separate copies; sources preserved |
| One row per model with measurements and failures | comparison.json and README table: IDs, results, calls, time, input/output tokens, reported cost, providers and full coverage |
| Unavailable/unsupported-model handling | Existing API-error stop/no automatic substitution and model selection remain. A detailed unavailable-versus-unsupported explanation is not implemented by the generic api_error summary; that conditional path was not exercised live. Retain this limitation. |
| Personal feature implemented | Optional tools-mode --max-cost-usd, precise Decimal accounting, next-request stop, safe telemetry and unchanged disabled behavior; ADR 020 |
| Personal feature used on a real task | Student's --help task: read_file, $0.000589356 cost, $0.0001 budget, budget_limit after 1/3 calls and coverage 1/1; filtered output preserved |
| Save working version | This release commit, followed by normal push; final response includes the actual hash and ref verification |

Both comparison failures remain failures. Neither changed factorial.py, so neither
delivered the combinations CLI. The personal-feature demonstration likewise does
not claim that --help was implemented: it demonstrates preventing the next turn.

## Seven milestone record

| Milestone | Delivered engineering scope | Saved reference/evidence |
| --- | --- | --- |
| 1 | Whole-file generation and follow-up in a separate demo workspace | 21dc46c; preserved early factorial snapshot; early video clip still to record/select |
| 2 | Validated unified diffs, preview/stale-source safety, measured format comparison | 7a48644 and 89da66f; docs/experiments/milestone2/README.md preserves failed comparisons and separate successful replay/demo |
| 3 | Native tools, bounded loop, matching IDs and Respan | 2026aef; successful 3/4 run and separate 1/1 call_limit clip |
| 4 | Fixed unittest tool, automatic post-edit verification, repair, protected tests and Docker isolation | fef6a5b; accepted repair 20/10 to 30/0 with unchanged tests |
| 5 | Multi-file discovery, filtered text search and two-source task | 3d0ec86; successful combinations 31/44 to 40/44 to 44/44; separate nonempty historical search evidence |
| 6 | Pinned local embeddings, cached/refreshed index and semantic tool | f6bd238; accepted grep 3/4 versus semantic 2/4, refresh range 5-17 to 7-19 |
| 7 | Controlled two-model comparison plus Budget Guard | This release; two honest failures, exact accounting tests and accepted live budget_limit demonstration |

Engineering work is closed with student approval. Final presentation/submission
and the explicit conditional model-unavailability limitation remain separate;
do not treat that approval as verification of unobserved behavior.

## Verification reused by hashes

The recorded final run has **567/567 Harness tests passed**, including 35 Budget
Guard cases, with actual HTTP blocked and dotenv disabled. The unchanged main
demo passed **44/44 tests in isolated Docker**, with cleanup confirmed. Source
hashes match the tested implementations and demo fingerprint. No tests were
rerun for this documentation/publication closure. No package or source edit was
needed. See ../../verification/budget-guard-2026-12-01/ and closure.json.

The demo's terminal.redacted.txt was independently read, matched to its request,
and parsed using Decimal. The recorded overrun equals cost minus budget exactly.
Its five workspace files and main demo remain identical to the prepared copy.
Both comparison outputs, all visible tests, acceptance test, saved attempt logs,
and original manifests retain their hashes. No closed trial or evaluation reran.

## Video and submission status

The [Exercise 1 checklist](../../submission-exercise1.md) maps each required clip
to saved evidence and identifies remaining work. Key distinctions:

- Both M7 coding trials failed; the successful two-source edit is the preserved
  M5 run, trace 21f810a2c4b5433b81e40af3a074e688.
- Its textual-search result is empty. Show the separate earlier nonempty search
  trace bdcd1167edad495199d691e1b0271e82 as a different, failed coding run.
- M7 search invocation/diagnostic details come from the student's terminal
  findings, not independently reconstructed model metrics. Neither M7 run called
  search_semantic. M6 real local-search and mocked native linkage retain their
  original verification scope.
- The live Budget Guard log proves the displayed stop and ingestion acceptance;
  independent Respan dashboard inspection of its cost fields remains unverified.
- The latest fresh-install evidence is M6 with unchanged dependencies. A fresh
  installation/start of the final published M7 checkout was not repeated here.
- Final video recording/editing, Drive sharing/signed-out playback verification,
  assignment2.pdf, ZIP assembly and Moodle upload are not complete in this task.

GitHub CLI read-only checks confirmed repository Boazalon/iCode is private,
default branch main, and instructor dk8827 has write permission. No invitation or
permission was changed. The app connector lacked metadata access, so these facts
were checked through the existing authenticated GitHub CLI instead.

## Security and publication scope

Only reviewed M7 implementation/tests, ADRs, operating documentation, sanitized
comparison/demo evidence and verification/release records are publication
candidates. security-review.json and staged-files.txt record the reviewed scope.
No .env, keys, local agent instructions, instructor PDF, weights/vectors, package
caches, environment or recordings are included. The held-out test is intentionally
included outside model workspaces. Synthetic redaction fixtures are identified
separately from real credentials; raw model conversations/headers were not saved.

Unrelated untracked demo_workspace/.gitkeep, tests/.gitkeep and the historical
docs/experiments/milestone1/factorial.incomplete.txt stay unstaged. Existing
baseline/diff whitespace is preserved byte-for-byte, never normalized merely to
make whitespace checks pass. The release never rewrites earlier commits.

## Release reference

This record is included in the commit with subject
`feat: add model comparison and budget guard`. Resolve it with:

```sh
git log -1 --format=%H --grep='^feat: add model comparison and budget guard$'
```

Publication uses ordinary git push origin main. HEAD, local origin/main and the
live remote refs/heads/main are compared after push; the final chat reports their
actual values and remaining git status without claiming a completed submission.

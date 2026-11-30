# Verified multi-file combinations run: closure preparation

Date: 2026-11-30. No API calls, commit or push were made during this closure.
No M6 work was started. Implementation and independent local verification passed;
Git saving and final video remain separate closure items. The student confirmed
the trace in the dashboard and Raw tab; its search result is empty, as recorded
below. That confirms transport/delivery, not a matched source-code excerpt.

## What the model delivered
The student ran iCode with DeepSeek V3.2 from the clean final-LF baseline and
pasted the unchanged, filename-free English request. The request names behavior
and public functions, not source filenames or implementation code. The log
records list_files, search_text, reads and the initial full test suite before
editing. Two model-generated patches were manually approved and applied:
- calculator.py adds reusable combinations calculation with exact integer
  multiplication/division, k > n returning zero, and the smaller complementary k.
  The existing factorial function's syntax tree is unchanged.
- factorial.py imports the new function and parses/delegates combinations n k.
  Existing factorial, route-count, verbose behavior, errors and Python -I imports
  remain covered by the unchanged original tests. No extra source file was created.

The implementation is the model's captured result, promoted byte-for-byte without
hand repairs. Only CLI invalid-input behavior is prescribed; the mathematical
API's negative/noninteger behavior is not expanded here. No new acceptance input
or hidden M7 test was selected, created or executed.

## Evidence and verification
| Stage | Passing | Failing | Exit | Source of evidence |
| --- | --- | --- | --- | --- |
| Clean baseline | 31 | 13 | 1 | Live terminal and independent Docker replay |
| After calculator.py | 40 | 4 | 1 | Live terminal and independent Docker replay |
| After factorial.py | 44 | 0 | 0 | Live terminal and independent Docker replay |
| Promoted demo_workspace | 44 | 0 | 0 | Independent Docker verification |

All independent runs used the unchanged fixed runner, 15-second suite deadline,
pinned Python image, no network/secrets, non-root user, read-only mounts and the
existing resource/output limits. All reports were complete and all cleanup checks
succeeded. Harness regression: **465/465 passed**, with dotenv disabled and actual
HTTP blocked; providers, Respan and Docker were mocked in that suite. Real Git
replayed the exact captured patches only on a temporary source copy.

[Result/hashes](result.json), [Docker and Harness reports](evidence/), and
[path-redacted successful terminal log](published-logs/deepseek-lf-terminal-6qjwox.redacted.txt).
Raw log and raw/processed diffs remain private in the original ignored logs/;
only hashes and reviewed redacted logs are publication candidates.
Processed capture bytes equal the raw decoded diff plus the existing terminal LF
normalization. They are derived representations, not independent OS stdin dumps.
Each replay matched the live workspace result byte-for-byte.

The run used **12/12 model calls**, stopped at **call_limit**, and finished with
**Verification: passed**. A final model prose answer was not necessary: the second
approved patch's automatic full-suite report established success. Its last tool
feedback remained local because the call budget ended. Model elapsed time, tokens
and cost are unavailable in these local records; Docker replay times are not
substituted for model measurements. Trace ID: 21f810a2c4b5433b81e40af3a074e688.

The student confirmed the dashboard **and Raw tab** for this trace:

```json
{
  "search_result": {"matches": [], "truncated": false, "skipped_files": 0},
  "outcome": "success",
  "feedback_in_model_request": true,
  "status_code": 200
}
```

This is successful empty search feedback supplied to a subsequent model request.
It is not a nonempty code hit, proof of source comprehension or proof that a
particular source line informed the edits. status_code is recorded exactly as
reported; no remote payload was fetched or span ownership inferred. See the
[search-evidence assessment](respan-search-evidence.json).

The initial local audit inventoried 181 M5 files and parsed 63 JSON documents;
no serialized live search-result payload was saved locally at that time. That
historical absence is now supplemented by the student's supplied Raw excerpt
and screenshot, without modifying the original logs.

## Confirmed historical nonempty search result
[Minimal publication record](respan-nonempty-search-evidence.json):
- Trace bdcd1167edad495199d691e1b0271e82, search_text span
  b57fd17530d24fab9423cb2f3125e4ce, DeepSeek V3.2, round 2.
- Start: 2026-11-29T18:56:35.204349Z (20:56:35 in Israel).
- outcome/status success, status_code 200, feedback_in_model_request=True.
- Five displayed matches, truncated=True, skipped_files=0:

| Relative path | Line | Matching text |
| --- | --- | --- |
| factorial.py | 1 | `import sys` |
| factorial.py | 2 | `import pathlib` |
| factorial.py | 4 | `# Add the resolved directory of __file__ to sys.path before importing` |
| factorial.py | 6 | `from calculator import factorial` |
| tests/test_combinations.py | 7 | `from pathlib import Path` |

All five lines match the exact saved historical baseline. Truncation is retained;
this is not a claim that only five matches existed. No query is inferred. The
Raw metadata values for round, search_result and feedback_in_model_request are
strings; the publication record explicitly labels its normalized typed form.
Delivery proves inclusion in a later model request, not comprehension or causal
reliance on a particular excerpt.

This is the earlier failed recovery experiment, not the successful combinations
trace. Its search succeeded, while both attempted source edits failed. The later
successful trace still has matches=[]. Keep both identities and outcomes visible.
The full Raw export contains unrelated account/contact/key metadata; none of
those fields or the unsanitized screenshot was copied into publication files.

## Remaining closing actions
The code, tests, promoted demo, clean M7 baseline, historical failures and search
observability evidence are prepared. There is now real nonempty search evidence;
no additional model call is needed solely to obtain a search hit for the demo.
The instructor permits clips from different commits. Present the old nonempty
search span and the later successful two-file edit transparently as separate runs,
never as nonempty output from the successful trace.

The final video still needs to show the multi-file request, the identified search
span/result supplied to the model, both changes and the changed program. Git
saving remains pending explicit commit/push authorization. No implementation,
additional API call or test rerun was performed for this documentation follow-up;
the recorded 465/465 Harness and 44/44 promoted demo results remain valid.

## Clean baseline for future M7
[Manifest](m7-baseline-manifest.json) pins the five files in ../baseline and the
byte-identical ../request.txt. They retain the pre-combinations factorial-only
sources with final LF and all 44 visible tests. Main demo and ../workspace now
contain the successful feature and must not be used as clean M7 starting inputs.
Use separate fresh copies for both model families, identical selected Harness/
tools, visible tests, request, 12-call ceiling and 15-second suite timeout. Before
those future runs, prepare the covered hidden acceptance input outside all model
workspaces/prompts/indexes; run it after both stop. This closure is not the M7
controlled comparison. The current Harness hashes provide provenance, not a ban
on the instructor-required later milestone work before that comparison.

## Preserved history
All pre-existing experiment files, raw evidence, used workspaces, baseline copies,
configuration and single-use markers remain unchanged. The only old navigation
index updated is the M5 README. The pre-promotion main source/tests are backed up
in pre-promotion-demo; the final main matches the live successful workspace.
[Previous failed runs](previous-failures.json) preserve:
- DeepSeek, trace 95001e0d61b84f4bb12e571b423df1e3: three context rejections,
  no edit, 12 calls, reported 31 passing / 13 failing tests; original diffs absent.
- GPT-4.1 mini, trace a8955059f53244e9811b814a24aa3e04: two context rejections,
  no edit, 12 calls, no test invocation; verification remained unverified.
- DeepSeek recovery run, trace bdcd1167edad495199d691e1b0271e82: two captured
  rejections caused by missing source EOF markers, no edit, 12 calls, 31/13.

Earlier structural-split runs and the three five-second Docker timeouts remain
in their original locations. LF-only source preparation and the fifteen-second
execution margin changed later experiment inputs; the historical rows are not
an unchanged-input causal model comparison. Failed edits remain failed even
when legacy tests passed. See ADRs 010–015 for the approved decisions.

## Publication review and proposed commit
See [security review](security-review.json) and [proposed file list](proposed-git-files.txt).
No staging was performed. .env, private logs/raw captures, personal launch notes,
virtual environments, generated files and the local instructor PDF stay ignored.
The path-neutral README.public.md preserves the old preparation notes for Git;
the original local README.md retains its bytes and hash. Synthetic alice/bob/
private path strings in security tests are deliberate fixtures, not personal data.
Unrelated pre-existing .gitkeep files and the milestone1 incomplete source are
excluded from the proposed file list. No new dependency or implementation change
was introduced during closure.

Proposed message (not executed):

```text
feat: add multi-file code discovery and combinatorial demo

Add bounded workspace discovery, approved source creation and source-aware patch recovery.
Preserve filtered search traces and reproducible experiment baselines.
Promote the model-built combinations calculator with 44 passing demo tests.
```

Review takeaway: call_limit describes why model orchestration stopped; passed
verification describes the independently checked state of the saved source.
They can both be true after a final-budget approved patch and automatic tests.

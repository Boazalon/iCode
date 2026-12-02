# Exercise 1 video and submission checklist

Reviewed 2026-12-01 against the local official instructor assignment, Exercise 1
and general submission requirements. This checklist concerns Exercise 1 only;
it does not start another exercise or claim the final assignment was submitted.

Updated 2026-12-02: the later
[fresh-checkout verification](verification/fresh-install-2026-12-02/README.md)
completed installation/startup checks at `6f2191151ac2011ed687db929194784e485fcff2`.
The 2026-12-01 closure statements below retain their historical scope; the
completed check is no longer an outstanding submission prerequisite.

## Video: target 5-8 readable minutes

The instructor permits short clips from earlier commits and saved runs. Label
earlier recordings and keep separate trace identities/outcomes visible. Never
show environment files, keys, account details or private browser metadata.

| Suggested portion | Show and explain | Existing evidence / remaining recording |
| --- | --- | --- |
| 0:00-0:40 | Launch iCode, visible model selection; early one-file generation and known input | Early commit 21dc46c and factorial snapshot. Select/record the early clip; no fresh model call is authorized by this checklist. |
| 0:40-1:35 | Follow-up diff preview; whole-file versus diff measurements; rejected bad patch leaves source intact | docs/experiments/milestone2/README.md: retain failed comparison results and distinguish the separate successful demonstration/replay. |
| 1:35-2:40 | Open one unit test; initial bug, test tool and failure/error feedback, approved source repair, same suite passes | docs/experiments/milestone4/README.md and live-repair evidence: 20/10 to 30/0, unchanged tests. Explain current 15-second timeout separately from historical five-second clips. |
| 2:40-3:45 | Filename-free multi-file request, search result supplied to model, both source edits, changed program | Successful M5 combinations trace 21f810a2c4b5433b81e40af3a074e688 and its 44/44 result. Its search result is empty; use the separate earlier nonempty search trace bdcd1167edad495199d691e1b0271e82, labeling it a failed coding run. |
| 3:45-4:45 | One pair of grep/semantic queries/results, scores out of four and lookup time; edit/refresh points to current lines | docs/experiments/milestone6/grep-semantic-2026-11-30/console.txt and line-shift.json: grep 3/4, semantic 2/4; factorial 5-17 to 7-19. Setup/refresh and lookup times remain distinct. |
| 4:45-6:10 | Open held-out acceptance test, explain new covered input, show both model rows and why neither is ready | docs/experiments/milestone7/model-comparison-2026-12-01/: each 40/44 visible, failed acceptance, 12/12 calls. Explain context mismatches versus structural diff defects with student-terminal-evidence.json provenance. |
| 6:10-6:35 | Low model-call limit stops before another request | M3 regular-CLI limit-terminal-qwen-Um39IG: 1/1, call_limit. This is distinct from the dollar-budget demonstration. |
| 6:35-7:30 | Use the personal feature on the actual --help task; explain why spending should stop | docs/experiments/budget-guard/demo-2026-12-01/terminal.redacted.txt: $0.0001 budget, $0.000589356 reported, $0.000489356 overrun, 1/3 calls, coverage 1/1, budget_limit. No edit occurred. Explain next-call control, not a hard billing cap. |

Saved evidence is available; the final assembled video has not been recorded,
edited, uploaded or checked in this task. Do not create new model runs merely to
replace preserved failures or obtain a more attractive search score.

## Verified publication inputs

- Harness, demo, inputs, visible tests and isolated test runner are in the repo.
- requirements.txt, optional requirements-semantic.txt, verified constraints and
  installation instructions exist; .env.example contains empty credential fields.
- Held-out test is included at
  docs/experiments/milestone7/model-comparison-2026-12-01/held_out/test_acceptance.py,
  outside both model workspaces and the main demo. Include this path in the ZIP.
- Release-time 567 Harness and 44 demo test reports retain their tested source
  hashes. The later focused error-guidance correction has separate current
  [offline and Docker verification](verification/m7-api-error-guidance-2026-12-01/README.md).
- At the 2026-12-01 closure, existing M6 clean-install evidence verified the
  dependency set and final M7 fresh-checkout installation/start had not been
  repeated. The subsequent 2026-12-02 remote-clone check passed on Mac ARM64 /
  CPython 3.14.7, with 591 Harness tests, 44 isolated demo tests and local semantic
  indexing/search. Its original commands, scope limits and hashes are preserved
  in the [fresh-install record](verification/fresh-install-2026-12-02/README.md).
- Read-only GitHub CLI checks confirmed private Boazalon/iCode, main default
  branch and dk8827 write access. No account permission was modified.

## Remaining submission actions

1. Select/record and assemble the readable Exercise 1 video using the table above.
   View the relevant Respan trace without exposing private fields. Budget Guard
   cost-field dashboard inspection is not independently verified by this closure.
2. Completed prerequisite: fresh-checkout installation/start was verified on
   2026-12-02 at `6f21911`. Retain that evidence and its tested platform scope.
   If implementation, dependencies or setup commands change before submission,
   reassess the affected checks; do not overwrite historical experiment scripts.
3. Upload the finished video to Google Drive, set Anyone with the link / Viewer,
   and verify playback signed out in a private browser. Keep it available through
   grading. None of these sharing/playback actions has been performed here.
4. In the eventual assignment2.pdf, include the Exercise 1 number/folder and
   clickable video and repository links. Reconfirm instructor access at final
   submission. Put the startup command in help or the PDF.
5. Use the exact final heading **What was not done:**. Do not write None while
   required work remains. Preserve both failed model outcomes as valid experiment
   results, not a fabricated success. Disclose remaining functionality limitations
   and distinguish offline-verified error guidance from a live demonstration.
6. When assembling the eventual assignment2.zip, include the source/tests/example
   settings and separate acceptance test, alongside assignment2.pdf. Exclude .env,
   secrets, .git, environments, caches, model weights/vectors, recordings and other
   excluded stored data. Do not indiscriminately zip the entire working directory.
7. Upload the final PDF/ZIP to Moodle and verify uploaded contents and links.
   Final assignment-wide packaging/upload is outside this release task.

## What was not done:

- Final video creation, upload, public-link playback verification, submission PDF,
  ZIP and Moodle checks remain outstanding.
- Safe unavailable-model/tools-endpoint/provider guidance and --model selection
  are implemented and verified offline in the focused ADR 021 correction. This
  conditional error path was not demonstrated live; the two comparison models
  did support tools. Unrecognized upstream wording intentionally stays generic.
- New Budget Guard Respan cost metadata was covered by mocked export tests;
  live ingestion was accepted, but independent dashboard inspection remains
  unverified. M7 textual-search result contents are likewise not locally saved;
  terminal findings report success only. Neither M7 trial used search_semantic.

The optional challenge was not attempted and does not need to be listed as a
missing required feature. No further inference or other exercise work is
authorized by this checklist.

## Repository visibility update - 2026-12-02

Following the instructor's approval of public hosting, the repository is public;
read-only GitHub checks on 2026-12-02 confirmed that dk8827 retains write access.
The private-repository check above describes the earlier closure state and is
preserved as a historical record. Public visibility does not replace instructor
access, alter milestone history or complete the remaining video/submission work.

import hashlib
import json
from pathlib import Path
import sys
import tempfile
import time

sys.path.insert(0, str(Path.cwd()))
from harness.patch_editor import FilePatch
from harness.workspace import Workspace
from harness.diagnostics import redact_secrets

root = Path.cwd()
experiments = root / 'docs/experiments/milestone2'
original = experiments / 'run-gj7a7sap'
protected = {str(p.relative_to(root)): hashlib.sha256(p.read_bytes()).hexdigest()
             for folder in (experiments, root/'harness', root/'demo_workspace')
             for p in folder.rglob('*') if p.is_file() and '__pycache__' not in p.parts}
out = Path(tempfile.mkdtemp(prefix='integration-filepatch-recount-', dir=experiments))
baseline = (original/'baseline.txt').read_bytes()
raw = (original/'diff/model-response.redacted.txt').read_bytes()
assert baseline == (original/'diff/factorial.py').read_bytes()
assert b'[REDACTED]' not in raw
assert hashlib.sha256(raw).hexdigest() == '92a5a52f508291777351764f3559be22def82d44d378ce0961f1bc27efa443ba'
parent_report = json.loads((original/'report.json').read_text())
parent_row = next(row for row in parent_report['rows'] if row['mode'] == 'diff')
(out/'baseline.txt').write_bytes(baseline)
(out/'model-response.original.diff').write_bytes(raw)
(out/'factorial.py').write_bytes(baseline)
(out/'request.txt').write_text(parent_report['request']+'\n')
(out/'integration-script.py').write_bytes(Path(__file__).read_bytes())
(out/'protected-file-hashes.json').write_text(json.dumps(protected, indent=2)+'\n')
report = {'kind':'local replay through improved FilePatch; not a new model call',
          'original_experiment':'../run-gj7a7sap/report.json',
          'model_calls':0, 'new_output_tokens':0, 'new_api_cost_usd':0,
          'original_model_metrics_reference':{'model':parent_report['requested_model'],
               'output_tokens':parent_row['output_tokens'],'cost_usd':parent_row['cost_usd'],
               'note':'Historical values only; not new usage or a rerun of the comparison.'},
          'status':'validating', 'baseline_sha256':hashlib.sha256(baseline).hexdigest(),
          'response_sha256':hashlib.sha256(raw).hexdigest(), 'docker_status':'not_run_pending_approval'}

def save():
    (out/'experiment.json').write_text(json.dumps(report, indent=2)+'\n')

def verify_protected():
    changed = [name for name,digest in protected.items()
               if not (root/name).is_file() or hashlib.sha256((root/name).read_bytes()).hexdigest()!=digest]
    report['protected_files_unchanged'] = not changed
    assert not changed

editor = FilePatch(Workspace(str(out)), 'factorial.py')
started = time.perf_counter()
def confirm(prompt):
    assert editor.stage == 'approval'
    assert (out/'factorial.py').read_bytes() == baseline
    candidates = list(out.glob('.icode-patch-*/factorial.py'))
    assert len(candidates) == 1
    candidate = candidates[0].read_bytes()
    expected = baseline.replace(b'sys.exit("Argument must be non-negative")',
                                b'sys.exit(f"Argument must be non-negative (received {n})")')
    assert candidate == expected and candidate != baseline
    (out/'candidate.txt').write_bytes(candidate)
    (out/'preview.txt').write_text('Patch preview for factorial.py:\n'+redact_secrets(raw.decode('utf-8')))
    report.update(status='awaiting_user_approval', stage=editor.stage,
                  checks={'headers':True,'source_version':True,'git_recount_check':True,
                          'temporary_application':True,'python_syntax':True,'only_requested_change':True},
                  validation_elapsed_seconds=time.perf_counter()-started)
    verify_protected()
    save()
    print('Experiment directory:', out.relative_to(root), flush=True)
    print('Review: only the negative-input error message changes; existing guard and exit behavior are preserved.', flush=True)
    print('Validation passed. Source copy is still unchanged. Waiting for explicit user approval.', flush=True)
    wait_start = time.perf_counter()
    answer = input(prompt)
    report['approval_wait_seconds'] = time.perf_counter()-wait_start
    return answer

try:
    applied = editor.apply(raw.decode('utf-8'), confirm=confirm)
    report.update(status='applied_awaiting_docker' if applied else 'cancelled', stage=editor.stage)
    if applied:
        assert (out/'factorial.py').read_bytes() == (out/'candidate.txt').read_bytes()
        report['applied_sha256'] = hashlib.sha256((out/'factorial.py').read_bytes()).hexdigest()
    verify_protected()
except Exception as error:
    report.update(status='failed',stage=editor.stage,error=redact_secrets(str(error)),
                  git_stderr=redact_secrets(editor.git_stderr or ''))
    raise
finally:
    report['edit_elapsed_seconds_excluding_approval'] = time.perf_counter()-started-report.get('approval_wait_seconds',0)
    save()

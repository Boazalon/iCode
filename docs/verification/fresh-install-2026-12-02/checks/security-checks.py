import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
from harness.workspace import Workspace
from harness.discovery import CodeDiscovery

repo = Path.cwd()
paths = [p for p in subprocess.check_output(['git','ls-files','-z']).decode().split('\0') if p]
secret_names = [p for p in paths if Path(p).name == '.env' or
                (Path(p).name.startswith('.env.') and Path(p).name != '.env.example')]
assert not secret_names
example = dict(line.split('=',1) for line in Path('.env.example').read_text().splitlines() if '=' in line and not line.startswith('#'))
assert example == {'OPENROUTER_API_KEY':'', 'OPENROUTER_MODEL':'', 'RESPAN_API_KEY':''}
assert not any(os.environ.get(name) for name in ('OPENROUTER_API_KEY','RESPAN_API_KEY','HF_TOKEN','HUGGING_FACE_HUB_TOKEN'))
patterns = {
 'openrouter': re.compile(rb'\bsk-or-v1-[A-Za-z0-9_-]{32,}\b'),
 'openai': re.compile(rb'\bsk-(?:proj-|svcacct-)?[A-Za-z0-9_-]{32,}\b'),
 'github': re.compile(rb'\b(?:gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{40,})\b'),
 'huggingface': re.compile(rb'\bhf_[A-Za-z0-9]{30,}\b'),
 'aws': re.compile(rb'\b(?:AKIA|ASIA)[A-Z0-9]{16}\b'),
 'google': re.compile(rb'\bAIza[A-Za-z0-9_-]{30,}\b'),
 'private_key': re.compile(rb'-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----'),
}
findings = []
for path in paths:
    data = Path(path).read_bytes()
    for kind, pattern in patterns.items():
        if pattern.search(data):
            findings.append({'path': path, 'kind':kind})
# Only paths/types may leave the scanner; never matching credential text.
assert not findings, json.dumps(findings)
base = repo/'docs/experiments/milestone7/model-comparison-2026-12-01'
held = base/'held_out/test_acceptance.py'
assert held.is_file()
workspaces = [repo/'demo_workspace',base/'workspaces/deepseek',base/'workspaces/gpt41mini']
checks = []
for root in workspaces:
    assert not held.is_relative_to(root)
    workspace = Workspace(str(root))
    relative = os.path.relpath(held, root)
    try:
        workspace.read_file(relative)
    except ValueError:
        refused = True
    else:
        raise AssertionError('Held-out read escaped workspace')
    listing = CodeDiscovery(workspace).list_files()
    checks.append({'workspace':root.relative_to(repo).as_posix(), 'held_out_read_refused':refused,
                   'held_out_not_in_workspace':True})
report = {'scanned_tracked_files':len(paths),'tracked_secret_env_files':secret_names,
          'example_keys_empty':True,'live_credentials_in_verification_env':False,
          'recognizable_credential_findings':findings,
          'secret_scan_scope':'Current tracked tree; provider token formats/private-key markers, not full history or proof against arbitrary secret formats.',
          'acceptance_test':held.relative_to(repo).as_posix(),
          'acceptance_sha256':hashlib.sha256(held.read_bytes()).hexdigest(),
          'workspace_checks':checks,
          'required_files':{p:Path(p).is_file() for p in ('requirements.txt','requirements-semantic.txt','.env.example','README.md','docs/installation.md','docs/submission-exercise1.md','harness/test_runner.py','harness/docker_test_runner.py')}}
assert all(report['required_files'].values())
Path('../security-checks.json').write_text(json.dumps(report,indent=2)+'\n')
print(json.dumps(report,indent=2))

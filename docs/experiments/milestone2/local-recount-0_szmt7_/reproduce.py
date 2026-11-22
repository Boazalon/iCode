import ast, hashlib, json, os, subprocess, tempfile, uuid
from pathlib import Path

root = Path.cwd()
previous = root / 'docs/experiments/milestone2'
protected = {str(p.relative_to(root)): hashlib.sha256(p.read_bytes()).hexdigest()
             for folder in (previous, root/'harness', root/'experiments', root/'tests', root/'demo_workspace')
             for p in folder.rglob('*') if p.is_file() and '__pycache__' not in p.parts}
out = Path(tempfile.mkdtemp(prefix='local-recount-', dir=previous))
parent = previous/'run-gj7a7sap'
baseline = (parent/'baseline.txt').read_bytes()
patch = (parent/'diff/model-response.redacted.txt').read_bytes()
assert baseline == (parent/'diff/factorial.py').read_bytes()
assert b'[REDACTED]' not in patch
(out/'original-response.diff').write_bytes(patch)
(out/'baseline.txt').write_bytes(baseline)
report = {'original_experiment': str(parent.relative_to(root)), 'api_calls': 0,
          'patch_sha256': hashlib.sha256(patch).hexdigest(), 'git': {}, 'controls': {}, 'docker': []}
env = {'PATH': os.environ.get('PATH', os.defpath), 'GIT_CONFIG_NOSYSTEM':'1',
       'GIT_CONFIG_GLOBAL':os.devnull, 'LC_ALL':'C'}
def git(directory, content, recount=False, check=True):
    args = ['git','apply','-p1'] + (['--recount'] if recount else []) + (['--check'] if check else [])
    result = subprocess.run(args, input=content, capture_output=True, cwd=directory,
                            env={**env, 'GIT_CEILING_DIRECTORIES':str(directory.parent)}, timeout=5)
    return {'command':args, 'exit_code':result.returncode,
            'stdout':result.stdout.decode(), 'stderr':result.stderr.decode()}
def docker(*args, timeout=10, check=True):
    return subprocess.run(['docker',*args], capture_output=True, text=True, timeout=timeout, check=check)
image = 'docker.io/library/python@sha256:9aaa474097d094040649f2162a627c0049b408f52138d980916788d80f04802f'
with tempfile.TemporaryDirectory(prefix='icode-recount-') as tmp:
    work = Path(tmp)
    target = work/'factorial.py'
    target.write_bytes(baseline)
    report['git']['strict_check'] = git(work, patch)
    assert target.read_bytes() == baseline
    report['git']['recount_check'] = git(work, patch, recount=True)
    assert target.read_bytes() == baseline
    wrong_context = patch.replace(b'     if verbose:\n', b'     if nonexistent_flag:\n')
    assert wrong_context != patch
    (out/'control-wrong-context.diff').write_bytes(wrong_context)
    report['controls']['wrong_context'] = git(work, wrong_context, recount=True)
    unwanted = patch.replace(b'+        sys.exit(f', b'+        print(f')
    assert unwanted != patch
    (out/'control-unwanted-change.diff').write_bytes(unwanted)
    report['controls']['unwanted_change_check'] = git(work, unwanted, recount=True)
    if report['controls']['unwanted_change_check']['exit_code'] == 0:
        report['controls']['unwanted_change_apply'] = git(work, unwanted, recount=True, check=False)
        ast.parse(target.read_bytes())
        report['controls']['unwanted_change_valid_python'] = True
        report['controls']['unwanted_change_explanation'] = 'Synthetic control changes sys.exit to print; valid Python but negative input no longer exits at this guard. Not model output and not an approved change.'
        target.write_bytes(baseline)
    if report['git']['recount_check']['exit_code'] == 0:
        report['git']['recount_apply'] = git(work, patch, recount=True, check=False)
        assert report['git']['recount_apply']['exit_code'] == 0
        candidate = target.read_bytes()
        expected = baseline.replace(b'sys.exit("Argument must be non-negative")',
                                    b'sys.exit(f"Argument must be non-negative (received {n})")')
        assert candidate == expected and candidate != baseline
        ast.parse(candidate)
        report['only_expected_change'] = True
        report['syntax_valid'] = True
        report['candidate_sha256'] = hashlib.sha256(candidate).hexdigest()
        (out/'candidate.txt').write_bytes(candidate)
        os.chmod(work, 0o755)
        os.chmod(target, 0o644)
        report['docker_image'] = image
        report['docker_isolation'] = {'network':'none','user':'65534:65534','read_only':True,
              'cap_drop':'ALL','no_new_privileges':True,'memory':'128m','memory_swap':'128m',
              'cpus':'0.5','pids_limit':16,'core_limit':0,'nofile_limit':'64:64',
              'execution_timeout_seconds':5,'environment':'env -i PATH=/usr/local/bin:/usr/bin:/bin HOME=/tmp',
              'source_mount':'single file, read-only','python_flags':['-I','-B']}
        docker('image','inspect',image)
        for args in [('-3',),('5',),('5','--verbose'),('0',)]:
            name = 'icode-recount-' + uuid.uuid4().hex
            result = {'arguments':list(args)}
            try:
                docker('create','--name',name,'--network','none','--user','65534:65534',
                       '--read-only','--cap-drop','ALL','--security-opt','no-new-privileges=true',
                       '--memory','128m','--memory-swap','128m','--cpus','0.5','--pids-limit','16',
                       '--ulimit','core=0','--ulimit','nofile=64:64',
                       '--mount',f'type=bind,source={target},target=/demo/factorial.py,readonly',
                       '--entrypoint','/usr/bin/env',image,'-i','PATH=/usr/local/bin:/usr/bin:/bin',
                       'HOME=/tmp','python','-I','-B','/demo/factorial.py',*args)
                proc = docker('start','--attach',name,timeout=5,check=False)
                state = json.loads(docker('inspect','--format','{{json .State}}',name).stdout)
                expected_out = {('5',):'120\n',('0',):'1\n',('5','--verbose'):'1 * 2 = 2\n2 * 3 = 6\n6 * 4 = 24\n24 * 5 = 120\n120\n'}
                good = (state['ExitCode']==1 and not proc.stdout and '-3' in proc.stderr and 'non-negative' in proc.stderr) if args==('-3',) else (state['ExitCode']==0 and proc.stdout==expected_out[args] and not proc.stderr)
                result.update(stdout=proc.stdout,stderr=proc.stderr,exit_code=state['ExitCode'],
                              passed=good and not state['Running'] and not state['OOMKilled'])
            except Exception as error:
                result.update(passed=False,error=type(error).__name__)
            finally:
                cleanup = docker('rm','--force',name,check=False)
                result['container_removed'] = cleanup.returncode == 0
                report['docker'].append(result)
        assert target.read_bytes() == candidate
report['temporary_workspace_removed'] = not Path(tmp).exists()
changed = [name for name,digest in protected.items() if not (root/name).is_file() or hashlib.sha256((root/name).read_bytes()).hexdigest()!=digest]
report['integrity'] = {'protected_file_hashes':protected,'changed_files':changed}
assert not changed
(out/'results.json').write_text(json.dumps(report,indent=2)+'\n')
(out/'reproduce.py').write_bytes(Path(__file__).read_bytes())
print(json.dumps({'directory':str(out.relative_to(root)),**{k:v for k,v in report.items() if k!='integrity'}},indent=2))

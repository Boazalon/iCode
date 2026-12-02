from contextlib import redirect_stderr, redirect_stdout
import io
import json
import subprocess
import sys
from unittest.mock import patch, Mock
from pathlib import Path

rows = []
for flags in (
    ['--help'],
    ['--model', 'example/local-check'],
    ['--model', 'example/local-check', '--mode', 'diff', '--diagnostics'],
    ['--model', 'example/local-check', '--mode', 'tools', '--workspace', 'demo_workspace',
     '--max-model-calls', '3', '--max-cost-usd', '0.0001'],
):
    command = [sys.executable, '-B', '-m', 'harness.cli', *flags]
    result = subprocess.run(command, input='\n', capture_output=True, text=True, timeout=30)
    assert result.returncode == 0, result.stderr
    assert 'iCode' in result.stdout
    if flags != ['--help']:
        assert 'example/local-check' in result.stdout
        assert 'No request entered.' in result.stdout
    else:
        for flag in ('--model', '--mode', '--workspace', '--max-model-calls', '--max-cost-usd', '--diagnostics'):
            assert flag in result.stdout
    rows.append({'flags': flags, 'exit_code': result.returncode, 'stdout': result.stdout})

for flags in (
    ['--mode', 'tools', '--diagnostics'],
    ['--mode', 'diff', '--max-cost-usd', '0.01'],
    ['--mode', 'tools', '--max-model-calls', '0'],
    ['--mode', 'tools', '--max-cost-usd', 'NaN'],
):
    result = subprocess.run([sys.executable, '-B', '-m', 'harness.cli', *flags],
                            input='\n', capture_output=True, text=True, timeout=30)
    assert result.returncode == 2
    rows.append({'flags': flags, 'exit_code': result.returncode, 'stderr': result.stderr})

# Exercise actual CLI -> loop -> client payload with only the HTTP boundary mocked.
with patch('dotenv.load_dotenv'), patch('requests.sessions.Session.send', side_effect=AssertionError('HTTP blocked')):
    from harness.cli import main
    for model in ('example/model-a', 'example/model-b'):
        response = Mock()
        response.ok = True
        response.status_code = 200
        response.json.return_value = {'choices': [{'finish_reason': 'stop',
                                     'message': {'role': 'assistant', 'content': 'Offline fixture.'}}]}
        output = io.StringIO()
        args = ['icode', '--mode', 'tools', '--model', model,
                '--workspace', 'demo_workspace', '--max-model-calls', '1']
        with patch.dict('os.environ', {'OPENROUTER_API_KEY': 'offline-fixture-not-a-real-key'}, clear=True), \
             patch.object(sys, 'argv', args), patch('builtins.input', return_value='Offline startup check'), \
             patch('requests.post', return_value=response) as post, redirect_stdout(output), redirect_stderr(output):
            main()
        post.assert_called_once()
        assert post.call_args.kwargs['json']['model'] == model
        assert 'Stop reason: model_finished' in output.getvalue()
        rows.append({'mocked_model': model, 'mock_http_calls': post.call_count, 'stdout': output.getvalue()})
Path('../cli-smoke.json').write_text(json.dumps(rows, indent=2)+'\n')
print(json.dumps(rows, indent=2))

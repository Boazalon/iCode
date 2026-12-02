from harness.docker_test_runner import run_demo_tests
from harness.workspace import Workspace
result = run_demo_tests(Workspace('demo_workspace'))
print(result.status, result.counts, result.reason)
assert result.status == 'passed' and result.counts == {'passed': 44}
assert result.cleanup_ok

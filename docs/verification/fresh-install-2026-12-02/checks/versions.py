import importlib.metadata as metadata
import json
import platform
from pathlib import Path
import re
import sys

def normalize(name):
    return re.sub(r'[-_.]+', '-', name).lower()

constraints = {}
for line in Path('docs/experiments/milestone6/local-embedding-smoke-2026-11-30/installed-packages.txt').read_text().splitlines():
    name, version = line.split('==')
    constraints[normalize(name)] = version
installed = {normalize(dist.metadata['Name']): dist.version for dist in metadata.distributions()}
mismatches = {name: {'installed': version, 'expected': constraints.get(name)}
              for name, version in installed.items() if constraints.get(name) != version}
result = {'python': sys.version, 'executable': sys.executable,
          'base_prefix': sys.base_prefix, 'venv_prefix': sys.prefix,
          'platform': platform.platform(), 'architecture': platform.machine(),
          'installed_count': len(installed), 'installed': dict(sorted(installed.items())),
          'constraint_mismatches': mismatches,
          'snapshot_packages_not_required_or_installed': sorted(set(constraints) - set(installed))}
Path('../versions.json').write_text(json.dumps(result, indent=2)+'\n')
print(json.dumps(result, indent=2))
assert sys.prefix != sys.base_prefix
assert not mismatches

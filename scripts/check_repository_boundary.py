#!/usr/bin/env python3
"""Check the reviewed source boundary without inspecting private local files.

Normally checks the Git index. --filesystem is for a clean exported tree with
no .git directory. No network access or model clients are used.
"""
from __future__ import annotations
import argparse
import ast
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]


def check(filesystem=False):
    policy = json.loads((ROOT / 'repository-files.json').read_text())
    expected = set(policy['files'])
    errors = []
    if filesystem:
        actual = {str(p.relative_to(ROOT)) for p in ROOT.rglob('*') if p.is_file()
                  and not any(x in p.parts for x in ('__pycache__', '.pytest_cache', '.git'))}
        def read(name): return (ROOT / name).read_bytes()
    else:
        result = subprocess.check_output(['git', 'ls-files', '-z'], cwd=ROOT)
        actual = set(result.decode().rstrip('\0').split('\0'))
        def read(name): return subprocess.check_output(['git', 'show', ':' + name], cwd=ROOT)
    errors += ['Unexpected tracked/distributed file: ' + p for p in sorted(actual - expected)]
    errors += ['Missing source file: ' + p for p in sorted(expected - actual)]
    checked = 0
    for name in sorted(expected & actual):
        data = read(name)
        checked += len(data)
        if name.endswith(('.py', '.json', '.md', '.toml', '.txt', '.js', '.html', '.css')):
            # High confidence token shapes only; emit filenames, never credential text.
            if re.search(rb'(?:sk-[A-Za-z0-9_-]{32,}|gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{40,}|-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----)', data):
                errors.append('Possible credential in: ' + name)
        if name.endswith('.py'):
            tree = ast.parse(data, filename=name)
            for node in ast.walk(tree):
                modules = []
                if isinstance(node, ast.Import): modules = [a.name for a in node.names]
                elif isinstance(node, ast.ImportFrom):
                    if node.module in ('pipeline', 'prompts'):
                        modules = [node.module + '.' + a.name for a in node.names if a.name != '*']
                    elif node.module: modules = [node.module]
                for module in modules:
                    if not module.startswith(('pipeline.', 'prompts.')): continue
                    target = module.replace('.', '/')
                    if target + '.py' not in expected and target + '/__init__.py' not in expected:
                        errors.append(f'Undistributed import in {name}: {module}')
    catalog = read('schemas/v2/field_catalog.json') if 'schemas/v2/field_catalog.json' in actual else b''
    if hashlib.sha256(catalog).hexdigest() != 'd5e407671785bc368b4930a49521f45bf5ad0706e05aa4c2fc036162475c535b':
        errors.append('Accepted field catalog content changed')
    if errors:
        print('\n'.join(sorted(set(errors))))
        return 1
    print(f'Boundary verified: {len(expected)} files, {checked:,} bytes; production imports and catalog intact.')
    return 0


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--filesystem', action='store_true', help='Check a clean exported tree without Git')
    args = parser.parse_args()
    sys.exit(check(args.filesystem))

#!/usr/bin/env python3
import ast
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
FORBIDDEN_DIRECTORIES = ('vendor/', 'out/', 'staging/', 'app/generated/', 'app/assets/')
FORBIDDEN_EXTENSIONS = {
    '.xex', '.xexp', '.iso', '.xci', '.nsp', '.nca', '.nacp', '.nro', '.elf',
    '.bin', '.dat', '.fat', '.keys', '.key', '.pem', '.p12', '.pfx',
    '.o', '.obj', '.a', '.so', '.dylib', '.dll', '.log',
}
PRIVATE_PATH = re.compile(rb'/Users/[A-Za-z0-9_.-]+/')


def main():
    result = subprocess.run(['git', 'ls-files', '-z'], cwd=ROOT, check=True, capture_output=True)
    names = [name.decode() for name in result.stdout.split(b'\0') if name]
    errors = []
    for name in names:
        path = ROOT / name
        if (name.startswith(FORBIDDEN_DIRECTORIES) or name == 'app/assets' or
                path.suffix.lower() in FORBIDDEN_EXTENSIONS or path.name == '.DS_Store' or
                re.search(r'_recomp\.\d+\.cpp$', path.name)):
            errors.append(name + ': local artifact must not be tracked')
            continue
        if not path.is_file():
            errors.append(name + ': tracked file is missing or not a regular file')
            continue
        data = path.read_bytes()
        if PRIVATE_PATH.search(data):
            errors.append(name + ': workstation-specific absolute path')
        if path.suffix == '.py':
            try:
                ast.parse(data, filename=name)
            except SyntaxError as error:
                errors.append(name + ': ' + str(error))
        elif path.suffix == '.sh':
            check = subprocess.run(['bash', '-n', str(path)], capture_output=True, text=True)
            if check.returncode:
                errors.append(name + ': ' + check.stderr.strip())
    if errors:
        print('\n'.join(errors), file=sys.stderr)
        raise SystemExit(1)
    print(f'Checked {len(names)} tracked source files; no local artifacts or syntax errors found')


if __name__ == '__main__':
    main()

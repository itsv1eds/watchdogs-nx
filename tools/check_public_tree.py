#!/usr/bin/env python3
import ast
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
FORBIDDEN_DIRECTORIES = (
    'vendor/',
    'out/',
    'app/out/',
    'sdk/out/',
    'pgo/',
    'pgo-inplace/',
    'staging/',
    'app/generated/',
    'app/assets/',
)
FORBIDDEN_EXTENSIONS = {
    '.xex', '.xexp', '.iso', '.xci', '.nsp', '.nca', '.nacp', '.nro', '.elf',
    '.bin', '.dat', '.fat', '.keys', '.key', '.pem', '.p12', '.pfx',
    '.o', '.obj', '.a', '.so', '.dylib', '.dll', '.log',
}
PRIVATE_PATH = re.compile(rb'/Users/[A-Za-z0-9_.-]+/')
LOCAL_HOME_BYTES = str(Path.home()).encode()
LOCAL_USER_PATH = re.compile(rb'/Users/' + re.escape(Path.home().name.encode()) + rb'/')
THIRDPARTY_PREFIXES = ('sdk/thirdparty/', 'app/thirdparty/')
PY2_SKIP_PREFIXES = ('sdk/thirdparty/FFmpeg/tools/',)


def main():
    check_all = '--all' in sys.argv[1:]
    cmd = ['git', 'ls-files', '-z']
    if check_all:
        cmd = ['git', 'ls-files', '--cached', '--others', '--exclude-standard', '-z']
    result = subprocess.run(cmd, cwd=ROOT, check=True, capture_output=True)
    names = sorted({name.decode() for name in result.stdout.split(b'\0') if name})
    errors = []
    for name in names:
        path = ROOT / name
        if check_all and not path.exists():
            continue
        if (name.startswith(FORBIDDEN_DIRECTORIES) or name == 'app/assets' or
                path.suffix.lower() in FORBIDDEN_EXTENSIONS or path.name == '.DS_Store' or
                re.search(r'_recomp\.\d+\.cpp$', path.name)):
            errors.append(name + ': local artifact must not be tracked')
            continue
        if not path.is_file():
            errors.append(name + ': tracked file is missing or not a regular file')
            continue
        data = path.read_bytes()
        is_ci_runner = (Path.home().name == 'runner')
        if (not name.startswith(THIRDPARTY_PREFIXES) or not is_ci_runner) and (
                LOCAL_USER_PATH.search(data) or
                (not name.startswith(THIRDPARTY_PREFIXES) and LOCAL_HOME_BYTES and LOCAL_HOME_BYTES in data)):
            errors.append(name + ': workstation-specific home path')
        elif not name.startswith(THIRDPARTY_PREFIXES) and PRIVATE_PATH.search(data):
            errors.append(name + ': workstation-specific absolute path')
        if path.suffix == '.py' and not name.startswith(PY2_SKIP_PREFIXES):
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
    mode = 'tracked + untracked' if check_all else 'tracked'
    print(f'Checked {len(names)} {mode} source files; no local artifacts or syntax errors found')


if __name__ == '__main__':
    main()

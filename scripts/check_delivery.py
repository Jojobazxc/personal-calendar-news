"""Read-only delivery inventory and conservative secret/link checks (stdlib only).

Reports locations and rule names, never the matching secret values. A clean scan
is evidence against these patterns, not a comprehensive penetration test.
"""
import fnmatch
import argparse
import json
import os
import re
import subprocess
from pathlib import Path
from urllib.parse import unquote

ROOT = Path(__file__).resolve().parents[1]


def delivery_files():
    patterns = [s.strip() for s in (ROOT / '.gitignore').read_text(encoding='utf-8').splitlines()
                if s.strip() and not s.startswith('#')]
    def ignored(relative, directory=False):
        value = relative.as_posix() + ('/' if directory else '')
        result = False
        for pattern in patterns:
            negate = pattern.startswith('!')
            pattern = pattern.lstrip('!')
            if pattern.startswith('/'):
                match = fnmatch.fnmatchcase(value, pattern[1:])
            elif '/' in pattern.rstrip('/'):
                match = fnmatch.fnmatchcase(value, pattern)
            else:
                match = fnmatch.fnmatchcase(relative.name + ('/' if directory else ''), pattern)
            if match:
                result = not negate
        return result
    files = []
    for parent, directories, names in os.walk(ROOT):
        directories[:] = [d for d in directories if d != '.git' and not ignored((Path(parent) / d).relative_to(ROOT), True)]
        for name in names:
            path = Path(parent) / name
            if not ignored(path.relative_to(ROOT)):
                files.append(path)
    return sorted(files)


def content(path, staged=False):
    if staged:
        return subprocess.check_output(['git', 'show', ':' + path.relative_to(ROOT).as_posix()], cwd=ROOT)
    return path.read_bytes()


def inspect(files, staged=False):
    findings = []
    rules = {
        'private_key': r'-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----',
        'api_credential': r'\b(?:sk-[A-Za-z0-9_-]{20,}|gh[pousr]_[A-Za-z0-9_]{30,})\b',
        'url_credentials': r'https?://[^\s/@:]+:[^\s/@]+@',
        'private_absolute_path': r'(?i)(?:[A-Z]:[/\\]+Users[/\\]+[^/\\\s]+|/(?:home|Users)/[^/\s]+)',
        'live_session_cookie': r'(?i)journal_profile=[0-9a-f]{8}-[0-9a-f-]{27}',
    }
    for path in files:
        if path.suffix in {'.db', '.sqlite', '.sqlite3', '.pem', '.key', '.log'}:
            findings.append({'file': path.relative_to(ROOT).as_posix(), 'rule': 'private_or_temporary_file'})
        if path.suffix in {'.png', '.jpg', '.woff2', '.ico'}:
            continue
        try:
            text = content(path, staged).decode('utf-8')
        except (UnicodeError, OSError):
            findings.append({'file': path.relative_to(ROOT).as_posix(), 'rule': 'unreviewed_binary'})
            continue
        for name, pattern in rules.items():
            for match in re.finditer(pattern, text):
                if (name == 'url_credentials' and path.relative_to(ROOT).as_posix() == 'backend/tests/test_news.py'
                        and match.group() == 'https://' + 'u:p@'):
                    continue  # Explicit invalid-URL fixture on reserved example.org, not a credential.
                findings.append({'file': path.relative_to(ROOT).as_posix(), 'line':text[:match.start()].count('\n')+1,'rule':name})
    return findings


def links(files=None, staged=False):
    broken = []
    files = files if files is not None else delivery_files()
    included = set(files)
    required = [ROOT / 'README.md', ROOT / 'docs/acceptance.md', ROOT / 'docs/acceptance-recommendations.md', ROOT / 'docs/ai-history/README.md']
    for path in required:
        if path not in included:
            broken.append({'file':path.relative_to(ROOT).as_posix(), 'target':'missing document'})
    for path in files:
        if path.suffix != '.md' or re.fullmatch(r'\d+-dialogue\.md', path.name):
            continue  # Historical quoted links are part of the original dialogue.
        for target in re.findall(r'\]\(([^)]+)\)', content(path, staged).decode('utf-8')):
            if re.match(r'^(https?://|#|mailto:)', target):
                continue
            target = unquote(target.split('#')[0].strip('<>'))
            if target and (path.parent / target).resolve() not in included:
                broken.append({'file':path.relative_to(ROOT).as_posix(), 'target':target})
    return broken


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--staged', action='store_true', help='Inspect the exact Git index instead of working files')
    args = parser.parse_args()
    files = ([ROOT / name for name in subprocess.check_output(['git', 'ls-files', '-z'], cwd=ROOT).decode('utf-8').split('\0') if name]
             if args.staged else delivery_files())
    result = dict(files=len(files), bytes=sum(len(content(p, args.staged)) for p in files),
                  staged=args.staged, git_history_present=(ROOT/'.git').exists(),
                  findings=inspect(files, args.staged), broken_links=links(files, args.staged))
    print(json.dumps(result, ensure_ascii=True, indent=2))
    raise SystemExit(bool(result['findings'] or result['broken_links']))

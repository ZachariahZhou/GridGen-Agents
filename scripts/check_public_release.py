"""Check the source-release boundary without reading ignored user workspaces."""
import ast
import re
import subprocess
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
PUBLIC_FOLDERS = ('src', 'scripts', 'tests', 'docs', 'examples', 'third_party', '.github', '.streamlit')


def check():
    # Scan only distributable content. Runtime workspaces and .git are private.
    files = [p for name in PUBLIC_FOLDERS for p in (ROOT / name).rglob('*')
             if p.is_file() and '__pycache__' not in p.parts and not p.is_symlink()
             and p.name != 'secrets.toml']
    files.extend(p for p in ROOT.iterdir() if p.is_file() and p.name in (
        'README.md', 'CHANGELOG.md', 'THIRD_PARTY.md', 'LICENSE', '.env.example',
        '.gitignore', 'pyproject.toml', 'app.py', 'requirements-tested.txt', 'MANIFEST.in',
        'streamlit_app.py', 'requirements.txt', 'packages.txt'))
    errors = []
    forbidden = ('src/feeder_agents/benchmark', 'src/feeder_agents/paper',
                 'src/feeder_agents/response_baselines.py', 'docs/results', 'docs/paper', 'docs/research')
    for name in forbidden:
        if (ROOT / name).exists():
            errors.append(f'Excluded research content: {name}')
    for p in files:
        name = p.relative_to(ROOT).as_posix()
        if p.suffix.lower() in ('.sqlite', '.db', '.dss', '.m', '.png', '.pdf', '.zip') or p.name == 'feeder.json':
            errors.append(f'Runtime or generated artifact: {name}')
        if p.suffix == '.py':
            for node in ast.walk(ast.parse(p.read_text(encoding='utf-8'))):
                module = node.module or '' if isinstance(node, ast.ImportFrom) else ''
                if any(part in module.split('.') for part in ('paper', 'benchmark', 'response_baselines')):
                    errors.append(f'Removed comparison dependency: {name}:{node.lineno}')
        if p.suffix in ('.md', '.py', '.json', '.yaml', '.toml'):
            if re.search(r'[\u3400-\u9fff\uf900-\ufaff]', p.read_text(encoding='utf-8')):
                errors.append(f'Non-English public source text: {name}')
    template = (ROOT / '.env.example').read_text()
    if not re.search(r'^OPENAI_API_KEY=\s*$', template, re.M):
        errors.append('The API-key template must be empty')
    if (ROOT / '.git').exists():
        tracked = subprocess.check_output(['git', '-C', str(ROOT), 'ls-files', '-z']).decode().split('\0')
        for name in tracked:
            if name and (ROOT / name).exists() and (
                    Path(name).name in ('.env', 'secrets.toml') or name.startswith(('workspace/', 'outputs/', 'experiments/', 'deliverables/'))):
                errors.append(f'Private/runtime path in Git: {name}')
    if errors:
        raise SystemExit('\n'.join(errors))
    print(f'Public release boundary passed: {len(files)} source/documentation files checked.')


if __name__ == '__main__':
    check()

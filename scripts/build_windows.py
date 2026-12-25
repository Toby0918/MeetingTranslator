"""Build a self-contained Windows x64 release from a clean build environment."""
import argparse
import hashlib
import importlib.metadata
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

PROJECT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT / 'app'))
from runtime import MODEL_FILES, MARIAN_FILES, resolve_model_root, missing_model_files


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--models', type=Path, default=resolve_model_root())
    parser.add_argument('--personal', action='store_true', help='Use local Marian model and personal data directory')
    parser.add_argument('--output', type=Path, default=PROJECT / 'dist')
    args = parser.parse_args()
    args.output = args.output.resolve()
    args.models = args.models.resolve()
    missing = missing_model_files(args.models)
    if missing:
        raise SystemExit('Missing model files: ' + ', '.join(missing))
    if sys.platform != 'win32':
        raise SystemExit('Build this distribution on Windows x64.')
    command = [sys.executable, '-m', 'PyInstaller', '--noconfirm', '--clean',
               '--onefile', '--windowed', '--icon', str(PROJECT / 'app/MeetingTranslator.ico'), '--name', 'MeetingTranslator',
               '--paths', str(PROJECT / 'app'), '--distpath', str(args.output),
               '--workpath', str(PROJECT / 'build'), '--specpath', str(PROJECT / 'build'),
               '--exclude-module', 'yt_dlp', '--exclude-module', 'jiwer',
               '--exclude-module', 'pytest', '--exclude-module', 'setuptools',
               '--exclude-module', 'pip']
    for package in ('faster_whisper', 'ctranslate2', 'sentencepiece', 'pyaudiowpatch', 'tokenizers'):
        command += ['--collect-all', package]
    assets = MARIAN_FILES if args.personal else MODEL_FILES + (
        'translation/translate-en_zh-1_9/model/shared_vocabulary.json',
        'translation/translate-en_zh-1_9/README.md')
    for item in (*assets, 'whisper-small.en/vocabulary.txt'):
        source = args.models / item
        if not source.is_file():
            raise SystemExit(f'Missing release asset {item}')
        command += ['--add-data', f'{source};models/{Path(item).parent.as_posix()}']
    with tempfile.TemporaryDirectory() as folder:
        bundle = Path(folder)
        collect_notices(bundle)
        if not args.personal:
            (bundle / 'public-edition.txt').write_text('1', encoding='ascii')
        command += ['--add-data', f'{bundle};.', str(PROJECT / 'app' / 'studio.py')]
        subprocess.run(command, cwd=PROJECT, check=True)
    archive = args.output / 'MeetingTranslator.exe'
    with archive.open('rb') as handle:
        digest = hashlib.file_digest(handle, 'sha256').hexdigest()
    (args.output / 'SHA256SUMS.txt').write_text(f'{digest}  {archive.name}\n', encoding='utf-8')
    print(json.dumps({'archive': str(archive), 'bytes': archive.stat().st_size, 'sha256': digest}))


def collect_notices(bundle):
    shutil.copy2(PROJECT / 'THIRD_PARTY_NOTICES.md', bundle)
    shutil.copytree(PROJECT / 'licenses', bundle / 'licenses', dirs_exist_ok=True)
    packages = [line.split('==')[0] for line in
                (PROJECT / 'requirements-lock.txt').read_text().splitlines() if line.strip()]
    for name in packages + ['pyinstaller']:
        distribution = importlib.metadata.distribution(name)
        for item in distribution.files or []:
            if any('license' in part.lower() or part.lower().startswith('copying')
                   for part in item.parts) and item.suffix.lower() not in ('.py', '.pyc'):
                origin = distribution.locate_file(item)
                if origin.is_file():
                    # Preserve directories when a wheel contains several licenses.
                    relative = Path(*[part for part in item.parts if part not in ('..', '.')])
                    target = bundle / 'licenses' / name / relative
                    target.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(origin, target)
    for name in ('tcl8.6', 'tk8.6'):
        terms = Path(sys.base_prefix) / 'tcl' / name / 'license.terms'
        if terms.is_file():
            shutil.copy2(terms, bundle / 'licenses' / f'{name}-license.terms')


if __name__ == '__main__':
    main()

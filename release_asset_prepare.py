"""GitHub Actions only: reconstruct full release from selected fresh build + prior assets."""
from __future__ import annotations
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

import voice_release_gate

ROOT = Path(__file__).resolve().parent
OUT = ROOT / 'release'


def gh(*args: str) -> str:
    return subprocess.check_output(['gh', *args], cwd=ROOT, text=True, encoding='utf-8').strip()


def sha_check(path: Path) -> None:
    checksum = path.with_name(path.name + '.sha256')
    if not path.is_file() or not checksum.is_file():
        raise RuntimeError(f'Asset/Prüfsumme fehlt: {path.name}')
    parts = checksum.read_text(encoding='utf-8').split()
    if len(parts) < 2 or parts[1] != path.name:
        raise RuntimeError(f'Prüfsummen-Dateiname falsch: {checksum.name}')
    if parts[0].lower() != hashlib.sha256(path.read_bytes()).hexdigest():
        raise RuntimeError(f'SHA256 falsch: {path.name}')


def expected_packages() -> list[str]:
    names = []
    for catalog in ('plugin_catalog.json', 'ai_plugin_catalog.json'):
        data = json.loads((ROOT / 'catalog' / catalog).read_text(encoding='utf-8'))
        for item in data['plugins']:
            if item.get('version') == '0.0.0':
                continue
            name = item.get('release_asset') or item.get('package_asset')
            if not name or not name.endswith(('.mhplugin', '.mhaiplugin')):
                raise RuntimeError(f'Ungültiges Paket im Katalog: {item}')
            names.append(name)
    if len(names) != len(set(names)):
        raise RuntimeError('Doppelte Paketnamen im Katalog')
    return names


def build_source_archive() -> Path:
    tag = os.environ['RELEASE_TAG']
    import re
    if not re.fullmatch(r'v[0-9]+\.[0-9]+\.[0-9]+', tag):
        raise RuntimeError('Ungültiger Source-Release-Tag')
    target = OUT / f'MediaHub_Plugins_Source_{tag}.zip'
    tracked = subprocess.check_output(['git', 'ls-tree', '-r', '--name-only', '-z', 'HEAD', '--', 'ai_node_plugins/voice_assistant', 'tools/dev/plugin_nulltest'], cwd=ROOT).decode('utf-8').split('\0')
    excludes = []
    for name in filter(None, tracked):
        if voice_release_gate.is_voice_dev_path(name):
            excludes.append(':(exclude,literal)' + name)
            continue
        try:
            voice_release_gate.deny_private_nulltest(name)
        except RuntimeError:
            excludes.append(':(exclude,literal)' + name)
    subprocess.run(['git', 'archive', '--format=zip', '--output=' + str(target), 'HEAD', '--', '.', *excludes], cwd=ROOT, check=True)
    voice_release_gate.check_source_archive(target)
    from build_plugins import create_sha256
    create_sha256(target)
    sha_check(target)
    return target


def main() -> None:
    plan = json.loads((ROOT / 'RELEASE_PLAN.json').read_text(encoding='utf-8'))
    tag = os.environ['RELEASE_TAG']
    if plan['tag'] != tag:
        raise RuntimeError('Release-Plan passt nicht zum Tag')
    voice_release_gate.check_source(ROOT)
    voice_release_gate.check_catalogs(ROOT)
    expected = expected_packages()
    # The local builder also builds catalog placeholders for development. They
    # must not enter the published asset inventory (or trigger the stale check).
    for catalog in ('plugin_catalog.json', 'ai_plugin_catalog.json'):
        data = json.loads((ROOT / 'catalog' / catalog).read_text(encoding='utf-8'))
        for item in data['plugins']:
            if item.get('version') != '0.0.0':
                continue
            name = item.get('release_asset') or item.get('package_asset')
            if not name or Path(name).name != name or not name.endswith(('_v0.0.0.mhplugin', '_v0.0.0.mhaiplugin')):
                raise RuntimeError(f'Ungültiges Platzhalterpaket: {name}')
            for suffix in ('', '.sha256'):
                (OUT / (name + suffix)).unlink(missing_ok=True)
    if plan['mode'] == 'single':
        selected = plan['package']
        if selected not in expected:
            raise RuntimeError('Gewähltes Plugin ist nicht im Katalog')
        sha_check(OUT / selected)
        repo = os.environ['GITHUB_REPOSITORY']
        releases = json.loads(gh('api', f'repos/{repo}/releases', '--paginate', '--slurp'))
        releases = [entry for page in releases for entry in page]
        # Never copy from drafts, prereleases, or the release currently being created.
        previous = next((rel for rel in releases if rel.get('tag_name') != tag
                         and not rel.get('draft') and not rel.get('prerelease')), None)
        if previous is None:
            raise RuntimeError('Kein früheres vollständiges GitHub-Release vorhanden')
        assets = {asset['name'] for asset in previous['assets']}
        for name in expected:
            if name == selected:
                continue
            if name not in assets or name + '.sha256' not in assets:
                raise RuntimeError(f'Vorheriges Release {previous["tag_name"]} enthält nicht: {name}')
            gh('release', 'download', previous['tag_name'], '--repo', repo,
               '--pattern', name, '--pattern', name + '.sha256', '--dir', str(OUT), '--clobber')
            sha_check(OUT / name)
        print(f'Unveränderte Plugins aus {previous["tag_name"]} übernommen und SHA256-geprüft.')
    elif plan['mode'] != 'all':
        raise RuntimeError('Ungültiger Release-Modus')
    for name in expected:
        sha_check(OUT / name)
        voice_release_gate.check_package(OUT / name)
    extra = [p.name for p in OUT.iterdir() if p.is_file()
             and (p.name.endswith('.mhplugin') or p.name.endswith('.mhaiplugin'))
             and p.name not in expected]
    if extra:
        raise RuntimeError(f'Veraltete Plugin-Pakete: {extra}')
    print(f'[OK] {len(expected)} aktuelle Plugin-Pakete vollständig SHA256-geprüft')


if __name__ == '__main__':
    try:
        main()
    except Exception as exc:
        print(f'FEHLER: {exc}', file=sys.stderr)
        sys.exit(1)

"""Regression tests for the release infrastructure, no network or publication."""
import hashlib
import io
import json
from pathlib import Path
import subprocess
import urllib.error
import zipfile

import pytest
import build_plugins as build
import release_asset_prepare as assets
import release_plugins as release
import voice_release_gate as gate


def nulltest_fixture(tmp_path, monkeypatch):
    source = tmp_path / 'sources'
    source.mkdir()
    output = tmp_path / 'release'
    monkeypatch.setattr(build, 'NULLTEST_SOURCE', source)
    monkeypatch.setattr(build, 'RELEASE_DIR', output)
    for name in ('README.md', 'RELEASE_NOTES.md'):
        (source / name).write_bytes(b'documentation\r\n')
    return source, output


def test_latest_regular_nulltest_and_line_endings(tmp_path, monkeypatch):
    source, output = nulltest_fixture(tmp_path, monkeypatch)
    (source / 'MediaHub_Gemeinsamer_Nulltest_v1.0.29.ps1').write_bytes(b'old')
    script = source / 'MediaHub_Gemeinsamer_Nulltest_v1.10.2.ps1'
    script.write_bytes(b'\xef\xbb\xbf# PowerShell\r\nClear-Host\r\n')
    (source / 'MediaHub_Gemeinsamer_Nulltest_v9.9.9_DEV.ps1').write_bytes(b'private')
    assert build.select_plugin_nulltest_source() == ((1, 10, 2), script)
    artifact = build.build_plugin_nulltest_release_asset()
    old = artifact.read_bytes()
    for p in (script, source / 'README.md', source / 'RELEASE_NOTES.md'):
        p.write_bytes(p.read_bytes().replace(b'\r\n', b'\n'))
    assert build.build_plugin_nulltest_release_asset().read_bytes() == old
    gate.check_nulltest_archive(artifact)
    assets.sha_check(artifact)
    script.write_bytes(b'changed content')
    with pytest.raises(RuntimeError, match='source mismatch'):
        build.verify_nulltest_archive(artifact, (1, 10, 2), script)
    assert build.build_plugin_nulltest_release_asset().read_bytes() != old
    assets.sha_check(artifact)


def test_missing_documentation_fails(tmp_path, monkeypatch):
    source, _ = nulltest_fixture(tmp_path, monkeypatch)
    (source / 'MediaHub_Gemeinsamer_Nulltest_v2.0.0.ps1').write_bytes(b'public')
    (source / 'RELEASE_NOTES.md').unlink()
    with pytest.raises(FileNotFoundError):
        build.build_plugin_nulltest_release_asset()


def test_invalid_nulltest_zip_fails(tmp_path, monkeypatch):
    source, _ = nulltest_fixture(tmp_path, monkeypatch)
    script = source / 'MediaHub_Gemeinsamer_Nulltest_v3.0.0.ps1'
    script.write_bytes(b'public')
    artifact = build.build_plugin_nulltest_release_asset()
    with zipfile.ZipFile(artifact, 'a') as z:
        z.writestr('extra.dev', b'bad')
    with pytest.raises(RuntimeError):
        gate.check_nulltest_archive(artifact)


def test_prepare_full_release_with_placeholder(tmp_path, monkeypatch):
    out = tmp_path / 'release'; out.mkdir()
    catalog = tmp_path / 'catalog'; catalog.mkdir()
    monkeypatch.setattr(assets, 'ROOT', tmp_path)
    monkeypatch.setattr(assets, 'OUT', out)
    monkeypatch.setenv('RELEASE_TAG', 'v0.5.35')
    (tmp_path / 'RELEASE_PLAN.json').write_text(json.dumps({'tag':'v0.5.35','mode':'all'}))
    good = 'MediaHub_Example_v1.0.0.mhplugin'
    planned = 'MediaHub_Planned_v0.0.0.mhplugin'
    for name in ('plugin_catalog.json','ai_plugin_catalog.json'):
        entries = [{'id':'mediahub.example','version':'1.0.0','release_asset':good}, {'id':'mediahub.planned','version':'0.0.0','release_asset':planned}] if name.startswith('plugin_') else []
        (catalog / name).write_text(json.dumps({'plugins':entries}))
    for name in (good, planned):
        with zipfile.ZipFile(out / name, 'w') as z:
            z.writestr('example/plugin.json', '{"id":"mediahub.example"}')
        build.create_sha256(out / name)
    assets.main()
    assert (out / good).exists()
    assert not (out / planned).exists()
    assert not (out / (planned + '.sha256')).exists()
    # Unexpected non-placeholder assets still fail.
    (out / 'unexpected.mhaiplugin').write_bytes(b'extra')
    with pytest.raises(RuntimeError, match='Veraltete Plugin-Pakete'):
        assets.main()


def test_source_archive_includes_regular_voice(tmp_path, monkeypatch):
    monkeypatch.setattr(assets, 'ROOT', tmp_path)
    out = tmp_path / 'release'; out.mkdir()
    monkeypatch.setattr(assets, 'OUT', out)
    monkeypatch.setenv('RELEASE_TAG', 'v0.5.35')
    def git(*args):
        subprocess.run(['git', *args], cwd=tmp_path, check=True, capture_output=True)
    git('init'); git('config','user.email','test@example.invalid'); git('config','user.name','Test')
    names = ['ai_node_plugins/voice_assistant/plugin.py','ai_node_plugins/voice_assistant/plugin.dev.json','tools/dev/plugin_nulltest/MediaHub_Gemeinsamer_Nulltest_v2.0.0.ps1','tools/dev/plugin_nulltest/MediaHub_Gemeinsamer_Nulltest_v3.0.0_DEV.ps1']
    for name in names:
        p = tmp_path / name; p.parent.mkdir(parents=True, exist_ok=True); p.write_text('fixture')
    git('add','--',*names); git('commit','-m','Fixture')
    artifact = assets.build_source_archive()
    with zipfile.ZipFile(artifact) as z:
        files = set(z.namelist())
    assert names[0] in files and names[2] in files
    assert names[1] not in files and names[3] not in files
    assets.sha_check(artifact)


def test_recovery_preflight_and_atomic_push(monkeypatch):
    commit = 'a' * 40; old = 'b' * 40; new = 'c' * 40; tag = 'v0.5.35'
    ref = 'refs/tags/' + tag
    calls = []
    def fakegit(*args, capture=False):
        if args[:2] == ('remote','get-url'): return 'https://github.com/Master0701/MediaHub_Plugins.git'
        if args[0] == 'ls-remote': return f'{old}\t{ref}\n{commit}\t{ref}^{{}}'
        if args[0] == 'rev-parse': return old
        if args[0] == 'rev-list': return commit
        if args[0] == 'branch': return 'main'
        if args[0] == 'merge-base': return ''
        raise AssertionError(args)
    def fakeurl(req, timeout):
        if '/releases/tags/' in req.full_url:
            raise urllib.error.HTTPError(req.full_url,404,'Not Found',{},None)
        return io.BytesIO(b'{"full_name":"Master0701/MediaHub_Plugins"}')
    monkeypatch.setattr(release, 'git', fakegit)
    monkeypatch.setattr(release.urllib.request, 'urlopen', fakeurl)
    assert release.failed_tag_ref(tag, commit) == old
    with pytest.raises(RuntimeError): release.failed_tag_ref(tag, 'd'*40)
    monkeypatch.setattr(release, 'failed_tag_ref', lambda *_: old)
    monkeypatch.setattr(release, 'git', lambda *args, **kw: new)
    monkeypatch.setattr(release, 'run', lambda *args, **kw: calls.append(args))
    release.publish_failed_tag(tag, commit, old)
    assert calls[-1] == ('git','push','--atomic',f'--force-with-lease={ref}:{old}','origin','HEAD:refs/heads/main',f'{ref}:{ref}')

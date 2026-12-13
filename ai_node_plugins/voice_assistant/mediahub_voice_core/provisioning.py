"""VA-007c.1: read-only local inventory and offline provisioning plan.

No network, package installs, deletion, license approval or activation. The asset
pins are from the accepted VA-006c.3b.2 DEV evidence, not a redistribution audit.
"""
import hashlib
import json
from pathlib import Path
import stat
import subprocess
from . import wake_runtime

ASSETS = [{'kind': 'piper', 'path': 'tts/jarvis-high/model.onnx', 'source': 'https://huggingface.co/ufozone/piper-de_DE-jarvis-high/resolve/61f75d450b256556ae48f0d7b5b2faa43ccfe93e/model.onnx', 'sha256': '48a2a52159cf285addde3a316da1633dcf8e10075468b45543945a3278ad2233', 'bytes': 113800453, 'declared_license': 'CC-BY-NC-SA-4.0', 'hash_origin': 'upstream_sha256'}, {'kind': 'piper', 'path': 'tts/jarvis-high/config.json', 'source': 'https://huggingface.co/ufozone/piper-de_DE-jarvis-high/resolve/61f75d450b256556ae48f0d7b5b2faa43ccfe93e/config.json', 'sha256': '612000f3db0317bc9040a59be25a0e02df85e2fc79b880ae5bbbcc46ab967feb', 'bytes': 7650, 'declared_license': 'CC-BY-NC-SA-4.0', 'hash_origin': 'previous_git_blob_check'}, {'kind': 'piper', 'path': 'tts/jarvis-medium/model.onnx', 'source': 'https://huggingface.co/ufozone/piper-de_DE-jarvis-medium/resolve/73dc3f53340f644e9db765e237bc061930779553/model.onnx', 'sha256': 'e85ba11fefe3e75f378838ae296d094ae19a957cf7301c02ae8397a833903a26', 'bytes': 63122309, 'declared_license': 'CC-BY-NC-SA-4.0', 'hash_origin': 'upstream_sha256'}, {'kind': 'piper', 'path': 'tts/jarvis-medium/config.json', 'source': 'https://huggingface.co/ufozone/piper-de_DE-jarvis-medium/resolve/73dc3f53340f644e9db765e237bc061930779553/config.json', 'sha256': '08aae63047b948527cd378ebbd2bddc108e8c2a094aad5b8545fade7bd81350b', 'bytes': 7652, 'declared_license': 'CC-BY-NC-SA-4.0', 'hash_origin': 'previous_git_blob_check'}, {'kind': 'wake', 'path': 'embedding_model.onnx', 'source': 'https://github.com/dscripka/openWakeWord/releases/download/v0.5.1/embedding_model.onnx', 'sha256': '70d164290c1d095d1d4ee149bc5e00543250a7316b59f31d056cff7bd3075c1f', 'bytes': 1326578, 'declared_license': 'review_required', 'hash_origin': 'previous_DEV_download'}, {'kind': 'wake', 'path': 'melspectrogram.onnx', 'source': 'https://github.com/dscripka/openWakeWord/releases/download/v0.5.1/melspectrogram.onnx', 'sha256': 'ba2b0e0f8b7b875369a2c89cb13360ff53bac436f2895cced9f479fa65eb176f', 'bytes': 1087958, 'declared_license': 'review_required', 'hash_origin': 'previous_DEV_download'}, {'kind': 'wake', 'path': 'hey_jarvis_v0.1.onnx', 'source': 'https://github.com/dscripka/openWakeWord/releases/download/v0.5.1/hey_jarvis_v0.1.onnx', 'sha256': '94a13cfe60075b132f6a472e7e462e8123ee70861bc3fb58434a73712ee0d2cb', 'bytes': 1271370, 'declared_license': 'review_required', 'hash_origin': 'previous_DEV_download'}]
PROFILES = {'piper': ('piper-tts', '1.9.0'), 'wake': ('openwakeword', '0.6.0')}


def _linked(path):
    for part in [*path.parents, path]:
        try:
            info = part.lstat()
        except FileNotFoundError:
            continue
        if stat.S_ISLNK(info.st_mode) or getattr(info, 'st_file_attributes', 0) & 0x400:
            return True
    return False


def _metadata(python):
    # -S avoids executing site .pth files; inspect metadata only, not package code.
    script = """import sys,json,importlib.metadata as m
from pathlib import Path
root=Path(sys.argv[1])
rows=[]
for dist in m.distributions(path=[str(root)]):
    rows.append({'name':dist.metadata.get('Name',''),'version':dist.version,
                 'license':dist.metadata.get('License-Expression') or dist.metadata.get('License',''),
                 'license_classifiers':[x for x in dist.metadata.get_all('Classifier',[]) if x.startswith('License ::')],
                 'license_files':sorted(str(x) for x in (dist.files or []) if '.dist-info/' in str(x) and ('license' in str(x).lower() or 'notice' in str(x).lower()))})
print(json.dumps({'python':list(sys.version_info[:3]),'packages':sorted(rows,key=lambda x:x['name'].lower())}))
"""
    site = python.parent.parent / 'Lib' / 'site-packages'
    result = subprocess.run([str(python), '-I', '-S', '-B', '-c', script, str(site)],
                            capture_output=True, timeout=60, check=True)
    if len(result.stdout)>2*1024*1024:
        raise ValueError('metadata too large')
    return json.loads(result.stdout)


def _asset(path, spec):
    try:
        if not path.is_file():
            return 'missing'
        if path.stat().st_size != spec['bytes']:
            return 'size_mismatch'
        with path.open('rb') as stream:
            digest=hashlib.file_digest(stream,'sha256').hexdigest()
        return 'match' if digest == spec['sha256'] else 'hash_mismatch'
    except OSError:
        return 'unreadable'


def inventory(base, *, metadata_probe=_metadata):
    """Fixed paths only; do not treat DEV links as a production installation."""
    base=Path(base).absolute()
    result={'stage':'VA-007c.1','mode':'inspection_only','profiles':{},'assets':[],
            'release_ready':False,'installation_allowed':False,'license_review':'pending',
            'runtime_archive_destination':'MediaHub_Tools (only after redistribution review)',
            'model_distribution':'official source only, after source/license review and confirmation'}
    for kind,(name,version) in PROFILES.items():
        root=base/'voice_reviewed_runtime'/kind
        managed=root/'private_python'/wake_runtime.MANAGED_PYTHON/'python.exe'
        python=root/'plugin_runtimes'/'voice_assistant'/'venv'/'Scripts'/'python.exe'
        models=root/'plugin_runtimes'/'voice_assistant'/'models'
        layout=wake_runtime.check_layout(root)
        linked=any(_linked(x) for x in (root,managed,python,models))
        row={'root':str(root),'managed_python':str(managed),'venv_python':str(python),
             'layout':layout,'uses_links':linked,'required_package':name+'=='+version,
             'python_source':'existing MediaHub Python Runtime plugin',
             'status':'missing_or_invalid_layout','packages':[]}
        if layout=='runtime_files_present_unverified':
            try:
                info=metadata_probe(python)
                packages=info['packages']; row['packages']=packages; row['python_version']=info['python']
                matches=[x for x in packages if x['name'].lower().replace('_','-')==name]
                if info['python']!=[3,12,10] or len(matches)!=1 or matches[0]['version']!=version:
                    row['status']='version_mismatch'
                else:
                    row['status']='dev_link_candidate' if linked else 'local_candidate'
            except Exception as exc:
                row['status']='metadata_unavailable';row['probe_error']=type(exc).__name__
        row['action']='review_reuse' if row['status'] in ('dev_link_candidate','local_candidate') else 'plan_separate_runtime'
        result['profiles'][kind]=row
        for spec in ASSETS:
            if spec['kind']!=kind:continue
            target=models.joinpath(*spec['path'].split('/'))
            status=_asset(target,spec)
            result['assets'].append({**spec,'target':str(target),'status':status,
                'uses_links':_linked(target),'action':'review_reuse' if status=='match' else 'review_official_source'})
    result['all_model_hashes_match']=all(x['status']=='match' for x in result['assets'])
    result['runtime_candidates']=all(x['status'] in ('dev_link_candidate','local_candidate') for x in result['profiles'].values())
    result['next_requirements']=['review exact transitive wheel versions and original license/NOTICE texts',
        'verify wheel origins and hashes; prepare independent offline wheel sets',
        'use shared managed Python, create venvs at final paths',
        'confirm model source and license before copying or downloading',
        'verify inference before setting voice_assets.json; no automatic enable',
        'integrate approved provisioning and reference-aware cleanup in existing Windows installer']
    return result

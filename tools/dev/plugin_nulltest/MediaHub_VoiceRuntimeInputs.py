"""VA-007k.2: shared nulltest adapter for approved MediaHub-Tools runtime assets.

No local runtime fallback. Models and Python input provisioning remain separate.
No network for plan or preflight; trusted source catalog must be approved first.
"""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import stat
import sys
import zipfile


def approved(spec):
    return (spec['allow_download'] is True and spec['release_ready'] is True
            and spec['rights_review'] == 'APPROVED')


def runtime_plan(downloader, tools, mode):
    if mode not in ('cpu', 'gpu', 'all'):
        raise ValueError('Unknown mode')
    plan = downloader.plan(cuda=mode != 'cpu', wake=True)
    rows = plan['packages']
    expected = {'voice-piper', 'voice-wake'} | ({'voice-piper-cuda-addon'} if mode != 'cpu' else set())
    if len(rows) != len(expected) or {r['id'] for r in rows} != expected:
        raise ValueError('Unexpected runtime plan')
    for spec in rows:
        path = Path(tools) / 'tools' / spec['id'] / 'tool.json'
        downloader._plain(path.absolute())
        if json.loads(path.read_text(encoding='utf-8-sig')) != spec:
            raise ValueError('Tools/Node catalog mismatch: ' + spec['id'])
    return {'mode': mode, 'prerequisites': plan['prerequisites'], 'packages': rows,
            'download_bytes': sum(p['package_bytes'] for p in rows),
            'blocked': [p['id'] for p in rows if not approved(p)],
            'scope': 'voice_runtime_only', 'full_online_nulltest': False,
            'pending': ['portable Python package provisioning', 'model source provisioning', 'production plugin registration']}


def require_ready(plan):
    if plan['blocked']:
        raise ValueError('Voice runtime download blocked before network: ' + ', '.join(plan['blocked']))


def extract_cuda(archive, target, spec, downloader):
    """Extract exact pinned wheels, no extractall, no overwrites or extra members."""
    archive, target = Path(archive).absolute(), Path(target).absolute()
    downloader._plain(target)
    if not downloader._verify(archive, spec):
        raise ValueError('CUDA package hash/size mismatch')
    if not target.is_dir() or any(target.iterdir()):
        raise ValueError('Fresh empty CUDA scratch directory required')
    wheels = {w['filename']: w for w in spec['wheels']}
    if len(wheels) != len(spec['wheels']) or any(Path(n).name != n or '\\' in n or ':' in n or not n.endswith('.whl') for n in wheels):
        raise ValueError('Invalid wheel inventory')
    expected = {'README.txt', 'wheel_manifest.json'} | {'wheels/' + n for n in wheels}
    created = []
    try:
        with zipfile.ZipFile(archive) as z:
            entries = z.infolist()
            if len(entries) != len(expected) or {e.filename for e in entries} != expected:
                raise ValueError('CUDA archive layout mismatch')
            for e in entries:
                if e.is_dir() or stat.S_ISLNK(e.external_attr >> 16) or e.flag_bits & 1:
                    raise ValueError('Unexpected CUDA member type')
            if z.getinfo('wheel_manifest.json').file_size > 65536:
                raise ValueError('CUDA manifest too large')
            manifest = json.loads(z.read('wheel_manifest.json'))
            if manifest.get('schema') != 1 or manifest.get('profile') != 'piper_cuda_addon' or manifest.get('wheels') != spec['wheels']:
                raise ValueError('CUDA manifest mismatch')
            # A reviewed production asset needs a new package hash and a reviewed manifest.
            if manifest.get('release_ready') is not True:
                raise ValueError('CUDA archive is still a private DEV candidate')
            for n,w in wheels.items():
                if z.getinfo('wheels/'+n).file_size != w['bytes']:
                    raise ValueError('Wheel size mismatch: '+n)
            for n,w in wheels.items():
                path = target/n
                with z.open('wheels/'+n) as src, path.open('xb') as dst:
                    created.append(path)
                    h = hashlib.sha256(); size = 0
                    while chunk := src.read(1024*1024):
                        size += len(chunk)
                        if size > w['bytes']: raise ValueError('Wheel exceeds pinned size')
                        h.update(chunk); dst.write(chunk)
                if size != w['bytes'] or h.hexdigest() != w['sha256']:
                    raise ValueError('Wheel SHA256 mismatch: '+n)
        return {n: target/n for n in wheels}
    except BaseException:
        for path in created: path.unlink(missing_ok=True)
        raise


def acquire(downloader, tools, mode, cache, scratch=None, *, confirmed=False):
    plan = runtime_plan(downloader, tools, mode)
    require_ready(plan)  # all selected packages before any transfer or cache write
    if confirmed is not True:
        raise ValueError('Explicit download confirmation required')
    if mode != 'cpu' and scratch is None:
        raise ValueError('CUDA scratch required')
    cache = Path(cache).absolute()
    downloader._plain(cache)
    if not cache.parent.is_dir():
        raise ValueError('Test root missing')
    # Conservative, fresh-run bound including extracted CUDA wheels.
    space = plan['download_bytes'] + sum(w['bytes'] for p in plan['packages'] if p['id']=='voice-piper-cuda-addon' for w in p['wheels'])
    if shutil.disk_usage(cache.parent).free < space:
        raise ValueError('Insufficient download/scratch disk space')
    packages = {}
    for spec in plan['packages']:
        p = Path(downloader.download(spec['id'], cache, confirmed=True)).absolute()
        if p != cache/spec['package_name'] or not downloader._verify(p, spec):
            raise ValueError('Downloader returned unexpected asset: '+spec['id'])
        packages[spec['id']] = p
    archives = {'piper': packages['voice-piper'], 'wake': packages['voice-wake']}
    wheels = None
    if mode != 'cpu':
        spec = next(p for p in plan['packages'] if p['id']=='voice-piper-cuda-addon')
        wheels = extract_cuda(packages[spec['id']], scratch, spec, downloader)
    return archives, wheels


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--node', required=True, type=Path)
    ap.add_argument('--tools', required=True, type=Path)
    ap.add_argument('--mode', required=True, choices=('cpu','gpu','all'))
    ap.add_argument('--require-ready', action='store_true')
    args = ap.parse_args()
    sys.path.insert(0,str(args.node.resolve(strict=True)))
    from windows_compute_node.runtime_support import voice_tool_download as downloader
    plan = runtime_plan(downloader,args.tools,args.mode)
    print(json.dumps({**plan, 'packages': [{k:p[k] for k in ('id','package_name','package_bytes','package_sha256','planned_download_url','rights_review','release_ready','allow_download')} for p in plan['packages']]},indent=2))
    if args.require_ready: require_ready(plan)


if __name__ == '__main__': main()

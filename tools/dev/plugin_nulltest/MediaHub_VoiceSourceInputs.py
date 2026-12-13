"""Pinned Python and model acquisition for private Voice nulltests.
No network until all runtime and model policies pass. No local DEV fallback.
"""
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import stat
import tempfile
import urllib.request
from urllib.parse import urlsplit
import zipfile

PYTHON_NAME = 'MediaHub-Python-3.12.10-x64.zip'
PYTHON_SHA = 'e1f891ef60245148ab41593d7600a5430b6549a450d67329702bd700926902f8'
PYTHON_URL = 'https://github.com/Master0701/MediaHub_Tools/releases/download/mediahub-tools/' + PYTHON_NAME
PYTHON_LIMIT = 256 * 1024**2
MODEL_PACKAGES = {'jarvis-high', 'jarvis-medium', 'wake-feature-models', 'hey-jarvis'}


def plan(downloader, models, tools):
    tools = Path(tools).absolute()
    py = tools/'tools/python-runtime/tool.json'
    catalog = tools/'tools/voice_models_catalog.json'
    for p in (py,catalog): downloader._plain(p)
    meta = json.loads(py.read_text(encoding='utf-8-sig'))
    for key,value in {'id':'python-runtime','package_name':PYTHON_NAME,'package_sha256':PYTHON_SHA,'python_version':'3.12.10','platform':'windows','architecture':'x64'}.items():
        if meta.get(key)!=value: raise ValueError('Python tool pin mismatch: '+key)
    doc = json.loads(catalog.read_text(encoding='utf-8-sig'))
    if doc.get('schema')!='VA007e2-policy-draft-v1': raise ValueError('Unknown model catalog')
    packs = doc['packages']
    if len(packs)!=4 or {p['id'] for p in packs}!=MODEL_PACKAGES: raise ValueError('Model package inventory mismatch')
    expected={models._key(a):a for a in models.ASSETS}; rows={}; blocked=[]
    if doc.get('deployable') is not True or doc.get('release_ready') is not True: blocked.append('model-catalog')
    for pack in packs:
        if pack.get('rights_review')!='APPROVED' or pack.get('allow_public_direct_download') is not True: blocked.append(pack['id'])
        for item in pack['files']:
            key=models._key(item)
            if key in rows or key not in expected or any(item.get(k)!=v for k,v in expected[key].items()): raise ValueError('Model pin mismatch: '+key)
            rows[key]=item
    if set(rows)!=set(expected): raise ValueError('Incomplete model inventory')
    return {'python':{'url':PYTHON_URL,'sha256':PYTHON_SHA,'max_bytes':PYTHON_LIMIT,'name':PYTHON_NAME},'models':rows,'model_bytes':sum(r['bytes'] for r in rows.values()),'blocked':blocked}


def require_ready(plan):
    if plan['blocked']: raise ValueError('Voice model download blocked before network: '+', '.join(plan['blocked']))


def allowed_model_url(url):
    p=urlsplit(url)
    if p.scheme!='https' or p.username or p.password or p.port not in (None,443): return False
    h=p.hostname or ''
    return h in {'huggingface.co','github.com','release-assets.githubusercontent.com','objects.githubusercontent.com','cas-bridge.xethub.hf.co','cdn-lfs.huggingface.co','cdn-lfs-us-1.hf.co','cdn-lfs-eu-1.hf.co','cdn-lfs.hf.co'}


class ModelRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,req,fp,code,msg,headers,newurl):
        if not allowed_model_url(newurl): raise ValueError('Unexpected model redirect')
        return super().redirect_request(req,fp,code,msg,headers,newurl)


def open_model(url):
    if not allowed_model_url(url): raise ValueError('Unexpected model URL')
    return urllib.request.build_opener(ModelRedirect()).open(urllib.request.Request(url,headers={'User-Agent':'MediaHub-Voice-Tools'}),timeout=60)


def transfer(downloader, target, url, sha, limit, opener, exact=None):
    target=Path(target).absolute(); downloader._plain(target)
    if not re.fullmatch('[0-9a-f]{64}',sha): raise ValueError('Invalid source hash')
    def matches(path):
        size=path.stat().st_size
        if not path.is_file() or size>limit or (exact is not None and size!=exact): return False
        with path.open('rb') as f: return hashlib.file_digest(f,'sha256').hexdigest()==sha
    if target.exists():
        if matches(target): return target
        raise ValueError('Existing source differs; not overwritten')
    target.parent.mkdir(parents=True,exist_ok=True)
    fd,name=tempfile.mkstemp(prefix='.voice-source-',suffix='.part',dir=target.parent)
    part=Path(name)
    try:
        with os.fdopen(fd,'wb') as out, opener(url) as src:
            count=0; h=hashlib.sha256()
            while chunk:=src.read(1024*1024):
                count+=len(chunk)
                if count>limit: raise ValueError('Source exceeds bound')
                h.update(chunk);out.write(chunk)
            if (exact is not None and count!=exact) or h.hexdigest()!=sha: raise ValueError('Source integrity mismatch')
        os.link(part,target)
        return target
    finally: part.unlink(missing_ok=True)


def acquire(downloader, models, tools, root, *, confirmed=False, python_archive=None):
    p=plan(downloader,models,tools);require_ready(p)
    if confirmed is not True: raise ValueError('Explicit download confirmation required')
    root=Path(root).absolute();downloader._plain(root)
    if not root.is_dir(): raise ValueError('Fresh test input root missing')
    if python_archive is None:
        py=transfer(downloader,root/PYTHON_NAME,PYTHON_URL,PYTHON_SHA,PYTHON_LIMIT,downloader._open)
    else:
        py=Path(python_archive).absolute(); downloader._plain(py)
        if py.name!=PYTHON_NAME or not py.is_file() or py.stat().st_size>PYTHON_LIMIT:
            raise ValueError('Invalid bootstrap Python archive')
        with py.open('rb') as f:
            if hashlib.file_digest(f,'sha256').hexdigest()!=PYTHON_SHA:
                raise ValueError('Bootstrap Python archive SHA256 mismatch')
    files={}
    for key,item in p['models'].items():
        files[key]=transfer(downloader,root/'models'/key,item['source'],item['sha256'],item['bytes'],open_model,exact=item['bytes'])
    return py,files


def extract_python_zip(downloader, archive, target, *, expected_sha=PYTHON_SHA):
    """Extract exact pinned portable ZIP, never execute a member before verification."""
    archive=Path(archive).absolute();target=Path(target).absolute()
    downloader._plain(archive);downloader._plain(target)
    with archive.open('rb') as f:
        if hashlib.file_digest(f,'sha256').hexdigest()!=expected_sha: raise ValueError('Python ZIP SHA256 mismatch')
    if target.exists(): raise ValueError('Fresh Python directory required')
    with zipfile.ZipFile(archive) as z:
        rows=[];seen=set();total=0
        for m in z.infolist():
            parts=m.filename.rstrip('/').split('/')
            if any(not x or x in ('.','..') or any(c in x for c in '\\:<>"|?*') or x[-1] in ' .' or x.split('.')[0].upper() in {'CON','PRN','AUX','NUL',*(f'COM{i}' for i in range(1,10)),*(f'LPT{i}' for i in range(1,10))} for x in parts): raise ValueError('Unsafe Python ZIP path')
            typ=stat.S_IFMT(m.external_attr>>16)
            if typ not in (0,stat.S_IFREG,stat.S_IFDIR) or m.flag_bits&1 or (m.create_system==0 and m.external_attr & 0x400): raise ValueError('Unsafe Python ZIP member')
            key='/'.join(parts).casefold()
            if key in seen: raise ValueError('Duplicate Python ZIP path')
            seen.add(key);total+=m.file_size
            if total>2*1024**3 or len(seen)>100000: raise ValueError('Python ZIP extraction bound exceeded')
            rows.append((m,parts))
        prefixes=[parts[:-1] for m,parts in rows if not m.is_dir() and parts[-1].lower()=='python.exe']
        # Portable tree must have python.exe, Lib/venv and python312.dll in the same root.
        valid=[p for p in prefixes if all('/'.join(p+x).casefold() in seen for x in (['Lib','venv','__init__.py'],['python312.dll']))]
        if len(valid)!=1: raise ValueError('Unknown portable Python ZIP layout')
        prefix=valid[0];target.mkdir(parents=True,exist_ok=False)
        try:
            for m,parts in rows:
                if parts[:len(prefix)]!=prefix: continue
                suffix=parts[len(prefix):]
                if not suffix: continue
                p=target.joinpath(*suffix);downloader._plain(p)
                if m.is_dir(): p.mkdir(parents=True,exist_ok=True)
                else:
                    p.parent.mkdir(parents=True,exist_ok=True)
                    with z.open(m) as src,p.open('xb') as dst: shutil.copyfileobj(src,dst)
                    if p.stat().st_size!=m.file_size: raise ValueError('Truncated Python ZIP member')
        except BaseException:
            shutil.rmtree(target);raise
    return target/'python.exe'


def main():
    import argparse,sys
    import MediaHub_VoiceRuntimeInputs as runtime
    ap=argparse.ArgumentParser()
    ap.add_argument('--node',required=True,type=Path);ap.add_argument('--tools',required=True,type=Path)
    ap.add_argument('--mode',required=True,choices=('cpu','gpu','all'));ap.add_argument('--require-ready',action='store_true')
    a=ap.parse_args();sys.path.insert(0,str(a.node.resolve(strict=True)))
    from windows_compute_node.runtime_support import voice_tool_download as downloader,voice_models as models
    r=runtime.runtime_plan(downloader,a.tools,a.mode);s=plan(downloader,models,a.tools)
    print(json.dumps({'runtime':r,'sources':s,'blocked':r['blocked']+s['blocked'],'full_online_nulltest':False,'scope':'voice_input_acquisition_only'},indent=2))
    if a.require_ready: runtime.require_ready(r);require_ready(s)


if __name__=='__main__':main()

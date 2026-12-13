"""Local-only Windows plugin installer operations; Linux/Pi behaviour unchanged."""
from __future__ import annotations
import importlib.util
import os
from pathlib import Path
import subprocess
import urllib.request


def _assets():
    p=Path(__file__).with_name('mediahub_local_assets.py')
    spec=importlib.util.spec_from_file_location('mediahub_local_asset_provider',p)
    if spec is None or spec.loader is None: raise RuntimeError('Lokaler Asset-Provider fehlt')
    m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m.LocalAssets.from_env()

def _release_assets():
    p=Path(__file__).with_name('speech_release_assets.py')
    spec=importlib.util.spec_from_file_location('mediahub_speech_release_assets',p)
    if spec is None or spec.loader is None: raise RuntimeError('Speech-Release-Asset-Provider fehlt')
    m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m

def retrieve(url, filename, *args, **kwargs):
    if os.name!='nt': return urllib.request.urlretrieve(url,filename,*args,**kwargs)
    if args or kwargs: raise RuntimeError('Nicht unterstuetzter lokaler Abruf')
    return _assets().retrieve(url,filename)

def open_url(url,*args,**kwargs):
    if os.name!='nt': return urllib.request.urlopen(url,*args,**kwargs)
    if args or set(kwargs)-{'timeout'}: raise RuntimeError('Nicht unterstuetzter lokaler Abruf')
    return _assets().open(url)

def local_command(command):
    if os.name!='nt' or not isinstance(command,(list,tuple)): return command
    values=[str(x) for x in command]
    try: i=values.index('pip')
    except ValueError: return command
    if i<1 or values[i-1]!='-m' or i+1>=len(values) or values[i+1]!='install': return command
    body=[];skip=False
    for token in values[i+2:]:
        if skip: skip=False;continue
        if token in ('--index-url','--extra-index-url','-i','--find-links','-f','--trusted-host'): skip=True;continue
        if token.startswith(('--index-url=','--extra-index-url=','--find-links=','--trusted-host=')):continue
        if '://' in token or 'git+' in token: raise RuntimeError('Direkte Paketquelle gesperrt: '+token)
        body.append(token)
    if skip: raise RuntimeError('Unvollstaendige pip-Quellenoption')
    if os.environ.get('MEDIAHUB_OFFLINE_ASSET_MANIFEST'):
        profile=os.environ.get('MEDIAHUB_OFFLINE_PROFILE','cpu')
        options=_assets().pip_arguments(profile)
    else:
        profile='gpu' if any(t.lower().startswith('nvidia-') for t in body) else 'cpu'
        options=_release_assets().pip_arguments(profile)
    return values[:i+2]+options+body

def run(command,*args,**kwargs):
    if os.name=='nt' and isinstance(command,(list,tuple)) and len(command)>1 and Path(str(command[1])).name.casefold()=='get-pip.py':
        return subprocess.run([str(command[0]),'-m','ensurepip','--upgrade'],*args,**kwargs)
    resolved=local_command(command)
    if os.name=='nt' and not os.environ.get('MEDIAHUB_OFFLINE_ASSET_MANIFEST') and isinstance(resolved,(list,tuple)) and '--no-index' in resolved:
        kwargs['env']={k:v for k,v in (kwargs.get('env') or os.environ).items() if not k.upper().startswith('PIP_')}
        kwargs['env']['PIP_CONFIG_FILE']=os.devnull
    return subprocess.run(resolved,*args,**kwargs)

def whisper_model(model_name, *args, **kwargs):
    """Resolve a named Whisper model to a checked, locally extracted model."""
    from faster_whisper import WhisperModel
    if os.name!='nt': return WhisperModel(model_name,*args,**kwargs)
    import re, shutil
    supplied=Path(str(model_name))
    if supplied.is_absolute():
        # Preserve the already-provisioned Voice path; no HF lookup or network fallback.
        if not (supplied.is_dir() and (supplied/'model.bin').is_file() and (supplied/'config.json').is_file()):
            raise RuntimeError('Lokaler Whisper-Modellpfad unvollstaendig: '+str(supplied))
        kwargs['local_files_only']=True
        return WhisperModel(str(supplied),*args,**kwargs)
    if not re.fullmatch(r'[A-Za-z0-9._-]+',str(model_name)) or str(model_name) in ('.','..'):
        raise RuntimeError('Whisper-Modellname nicht im lokalen Katalog verwendbar')
    runtime=os.environ.get('MEDIAHUB_COMPUTE_RUNTIME')
    if not runtime: raise RuntimeError('Isolierter Runtime-Pfad fehlt')
    assets=_assets() if os.environ.get('MEDIAHUB_OFFLINE_ASSET_MANIFEST') else _release_assets().ModelAssets();key='faster-whisper:'+str(model_name)
    if key not in assets.models: raise RuntimeError('Lokales Whisper-Modell fehlt: '+str(model_name))
    row=assets.models[key]
    root=Path(runtime)/'plugin_runtimes'/'speech_to_text'/'models';root.mkdir(parents=True,exist_ok=True)
    target=root/str(model_name);stage=root/(str(model_name)+'.local-staging');marker=target/'.mediahub-local-sha256'
    expected=row['sha256'].lower()
    if target.exists():
        if not marker.is_file() or marker.read_text(encoding='ascii').strip()!=expected or not (target/'model.bin').is_file():
            raise RuntimeError('Vorhandenes Whisper-Modell ist nicht als lokales Paket nachgewiesen: '+str(target))
    else:
        assets.extract_model(key,stage)
        try:
            if not (stage/'model.bin').is_file() or not (stage/'config.json').is_file(): raise RuntimeError('Whisper-Modellarchiv unvollstaendig')
            (stage/'.mediahub-local-sha256').write_text(expected,encoding='ascii');stage.rename(target)
        except BaseException:
            shutil.rmtree(stage,ignore_errors=True);raise
    kwargs['local_files_only']=True
    return WhisperModel(str(target),*args,**kwargs)

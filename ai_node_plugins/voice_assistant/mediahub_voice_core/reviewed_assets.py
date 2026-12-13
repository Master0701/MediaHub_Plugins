"""Local provisioning metadata; no downloads or implicit license approval."""
import json
from pathlib import Path
from . import wake_runtime, piper_runtime


def _unique(pairs):
    obj = {}
    for key, value in pairs:
        if key in obj:
            raise ValueError('duplicate_voice_asset_key')
        obj[key] = value
    return obj


def _entry(entry):
    if not isinstance(entry, dict) or set(entry) != {'hashes', 'license_accepted'}:
        raise ValueError('invalid_reviewed_voice_asset')
    if entry['license_accepted'] is not True:
        raise ValueError('voice_asset_license_not_accepted')
    return entry['hashes']


MANAGED_ACTIVE = 'voice_managed_active.json'
MANAGED_SCOPE = 'private_noncommercial_dev_only'
RELEASE_MANAGED_SCOPE = 'release_managed_noncommercial'
MANAGED_OWNER = 'mediahub.voice_assistant'


def _read_local(path, maximum):
    path = wake_runtime._plain_managed(path)
    with path.open('rb') as stream:
        data = stream.read(maximum+1)
    if len(data)>maximum:
        raise ValueError('managed_voice_metadata_too_large')
    return json.loads(data, object_pairs_hook=_unique)


def _managed(base):
    """A selected but invalid managed installation fails closed, never falls back."""
    import os
    marker = base / MANAGED_ACTIVE
    if not os.path.lexists(marker):
        return False
    doc = _read_local(marker,1024)
    if doc not in ({'schema':1,'scope':MANAGED_SCOPE,'owner':MANAGED_OWNER}, {'schema':1,'scope':RELEASE_MANAGED_SCOPE,'owner':MANAGED_OWNER}) or type(doc['schema']) is not int:
        raise ValueError('invalid_managed_voice_marker')
    binding = _read_local(base/'voice_managed_binding.json',16*1024*1024)
    if (not isinstance(binding,dict) or binding.get('schema')!=1 or
            binding.get('scope')!=doc['scope'] or not isinstance(binding.get('owners'),list) or
            MANAGED_OWNER not in binding['owners']):
        raise ValueError('managed_voice_consumer_not_registered')
    return True


def _managed_assets(base):
    # Use the exact source pins shipped in the inspected DEV package, never hashes
    # from arbitrary UI input or a mutable path manifest.
    from .provisioning import ASSETS
    expected={row['kind']+'/'+row['path']:row for row in ASSETS}
    receipt=_read_local(base/'voice_managed_models'/'model_receipt.json',32768)
    if (not isinstance(receipt,dict) or receipt.get('schema')!=1 or
            receipt.get('scope')!=_read_local(base/MANAGED_ACTIVE,1024).get('scope') or receipt.get('redistribution_approved') is not False or
            not isinstance(receipt.get('assets'),dict) or not receipt['assets'] or
            not set(receipt['assets']).issubset(expected)):
        raise ValueError('invalid_managed_model_receipt')
    keys=set(receipt['assets'])
    groups={}
    for key,row in expected.items():
        group='wake' if row['kind']=='wake' else row['path'].split('/')[1]
        groups.setdefault(group,set()).add(key)
    if any(keys & members and not members <= keys for members in groups.values()):
        raise ValueError('incomplete_managed_model_group')
    voices={};wake={}
    for key,row in expected.items():
        if key not in keys:
            continue
        record=receipt['assets'][key]
        if (not isinstance(record,dict) or record.get('sha256')!=row['sha256'] or record.get('bytes')!=row['bytes']):
            raise ValueError('managed_model_receipt_mismatch')
        wake_runtime._plain_managed(base/'voice_managed_models'/key)
        if row['kind']=='piper':
            _,voice_id,name=row['path'].split('/')
            voices.setdefault(voice_id,{'hashes':{},'license_accepted':True})['hashes'][name]=row['sha256']
        else:
            wake[row['path']]=row['sha256']
    return {'version':1,'voices':voices,'wake':{'hashes':wake,'license_accepted':True}}


def provider_base(base, kind):
    """Fixed local DEV layout for independently provisioned environments.

    Never accept paths from the UI or from voice_assets.json. The layout is
    created only by an explicit local provisioning operation with Node stopped.
    Legacy single-runtime layouts remain supported.
    """
    if kind not in ('piper', 'wake'):
        raise ValueError('unknown_voice_runtime_kind')
    base = Path(base).resolve()
    if _managed(base):
        return wake_runtime._plain_managed(base / 'voice_managed_runtime' / kind)
    root = base / 'voice_reviewed_runtime'
    if root.exists():
        return root / kind
    return base


def _cuda_options(base, manager):
    """Select a detected UUID, never a UI-supplied device or an assumed GPU.

    This is a conservative admission budget, not a measured VRAM requirement.
    The shared manager performs actual admission for every synthesis.
    """
    import os
    import re
    if manager is None or not _managed(base):
        return None
    from windows_compute_node.hardware.resource_manager import ResourceManager
    from windows_compute_node.hardware.gpu_telemetry import nvidia_free_memory
    from windows_compute_node.runtime_support.voice_runtime import verify_cuda
    from .piper_node_cuda import cuda_layout, cuda_python
    if not isinstance(manager, ResourceManager):
        return None
    piper = provider_base(base, 'piper')
    managed, python = cuda_python(piper)
    if not os.path.lexists(piper/'cuda_runtime_receipt.json') and not os.path.lexists(python):
        return None
    if not cuda_layout(piper):
        raise ValueError('voice_piper_cuda_layout_invalid')
    # Validate the installed private receipt and isolated runtime before use.
    verify_cuda(piper, managed)
    devices = nvidia_free_memory()
    if not isinstance(devices, dict):
        return None
    mask = os.environ.get('CUDA_VISIBLE_DEVICES')
    candidates = [(uid, free) for uid, free in devices.items()
                  if isinstance(uid, str) and re.fullmatch(r'GPU-[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}', uid)
                  and type(free) is int and free >= 0 and (not mask or mask == uid)]
    if not candidates:
        return None
    uid, _ = sorted(candidates, key=lambda row: (-row[1], row[0]))[0]
    # Deliberately keep the warm reservation equally conservative for now.
    return {'device_id': uid, 'budget_mib': 2048, 'warm_mib': 2048}


def resolve(base, profile, mode, *, resource_manager=None):
    """Only fixed paths and supported models. Manifest is written by local provisioning."""
    profile.activation_settings(mode)
    if not profile.tts_enabled and mode == 'manual':
        return {}
    base = Path(base).resolve()
    if _managed(base):
        doc = _managed_assets(base)
    else:
        path = base / 'voice_assets.json'
        try:
            with path.open('rb') as stream:
                data = stream.read(32769)
        except OSError as exc:
            raise RuntimeError('Gepruefte Sprachdateien fehlen: voice_assets.json') from exc
        if len(data) > 32768:
            raise ValueError('voice_asset_manifest_too_large')
        doc = json.loads(data, object_pairs_hook=_unique)
        if not isinstance(doc, dict) or set(doc) != {'version','voices','wake'} or type(doc['version']) is not int or doc['version'] != 1 or not isinstance(doc['voices'],dict):
            raise ValueError('invalid_voice_asset_manifest')
    options = {}
    if profile.tts_enabled:
        piper_base = provider_base(base, 'piper')
        spec = piper_runtime.stock_voice(piper_base, profile.tts.voice_id,
            _entry(doc['voices'].get(profile.tts.voice_id)), license_accepted=True)
        spec.verify()
        options['voice_spec'] = spec
    if mode == 'wake':
        if profile.wake_word.strip().casefold() != 'hey jarvis':
            raise ValueError('wake_model_mismatch')
        wake_base = provider_base(base, 'wake')
        spec = wake_runtime.stock_model(wake_runtime.runtime_paths(wake_base)[2],
            _entry(doc['wake']), license_accepted=True)
        spec.verify()
        options.update(wake_model=spec, wake_runtime_base=wake_base)
    if profile.tts_enabled and profile.piper_backend != 'cpu':
        cuda = _cuda_options(base, resource_manager)
        if cuda is not None:
            options['piper_cuda'] = cuda
        elif not profile.piper_cpu_fallback:
            raise ValueError('Piper CUDA: gepruefte GPU-Zuordnung fehlt')
    return options

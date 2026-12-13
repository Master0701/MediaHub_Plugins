"""Versioned local preferences, deliberately separate from device activation.

Only the trusted local host chooses the configuration path. Loading or saving
never starts a microphone, installs assets, configures a provider or starts jobs.
"""
from dataclasses import asdict, dataclass, field, fields
import json
import os
from pathlib import Path
import tempfile

from .capture import CaptureSettings
from .piper_tts import TtsSettings
from .settings import VoiceSettings
from .node_dialog import SPEECH_MODELS

VERSION = 1
MAX_PROFILE_BYTES = 16384


def _choice(value, choices, name):
    if not isinstance(value, str) or value not in choices:
        raise ValueError(name)


def _text(value, name, limit):
    if not isinstance(value, str) or not value.strip() or len(value) > limit or any(ord(c)<32 for c in value):
        raise ValueError(name)


@dataclass(frozen=True)
class VoiceProfile:
    enabled: bool = False
    manual_allowed: bool = True
    wake_allowed: bool = True
    tts_enabled: bool = True
    wake_word: str = 'Hey Jarvis'
    wake_threshold: float = 0.5
    microphone_name: str | None = None  # None is explicit Windows default
    speech_model: str = 'medium'
    speech_backend: str = 'cuda'
    chat_backend: str = 'cuda'
    chat_context: int = 4096
    speech_idle_seconds: int = 300
    chat_idle_seconds: int = 300
    piper_backend: str = 'cpu'
    piper_cpu_fallback: bool = True
    tts: TtsSettings = field(default_factory=lambda: TtsSettings(voice_id='jarvis-high', speed=.9, volume=.9, noise_factor=.5, rhythm_factor=.5))
    capture: CaptureSettings = field(default_factory=CaptureSettings)

    def __post_init__(self):
        for name in ('enabled','manual_allowed','wake_allowed','tts_enabled','piper_cpu_fallback'):
            if type(getattr(self,name)) is not bool:
                raise ValueError(name)
        _text(self.wake_word,'wake_word',64)
        VoiceSettings(wake_word=self.wake_word,wake_threshold=self.wake_threshold)
        if self.microphone_name is not None:
            _text(self.microphone_name,'microphone_name',256)
        _choice(self.speech_model,SPEECH_MODELS,'speech_model')
        for name in ('speech_backend','chat_backend','piper_backend'):
            _choice(getattr(self,name),('auto','cpu','cuda'),name)
        if type(self.chat_context) is not int or self.chat_context not in (4096,8192,16384):
            raise ValueError('chat_context')
        for name in ('speech_idle_seconds','chat_idle_seconds'):
            v=getattr(self,name)
            if type(v) is not int or not 10<=v<=3600:
                raise ValueError(name)
        if not isinstance(self.tts,TtsSettings) or not isinstance(self.capture,CaptureSettings):
            raise ValueError('invalid_nested_profile')
        if self.enabled and not (self.manual_allowed or self.wake_allowed):
            raise ValueError('no_activation_mode')

    def activation_settings(self, mode):
        """Build settings only; caller must have explicit local user activation."""
        if not self.enabled or mode not in ('manual','wake'):
            raise ValueError('activation_not_allowed')
        if not (self.manual_allowed if mode=='manual' else self.wake_allowed):
            raise ValueError('activation_not_allowed')
        return VoiceSettings(manual=mode=='manual',wake_word_enabled=mode=='wake',tts_enabled=self.tts_enabled,
                             wake_word=self.wake_word,wake_threshold=self.wake_threshold)

    def resolve_microphone(self, devices):
        """Do not silently substitute another named microphone after reordering."""
        if self.microphone_name is None:
            return -1
        matches=[d['id'] for d in devices if d.get('name')==self.microphone_name and type(d.get('id')) is int and d['id']>=0]
        if len(matches)!=1:
            raise ValueError('microphone_missing_or_ambiguous')
        return matches[0]

    def dialog_preferences(self):
        """Only already-supported configure_dialog arguments, not an activation."""
        return dict(speech_model=self.speech_model,speech_idle_seconds=self.speech_idle_seconds,
                    chat_idle_seconds=self.chat_idle_seconds)

    def provider_preferences(self):
        """Requested, not verified or applied. Host must validate installed providers."""
        return dict(speech_backend=self.speech_backend,chat_backend=self.chat_backend,chat_context=self.chat_context,
                    piper_backend=self.piper_backend,piper_cpu_fallback=self.piper_cpu_fallback)


def _unique(pairs):
    result={}
    for key,value in pairs:
        if key in result: raise ValueError('duplicate_profile_key')
        result[key]=value
    return result


def _invalid_constant(_):
    raise ValueError('nonfinite_profile_number')


def encode_profile(profile):
    if not isinstance(profile,VoiceProfile): raise TypeError('VoiceProfile required')
    data=json.dumps({'version':VERSION,'profile':asdict(profile)},ensure_ascii=False,allow_nan=False,indent=2).encode('utf-8')+b'\n'
    if len(data)>MAX_PROFILE_BYTES: raise ValueError('profile_too_large')
    return data


def decode_profile(data):
    if not isinstance(data,bytes) or len(data)>MAX_PROFILE_BYTES:
        raise ValueError('invalid_profile_size')
    obj=json.loads(data.decode('utf-8-sig'),object_pairs_hook=_unique,parse_constant=_invalid_constant)
    if not isinstance(obj,dict) or set(obj)!={'version','profile'} or type(obj['version']) is not int or obj['version']!=VERSION:
        raise ValueError('unsupported_profile_version')
    p=obj['profile']
    if not isinstance(p,dict) or set(p)!={f.name for f in fields(VoiceProfile)}:
        raise ValueError('invalid_profile_fields')
    for name,cls in (('tts',TtsSettings),('capture',CaptureSettings)):
        v=p[name]
        if not isinstance(v,dict) or set(v)!={f.name for f in fields(cls)}:
            raise ValueError('invalid_'+name+'_fields')
        p[name]=cls(**v)
    return VoiceProfile(**p)


def load_profile(path):
    path=Path(path)
    if path.is_symlink(): raise ValueError('profile_symlink')
    try:
        with path.open('rb') as f: data=f.read(MAX_PROFILE_BYTES+1)
    except FileNotFoundError:
        return VoiceProfile()
    return decode_profile(data)


def save_profile(path,profile):
    """Atomic replacement in a host-selected existing directory; no backups."""
    path=Path(path)
    data=encode_profile(profile)
    if path.is_symlink(): raise ValueError('profile_symlink')
    temp=None
    try:
        with tempfile.NamedTemporaryFile(mode='wb',dir=path.parent,prefix='.voice-profile-',suffix='.tmp',delete=False) as f:
            temp=Path(f.name); f.write(data); f.flush(); os.fsync(f.fileno())
        os.replace(temp,path)
    finally:
        if temp is not None:
            temp.unlink(missing_ok=True)

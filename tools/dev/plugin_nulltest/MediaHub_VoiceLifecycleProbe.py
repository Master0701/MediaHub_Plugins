"""Private runtime-only check of the newly wired actual PiperLifecycle."""
import sys,json,hashlib,os
from pathlib import Path
from dataclasses import replace
from mediahub_voice_core import reviewed_assets as assets
from mediahub_voice_core.piper_lifecycle import PiperLifecycle
from mediahub_voice_core.voice_profile import VoiceProfile
from windows_compute_node.hardware.gpu_telemetry import nvidia_free_memory
from windows_compute_node.hardware.resource_manager import ResourceManager

def main(root,mode):
    root=Path(root).resolve()
    assert mode in ('cpu','cuda') and root.name=='runtime' and assets._managed(root)
    manager=ResourceManager(nvidia_free_memory)
    piper=PiperLifecycle(assets.provider_base(root,'piper'),manager)
    profile=VoiceProfile(enabled=True,piper_backend=mode,piper_cpu_fallback=False)
    rows=[]
    try:
        for voice in ('jarvis-high','jarvis-medium'):
            profile=replace(profile,tts=replace(profile.tts,voice_id=voice))
            options=assets.resolve(root,profile,'manual',resource_manager=manager)
            piper.configure(options['voice_spec'],backend=mode,cpu_fallback=False,tts_settings=profile.tts,**options.get('piper_cuda',{}))
            pcm=piper.synthesize('MediaHub Sprachassistent. Automatische Funktionspruefung.')
            assert piper.last_backend==mode and pcm.seconds>0.1 and any(pcm.pcm)
            rows.append({'voice':voice,'backend':piper.last_backend,'seconds':pcm.seconds,'wav_sha256':hashlib.sha256(pcm.wav_bytes()).hexdigest()})
    finally:piper.close()
    assert not manager.reservations()
    print(json.dumps({'status':'PASS','mode':mode,'voices':rows,'microphone':False,'playback':False,'cleanup_confirmed':True}))
if __name__=='__main__':main(*sys.argv[1:])

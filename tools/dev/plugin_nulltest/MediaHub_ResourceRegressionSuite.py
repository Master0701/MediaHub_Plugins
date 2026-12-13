"""Single DEV regression entrypoint, no builds, installations, downloads or GPU."""
from pathlib import Path
import base64
import re
import subprocess
import sys

if len(sys.argv) != 3:
    raise SystemExit('Usage: MediaHub_ResourceRegressionSuite.py NODE_REPO PLUGIN_REPO')
node, plugins = (Path(arg).resolve() for arg in sys.argv[1:])
nulltest = plugins / 'tools/dev/plugin_nulltest'
speech = plugins / 'ai_node_plugins/speech_to_text'
ki = plugins / 'ai_node_plugins/interaktions_ki'
steps = []
for pattern, count in [('resource_manager',8),('gpu_telemetry',5),('dispatcher_resources',5),('model_eviction',7),('resource_context',2),('node_lifecycle',16)]:
    steps.append((pattern, node, ['-m','unittest','discover','-s','tests','-p',f'test_windows_{pattern}.py','-v'],count))
steps += [
    ('CUDA device selection', speech, ['-c',base64.b64decode('aW1wb3J0IHVuaXR0ZXN0CmZyb20gdW5pdHRlc3QubW9jayBpbXBvcnQgcGF0Y2gKZnJvbSB0eXBlcyBpbXBvcnQgU2ltcGxlTmFtZXNwYWNlCmZyb20gcGF0aGxpYiBpbXBvcnQgUGF0aAppbXBvcnQgcnVudGltZV9icmlkZ2UgYXMgYgoKVSA9ICJHUFUtNjBhZDUyNmQtOWE3NS0yOTQ1LTM4ZTEtNjBjMzE0YTkyNzg2IgpWID0gIkdQVS02MGFkNTI2ZC05YTc1LTI5NDUtMzhlMS02MGMzMTRhOTI3ODciCgpjbGFzcyBEZXZpY2VUZXN0cyh1bml0dGVzdC5UZXN0Q2FzZSk6CiAgICBkZWYgcmVzb2x2ZShzZWxmLCBhY2NlbGVyYXRvciwgcm93cyk6CiAgICAgICAgd2l0aCBwYXRjaC5vYmplY3QoYi5zaHV0aWwsICJ3aGljaCIsIHJldHVybl92YWx1ZT0ibnZpZGlhLXNtaSIpLCBwYXRjaC5vYmplY3QoYi5zdWJwcm9jZXNzLCAicnVuIiwgcmV0dXJuX3ZhbHVlPVNpbXBsZU5hbWVzcGFjZShzdGRvdXQ9cm93cykpOgogICAgICAgICAgICByZXR1cm4gYi5yZXNvbHZlX2N1ZGFfdXVpZChhY2NlbGVyYXRvcikKICAgIGRlZiB0ZXN0X25hbWUoc2VsZik6CiAgICAgICAgc2VsZi5hc3NlcnRFcXVhbChzZWxmLnJlc29sdmUoeyJuYW1lIjoiUlRYIiwgImluZGV4Ijo3fSwgVSsiLCBSVFgiKSwgVSkKICAgIGRlZiB0ZXN0X2FtYmlndW91cyhzZWxmKToKICAgICAgICB3aXRoIHNlbGYuYXNzZXJ0UmFpc2VzKGIuU3BlZWNoUnVudGltZUJyaWRnZUVycm9yKToKICAgICAgICAgICAgc2VsZi5yZXNvbHZlKHsibmFtZSI6IlJUWCJ9LCBVKyIsIFJUWFxuIitWKyIsIFJUWCIpCiAgICBkZWYgdGVzdF9leHBsaWNpdChzZWxmKToKICAgICAgICBzZWxmLmFzc2VydEVxdWFsKHNlbGYucmVzb2x2ZSh7InV1aWQiOlZ9LCBVKyIsIFJUWFxuIitWKyIsIFJUWCIpLCBWKQogICAgZGVmIHRlc3RfbWlzc2luZyhzZWxmKToKICAgICAgICB3aXRoIHNlbGYuYXNzZXJ0UmFpc2VzKGIuU3BlZWNoUnVudGltZUJyaWRnZUVycm9yKToKICAgICAgICAgICAgc2VsZi5yZXNvbHZlKHsibmFtZSI6Ik90aGVyIn0sIFUrIiwgUlRYIikKICAgIGRlZiBlbnYoc2VsZiwgZXhlY3V0aW9uKToKICAgICAgICByZXR1cm4gYi5fc3VicHJvY2Vzc19lbnZpcm9ubWVudChydW50aW1lX3B5dGhvbj1QYXRoKCJweXRob24uZXhlIiksIGV4ZWN1dGlvbj1leGVjdXRpb24pCiAgICBkZWYgdGVzdF9tYXNrKHNlbGYpOgogICAgICAgIHdpdGggcGF0Y2guZGljdChiLm9zLmVudmlyb24sIHt9LCBjbGVhcj1UcnVlKToKICAgICAgICAgICAgc2VsZi5hc3NlcnRFcXVhbChzZWxmLmVudih7ImJhY2tlbmQiOiJjdWRhIiwiY3VkYV9ncHVfdXVpZCI6VX0pWyJDVURBX1ZJU0lCTEVfREVWSUNFUyJdLCBVKQogICAgICAgICAgICBzZWxmLmFzc2VydE5vdEluKCJDVURBX1ZJU0lCTEVfREVWSUNFUyIsIHNlbGYuZW52KHsiYmFja2VuZCI6ImNwdSJ9KSkKICAgICAgICAgICAgc2VsZi5hc3NlcnROb3RJbigiQ1VEQV9WSVNJQkxFX0RFVklDRVMiLCBzZWxmLmVudih7ImJhY2tlbmQiOiJjdWRhIn0pKQogICAgZGVmIHRlc3RfaW5oZXJpdGVkKHNlbGYpOgogICAgICAgIHdpdGggcGF0Y2guZGljdChiLm9zLmVudmlyb24sIHsiQ1VEQV9WSVNJQkxFX0RFVklDRVMiOlZ9LCBjbGVhcj1UcnVlKToKICAgICAgICAgICAgd2l0aCBzZWxmLmFzc2VydFJhaXNlcyhiLlNwZWVjaFJ1bnRpbWVCcmlkZ2VFcnJvcik6CiAgICAgICAgICAgICAgICBzZWxmLmVudih7ImJhY2tlbmQiOiJjdWRhIiwiY3VkYV9ncHVfdXVpZCI6VX0pCgppZiBfX25hbWVfXyA9PSAiX19tYWluX18iOiB1bml0dGVzdC5tYWluKCkK').decode('utf-8')],6),
    ('Speech baseline',speech,[str(nulltest/'MediaHub_SpeechRegression.py'),str(speech)],3),
    ('Speech cache evidence',speech,[str(nulltest/'MediaHub_SpeechCacheEvidence.py'),str(speech)],9),
    ('Speech resources',speech,[str(nulltest/'MediaHub_SpeechGPUResourceRegression.py'),str(node),str(speech)],20),
    ('Speech Node integration',speech,[str(nulltest/'MediaHub_SpeechNodeIntegration.py'),str(node),str(speech)],9),
    ('llama GPU coordination',ki,[str(nulltest/'MediaHub_LlamaGPUResourceRegression.py'),str(node),str(ki)],18),
]
for pattern,count in [('test_native_tools.py',77),('test_server_control.py',5),('test_plugin.py',7)]:
    steps.append((pattern,ki,['-m','unittest','discover','-s','tests','-p',pattern,'-v'],count))
voice = plugins / 'ai_node_plugins/voice_assistant'
steps.append(('Voice Assistant DEV core', voice, ['-m','unittest','discover','-s','tests','-p','test_voice_control.py','-v'],16))
steps.append(('Voice Assistant Node binding', voice, [str(voice/'tests/test_node_binding.py'),str(node)],9))
steps.append(('Voice Assistant wake-word adapter', voice, ['-m','unittest','discover','-s','tests','-p','test_wake_word.py','-v'],17))
steps.append(('Voice Assistant isolated wake runtime', voice, ['-m','unittest','discover','-s','tests','-p','test_wake_runtime.py','-v'],18))
steps.append(('Voice Assistant wake practice evidence', voice, ['-m','unittest','discover','-s','tests','-p','test_wake_practice.py','-v'],10))
steps.append(('Voice Assistant Piper adapter and runtime', voice, ['-m','unittest','discover','-s','tests','-p','test_piper_tts.py','-v'],21))
steps.append(('Voice Assistant Piper practice evidence', voice, ['-m','unittest','discover','-s','tests','-p','test_piper_practice.py','-v'],8))
steps.append(('Voice Assistant dialog adapter', voice, ['-m','unittest','discover','-s','tests','-p','test_dialog.py','-v'],9))
steps.append(('Voice Assistant provider boundary', voice, ['-m','unittest','discover','-s','tests','-p','test_providers.py','-v'],9))
steps.append(('Voice Assistant shared Node CUDA admission', voice, [str(voice/'tests/test_node_resources.py'),str(node)],13))
steps.append(('Voice Assistant isolated CUDA provider', voice, [str(voice/'tests/test_piper_node_cuda.py'),str(node)],7))
steps.append(('Voice Assistant resident Piper CUDA', voice, [str(voice/'tests/test_piper_resident.py'),str(node)],12))
steps.append(('Voice Assistant Piper lifecycle', voice, [str(voice/'tests/test_piper_lifecycle.py'),str(node)],15))
steps.append(('Voice Assistant submitted dialog', voice, [str(voice/'tests/test_node_dialog.py'),str(node)],22))
steps.append(('Voice Assistant local CUDA context profile', voice, [str(voice/'tests/test_voice_context_profile.py')],3))
steps.append(('Voice Assistant local capture and transcript policy', voice, ['-m','unittest','discover','-s','tests','-p','test_local_capture.py','-v'],28))
steps.append(('Voice Assistant local Node service', voice, [str(voice/'tests/test_local_service.py'),str(node)],24))
steps.append(('Voice Assistant local idle policy', voice, [str(voice/'tests/test_voice_retention.py'),str(node)],8))
steps.append(('Voice Assistant persistent local profile', voice, ['-m','unittest','discover','-s','tests','-p','test_voice_profile.py','-v'],17))
steps.append(('Voice Assistant local GUI profile editor', node, [str(node/'tests/test_voice_settings_window.py'),str(voice)],28))
steps.append(('Voice Assistant local browser settings', node, [str(node/'tests/test_voice_settings_web.py'),str(voice)],12))
steps.append(('Jarvis chat HUD and local playback visual', node, [str(nulltest/'MediaHub_JarvisVisualRegression.py'),str(node),str(plugins)],23))
steps.append(('Voice Assistant local profile application', voice, [str(voice/'tests/test_profile_apply.py'),str(node)],27))
steps.append(('Voice Assistant independent chat profile', ki, [str(nulltest/'MediaHub_VoiceChatProfileRegression.py'),str(node),str(ki)],17))
steps.append(('Voice Assistant reviewed assets and local controls', node, [str(node/'tests/test_voice_activation_controls.py')],23))
steps.append(('Jarvis local chat activation and history', node, [str(nulltest/'MediaHub_JarvisChatRegression.py'),str(node),str(plugins)],41))
steps.append(('Voice Assistant DEV package and dependency inspection', plugins, [str(nulltest/'MediaHub_VoicePackageRegression.py'),str(node),str(plugins)],12))
steps.append(('Voice Assistant runtime and asset provisioning plan', voice, ['-m','unittest','discover','-s','tests','-p','test_provisioning.py','-v'],12))
steps.append(('Voice Assistant offline installer', node, ['-m','unittest','discover','-s','tests','-p','test_voice_offline_runtime.py','-v'],14))
steps.append(('Voice Assistant model installer', node, ['-m','unittest','discover','-s','tests','-p','test_voice_model_install.py','-v'],14))
steps.append(('Voice Assistant managed lifecycle', node, ['-m','unittest','discover','-s','tests','-p','test_voice_lifecycle_install.py','-v'],28))
steps.append(('Voice Assistant managed active assets', voice, ['-m','unittest','discover','-s','tests','-p','test_managed_assets.py','-v'],10))
steps.append(('Voice Assistant CUDA offline pins', node, ['-m','unittest','discover','-s','tests','-p','test_voice_cuda_offline_pins.py','-v'],8))
steps.append(('Voice private CPU dialogue adapter', plugins, [str(nulltest/'MediaHub_VoiceDialogRegression.py'),str(nulltest)],12))
steps.append(('Voice runtime download regression', plugins, [str(nulltest/'MediaHub_VoiceRuntimeInputsRegression.py'),str(node),str(nulltest)],10))
steps.append(('Voice Python/model source regression', plugins, [str(nulltest/'MediaHub_VoiceSourceInputsRegression.py'),str(node),str(nulltest),str(plugins.parent/'MediaHub-Tools')],14))
total = 0
for name,cwd,args,minimum in steps:
    print(f'=== DEV REGRESSION: {name} ===',flush=True)
    result = subprocess.run([sys.executable,'-B',*args],cwd=cwd,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,encoding='utf-8',errors='replace',timeout=300)
    print(result.stdout,flush=True)
    counts = re.findall(r'^Ran (\d+) tests? in ',result.stdout,re.M)
    if result.returncode or len(counts)!=1 or int(counts[0])<minimum or not re.search(r'^OK\s*$',result.stdout,re.M) or re.search(r'^OK \(',result.stdout,re.M):
        raise SystemExit(f'FAIL/incomplete: {name}')
    total += int(counts[0])
print(f'DEV REGRESSION PASS: {total} tests; no real GPU inference.',flush=True)

"""Derive a registered Voice variant, preserving the original embedded child."""
import argparse
import hashlib
from pathlib import Path
EXPECTED='226b9c8622d325b8c9523c692df673e44f0a12357a9d521d7ad8ae4e77bc35f5'

def replace_once(text,old,new):
    if text.count(old)!=1: raise ValueError('Original child anchor changed: '+old[:100])
    return text.replace(old,new,1)

def derive(text):
    text=text.replace('\r\n','\n')
    if hashlib.sha256(text.encode()).hexdigest()!=EXPECTED:raise ValueError('Original child changed')
    text=replace_once(text,"    [string]$JointAudioPath = ''", "    [string]$JointAudioPath = '',\n    [Parameter(Mandatory=$true)][string]$VoiceBase,\n    [Parameter(Mandatory=$true)][string]$VoiceRunner")
    text=replace_once(text,"        Assert ($Mode -eq 'gpu' -and -not $DiagnosePause) 'Gemeinsamer Test nur CUDA.'", "        Assert (-not $DiagnosePause) 'Kein DiagnosePause im registrierten Voice-Test.'")
    text=replace_once(text,"'X-Speech-Install-Profile'='cuda'", "'X-Speech-Install-Profile'=$backend")
    text=replace_once(text,"try {\n    if ($JointSpeechPackage) {", "try {\n    Assert ($JointSpeechPackage -and $VoiceBase -and (Test-Path -LiteralPath $VoiceRunner -PathType Leaf)) 'Voice-Parameter fehlen.'\n    $env:PYTHONDONTWRITEBYTECODE='1'\n    if ($JointSpeechPackage) {")
    anchor="    # The Web bridge starts at node startup, not as part of /plugins/plan/confirm."
    text=replace_once(text,anchor,"""    # Voice declares Python Runtime as an actual package dependency, not just Python.exe.
    $pythonManifest = Join-Path $runtime 'plugins\\mediahub.python_runtime\\plugin.json'
    if (-not (Test-Path -LiteralPath $pythonManifest -PathType Leaf)) {
        $pythonPkg = Get-Item -LiteralPath $PythonPackage
        $pythonHash = (Get-FileHash -LiteralPath $pythonPkg.FullName -Algorithm SHA256).Hash.ToLowerInvariant()
        $pythonPlan = Request "$url/plugins/plan" 'Post' @{'X-Plugin-Filename'=$pythonPkg.Name;'X-Plugin-SHA256'=$pythonHash} $pythonPkg.FullName
        Assert $pythonPlan.plan_id 'Python Runtime Installationsplan fehlt.'
        $pythonInstall = Request "$url/plugins/plan/$($pythonPlan.plan_id)/confirm" 'Post' @{'X-Plugin-SHA256'=$pythonHash}
        Assert $pythonInstall.installed 'Python Runtime Installation fehlgeschlagen.'
    }
"""+anchor)
    anchor="    Assert (Wait-Port 8766 $false 15) 'Port 8766 nach Node-Stopp noch belegt.'"
    text=replace_once(text,anchor,anchor+"""
    & python -B -u $VoiceRunner prepare --base $VoiceBase --runtime $runtime --mode $Mode
    Assert ($LASTEXITCODE -eq 0) 'Private Voice-Installation oder native TTS-Probe fehlgeschlagen; VA007n_Registration.json beachten.'
""")
    anchor="        & (Join-Path $PSScriptRoot 'Speech_Llama_Joint_GPU.ps1') -NodeUrl $url -Runtime $runtime -AudioPath $JointAudioPath -Report (Join-Path $TestFolder 'speech_llama_gpu_measurements.json')"
    text=replace_once(text,anchor,"""        Assert ($url -eq 'http://127.0.0.1:8766' -and $node -and -not $node.HasExited) 'Isolierter Node nicht aktiv.'
        & python -B -u $VoiceRunner dialog --base $VoiceBase --runtime $runtime --mode $Mode --audio $JointAudioPath
        Assert ($LASTEXITCODE -eq 0) 'Registrierter Voice-Dialog fehlgeschlagen; VA007n_Dialog.json beachten.'
        Write-Host 'REGISTRIERTER PRIVATER VOICE-DIALOG BESTANDEN' -ForegroundColor Green""")
    return text

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('source',type=Path);p.add_argument('target',type=Path);a=p.parse_args()
    result=derive(a.source.read_text(encoding='utf-8-sig'))
    with a.target.open('xb') as f:f.write(result.replace('\n','\r\n').encode('utf-8-sig'))

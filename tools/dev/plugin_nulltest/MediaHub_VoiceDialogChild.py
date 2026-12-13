"""Generate the private CPU dialogue variant from the exact previous embedded child.
The original child bytes are never edited; no independent release or installer.
"""
import argparse
import hashlib
from pathlib import Path

EXPECTED = '226b9c8622d325b8c9523c692df673e44f0a12357a9d521d7ad8ae4e77bc35f5'

def replace_once(text, old, new):
    if text.count(old)!=1: raise ValueError('nulltest child anchor changed: '+old[:100])
    return text.replace(old,new,1)

def derive(text):
    text=text.replace('\r\n','\n')
    if hashlib.sha256(text.encode('utf-8')).hexdigest()!=EXPECTED: raise ValueError('original Interaktions-KI child changed')
    text=replace_once(text,"    [string]$JointAudioPath = ''", "    [string]$JointAudioPath = '',\n    [Parameter(Mandatory=$true)][string]$VoiceRoot,\n    [Parameter(Mandatory=$true)][string]$VoiceRunner,\n    [int]$VoiceDevice = -1")
    text=replace_once(text,"        Assert ($Mode -eq 'gpu' -and -not $DiagnosePause) 'Gemeinsamer Test nur CUDA.'", "        Assert ($Mode -eq 'cpu' -and -not $DiagnosePause) 'Privater Sprachdialog nur CPU.'")
    text=replace_once(text,"        Assert (Test-Path -LiteralPath $JointAudioPath -PathType Leaf) 'Speech-Testaudio fehlt.'", "        Assert (Test-Path -LiteralPath $VoiceRunner -PathType Leaf) 'Voice-Dialog-Runner fehlt.'\n        Assert (Test-Path -LiteralPath (Join-Path $VoiceRoot 'report\\Status.json') -PathType Leaf) 'Voice-Paketnachweis fehlt.'")
    text=replace_once(text,"'X-Speech-Install-Profile'='cuda'", "'X-Speech-Install-Profile'='cpu'")
    text=replace_once(text,"    & (Join-Path $PSScriptRoot 'Speech_Llama_Joint_GPU.ps1') -NodeUrl $url -Runtime $runtime -AudioPath $JointAudioPath -Report (Join-Path $TestFolder 'speech_llama_gpu_measurements.json')", "    Assert ($url -eq 'http://127.0.0.1:8766' -and $node -and -not $node.HasExited) 'Isolierter Node nicht aktiv.'\n        $dialogReport = Join-Path $TestFolder 'voice_dialog_measurements.json'\n        & python -B -u $VoiceRunner --voice-root $VoiceRoot --node-runtime $runtime --report $dialogReport --device $VoiceDevice\n        Assert ($LASTEXITCODE -eq 0) 'Echter Voice-Dialog fehlgeschlagen; Dialogbericht beachten.'\n        $dialog = Get-Content -LiteralPath $dialogReport -Raw -Encoding UTF8 | ConvertFrom-Json\n        Assert ($dialog.status -eq 'PASS_PRIVATE_CPU_DIALOG_API_BRIDGE_ONLY' -and $dialog.release_ready -eq $false -and @($dialog.turns).Count -eq 2) 'Voice-Dialog-Nachweis fehlt.'\n        Write-Host 'ECHTER PRIVATER CPU-SPRACHDIALOG BESTANDEN' -ForegroundColor Green")
    text=replace_once(text,"try {\n    if ($JointSpeechPackage) {", "try {\n    Assert ($JointSpeechPackage -and $VoiceRoot -and $VoiceRunner) 'Voice-Dialog-Argumente fehlen.'\n    if ($JointSpeechPackage) {")
    return text

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('source',type=Path);p.add_argument('target',type=Path);a=p.parse_args()
    if a.target.exists():raise ValueError('private child already exists')
    result=derive(a.source.read_text(encoding='utf-8-sig'))
    with a.target.open('xb') as f:f.write(result.replace('\n','\r\n').encode('utf-8-sig'))

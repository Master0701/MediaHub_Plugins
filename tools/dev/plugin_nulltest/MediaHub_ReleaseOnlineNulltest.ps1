# MediaHub gemeinsamer Nulltest v1.0.31. Windows PowerShell 5.1.
# Published core plugins and regular Voice Assistant. No private Voice registration for this path.
param([ValidateSet('cpu','gpu','all','auto')][string]$Mode='all',
      [string]$TestRoot='', [string]$PluginTag='', [string]$NodeTag='',
      [switch]$Run, [switch]$DiagnoseAlle, [switch]$DiagnosePause, [switch]$RegressionOnly, [switch]$GemeinsamGpu, [string]$VideoPath='',
      [ValidateSet('GitHub','Local')][string]$Source='GitHub',
      [string]$LocalRoot='D:\eigenes program', [string]$LocalAssetManifest='',
      [string]$LocalPluginDir='', [string]$LocalNodeDir='', [string]$LocalPythonDir='', [string]$LocalVoiceDir='',
      [ValidateSet('qwen3_1_7b_q8_0','qwen3_4b_q4_k_m','qwen3_8b_q4_k_m','qwen3_14b_q4_k_m')][string]$Model='qwen3_1_7b_q8_0',
      [ValidateSet('qwen3_1_7b_q8_0','qwen3_4b_q4_k_m','qwen3_8b_q4_k_m','qwen3_14b_q4_k_m')][string]$SwitchModel,
      [ValidateSet('gliner','smolvlm2','speech_to_text','interaktions_ki','voice_assistant')][string[]]$Plugins=@('gliner','smolvlm2','speech_to_text','interaktions_ki','voice_assistant'))
# Compatibility entry point; the current regular nulltest is v1.0.31.
& (Join-Path $PSScriptRoot 'MediaHub_Gemeinsamer_Nulltest_v1.0.31.ps1') @PSBoundParameters
exit $LASTEXITCODE

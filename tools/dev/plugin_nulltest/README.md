# MediaHub Plugin-Nulltest v1.0.29

Ein gemeinsames Testskript fuer Windows PowerShell 5.1. Kein installierbares Plugin. Kein Commit, Push oder Release durch den Test.

## Start

```powershell
cls
powershell.exe -NoProfile -ExecutionPolicy Bypass -File ".\MediaHub_Gemeinsamer_Nulltest_v1.0.29.ps1" -Source GitHub -Mode all -Run
```

Ohne `-Run` werden nur die Paketmetadaten und SHA256-Pins geprueft. `-Mode cpu`, `-Mode gpu` oder `-Mode all`; `-Plugins` kann gliner, smolvlm2, speech_to_text, interaktions_ki, voice_assistant auswaehlen. Python Runtime wird als Abhaengigkeit bereitgestellt. Testordner muss ausserhalb von Git-Repositories liegen; kein produktiver Node darf gleichzeitig laufen.

Lokale Pakete statt GitHub:

```powershell
cls
powershell.exe -NoProfile -ExecutionPolicy Bypass -File ".\MediaHub_Gemeinsamer_Nulltest_v1.0.29.ps1" -Source Local -Mode all -Run
```

Local verwendet die regulaeren lokal gebauten Plugin- und Node-Archive mit SHA256-Dateien. Die lokalen Speech-/KI-Ressourcen werden ueber `-LocalAssetManifest` bereitgestellt; Voice verwendet `-LocalVoiceDir`. Die voreingestellten Pfade entsprechen dem Entwicklungsrechner. `-LocalRoot`, `-LocalPluginDir`, `-LocalNodeDir`, `-LocalPythonDir` koennen abweichende Pfade angeben. GLiNER und SmolVLM2 behalten ihre urspruenglichen Runtime-Bezugswege; Local ist deshalb kein Netzwerk-Isolationstest des gesamten Systems. Ein fehlender lokaler Sprachbestand ist ein Fehler, kein automatischer Wechsel zu GitHub.

## Zielversionen

- Compute Node 0.2.2 (AI-Node Release v0.9.2)
- Plugin-Release v0.5.35: Python Runtime 0.1.4, GLiNER 0.1.3, SmolVLM2 0.1.3, Speech-to-Text 0.1.4, Interaktions-KI 0.1.16, Voice Assistant 0.1.0
- Tools: MediaHub_Tools, Release-Tag mediahub-tools; versionierte Voice-Archive 0.1.0

Pruefung: echte CPU-/CUDA-Inferenz, Sprachstream, native Tool-Calling-Runde, gemeinsamer Whisper/llama-GPU-Wechsel bei ausgewaehlten GPU-Profilen, regulaere Voice-Installation, WAV-Dialog und Deinstallation mit zwei nachgewiesenen PID-Wechseln. Kein Live-Mikrofon- oder GUI-Nachweis. Lokale Modellbedingungen muessen ausdruecklich akzeptiert werden. Lokale Asset-Pins sind keine oeffentliche Weitergabefreigabe.

## Abnahmestand

Quell- und Paketvorbereitung; echter Windows-Gesamttest und GitHub-Online-Abnahme des neuen Stands stehen aus. Die alten privaten Teststaende sind keine oeffentlichen Release-Assets. Der Build-Assistent erkennt die neueste regulaere Nulltest-Version automatisch und paketiert sie mit diesem README und den Release-Notizen. DEV-Varianten mit Namenszusatz werden nicht paketiert.

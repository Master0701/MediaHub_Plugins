# MediaHub Plugin-Nulltest v1.0.31

Ein gemeinsames Testskript fuer Windows PowerShell 5.1. Kein installierbares Plugin. Kein Commit, Push oder Release durch den Test.

## Start

```powershell
cls
powershell.exe -NoProfile -ExecutionPolicy Bypass -File ".\MediaHub_Gemeinsamer_Nulltest_v1.0.31.ps1" -Source GitHub -Mode all -Run
```

Ohne `-Run` werden nur die Paketmetadaten und SHA256-Pins geprueft. `-Mode cpu`, `-Mode gpu` `-Mode auto` oder `-Mode all`; `-Plugins` kann gliner, smolvlm2, speech_to_text, interaktions_ki, voice_assistant auswaehlen. Python Runtime wird als Abhaengigkeit bereitgestellt. Testordner muss ausserhalb von Git-Repositories liegen; kein produktiver Node darf gleichzeitig laufen.

Der regulaere Nulltest verwendet ausschliesslich fertige, SHA256-gepruefte Release-Pakete (Node-ZIP, .mhaiplugin-Pakete, Python-/Runtime-Archive). `-Source GitHub` bedeutet nur Download dieser Release-Assets, kein Git-Clone, kein Download von Quellcode-Archiven und kein DEV-Build. Der interne Ordnername Quellen bezeichnet lediglich Paketkopien. `-RegressionOnly` ist ein separater Entwicklertest mit lokal vorhandenen Repositories, nicht der 0-Install-Test.

Lokale Pakete statt GitHub:

```powershell
cls
powershell.exe -NoProfile -ExecutionPolicy Bypass -File ".\MediaHub_Gemeinsamer_Nulltest_v1.0.31.ps1" -Source Local -Mode all -Run
```

Local verwendet die regulaeren lokal gebauten Plugin- und Node-Archive mit SHA256-Dateien. Die lokalen Speech-/KI-Ressourcen werden ueber `-LocalAssetManifest` bereitgestellt; Voice verwendet `-LocalVoiceDir`. Die voreingestellten Pfade entsprechen dem Entwicklungsrechner. `-LocalRoot`, `-LocalPluginDir`, `-LocalNodeDir`, `-LocalPythonDir` koennen abweichende Pfade angeben. GLiNER und SmolVLM2 behalten ihre urspruenglichen Runtime-Bezugswege; Local ist deshalb kein Netzwerk-Isolationstest des gesamten Systems. Ein fehlender lokaler Sprachbestand ist ein Fehler, kein automatischer Wechsel zu GitHub.

## Modellwahl Interaktions-KI / Voice

`-Model` akzeptiert `qwen3_1_7b_q8_0` (Standard), `qwen3_4b_q4_k_m`, `qwen3_8b_q4_k_m` oder `qwen3_14b_q4_k_m`.
`-Mode auto` prueft NVIDIA-Verfuegbarkeit und verlangt den dazu passenden auto-Installationsplan der Interaktions-KI. CPU/GPU/all bleiben erhalten. GPU ist kein garantierter VRAM-Nachweis.

Beispiel mit optionalem echtem Modellwechsel in der isolierten Testinstallation:

```powershell
cls
powershell.exe -NoProfile -ExecutionPolicy Bypass -File ".\MediaHub_Gemeinsamer_Nulltest_v1.0.31.ps1" -Source GitHub -Plugins interaktions_ki -Mode cpu -Model qwen3_1_7b_q8_0 -SwitchModel qwen3_4b_q4_k_m -Run
```

Der bestehende Node-Installationsplan muss Modell-ID und Profil bestaetigen. Echte Chat-Inferenz muss Modell und Backend nachweisen. Der Test prueft das Ablehnen der Entfernung des aktiven und eines unbekannten Modells. Bei `-SwitchModel` werden der echte Wechsel, die Inferenz danach, das Entfernen des alten Modells und der Schutz des neuen Modells geprueft. Die Auswahl gilt auch fuer den regulären Voice-Installationsplan; der Wechseltest gilt nur fuer Interaktions-KI. Kein Wechsel in produktiver Installation. Die Option laedt ein weiteres grosses Modell, deshalb Speicher und CUDA-Eignung vorher beachten.
Local braucht einen aktuellen Offline-Asset-Katalog mit V2-Manifest und allen gewaehlten Modellteilen. Kein automatischer GitHub-Ersatz.

## Vorgesehene Zielversionen (vor Release final abgleichen)

- Compute Node 0.2.4 (AI-Node Release v0.9.4)
- Plugin-Release v0.5.37: Python Runtime 0.1.4, GLiNER 0.1.3, SmolVLM2 0.1.3, Speech-to-Text 0.1.4, Interaktions-KI 0.1.18, Voice Assistant 0.1.1
- Tools: MediaHub_Tools, Release-Tag mediahub-tools; versionierte Voice-Archive 0.1.0

Pruefung: echte CPU-/CUDA-Inferenz, Sprachstream, native Tool-Calling-Runde, gemeinsamer Whisper/llama-GPU-Wechsel bei ausgewaehlten GPU-Profilen, regulaere Voice-Installation, WAV-Dialog und Deinstallation mit zwei nachgewiesenen PID-Wechseln. Kein Live-Mikrofon- oder GUI-Nachweis. Lokale Modellbedingungen muessen ausdruecklich akzeptiert werden. Lokale Asset-Pins sind keine oeffentliche Weitergabefreigabe.

## Abnahmestand

Quell- und Paketvorbereitung; echter Windows-Gesamttest und GitHub-Online-Abnahme des neuen Stands stehen aus. Die alten privaten Teststaende sind keine oeffentlichen Release-Assets. Der Build-Assistent erkennt die neueste regulaere Nulltest-Version automatisch und paketiert sie mit diesem README und den Release-Notizen. DEV-Varianten mit Namenszusatz werden nicht paketiert.

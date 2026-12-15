# MediaHub Voice Assistant 0.1.1

Regulaeres Windows-Compute-Node-Codepaket (`MediaHub_VoiceAssistant_v0.1.1.mhaiplugin`). Abhaengigkeiten: Python Runtime 0.1.4, Speech-to-Text 0.1.4 und Interaktions-KI 0.1.17. Der normale Installationsplan bestaetigt die Codeinstallation; die vorbereitete verwaltete Voice-Runtime und die bestaetigten Modelle muessen bereits verifiziert vorliegen. Keine Fremdmodelle oder Wheels im Plugin-Paket. Frische Online-Runtime-Bereitstellung und regulare Neustartabnahme sind noch offen. Keine automatische Mikrofonaktivierung. Historische DEV-Nachweise unten bleiben erhalten.

## Netzwerk-Jarvis v0.1.1

Zentrales Profil, Piper-WAV für den Browser und getrennte lokale Aufnahme. Keine Fremdmodelle im Paket; keine automatische Mikrofonaktivierung. Echte Windows-/Browser-Abnahme offen.

---

# MediaHub Voice Assistant – VA-003b (DEV)

Plugin-ID `mediahub.voice_assistant`, Windows Compute Node zuerst. Der Programmcode liegt jetzt im endgültigen Ordner `ai_node_plugins/voice_assistant`. `plugin.dev.json` ist ein Manifestentwurf; **kein `plugin.json`**, keine automatische Release-Erkennung und keine installierbare Freigabe. Die Tests kopieren den Entwurf nur in eine temporäre Node-Testinstallation. Noch keine Fremdbibliotheken installiert.

## Aufbau

- `plugin.py`: Node-Einstieg, read-only Job `voice_assistant_status`, Sleep/Wake/Shutdown. Isolierter Core-Namensraum pro Plugin-Instanz; keine generischen `settings`-Importe aus anderen Plugins.
- `mediahub_voice_core/settings.py`: validierte Einstellungen, standardmäßig alle Aktivierungen aus.
- `mediahub_voice_core/voice_control.py`: threadsichere Zustandsmaschine und eindeutige Phasen-Tickets, aus VA-001 übernommen.
- `tests/test_voice_control.py`: 16 Zustandsprüfungen.
- `tests/test_node_binding.py`: 9 Prüfungen mit echtem Node-Loader/Dispatcher und temporärem Manifest. Provider-Registry-Einträge simuliert; keine Inferenz.

## Node-Vertrag

Der Statusjob akzeptiert leeren Payload und CPU/auto. Er prüft die Registry-Einträge der vorhandenen Speech- und Chat-Worker (Identität, Jobtyp, enabled/healthy/executable, explizit fehlende Engine). `worker_available` bedeutet nur, dass ein registrierter Worker die Prüfungen erfüllt; `inference_verified` bleibt false. Capture und TTS melden `not_implemented`; Wake-Word meldet den lokalen Runtime-Dateistatus, aber weiterhin keine verifizierte Inferenzbereitschaft. Der Statusjob löst keine fremden Jobs aus, speichert keine Audio-/Chatdaten und erlaubt keine Aktivierung. Node-Wake startet keine Aufnahme. Shutdown macht alte Handler unbrauchbar.

## VA-003a – Lokaler Wake-Word-Adapter

- `mediahub_voice_core/wake_word.py`: explizit konfigurierte ONNX-Modelle, SHA256-Prüfung aller drei Modellassets, Lizenzbestätigung, CPU-Adapter für openWakeWord 0.6.0; nur 80-ms-Frames (16 kHz, Mono, PCM16LE). Kein Download, kein Mikrofonzugriff, kein Whisper-Aufruf und keine Inferenz beim Plugin-Start.
- `WakeWordGate` verarbeitet nur das aktuelle ARMED-Ticket. Nach einer Aktivierung, bei Disarm und bei Fehlern wird die eigene Scorer-Instanz freigegeben. Der spätere Audioadapter muss bei Stop/Suspend/Reload/Shutdown explizit disarm/close ausführen. Die isolierte Prozessanbindung ist seit VA-003b vorhanden; der Audioadapter ist noch nicht angebunden. Ein Treffer ist keine Authentifizierung oder Berechtigung.
- `VoiceSettings.wake_threshold`: 0.05–0.99 (Standard 0.5). Ein höherer Schwellwert bedeutet weniger empfindliche Erkennung. Die Phrase muss zum tatsächlich trainierten Modell passen. **Hey Jarvis** ist der bestätigte Standard; dazu passt das vortrainierte `hey_jarvis_v0.1.onnx`. Für Jarvis allein wird ein passendes separat geprüftes Modell benötigt. Keine Behauptung, dass beliebige Texte als Wake Word funktionieren.
- `requirements-wake-word.dev.txt`: Die isolierte Runtime ist im DEV-Manifest deklariert. Der reguläre Installationsplan und die Python-Runtime-Plugin-Abhängigkeit müssen vor Freigabe mit dem echten Installer geprüft werden. Keine zusätzlichen globalen Python-Pakete.
- 17 zusätzliche Regressionen mit künstlichen PCM-Frames, Test-Scorern und simulierter openWakeWord-API; kein echtes ONNX-Modell, keine gemessene Erkennungsqualität oder CPU-Auslastung. Der Statusjob bleibt read-only und startet keine Modelle.

### Drittanbieter und Modelle (vorläufige Prüfung)

| Komponente | Herkunft / Lizenz |
|---|---|
| openWakeWord 0.6.0 (Code) | [Projekt](https://github.com/dscripka/openWakeWord), [PyPI](https://pypi.org/project/openwakeword/0.6.0/), Apache-2.0 |
| Vortrainiertes Hey-Jarvis-Modell | [Modellbeschreibung](https://github.com/dscripka/openWakeWord/blob/main/docs/models/hey_jarvis.md), [offizielle Releases](https://github.com/dscripka/openWakeWord/releases), CC BY-NC-SA 4.0, nicht kommerziell; Namensnennung und Share-Alike beachten |
| ONNX-Runtime / NumPy / Feature-Modelle | Transitive Abhängigkeiten und konkrete Modellassets vor Freigabe mit Versions-/Lizenz-/Hash-Nachweisen erfassen |

Keine Fremdmodelle gebündelt oder heruntergeladen. Modellpfade und SHA256 stammen künftig aus einer vertrauenswürdigen, vom Benutzer bestätigten Provisionierung; nicht aus offenen Node-Job-Payloads. Eine lokale Lizenzbestätigung ist keine automatische rechtliche Freigabe. Modell- und Bibliothekslizenz getrennt erfassen; zentrale Drittanbieter-Dokumentation und Installer/Release-Prüfung vor Freigabe ergänzen.

## Nächste Schritte

Echte openWakeWord-Runtime-/Modellabnahme nach bestätigter Provisionierung, Piper, Audioverarbeitung, per Client getrennte Dialogsitzungen und bestehende autorisierte Chat-/Speech-Jobwege anbinden. Vor der Manifestfreigabe Abhängigkeiten, Runtime, Lizenzen, Plattformen, Katalog, Paketbau und vollständigen Nulltest prüfen. Wake-Word ist keine Authentifizierung. Der Pi-Installer bleibt unverändert.

Alle Tests laufen über den gemeinsamen Nulltest v1.0.29 mit `-RegressionOnly`. Kein separates dauerhaftes Testsystem.

## VA-003b – Isolierte Runtime und Modellprobe

- Bestätigter Standard: **Hey Jarvis**. Wake Word bleibt standardmäßig deaktiviert.
- Vorhandene portable Python-Basis 3.12.10 x64 (`private_python/cpython-3.12.10-x64-astral-20250409`), eigene Umgebung `plugin_runtimes/voice_assistant/venv`, Modelle unter `plugin_runtimes/voice_assistant/models`. Keine Nutzung des Speech-venv, keine globale Python-Installation.
- `wake_runtime.py`: prüft Umgebung und getrennte Python-Basis; `provisioning_plan` liefert Daten zur späteren bestätigten Modellbereitstellung. `plugin.dev.json` deklariert `openwakeword==0.6.0` über die vorhandene generische Node-Runtime-Logik. Noch kein aktives Manifest oder ausgeführter Installationsplan.
- `IsolatedWakeWordScorer` / `wake_runtime_runner.py`: ein eigener CPU-Kindprozess pro bewaffnetem Modell, JSON-Zeilen, 45 s Lade- und 5 s Antwortdeadline, Sequenzprüfung, begrenzte Frames, Prozessende bei Fehler/Disarm/Close des Gates. Keine Modell- oder Paketdownloads während der Inferenz. Die Kindprozessidentität und Python-Basis werden geprüft; die reale Node-Statusabfrage lädt keine Modelle.
- `stock_model`: benötigt drei separat überprüfte SHA256-Werte und explizite Modelllizenzbestätigung. Keine erfundenen Hashwerte, keine automatische Lizenzannahme. `probe_model`: nach expliziter Provisionierung Offline-Ladeprobe und 20 stille Frames; misst Lade- und Framezeiten, prüft aber keine Erkennungsqualität. Modellquellen, vollständige transitive Lizenzliste und Paket-/Modellhashes vor Freigabe prüfen.
- 14 Runtime-Regressionen, einschließlich realer Test-Kindprozesse (simulierte Antworten), Modellwiederverwendung, Lizenz-/Dateiprüfung, Timeout und Prozessfreigabe. Echte openWakeWord-Pakete und ONNX-Modelle noch nicht installiert, Windows-Praxisabnahme offen.
- Vor Aktivierung: tatsächliche Installation über den vorhandenen Plugin-Manager, managed Python explizit sicherstellen, Modellbereitstellung und Lizenzbestätigung in den bestätigten Plan integrieren. Capture/Lebenszyklus muss das Gate auf Stop/Suspend/Reload/Shutdown schließen; noch keine aktive Capture-Verbindung.

## VA-003c – DEV-Praxisprüfung

- VA-003b unter Windows bestätigt: 253/253. 10 zusätzliche lokale Tests für WAV-Frames, Modellintegrität, Lizenzfreigabe, Messbericht und Prozessfreigabe; erwartete Gesamtsuite 263.
- `tests/wake_word_practice.py` im Voice-Assistant-Plugin: explizite CPU-ONNX-Prüfung mit drei positiven und vier negativen synthetischen WAV-Dateien, fünf Schwellwerten, Ladezeit, Framezeiten und CPU-Zeit des eigenen Kindprozesses. Keine Mikrofonprüfung.
- Praxisstart separat bestätigt, in frischem D:\MHVA003c_* Testordner mit Kopie der bestehenden portablen Python-Basis und eigener venv. Keine Änderungen an produktiver Runtime oder Release-Paketen. Offizielle Modelle v0.5.1, Lizenz und lokale SHA256; wenn upstream-Digest fehlt, getrennte Benutzerbestätigung, keine unabhängige Herkunftsprüfung behauptet. Paketversionen protokolliert.
- Echte Inferenz und Erkennungsqualität erst nach Windows-Messbericht bewerten. Regulärer Plugin-Manager/Modellbereitstellung und vollständige Lizenzprüfung vor Freigabe offen; Manifest bleibt DEV.

## VA-004a – Piper (DEV)

- VA-003c Praxis bestätigt: echte CPU-ONNX-Inferenz mit Hey Jarvis, 3/3 positive und 0/4 falsche Aktivierungen bei Schwellwert 0.5. Ladezeit 5.27 s, ca. 3.78 ms pro 80-ms-Frame. CPU-Zeitmessung lieferte Nullwerte, daher kein belastbarer CPU-Auslastungswert. Noch kein Mikrofontest; lokale SHA256 ohne unabhängige upstream-Digests.
- Standardstimme `jarvis-high` (Deutsch), alternative `jarvis-medium`; beide von [ufozone](https://huggingface.co/ufozone/piper-de_DE-jarvis-high) bzw. [Medium](https://huggingface.co/ufozone/piper-de_DE-jarvis-medium), CC BY-NC-SA 4.0 laut Anbieter. Ähnlichkeit zur Filmsynchronstimme und Rechte am Trainingsmaterial nicht verifiziert. Modelle nicht gebündelt. Modell- und Konfigurationsdatei müssen separat geprüft und mit bestätigter Lizenz provisioniert werden.
- `piper-tts==1.9.0` ([PyPI](https://pypi.org/project/piper-tts/1.9.0/), [Projekt](https://github.com/OHF-Voice/piper1-gpl), GPL-3.0) im DEV-Manifest ergänzt, gemeinsame isolierte Voice-venv, eigener CPU-Kindprozess. Kein Fremdcode gebündelt. Lizenzpflichten und transitive Abhängigkeiten vor Freigabe prüfen; keine Aussage über automatische rechtliche Freigabe. Modelle unter `models/tts/<voice-id>/model.onnx` und `config.json`.
- `piper_tts.py`, `piper_runtime.py`, `piper_runtime_runner.py`: lokale API mit Modellcache je Sitzung, Speed 0.5–2.0, Lautstärke 0–1, begrenztem Text/PCM, WAV ohne wave-Import im Node, privatem temporärem Audioaustausch, Deadline und Prozessfreigabe. Kein Download, keine Wiedergabe und keine öffentlichen Synthese-Jobs. Stimme wechseln durch kontrolliertes Schließen und erneutes Laden; kein stiller Fallback. TTS bleibt optional; Statusjob meldet keine bestätigte Verfügbarkeit.
- 19 zusätzliche Regressionen (simulierte Piper-API, echte Test-Kindprozesse); erwartete Gesamtsuite 282 = 275 ResourceSuite + 7 Paketbau. Echte Piper-Inferenz, High-/Medium-Hörprobe, Integration in den Sprachdialog und finaler Installationsplan noch offen. Keine Änderung an Pi-Installer, Release oder bestehenden Testinstallationen.

## VA-004b – Piper CPU/CUDA-Praxisvergleich (DEV)

- VA-004a Windows: 282/282 Tests bestanden. Acht zusätzliche Tests für Provider-/Inferenznachweis, Messung und Geräte-Telemetrie; erwartete Gesamtsuite 290 = 283 ResourceSuite + 7 Paketbau.
- `tests/piper_practice.py`: getrennte frische CPU/CUDA-Test-venvs, Piper 1.9.0, ONNX Runtime 1.20.0 (CUDA 12.x/cuDNN 9). Kein Eingriff in vorhandene Voice-/Whisper-Runtimes; NVIDIA-Pakete nur im bestätigten Test. CPU- und GPU-ORT dürfen nicht gemeinsam installiert sein. Die GPU-Testvenv kann wegen der Piper-Paketmetadaten eine explizit dokumentierte Ausnahme von `pip check` benötigen; kein produktiver Installationsstandard.
- Beide Jarvis-Modelle aus der jeweiligen Hugging-Face-Revision; SHA256/LFS-Digest bzw. Git-Blob geprüft, Lizenzbestätigung vor Download. Keine Modelle gebündelt.
- Ein Modell pro Messprozess, vier Synthese-Aufträge, separate profilierte Inferenz als Nachweis tatsächlicher CUDA-Operatoren; kein kompletter CPU-Fallback als GPU-PASS. CPU-Operatoren innerhalb eines CUDA-Graphen werden separat ausgewiesen. Zeitmessung ohne Profiling, Threadlimit 4, Prozess-CPU-Zeit, RAM und stichprobenartige geräteweite VRAM-Messung. WAV-Hörproben und JSON-Berichte.
- Kein Node-Start, keine parallele Whisper/llama.cpp-Inferenz. Produktiver CPU/GPU/Auto-Modus, GPU-Reservierung, Fallback-Policy, gemeinsame Installation und Lizenzprüfung bleiben offen bis zur Auswertung.

## VA-005a – Dialogsteuerung (DEV)

- VA-004b Fix1: 4/4 Praxisvarianten bestanden, beide Stimmen klanglich akzeptiert, CUDA subjektiv weicher. CUDA bevorzugt geplant, CPU bleibt verfügbar.
- Lokaler Dialogadapter mit injizierten synchronen Providern, Ticketprüfung, Mikrofon-Freigabevertrag und 9 Regressionen. Keine echte Aufnahme, Wiedergabe, Node-Jobausführung oder GPU-Verwaltung. Laufende Provider müssen selbst Abbruch und Deadline implementieren. Erwartete Gesamtsuite 299.

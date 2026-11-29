# MediaHub Plugins

Offizielles Erweiterungs-Repository für MediaHub.

## Aktueller Stand

- **MediaHub KI-Assistent 7.0.11**
- **MediaHub Audio Metadata Editor 0.0.1**
- **MediaHub Listen & Export 0.0.0**
- **MediaHub Metadata Editor 0.4.5**
- **MediaHub Mobile Dashboard 0.1.7**
- **MediaHub Smart Renamer 0.5.18**
- **MediaHub WebRemote 0.13.7**
- **MediaHub GLiNER 0.1.3**
- **MediaHub Interaktions-KI 0.1.15**
- **MediaHub AI Test Provider 1.0.0**
- **MediaHub Python Runtime 0.1.3**
- **MediaHub SmolVLM2 Vision 0.1.3**
- **MediaHub Speech-to-Text 0.1.3**

# MediaHub Plugins v0.5.34 – Einzel-Release: MediaHub Interaktions-KI

## MediaHub KI-Assistent v7.0.11

- Lokaler MediaHub-KI-Assistent mit intelligenter Medienerkennung, In-Video- und Speech-Analyse, Semantic Identity Pipeline, Knowledge Graph, bestätigtem Lernen und neuer Lernroutine mit Review, manueller Korrektur, Lernhistorie und fallgenauem Rückgängig-System.
- Plugin-Version unverändert; im aktuellen Windows-Gesamtbuild erfolgreich paketiert.

## MediaHub Audio Metadata Editor v0.0.1

- Audio-Metadaten-Editor für allgemeine Audiodateien und Hörbücher. Der allgemeine Audio-Bereich und der spezialisierte Hörbuch-Bereich verwenden dieselbe Audio-Metadaten-Engine, Tool-Infrastruktur und Sicherheitslogik.
- Plugin-Version unverändert; im aktuellen Windows-Gesamtbuild erfolgreich paketiert.

## MediaHub Listen & Export v0.0.0

- Entwicklungsstand 0.0.0: im Katalog geführt, nicht als GitHub-Release-Plugin veröffentlicht.

## MediaHub Metadata Editor v0.4.5

- Lokaler Medienbrowser mit Metadaten-, NFO- und Bildeditor, Ordnerauswahl und integrierter Poster-Vorschau.
- Plugin-Version unverändert; im aktuellen Windows-Gesamtbuild erfolgreich paketiert.

## MediaHub Mobile Dashboard v0.1.7

- Mobile MediaHub-Oberfläche für Handy und Tablet mit einklappbarer linker Sidebar, QR-Code und Geräte-Kopplung.
- Plugin-Version unverändert; im aktuellen Windows-Gesamtbuild erfolgreich paketiert.

## MediaHub Smart Renamer v0.5.18

- Smart Renamer mit Review-Priorisierung, Konfliktgewichtung und prioritätsbasierter Sortierung in Web/Desktop.
- Plugin-Version unverändert; im aktuellen Windows-Gesamtbuild erfolgreich paketiert.

## MediaHub WebRemote v0.13.7

- Lokales MediaHub Desktop-Control-Center für PC und Notebook mit vollständigem Web-Assistenten und Live-Downloads.
- Plugin-Version unverändert; im aktuellen Windows-Gesamtbuild erfolgreich paketiert.

## MediaHub GLiNER v0.1.3

- GLiNER für Windows Compute Node und Raspberry Pi mit isolierter Runtime und kontrollierter Bereitstellung.
- Frische CPU- und CUDA-Nullinstallationen unter Windows mit echter GLiNER-Modellinferenz getestet.
- Private Python-3.12.10-Laufzeit und CPU-/CUDA-PyTorch-Profile geprüft.
- Runtime-Bereitschaft wird vor Analyseaufträgen geprüft; keine stillschweigende Installation durch Worker.

## MediaHub Interaktions-KI v0.1.15

- Bestaetigtes CPU-/CUDA-Profil wird nach erfolgreicher lokaler Runtime-/Modellinstallation gespeichert.
- Lokaler llama.cpp-Server kann bei Chat-Auftraegen anhand der gespeicherten Freigabe automatisch gestartet werden.
- Runtime-Pfad aus Plugin-Kontext; korrekt gekennzeichnete verwaltete Installation.
- Keine stillschweigenden Downloads und kein Start fuer LAN-/Remote-Endpunkte.
- CPU- und CUDA-Nulltest mit echter Inferenz sowie nativem Node-/HTTPS-Tool-Calling bestanden.
- Native Werkzeugaufrufe mit `required`, benanntem Werkzeug, `none` und `auto` geprüft.
- GPU-HTTP-400-Fehler durch älteren JSON-Schema-Validator identifiziert: ioBroker `system_info` enthält `$schema`; die aktuelle gemeinsame Implementierung akzeptiert dieses Schema.
- Reale ioBroker-`system_info`-Abfrage über die GPU-Interaktions-KI erfolgreich.
- CPU-/GPU-Version auf 0.1.15 vereinheitlicht und Paket mit SHA256-Prüfsumme gebaut; CPU-/CUDA-Installation und ioBroker-Test im Entwicklungsstand geprüft.
- Andere Plugin-Versionen unverändert.

## MediaHub AI Test Provider v1.0.0

- Test-Plugin für die komplette MediaHub-AI-Node-Installationskette.
- Plugin-Version unverändert; im aktuellen Windows-Gesamtbuild erfolgreich paketiert.

## MediaHub Python Runtime v0.1.3

- Gemeinsame portable Python-Runtime v0.1.3 als eigenständiges Windows-Compute-Node-Plugin.
- Kontrollierte Python-Bereitstellung mit SHA256-/Manifestprüfung, sicherer Entpackung und Schutz vorhandener Installationen.
- Pluginübergreifende Runtime-Nutzung für GLiNER, SmolVLM2 und Speech-to-Text vorbereitet.
- Kein automatischer Download allein beim Plugin-Start.

## MediaHub SmolVLM2 Vision v0.1.3

- SmolVLM2 v0.1.3 mit korrigierter CPU-/CUDA-Erkennung und isolierten Runtime-Pfaden.
- Echte CPU- und CUDA-Modellinferenz in separaten Nullinstallationen getestet.
- FFmpeg und FFprobe werden für die Video-Frame-Verarbeitung im Plugin-Paket mitgeliefert.
- Gemeinsame Python-Runtime und getrennte Plugin-Abhängigkeiten berücksichtigt.

## MediaHub Speech-to-Text v0.1.3

- Speech-to-Text v0.1.3 mit isolierter faster-whisper-Laufzeit.
- Runtime-Anbindung für den gemeinsamen Python-Runtime-Provider und getrennte Plugin-Umgebung weiterentwickelt.
- Paketbau und Windows-Tests erfolgreich; frühere echte CPU-Transkription auf Raspberry Pi dokumentiert.
- Keine unbelegte Aussage über eine erneute vollständige Windows-Nullinstallation.

## Release-Umfang

- Auf GitHub neu gebaut: **MediaHub Interaktions-KI v0.1.15**.
- Alle anderen Plugin-Pakete werden unverändert aus einem vorherigen GitHub-Release übernommen und mit SHA256 geprüft.
- Die vollständige Plugin-Übersicht zeigt den gemeinsamen Katalogstand, nicht neu gebaute Pakete.

## Gemeinsamer Build- und Teststand

- Aktueller Gesamtbuild vom 25.11.2026: `python -B build_plugins.py all` erfolgreich abgeschlossen; 13 Plugin-Pakete erstellt (7 MediaHub, 6 AI-Node), jeweils mit SHA256-Datei.
- Beide Plugin-Kataloge wurden im aktuellen Gesamtbuild aktualisiert.
- Nulltest v1.0.26 lokal mit `python build_plugins.py nulltest` erfolgreich gebaut; ZIP und SHA256 im Release-Assistenten geprüft.
- Python-Syntaxprüfung von `build_plugins.py` und `release_plugins.py` erfolgreich; `git diff --check` ohne Fehler (nur Zeilenenden-Warnungen).
- Release-Assistent `--dry-run --tag v0.5.33` erfolgreich: generierte GitHub-Release-Beschreibung, bestehende Artefakte und Nulltest-Prüfsumme geprüft; kein Commit, Tag, Push oder Release.
- Historischer Teststand vom 31.10.2026: 102 Python-Haupttests bestanden; fünf zusätzliche Plugin-Testsuiten erfolgreich.
- Historischer Gesamtbuild vom 31.10.2026: zwölf Plugin-Pakete (7 MediaHub, 5 AI-Node), einschließlich Listen & Export v0.0.0.
- Listen & Export v0.0.0 bleibt Entwicklungsstand und darf nicht als GitHub-Plugin-Asset hochgeladen werden.
- Ein vollständiger erneuter Mehrplugin-Nulltest sowie die gesonderte Abnahme von `-DiagnoseAlle` stehen weiterhin aus.

## Zusatzwerkzeug: MediaHub Plugin-Nulltest v1.0.26

- Separates ZIP-Asset `MediaHub_Plugin_Nulltest_v1.0.26.zip` mit SHA256-Prüfsumme.
- Enthaltenes Testskript: `MediaHub_Gemeinsamer_Nulltest_v1.0.26.ps1`.
- Nulltest ist ein Diagnosewerkzeug, kein installierbares Plugin.
- Frühere Teststände und offene Tests sind im Abschnitt 'Gemeinsamer Build- und Teststand' dokumentiert.

## Kompatibilität

- **MediaHub KI-Assistent 7.0.11** – mindestens MediaHub v1.0.17
- **MediaHub Audio Metadata Editor 0.0.1** – mindestens MediaHub v1.0.17
- **MediaHub Listen & Export 0.0.0** – mindestens MediaHub v1.0.17
- **MediaHub Metadata Editor 0.4.5** – mindestens MediaHub v1.0.5
- **MediaHub Mobile Dashboard 0.1.7** – mindestens MediaHub v1.0.5
- **MediaHub Smart Renamer 0.5.18** – mindestens MediaHub v1.0.18
- **MediaHub WebRemote 0.13.7** – mindestens MediaHub v1.0.5
- **MediaHub GLiNER 0.1.3** – AI-Node API 1
- **MediaHub Interaktions-KI 0.1.15** – AI-Node API 1
- **MediaHub AI Test Provider 1.0.0** – AI-Node API 1
- **MediaHub Python Runtime 0.1.3** – AI-Node API 1
- **MediaHub SmolVLM2 Vision 0.1.3** – AI-Node API 1
- **MediaHub Speech-to-Text 0.1.3** – AI-Node API 1

## Projektaufbau

- `plugins/` – MediaHub-Plugins (`.mhplugin`)
- `ai_node_plugins/` – AI-Node-/Raspberry-Pi-Plugins (`.mhaiplugin`)
- `shared/` – gemeinsam genutzte Laufzeiten, APIs und Design-Bausteine
- `catalog/` – Plugin-Store- und Updatekataloge
- `docs/` – Architektur-, Design- und Entwicklungsunterlagen
- `tools/dev/` – dauerhaft nützliche Entwickler- und Diagnosetools
- `release/` – lokal und in GitHub Actions erzeugte Plugin-Pakete

Jedes Plugin bleibt optional und kann einzeln installiert, aktualisiert und entfernt werden.

## Release ausführen

Lokaler Prüflauf ohne Veröffentlichung:

```powershell
release_plugins.cmd -Tag v0.5.34 -NoPush
```

Vollständiges Release:

```powershell
release_plugins.cmd -Tag v0.5.34
```

Alle Versions- und Paketnamen werden automatisch aus den jeweiligen
`plugins/*/plugin.json` und `ai_node_plugins/*/plugin.json` übernommen.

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
- **MediaHub Interaktions-KI 0.1.17**
- **MediaHub AI Test Provider 1.0.0**
- **MediaHub Python Runtime 0.1.4**
- **MediaHub SmolVLM2 Vision 0.1.3**
- **MediaHub Speech-to-Text 0.1.4**
- **MediaHub Voice Assistant 0.1.1**

# MediaHub Plugins v0.5.36 – vollständiges Release

## MediaHub KI-Assistent v7.0.11

- Keine Funktions- oder Versionsänderung in diesem Release. Lokaler MediaHub-KI-Assistent mit intelligenter Medienerkennung, In-Video- und Speech-Analyse, Semantic Identity Pipeline, Knowledge Graph, bestätigtem Lernen und neuer Lernroutine mit Review, manueller Korrektur, Lernhistorie und fallgenauem Rückgängig-System.

## MediaHub Audio Metadata Editor v0.0.1

- Keine Funktions- oder Versionsänderung in diesem Release. Audio-Metadaten-Editor für allgemeine Audiodateien und Hörbücher. Der allgemeine Audio-Bereich und der spezialisierte Hörbuch-Bereich verwenden dieselbe Audio-Metadaten-Engine, Tool-Infrastruktur und Sicherheitslogik.

## MediaHub Listen & Export v0.0.0

- Entwicklungsstand 0.0.0: im Katalog geführt, nicht als GitHub-Release-Plugin veröffentlicht.

## MediaHub Metadata Editor v0.4.5

- Keine Funktions- oder Versionsänderung in diesem Release. Lokaler Medienbrowser mit Metadaten-, NFO- und Bildeditor, Ordnerauswahl und integrierter Poster-Vorschau.

## MediaHub Mobile Dashboard v0.1.7

- Keine Funktions- oder Versionsänderung in diesem Release. Mobile MediaHub-Oberfläche für Handy und Tablet mit einklappbarer linker Sidebar, QR-Code und Geräte-Kopplung.

## MediaHub Smart Renamer v0.5.18

- Keine Funktions- oder Versionsänderung in diesem Release. Smart Renamer mit Review-Priorisierung, Konfliktgewichtung und prioritätsbasierter Sortierung in Web/Desktop.

## MediaHub WebRemote v0.13.7

- Keine Funktions- oder Versionsänderung in diesem Release. Lokales MediaHub Desktop-Control-Center für PC und Notebook mit vollständigem Web-Assistenten und Live-Downloads.

## MediaHub GLiNER v0.1.3

- Keine Funktions- oder Versionsänderung in diesem Release. Lokale semantische Entitaets- und Identitaetserkennung fuer den MediaHub-KI-Assistenten.

## MediaHub Interaktions-KI v0.1.17

- Netzwerk-KI-Chat mit zentralem Jarvis-Profil und aufgeräumter Einstellungsseite: Allgemein, Modelle/Hardware, Stimme, Spracheingabe sowie ioBroker/OpenAI-kompatible API.
- Alte Modell-/Hardware-/Freigabemodus-Platzhalter entfernt; Browser-Mikrofon und lokale Node-Aufnahme bleiben getrennt.
- Authentifizierte Weiterleitung der Netzwerk-Sprachaufträge; Piper-WAV-Wiedergabe im Browser mit Unterbrechung der Mikrofonverarbeitung während der Ausgabe.
- Bestehende Chat-, Wake-Word-, Speech- und externe API-Funktionen erhalten.

## MediaHub AI Test Provider v1.0.0

- Keine Funktions- oder Versionsänderung in diesem Release. Test-Plugin für die komplette MediaHub-AI-Node-Installationskette.

## MediaHub Python Runtime v0.1.4

- Keine Funktions- oder Versionsänderung in diesem Release. Gemeinsame portable Python-Runtime fuer Windows Compute Nodes.

## MediaHub SmolVLM2 Vision v0.1.3

- Keine Funktions- oder Versionsänderung in diesem Release. Lokale SmolVLM2 Vision- und Video-Frame-Analyse fuer MediaHub AI Nodes und Windows Compute Nodes.

## MediaHub Speech-to-Text v0.1.4

- Keine Funktions- oder Versionsänderung in diesem Release. Lokale Speech-to-Text-Ausführung für MediaHub AI- und Compute-Nodes.

## MediaHub Voice Assistant v0.1.1

- Gemeinsames Jarvis-Profil für die Netzwerk-Sprachkette; Speech- und Chat-Backend, Kontext und Haltezeiten werden aus dem Profil übernommen.
- Piper-Synthese über vorhandene verwaltete Ressourcen; Rückgabe von WAV-Audio ohne Mikrofon oder Lautsprecher am Home-Server.
- Lokale Sprachsteuerung, bestehende Modell-/Runtime-Prüfungen und Aktivierungsfreigaben bleiben erhalten.
- Mindestversion Interaktions-KI 0.1.17; passend zu Windows Compute Node 0.2.3.

## Gemeinsamer Release-Stand

- Alle veröffentlichten Plugins wurden aus den aktuellen Manifesten vollständig neu gebaut.
- Für jedes veröffentlichte Plugin stehen eine `.mhplugin`- oder `.mhaiplugin`-Datei und eine `.sha256`-Prüfsumme bereit.
- Die MediaHub- und AI-Node-Plugin-Kataloge wurden aus den aktuellen Manifesten erzeugt.
- Geplante Plugins mit Version 0.0.0 bleiben im Katalog sichtbar, werden aber nicht als veröffentlichte Release-Pakete geprüft.

## Gemeinsamer Build- und Teststand

- Lokaler Entwicklungs-PC: 5 Netzwerk-Integrationstests, 27 Profiltests, 12 Node-Webeinstellungstests und 77 Chat-/API-Tests einschließlich 42 Subtests bestanden (insgesamt 121 Tests). Die neuen Netzwerk-Tests verwenden simulierte Provider und WAV-Testdaten. Erwartete HTTP-Ablehnungen waren Teil der Sicherheitstests.
- Echter Browser-/Windows-/CUDA-/Piper-Praxistest der neuen Netzwerk-Sprachausgabe und vollständiger Online-Nulltest stehen aus. Der zuvor beobachtete Node-Neustart-/VRAM-Fehler wurde nicht separat korrigiert.
- Alle übrigen Plugin-Versionen, Modell-/Runtime-Archive und Lizenzangaben bleiben unverändert. Keine zusätzliche Lizenzfreigabe behauptet.
- Gemeinsamer Nulltest v1.0.30: Zielversionen und eingebetteter Voice-Test aktualisiert; kein neuer Windows-Praxisdurchlauf.
- Gemeinsamer Build, Katalog, Prüfsummen und GitHub-Release erfolgen über den vorhandenen Release-Assistenten.

### Übernommene lokale Notizen – vorheriger Stand

Die folgenden Notizen waren bereits lokal vorhanden. Sie werden zur Nachvollziehbarkeit übernommen; frühere Versions- und Testangaben sind keine neue Freigabe oder neue Prüfergebnisse.

> # MediaHub Plugins v0.5.35 – vollständiges Release
>
> ## `MediaHub KI-Assistent` v7.0.11
>
> - Lokaler MediaHub-KI-Assistent mit intelligenter Medienerkennung, In-Video- und Speech-Analyse, Semantic Identity Pipeline, Knowledge Graph, bestätigtem Lernen und neuer Lernroutine mit Review, manueller Korrektur, Lernhistorie und fallgenauem Rückgängig-System.
> - Für dieses Release keine Funktionsänderung vorgesehen. Aktuellen Manifeststand vor Build prüfen.
>
> ## `MediaHub Audio Metadata Editor` v0.0.1
>
> - Audio-Metadaten-Editor für allgemeine Audiodateien und Hörbücher. Der allgemeine Audio-Bereich und der spezialisierte Hörbuch-Bereich verwenden dieselbe Audio-Metadaten-Engine, Tool-Infrastruktur und Sicherheitslogik.
> - Für dieses Release keine Funktionsänderung vorgesehen. Aktuellen Manifeststand vor Build prüfen.
>
> ## `MediaHub Listen & Export` v0.0.0
>
> - Entwicklungsstand 0.0.0: im Katalog geführt, nicht als GitHub-Release-Plugin veröffentlicht.
>
> ## `MediaHub Metadata Editor` v0.4.5
>
> - Lokaler Medienbrowser mit Metadaten-, NFO- und Bildeditor, Ordnerauswahl und integrierter Poster-Vorschau.
> - Für dieses Release keine Funktionsänderung vorgesehen. Aktuellen Manifeststand vor Build prüfen.
>
> ## `MediaHub Mobile Dashboard` v0.1.7
>
> - Mobile MediaHub-Oberfläche für Handy und Tablet mit einklappbarer linker Sidebar, QR-Code und Geräte-Kopplung.
> - Für dieses Release keine Funktionsänderung vorgesehen. Aktuellen Manifeststand vor Build prüfen.
>
> ## `MediaHub Smart Renamer` v0.5.18
>
> - Smart Renamer mit Review-Priorisierung, Konfliktgewichtung und prioritätsbasierter Sortierung in Web/Desktop.
> - Für dieses Release keine Funktionsänderung vorgesehen. Aktuellen Manifeststand vor Build prüfen.
>
> ## `MediaHub WebRemote` v0.13.7
>
> - Lokales MediaHub Desktop-Control-Center für PC und Notebook mit vollständigem Web-Assistenten und Live-Downloads.
> - Für dieses Release keine Funktionsänderung vorgesehen. Aktuellen Manifeststand vor Build prüfen.
>
> ## `MediaHub GLiNER` v0.1.3
>
> - GLiNER für Windows Compute Node und Raspberry Pi mit isolierter Runtime und kontrollierter Bereitstellung.
> - Frische CPU- und CUDA-Nullinstallationen unter Windows mit echter GLiNER-Modellinferenz getestet.
> - Private Python-3.12.10-Laufzeit und CPU-/CUDA-PyTorch-Profile geprüft.
> - Runtime-Bereitschaft wird vor Analyseaufträgen geprüft; keine stillschweigende Installation durch Worker.
> - Ursprüngliche Plugin-Quellen wiederhergestellt. Version bleibt nur dann unverändert, wenn das veröffentlichte Paket tatsächlich unverändert wiederverwendet wird; andernfalls neue Paketversion. Keine neue Runtime-Architektur.
>
> ## `MediaHub Interaktions-KI` v0.1.16
>
> - Ergänzte Sprachsteuerung, Sprachdialog und Integration des optionalen Voice Assistant; vorhandene CPU-/CUDA- und Tool-Calling-Funktionen beibehalten.
> - Lokale Neuinstallation, echte Chat-Inferenz, Node-/HTTPS-Tool-Calling und GPU-Wechsel Whisper/llama.cpp im Entwicklungsstand erfolgreich.
> - Reguläre GitHub-Paketbezüge und abschließender Build noch zu bestätigen.
>
> ## `MediaHub AI Test Provider` v1.0.0
>
> - Test-Plugin für die komplette MediaHub-AI-Node-Installationskette.
> - Für dieses Release keine Funktionsänderung vorgesehen. Aktuellen Manifeststand vor Build prüfen.
>
> ## `MediaHub Python Runtime` v0.1.4
>
> - Gemeinsamer verwalteter Python-Provider mit SHA256-/Manifestprüfung und lokaler Paketversorgung für die getestete Sprachkette.
> - CPython 3.12.10 als vorhandene portable Laufzeit; keine Änderung der Upstream-Version.
> - Reguläre Bezugsquelle und Kompatibilität der endgültigen Paketversion vor Veröffentlichung prüfen.
>
> ## `MediaHub SmolVLM2 Vision` v0.1.3
>
> - SmolVLM2 v0.1.3 mit korrigierter CPU-/CUDA-Erkennung und isolierten Runtime-Pfaden.
> - Echte CPU- und CUDA-Modellinferenz in separaten Nullinstallationen getestet.
> - FFmpeg und FFprobe werden für die Video-Frame-Verarbeitung im Plugin-Paket mitgeliefert.
> - Gemeinsame Python-Runtime und getrennte Plugin-Abhängigkeiten berücksichtigt.
> - Ursprüngliche Plugin-Quellen wiederhergestellt. Version bleibt nur dann unverändert, wenn das veröffentlichte Paket tatsächlich unverändert wiederverwendet wird; andernfalls neue Paketversion. Keine neue Runtime-Architektur.
>
> ## `MediaHub Speech-to-Text` v0.1.4
>
> - Lokale CPU-/CUDA-Neuinstallation mit geprüften faster-whisper-Abhängigkeiten; echte Inferenz und API-Tests bestanden.
> - Gemeinsame Nutzung durch Interaktions-KI und Voice Assistant, getrennte Plugin-Laufzeit.
> - Versionierte Speech-Runtime-Archive (CPU/CUDA) und Whisper tiny/small/medium 0.1.0 erstellt; GitHub-Pins eingebunden. Das Standardmodell small ist mit Originalrevision, SHA256 und MIT-Model-Card nachgewiesen. Veröffentlichung und Windows-Abnahme stehen noch aus.
>
> ## `MediaHub Voice Assistant` v0.1.0
>
> - Erstes reguläres Release vorgesehen, bisher 0.1.0-dev.
> - Optionale lokale Spracheingabe und -ausgabe mit manueller Mikrofonaktivierung und konfigurierbarem Wake-Word (z. B. Jarvis).
> - Piper CPU/CUDA und Wake-Runtime separat verwaltet; Integration in die vorhandene Interaktions-KI und den Plugin-Assistenten.
> - Kontrollierte Aktivierung/Deaktivierung mit automatischem Node-Neustart und erhaltener Node-Identität.
> - WAV-Sprachkette CPU/CUDA und beide CPU-Neustarts im privaten Test bestanden. Reguläre Plugin-Registrierung, Runtime-Manifeste und bestätigte Neustartübergabe im Quellcode integriert; Windows-Abnahme und Weitergabefreigaben stehen noch aus.
>
> ## Gemeinsamer Release-Stand
>
> - Alle veröffentlichten Plugins wurden aus den aktuellen Manifesten vollständig neu gebaut.
> - Für jedes veröffentlichte Plugin stehen eine `.mhplugin`- oder `.mhaiplugin`-Datei und eine `.sha256`-Prüfsumme bereit.
> - Die MediaHub- und AI-Node-Plugin-Kataloge wurden aus den aktuellen Manifesten erzeugt.
> - Geplante Plugins mit Version 0.0.0 bleiben im Katalog sichtbar, werden aber nicht als veröffentlichte Release-Pakete geprüft.
>
> ## Gemeinsamer Build- und Teststand
>
> - 12.12.2026: lokaler Nulltest v1.0.38, Speech-to-Text CPU/CUDA, Interaktions-KI CPU/CUDA, Voice Assistant CPU/CUDA mit WAV-Sprachdialog, GPU-Backend-Wechsel Whisper/llama.cpp und zwei echte CPU-Node-Neustarts: acht Prüfergebnisse PASS.
> - Separater lokaler Durchlauf: SmolVLM2 CPU/CUDA PASS; GLiNER CPU/CUDA Installationsbestätigung fehlgeschlagen. Die GLiNER- und SmolVLM2-Originalquellen wurden anschließend wiederhergestellt (PASS_SOURCE_RESTORE). Die vorhandenen Testpakete stammen noch von vor der Wiederherstellung.
> - Pauschale Voice-Namenssperre im Plugin-Release-Assistenten entfernt (PASS_VOICE_NAME_BLOCK_REMOVED). Lizenzprüfung und Ausschluss echter DEV-Artefakte bleiben erhalten.
> - Kein öffentlicher Online-Nulltest, keine abschließende Abnahme der neuen Release-Binaries, kein Nachweis einer vollständigen Mikrofon-/GUI-Abnahme.
>
> ## Release-Infrastruktur
>
> - Der aktuelle reguläre Nulltest wird automatisch numerisch aus seinem Dateinamen ermittelt; DEV-Varianten werden nicht paketiert.
> - Nulltest-Quellen werden unabhängig von Git-Zeilenenden reproduzierbar paketiert und mit SHA256 geprüft.
> - Platzhalter bleiben im Katalog, aber nicht in den öffentlichen Release-Assets. Das Quellpaket enthält reguläre Voice-Quellen und eine eigene SHA256-Datei.
>
> ## Zusatzwerkzeug: MediaHub Plugin-Nulltest v1.0.29
>
> - Separates ZIP-Asset `MediaHub_Plugin_Nulltest_v1.0.29.zip` mit SHA256-Prüfsumme.
> - Enthaltenes Testskript: `MediaHub_Gemeinsamer_Nulltest_v1.0.29.ps1`.
> - Nulltest ist ein Diagnosewerkzeug, kein installierbares Plugin.
> - Frühere Teststände und offene Tests sind im Abschnitt 'Gemeinsamer Build- und Teststand' dokumentiert.

## Release-Infrastruktur

- Der aktuelle reguläre Nulltest wird automatisch numerisch aus seinem Dateinamen ermittelt; DEV-Varianten werden nicht paketiert.
- Nulltest-Quellen werden unabhängig von Git-Zeilenenden reproduzierbar paketiert und mit SHA256 geprüft.
- Platzhalter bleiben im Katalog, aber nicht in den öffentlichen Release-Assets. Das Quellpaket enthält reguläre Voice-Quellen und eine eigene SHA256-Datei.

## Zusatzwerkzeug: MediaHub Plugin-Nulltest v1.0.30

- Separates ZIP-Asset `MediaHub_Plugin_Nulltest_v1.0.30.zip` mit SHA256-Prüfsumme.
- Enthaltenes Testskript: `MediaHub_Gemeinsamer_Nulltest_v1.0.30.ps1`.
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
- **MediaHub Interaktions-KI 0.1.17** – AI-Node API 1
- **MediaHub AI Test Provider 1.0.0** – AI-Node API 1
- **MediaHub Python Runtime 0.1.4** – AI-Node API 1
- **MediaHub SmolVLM2 Vision 0.1.3** – AI-Node API 1
- **MediaHub Speech-to-Text 0.1.4** – AI-Node API 1
- **MediaHub Voice Assistant 0.1.1** – AI-Node API 1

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
release_plugins.cmd -Tag v0.5.36 -NoPush
```

Vollständiges Release:

```powershell
release_plugins.cmd -Tag v0.5.36
```

Alle Versions- und Paketnamen werden automatisch aus den jeweiligen
`plugins/*/plugin.json` und `ai_node_plugins/*/plugin.json` übernommen.
Der neueste reguläre Nulltest wird automatisch erkannt; seine Prüfsumme wird beim Build erzeugt.
Ein fehlgeschlagener, noch unveröffentlichter Tag kann mit dem bestehenden
Release-Assistenten über `--retry-failed-tag OLD_COMMIT` wiederaufgenommen werden.
Bereits veröffentlichte Tags und abweichende Remote-Refs bleiben unverändert.

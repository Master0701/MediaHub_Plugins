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
- **MediaHub Interaktions-KI 0.1.18**
- **MediaHub AI Test Provider 1.0.0**
- **MediaHub Python Runtime 0.1.4**
- **MediaHub SmolVLM2 Vision 0.1.3**
- **MediaHub Speech-to-Text 0.1.4**
- **MediaHub Voice Assistant 0.1.1**

# MediaHub Plugins v0.5.37 – Einzel-Release: MediaHub Interaktions-KI

## MediaHub KI-Assistent v7.0.11

- Keine Funktions- oder Versionsänderung im vorgesehenen Jarvis-Teilrelease.

## MediaHub Audio Metadata Editor v0.0.1

- Keine Funktions- oder Versionsänderung im vorgesehenen Jarvis-Teilrelease.

## MediaHub Listen & Export v0.0.0

- Keine Funktions- oder Versionsänderung im vorgesehenen Jarvis-Teilrelease.
- Entwicklungsstand: kein veröffentlichtes Plugin-Paket.
- Entwicklungsstand: kein veröffentlichtes Plugin-Paket.

## MediaHub Metadata Editor v0.4.5

- Keine Funktions- oder Versionsänderung im vorgesehenen Jarvis-Teilrelease.

## MediaHub Mobile Dashboard v0.1.7

- Keine Funktions- oder Versionsänderung im vorgesehenen Jarvis-Teilrelease.

## MediaHub Smart Renamer v0.5.18

- Keine Funktions- oder Versionsänderung im vorgesehenen Jarvis-Teilrelease.

## MediaHub WebRemote v0.13.7

- Keine Funktions- oder Versionsänderung im vorgesehenen Jarvis-Teilrelease.

## MediaHub GLiNER v0.1.3

- Keine Funktions- oder Versionsänderung im vorgesehenen Jarvis-Teilrelease.

## MediaHub Interaktions-KI v0.1.18

- Auswahl von Qwen3 1.7B, 4B, 8B und 14B im bestätigten Installationsplan.
- Verifizierte Modellaktivierung mit Rollback und gezieltes Entfernen inaktiver installierter Modelle.
- Bestehende Chat- und Werkzeugfunktionen bleiben erhalten. Passende Windows Compute Node 0.2.4 und Tools-V2-Manifest 0.2.0 vorgesehen.

## MediaHub AI Test Provider v1.0.0

- Keine Funktions- oder Versionsänderung im vorgesehenen Jarvis-Teilrelease.

## MediaHub Python Runtime v0.1.4

- Keine Funktions- oder Versionsänderung im vorgesehenen Jarvis-Teilrelease.

## MediaHub SmolVLM2 Vision v0.1.3

- Keine Funktions- oder Versionsänderung im vorgesehenen Jarvis-Teilrelease.

## MediaHub Speech-to-Text v0.1.4

- Keine Funktions- oder Versionsänderung im vorgesehenen Jarvis-Teilrelease.

## MediaHub Voice Assistant v0.1.1

- Keine Funktions- oder Versionsänderung im vorgesehenen Jarvis-Teilrelease.

## Release-Umfang

- Auf GitHub neu gebaut: **MediaHub Interaktions-KI v0.1.18**.
- Alle anderen Plugin-Pakete werden unverändert aus einem vorherigen GitHub-Release übernommen und mit SHA256 geprüft.
- Die vollständige Plugin-Übersicht zeigt den gemeinsamen Katalogstand, nicht neu gebaute Pakete.

## Gemeinsamer Build- und Teststand

- Windows-Entwicklungsintegration: 2473 Tests, 81 Subtests, 4 übersprungen; keine Fehler laut V11-Integrationsbericht.
- Echte isolierte CPU-/CUDA-Inferenz und kontrollierter Rollback geprüft; 14B CUDA nicht praktisch abgenommen.
- Nulltest v1.0.31: 35 Offline-Prüfungen bestanden; echter Windows- und Online-Test nach Veröffentlichung offen.
- Speech-/Voice-Archive technisch vorhanden; ausgewiesene Rechteprüfung ist nicht abschließend. Keine Provider-Freigabe behauptet.
- Kein Release wurde in der Vorbereitung veröffentlicht.

## Release-Infrastruktur

- Der aktuelle reguläre Nulltest wird automatisch numerisch aus seinem Dateinamen ermittelt; DEV-Varianten werden nicht paketiert.
- Nulltest-Quellen werden unabhängig von Git-Zeilenenden reproduzierbar paketiert und mit SHA256 geprüft.
- Platzhalter bleiben im Katalog, aber nicht in den öffentlichen Release-Assets. Das Quellpaket enthält reguläre Voice-Quellen und eine eigene SHA256-Datei.

## Zusatzwerkzeug: MediaHub Plugin-Nulltest v1.0.31

- Separates ZIP-Asset `MediaHub_Plugin_Nulltest_v1.0.31.zip` mit SHA256-Prüfsumme.
- Enthaltenes Testskript: `MediaHub_Gemeinsamer_Nulltest_v1.0.31.ps1`.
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
- **MediaHub Interaktions-KI 0.1.18** – AI-Node API 1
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
release_plugins.cmd -Tag v0.5.37 -NoPush
```

Vollständiges Release:

```powershell
release_plugins.cmd -Tag v0.5.37
```

Alle Versions- und Paketnamen werden automatisch aus den jeweiligen
`plugins/*/plugin.json` und `ai_node_plugins/*/plugin.json` übernommen.
Der neueste reguläre Nulltest wird automatisch erkannt; seine Prüfsumme wird beim Build erzeugt.
Ein fehlgeschlagener, noch unveröffentlichter Tag kann mit dem bestehenden
Release-Assistenten über `--retry-failed-tag OLD_COMMIT` wiederaufgenommen werden.
Bereits veröffentlichte Tags und abweichende Remote-Refs bleiben unverändert.

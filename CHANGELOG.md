# Changelog

## v0.5.37 – Release-Vorbereitung

- Interaktions-KI 0.1.18: vier Qwen3-Modelle, geprüfter Modellwechsel und gezieltes Entfernen über den Windows Compute Node.
- Gemeinsamer Nulltest 1.0.31 mit Modellauswahl; lokaler Paketbau geprüft, Windows-/Online-Abnahme des neuen Nulltests offen.
- Unveränderte Plugin-Pakete behalten ihre Versionen. Speech-/Voice-Rechteprüfung bleibt unverändert offen.

## Integrationsstand 13.12.2026 (Release-Vorbereitung)

- Voice Assistant 0.1.0, Interaktions-KI 0.1.16, Speech-to-Text 0.1.4 und Python Runtime 0.1.4: reguläre Quellen vorbereitet. Gemeinsamer Nulltest v1.0.29 mit lokaler/GitHub-Auswahl übernommen. Alte private Tests sind keine Release-Assets.

## v0.5.35 – Release-Vorbereitung

- Release-Infrastruktur: reguläre Nulltest-Version automatisch ermitteln, LF/CRLF-unabhängiger Paketbau und aktuelle SHA256-Prüfung; Platzhalter vor öffentlicher Asset-Prüfung ausschließen; reguläre Voice-Quellen im Quellpaket. Explizite Wiederaufnahme unveröffentlichter fehlgeschlagener Tags mit Commit- und Ref-Prüfung.

- Sprachkette, Voice Assistant und Windows-Compute-Node-Anbindung; Zielversionen siehe RELEASE_NOTES_PENDING.md.
- Voice-Namenssperre entfernt; Lizenz- und DEV-Artefakt-Prüfungen bleiben aktiv.
- Gemeinsamer Nulltest v1.0.29 mit lokaler/GitHub-Quelle und Voice-Neustartprüfung im Quellcode übernommen; Windows-Abnahme offen.

## v0.5.5

### MediaHub KI-Assistent v4.9.0

- Semantic Query Pipeline, Input Quality Gate und sichere Online-Evidenzbewertung ergänzt.
- Persistenten Knowledge Graph, Graph-Reasoning und bestätigungsgebundenes Lernen integriert.
- Fingerprint-, Alias- und Visual-Knowledge-Verknüpfung erweitert.
- Vollständigen Visual-Intelligence-Block mit Smart Frames, Visual Fingerprint, Scene Signature, OCR-/Logo-Fusion sowie Intro-/Outro-Erkennung abgeschlossen.
- Optionalen, standardmäßig deaktivierten Online-Visual-Provider mit Freigabe- und Datenschutzsperre ergänzt.
- Analyse-Cache, Werkzeugerkennung und Integrationstests erweitert.

### Repository und Release

- Dokumentation, Release Notes und Plugin-Store-Katalog auf den aktuellen Stand gebracht.
- Entwicklerreste und lokale Laufzeitdaten aus dem Release-Stand ausgeschlossen.
- Build- und Testanweisungen aktualisiert.

## v0.3.0

### Neu

- GitHub-Grundstruktur für `MediaHub_Plugins`.
- Gemeinsame Komponenten unter `shared/`.
- Pluginspezifische Komponenten unter `plugins/<Pluginname>/`.
- Automatischer Build installierbarer `.mhplugin`-Pakete.
- SHA-256-Prüfsummen und internes Dateimanifest.
- GitHub-Release-Workflow ohne Setup- oder Portable-Paket.
- Kompatibilitätsbasis für MediaHub 1.0.3.

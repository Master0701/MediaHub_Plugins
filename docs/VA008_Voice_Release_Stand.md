# VA-008 – Voice Assistant: privater Entwicklungs- und Release-Stand

**Status: PRIVATE DEV / NICHT ZUR VEROEFFENTLICHUNG FREIGEGEBEN.**
Dieser Entwurf ist kein Release-Auftrag und kein Ersatz fuer die vorhandene
`RELEASE_NOTES_PENDING.md`. Bestehende Release-Notizen und Versionsnummern
anderer Plugins bleiben unveraendert. Erst nach vollstaendiger Freigabe den
zutreffenden Abschnitt in den vorhandenen Release-Assistenten uebernehmen.

## MediaHub-Plugins – Voice Assistant 0.1.0-dev
- Jarvis High und Medium, CPU und CUDA; Wake-Word Hey Jarvis und manuelle Aktivierung.
- Modellgruppen, private Plugin-Registrierung, Abhaengigkeiten und kontrollierte Entfernung.
- Gemeinsamer Nulltest v1.0.36: automatische WAV-Dateikette; kein Mikrofon- oder Hoertest erforderlich.
- VA-007n Fix 2: private Registrierung und Audio-Dateikette CPU/CUDA bestanden.
- VA-007o: native Piper-Lifecycle-Zuordnung CPU/CUDA, Ressourcenfreigabe,
  Desktop- und Web-Einstellungen; 100 Regressionstests laut Windows-Bericht bestanden.
- Neuer privater Paketkandidat: 35 Dateien; SHA256
  `a6abb78c0bd6c1b967a793910faa4ba204b7bfc4c0fa72d5338e04fcb8103833`.
  VA-008c Fix 1: Dieser Kandidat wurde auf beiden vorhandenen isolierten CPU-/CUDA-Nodes registriert, geladen und wieder entfernt; Worker und authentifizierter Status geprueft. Urspruenglicher Testbestand wiederhergestellt. Keine frische Runtime-Installation.

## MediaHub-AI-Node – Windows Compute Node
- Gemeinsame Ressourcenverwaltung und optionale CUDA-Sprachausgabe.
- Verwaltete Runtime, Modellgruppen, Status, Installations-/Entfernungsvorschau.
- Authentifizierte Remote-Statusabfrage; produktive Remote-Aenderungen bleiben gesperrt.
- Raspberry-Pi-Online-Installer unveraendert. Keine neue Release-Version festgelegt.

## MediaHub-Tools – geplanter gemeinsamer Release mediahub-tools
- Drei private, optionale Windows-Tool-Pakete: Piper CPU, Wake-Runtime, CUDA-Erweiterung.
- Bestehendes Python 3.12.10 verwenden; keine doppelte Python-Runtime.
- Zentraler Lizenzkatalog: 37 Wheel-Komponenten, 66 unterschiedliche Texte,
  80 Zuordnungen, 67 festgeschriebene Dateipruefsummen.
- Originalquellen, Revisionen und SHA256 fuer sieben Modelldateien im Katalog.
- Kein Upload, kein Mirror, keine Freigabe der direkten Modelldownloads.

## MediaHub – Hauptprogramm
- Tool-Manager: Runtime-Verwaltung. Voice-Modellstatus, Installationsplanung und
  privater Wartungsauftrag im bestehenden Windows-Compute-Node-Reiter der Plugin-Verwaltung
  fuer den ausgewaehlten Windows-Node; keine produktive Installation ueber die GUI.
- Keine neue Release-Version festgelegt.

## Freigabesperren und notwendige Abnahme
1. Rechte/Quellnachweise: Jarvis-Modelle und Trainingsdaten (CC BY-NC-SA/CC BY-NC-ND),
   Wake-Word-Modell und Hilfsmodelle, statischer eSpeak-Build/Quellbereitstellung,
   OpenBLAS/NumPy/SciPy-Buildherkunft, ONNX/CUDA und weitere Drittanbieterhinweise.
   Hash-Gleichheit ist keine Rechtefreigabe. Keine Herstelleranfragen versandt.
2. Nach belegter Freigabe Paket- und Modellkataloge, Release-Gates und Bootstrap-Pins
   gemeinsam aktualisieren. Private Kandidaten nicht einfach umbenennen oder hochladen.
3. VA-008a: 30 Quelldateien im privaten Nulltest-ZIP. VA-008b Fix 1: 98 Dateien im eigenstaendigen privaten Voice-Kit; CPU-/CUDA-Downloadplanung ohne Checkout, jedoch kein oeffentlicher Download. VA-008d: Core-Online-Einstieg und sieben veroeffentlichte Assets samt SHA256 aufgeloest. Kein stiller Rueckfall auf DEV-Pfade; vollstaendiger Online-Test weiterhin offen.
4. Aktualisierte Paketregistrierung im bestehenden isolierten Windows-Node ist bestanden (VA-008c Fix 1). Abschliessende Online-Nullinstallation CPU/CUDA ohne lokale Altarchive oder DEV-Eingabedatei bleibt offen. Keine erneuten Live-Mikrofon-/Hoerproben.
5. Produktiven Installations-/Deinstallationsablauf und Remote-Ausfuehrung erst nach
   Umsetzung und praktischer Pruefung freigeben. Status-/Vorschau-Tests sind kein Nachweis.
6. Vor echtem Release bestehende Assistenten verwenden; alle enthaltenen Plugin-Versionen
   und Aenderungen in Release-Notizen aktualisieren, Titel/Text aus aktuellem Stand
   erzeugen, Asset-Pruefsummen und Tag auf letzten Release-Commit pruefen.
   Keine Veroeffentlichung ohne ausdrueckliche Freigabe.

VA-008 ist ein privater Vorbereitungsstand, kein oeffentlicher Release und kein Nachweis
fuer eine bereits funktionierende eigenstaendige Online-Installation.

## VA-008a bis VA-008e – konsolidierter Stand

- VA-008a: drei vorhandene Runtime-Archive SHA256-geprueft und unveraendert. Separates
  Piper/eSpeak-Quellcode-Kandidatenarchiv (10 Dateien, 43,64 MB) erstellt;
  Vollstaendigkeit des korrespondierenden Quellcodes nicht nachgewiesen.
- VA-008c Fix 1: NVIDIA-Wheel-Inventar enthaelt Runtime-DLLs sowie Header und LIB-Dateien.
  cuDNN-9.10.2-Lizenz: https://docs.nvidia.com/deeplearning/cudnn/backend/v9.10.2/reference/eula.html
  Die Runtime-Weitergabe unter Bedingungen ist keine pauschale Erlaubnis zur
  Weitergabe der vollstaendigen unveraenderten Wheels.
- VA-008e: lokale Wartungsfunktionen im bestehenden ComputePluginInstaller:
  `install_voice_dev_local`, `activate_prepared_voice_dev`, `deactivate_voice_dev_local`.
  Vorbereitete Stores werden ohne erneute Installation verwendet. Die Entfernung
  laesst Runtime, Modelle und deren Referenzen bestehen; separate vorhandene
  Freigabeoperation bleibt erforderlich. Kein automatischer Node-Start, kein HTTP-
  Mutation-Endpunkt, keine produktive Freigabe. Die aufrufende lokale Wartung muss
  exklusiv sein und den Node tatsaechlich gestoppt haben.
- Release-Auftrag des Benutzers liegt vor. Bestehende Sperren unveraendert,
  kein Upload/Commit/Push. Versionsnummern und fremde parallele Release-Notizen
  nicht aendern. Erst nach Klaerung der konkreten Weitergabepflichten die
  vorhandenen Release-Assistenten mit ihren normalen Pruefungen verwenden.

## VA-008f - privater Remote-Wartungsauftrag

- Ein lokal freigegebener, zeitlich begrenzter Auftrag kann vom authentifizierten
  MediaHub-Client uebermittelt werden. Nur exakt der gepruefte private Kandidat,
  kein Upload fremder Dateien und keine beliebigen Pfade oder URLs.
- Ausfuehrung erst durch lokale Offline-Wartung mit realer Prozesspruefung und
  ausdruecklicher Freigabe. Aktivierung vorbereiteter Stores oder Entfernung
  unter Erhalt der Stores. Kein autonomes Stoppen/Neustarten.
- Produktions- und oeffentliche Release-Sperren bleiben bestehen; kein Nachweis
  einer vollautomatischen Remote-Installation.

- VA-008f Fix 1: DEV-Zugang im bestehenden PluginStorePanel (Windows Compute Node),
  nur fuer den dort ausgewaehlten gekoppelten Node. Der alte Voice-Dialogzugang im
  Tool-Center entfaellt; Runtime-Katalog und Tool-Manager bleiben unveraendert.
  Kein oeffentlicher Katalogeintrag und keine produktive Remote-Installation.

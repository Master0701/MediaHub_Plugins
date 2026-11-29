> Teststatus 24.11.2026: Interaktions-KI v0.1.13 CPU und CUDA mit nativer Node-/HTTPS-Werkzeugrunde erfolgreich; CUDA in drei Wiederholungen. PowerShell-5.1-Syntax und Nulltest-Build bestanden. `-DiagnoseAlle` und andere Pluginprofile noch nicht neu vollstaendig abgenommen.

# MediaHub Plugin-Nulltest – aktueller Entwicklungsstand (24.11.2026)

**Aktive Testdatei:** `MediaHub_Gemeinsamer_Nulltest_v1.0.25_BOM_DiagnoseAlle.ps1`.
Der Build und Release-Assistent waehlen automatisch das einzige Nulltest-Skript mit der hoechsten Versionsnummer aus. Es ist keine Auswahl-Datei erforderlich. Falls mehrere Skripte dieselbe hoechste Version tragen, wird der Build aus Sicherheitsgruenden gestoppt; in diesem Fall nur die tatsaechlich aktuelle Variante im Nulltest-Ordner belassen.

**Erfolgreich getestet am 24.11.2026:** Interaktions-KI v0.1.13 CPU mit HTTPS, nativer Node-/HTTPS-Tool-Calling-Runde, simuliertem Temperaturwerkzeug und vollstaendiger Bereinigung. Das ist ein Testnachweis fuer die BOM-Fix-Variante; die neu erweiterte `-DiagnoseAlle`-Fassung ist noch nicht unter Windows PowerShell 5.1 end-to-end abgenommen.

**Testschalter:** `-DiagnosePause` testet ausschliesslich Interaktions-KI CPU und wartet vor der Bereinigung auf `JA`. `-DiagnoseAlle` ergaenzt Logmarker fuer die ausgefuehrten Profile, ersetzt aber weder die eigentlichen Tests noch die Pause. `-Mode all -DiagnoseAlle` startet alle acht CPU-/CUDA-Profile, nicht nur ioBroker. Ohne Pause bleibt die automatische Bereinigung aktiv.

**Release-Paket:** `python build_plugins.py nulltest` erzeugt `release/MediaHub_Plugin_Nulltest_v1.0.25.zip` und `.sha256` mit dem aktiven PS1 und diesem README. `release_plugins.py` verwendet dieselbe Auswahl und erzeugt dynamische Release-Notizen. Die separat bearbeitbare `native_tool_calling_probe.py` ist nicht als dritte Datei im ZIP enthalten, weil sie in der PS1 eingebettet ist; Quelle und Einbettung bei kuenftigen Aenderungen synchron halten.

**Noch zu pruefen:** PowerShell-5.1-Syntax, neuer `-DiagnoseAlle`-Ablauf, Release-Asset-Test ohne Git-Push. Ein GitHub-Release darf erst nach ausdruecklicher Freigabe stattfinden.

---

# MediaHub Nulltest – BOM-Fix und optionale Gesamtdiagnose (24.11.2026)

Aktuelle vorgeschlagene Hauptdatei: `MediaHub_Gemeinsamer_Nulltest_v1.0.25_BOM_DiagnoseAlle.ps1`.
Die bisherige v1.0.25 bleibt unveraendert. Die neue Datei basiert auf der vom Benutzer erfolgreich getesteten UTF-8-BOM-Fix-Fassung.

**Bestaetigt:** Interaktions-KI CPU v0.1.13, native Node-/HTTPS-Tool-Calling-Runde mit simuliertem Werkzeug, anschliessende Bereinigung PASS (24.11.2026). Die neue optionale Diagnose fuer alle Plugins wurde noch nicht unter Windows PowerShell 5.1 oder mit echten Installationen getestet.

- Normaler Aufruf ohne `-DiagnosePause` fuehrt auch die HTTPS-Tool-Calling-Probe aus (drei Wiederholungen) und bereinigt automatisch.
- `-DiagnosePause` bleibt auf Interaktions-KI CPU beschraenkt (eine Wiederholung; Bereinigung erst nach JA).
- **Neu:** `-DiagnoseAlle` kann mit `-Mode all`, `-Mode cpu` oder `-Mode gpu` kombiniert werden. Fuer jedes ausgefuehrte Profil wird eine datensparsame `DIAG_ALLE`-Zusammenfassung aus dem vorhandenen Startprotokoll erzeugt. Sie enthaelt nur Marker (true/false), Exitcode und Profilname, keine Rohantworten, Passwoerter oder API-Schluessel. Marker sind keine zusaetzlichen PASS-Beweise.
- Die eigentlichen GLiNER-, SmolVLM2- und Speech-Testskripte, ihre Startargumente, Erfolgsbedingungen und Bereinigungsablaeufe bleiben unveraendert. `-DiagnoseAlle` ist **keine** allgemeine Pausefunktion.
- `native_tool_calling_probe.py` als Entwicklungsquelle behalten; der Nulltest enthaelt die Probe bereits eingebettet. Beide muessen bei spaeteren Aenderungen synchron gehalten werden.

Beispiel (Windows PowerShell 5.1):

```powershell
cls
powershell.exe -NoProfile -ExecutionPolicy Bypass -File ".\MediaHub_Gemeinsamer_Nulltest_v1.0.25_BOM_DiagnoseAlle.ps1" -Mode all -DiagnoseAlle
```

**Vor einem produktiven Ersatz:** PowerShell-5.1-Parser pruefen, dann mindestens einen kontrollierten Testlauf ausfuehren. Kein Build oder Release wurde erstellt.

---

# MediaHub Plugin-Nulltest v1.0.25

Aktueller Nulltest im Repository: `MediaHub_Gemeinsamer_Nulltest_v1.0.25_ToolCalling_Diagnose.ps1`.

## Start (Windows PowerShell)

```powershell
cls
powershell.exe -NoProfile -ExecutionPolicy Bypass -File ".\MediaHub_Gemeinsamer_Nulltest_v1.0.25_ToolCalling_Diagnose.ps1"
```

Die jeweils unterstuetzten Parameter mit `Get-Help` bzw. im Skriptkopf kontrollieren. Dieses Testwerkzeug ist kein installierbares Plugin.

## Teststand

- Der Benutzer hat die vorherigen CPU-/CUDA- und HTTPS-Tests der Interaktions-KI erfolgreich durchgefuehrt.
- Diese Uebernahme allein ist **kein** neuer erfolgreicher Nulltest.
- Die bisherigen historischen Testergebnisse und Hinweise folgen unten.

---
# MediaHub Plugin-Nulltest v1.0.8 – Interaktions-KI und Prozessbereinigung

Eigenstaendiges Windows-PowerShell-5.1-Testwerkzeug fuer frische Plugin-Installationen und echte API-/Inferenzpruefungen. **Kein installierbares `.mhaiplugin`.**

## Umfang

- GLiNER, SmolVLM2 Vision, Speech-to-Text und Interaktions-KI: jeweils CPU- und GPU/CUDA-Profil (insgesamt acht Varianten).
- Interaktions-KI: echte Chat-API-Anfrage mit technischem Backend-Nachweis (`backend_used`, `backend_verified`, `evidence`). Der angeforderte Modus allein zaehlt nicht als Beweis.
- Interaktions-KI: selbst gestartete Compute-Node-Prozessfamilie wird am Testende bereinigt, einschliesslich des zugehoerigen `llama-server.exe`-Prozesses. Fremde Prozesse duerfen nicht beendet werden.
- Getrennte isolierte Modell-Caches pro Plugin/Testprofil unter `_Isolierte_Modellcaches`; die vorhandene Pfad-/Reparse-Point-Schutzlogik bleibt erhalten.

## Voraussetzungen

Windows PowerShell 5.1, Internet, freier Speicherplatz, Schreibrechte in einem separaten Testordner. CUDA benoetigt NVIDIA-GPU und funktionierenden Treiber. Die im Skript konfigurierten Projektpfade sind `D:\eigenes program\MediaHub-Plugins` und `D:\eigenes program\MediaHub-AI-Node`. Release-Pakete und Compute-Node-EXE werden aus den vorhandenen Projekt-Builds bezogen; bei Bedarf fragt das Skript nach einem Build.

## Start

ZIP entpacken, im Ordner `plugin_nulltest` PowerShell oeffnen und ausfuehren:

```powershell
cls; powershell.exe -NoProfile -ExecutionPolicy Bypass -File ".\MediaHub_Gemeinsamer_Nulltest_v1.0.8_Prozessbereinigung.ps1" -Mode all
```

`-Mode cpu` bzw. `-Mode gpu` beschraenkt die Profile. `-TestRoot "D:\Testordner"` waehlt einen separaten Testordner; ohne Parameter erfolgt eine Rueckfrage. `-VideoPath` kann eine Testvideodatei vorgeben.

**Achtung:** Alte isolierte Test-Caches der betreffenden Plugins koennen innerhalb des ausgewaehlten Testordners gezielt geloescht werden. Nicht auf Produktivordner zeigen. Das Skript erstellt keine GitHub-Releases und aendert den Raspberry-Pi-Online-Installer nicht.

## Teststand

- 31.10.2026: Historischer Test der urspruenglichen sechs Varianten: 6/6 PASS.
- 08.11.2026: Nulltest-Durchlauf 13, Interaktions-KI v0.1.11: CPU PASS, CUDA PASS, echte Chat-Inferenz und technischer Backend-Nachweis; der Benutzer bestaetigte, dass sich die CMD-Fenster wieder schliessen.
- Fuer die uebrigen sechs Varianten ist mit genau dieser Skriptversion kein erneuter Gesamt-Durchlauf dokumentiert.
# Native Tool-Calling-Abnahme (gemeinsamer Stand v1.0.25)

Grundlage ist die vom Benutzer bestaetigte Datei unter
`D:\eigenes program\cheti sicherungs datein\2-1\Neuer Ordner\MediaHub_Gemeinsamer_Nulltest_v1.0.25_ToolCalling_Diagnose.ps1`.
Die zusammengefuehrte startbare Datei liegt hier im Repository; die Grundlage bleibt unveraendert.

Alle v1.0.25-Ablaufe fuer Installation, EXE-Auswahl, Benutzer-Einrichtung,
HTTPS-Anmeldung, API-Aktivierung/Schluessel/Modellliste, Firewall, CPU/CUDA,
Prozessbereinigung und Gesamtfehlerstatus bleiben erhalten. Die anderen
Plugin-Testskripte und Python-Setup-Helfer sind inhaltlich unveraendert.

Die bisherige einzelne HTTPS-Required-Probe wird durch eine gemeinsame native
Probe fuer Node und HTTPS ersetzt. Je drei Wiederholungen pruefen Required,
Named, None, Auto, normalen Chat und die Verarbeitung des ausschliesslich lokal
simulierten Messwerts 21,5 Grad Celsius. Keine echten ioBroker-Geraete werden
angesprochen. Jede Node-Antwort muss Worker-ID, backend_used, backend_verified
und evidence nachweisen; nach HTTPS wird das Backend erneut geprueft.

`native_tool_calling_probe.py` bleibt die bearbeitbare, isoliert getestete
Entwicklungsquelle und ist bytegleich im PS1 eingebettet. Zum Start ist allein
das gemeinsame PS1 erforderlich. Die Probe laeuft vor der bestehenden
API-Deaktivierung und Prozess-/Firewallbereinigung. Der API-Key wird ueber stdin
uebergeben, nicht als Prozessargument oder Datei. Die selbstsignierte
HTTPS-Testverbindung behaelt die isolierte v1.0.25-Zertifikatspolitik bei;
manuelle HTTPS-Proben validieren weiterhin das Zertifikat.

Start fuer beide Profile:

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "D:\eigenes program\MediaHub-Plugins\tools\dev\plugin_nulltest\MediaHub_Gemeinsamer_Nulltest_v1.0.25_ToolCalling_Diagnose.ps1" -Mode all
```

Der Test fragt nach dem separaten Testordner und der Compute-Node-EXE.
Interaktions-KI v0.1.13 wird aus dem lokalen release-Ordner bezogen.
Die ausgewaehlte Compute-Node-EXE muss den HTTPS-/API-Schluessel-Stand enthalten.
Die Vorbereitung ist kein Nachweis einer erfolgreichen echten CPU-/GPU-Inferenz;
den vollstaendigen Nulltest startet der Benutzer anschliessend selbst.

## Gezielte Fehlerdiagnose (24.11.2026)

Die Probe protokolliert ausschliesslich feste Diagnosefelder: Transport,
Teilpruefung/Wiederholung, HTTP-Status, Jobstatus, erlaubte finish_reason-Werte,
Tool-Anzahl, bekannten Testwerkzeugnamen, Schema-Ergebnis und Uebergabe/Verarbeitung
der simulierten 21,5 Grad. Fremde Namen, Antworttexte, Argumentwerte, Zugangsdaten
und rohe Fehlermeldungen werden nicht ausgegeben. Vom Plugin verworfene Rohantworten
sind am Node-/HTTPS-Endpunkt nicht verfuegbar; die Probe kennzeichnet dies explizit.

Nur gegen eine bereits laufende isolierte CPU-Test-Node (keine Installation):

```powershell
python -B "D:\eigenes program\MediaHub-Plugins\tools\dev\plugin_nulltest\native_tool_calling_probe.py" --backend cpu --node-no-auth --repetitions 1
```

`--node-no-auth` nur bei der isolierten Node mit deaktivierter Node-Authentifizierung
verwenden. Sonst weglassen; das Token wird verdeckt abgefragt. Fuer HTTPS zusaetzlich
`--api-url "https://<Node-IP>:8769/v1" --ca-file "<Zertifikat.pem>"` angeben;
der API-Key wird verdeckt abgefragt. Der gemeinsame Nulltest nutzt weiterhin seine
bereits vorhandene isolierte HTTPS-Konfiguration und Bereinigung.

Bei verworfener Modellantwort separat den bereits laufenden llama-server pruefen:

```powershell
python -B "D:\eigenes program\MediaHub-Plugins\tools\dev\plugin_nulltest\native_tool_calling_probe.py" --backend cpu --direct-llama --repetitions 1
```

Diese Direktprobe zeigt die Rohantwort-Metadaten ohne Inhalte, umgeht Plugin und
Web-Bridge und gilt nicht als CPU-/CUDA-Backend-Nachweis. Sie uebertraegt dieselben
Testwerkzeuge und Named-zu-Required-Abbildung, aber nicht den vom Plugin ergaenzten
Systemprompt. Ein Erfolg beweist deshalb nicht den Erfolg des gesamten Plugin-Pfads.
Nach abgeschlossener Bereinigung sind die Dienste gestoppt; die Probe startet sie
nicht selbst. Fuer CUDA bei bereits entsprechend gestarteter Node `--backend cuda`.

## Optionaler CPU-Diagnoselauf mit Pause

`-DiagnosePause` beschraenkt die Auswahl auf Interaktions-KI und erzwingt CPU,
auch wenn `-Mode all` oder `-Mode gpu` angegeben ist. Die vorhandenen
Installations-, Chat-, Backend-, HTTPS- und API-Pruefungen laufen weiter.
Die native Node-/HTTPS-Probe wird mit einer Wiederholung ausgefuehrt.
Danach wartet der Test auch bei einem Werkzeugfehler auf die Eingabe `JA`.
Bis dahin bleiben Node, llama-server, API und Test-Firewall fuer weitere
Pruefungen verfuegbar. Das vorhandene Startprotokoll enthaelt die DIAG-Ausgaben.
Erst `JA` fuehrt zur bisherigen Bereinigung; ein Fehler bleibt ein Fehler.
Bei frueherem Abbruch wird ebenfalls pausiert, sofern die eigene Node noch laeuft.
Ohne `-DiagnosePause` bleiben Auswahl, drei Wiederholungen und automatische
Bereinigung unveraendert. Das Diagnosefenster geoeffnet lassen und weitere
Pruefungen in einem zweiten PowerShell-Fenster ausfuehren.

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "D:\eigenes program\MediaHub-Plugins\tools\dev\plugin_nulltest\MediaHub_Gemeinsamer_Nulltest_v1.0.25_ToolCalling_Diagnose.ps1" -DiagnosePause
```


## Wiederaufnahme 2026-11-28: echter Admin-Chat

- Isolierte Installation: `D:\eigenes program\cheti sicherungs datein\iotest\interaktions_ki_v0.1.14\interaktions_ki_cpu_v0.1.14_20261125_180150_272`.
- Uebernahme und Neustart vor Unterbrechung erfolgreich; nicht wiederholen. Launcher 29448, Node 15692. Alle drei MEDIAHUB_TOOL_DIAGNOSTICS / CPU_TEST_PROFILE / CPU_MEMORY_TEST_PROFILE Variablen = 1.
- Runtime und Quelle identisch: plugin.py SHA256 `f58847514f2a5cd45ec71ba1d565383798b91f0628e368664fa1422bc6149a4b`; web_bridge.py `9d67adbc2e04fa769002c7b0a795d50d5a09dc953253ccbd047f1a9b83e66e99`.
- CPU-Testfrist 210 s, Bridge-Testfrist 360 s; 99 isolierte Tests bestanden. Default-Modellfrist 120 s unveraendert.
- Vorpruefung: keine Jobs, kein llama-Prozess, seit Neustart keine Modellanfrage. HTTPS-Ziel 192.168.1.56:8769.
- Naechster Schritt: genau ein echter Admin-chat:send im read-Modus ueber pushedAnswer; Frage 2 plus 2, keine Tools benoetigt, keine Schreibfreigaben. Vor weiteren Versuchen immer Logs/Jobs/Slotfreigabe pruefen. Keine automatischen Wiederholungen.

- Chat-Test gestartet: requestId `mediahub-read-1795884510157`, Shell-Session 88474. Nicht erneut senden, zuerst Ergebnis bzw. Logs pruefen. TLS vor Versand erfolgreich verifiziert.

### Abschluss 2026-11-28 17:51 MEZ

- Echter Admin-8.3.15-chat:send im read-Modus erfolgreich; pushedAnswer fuer `mediahub-read-1795884510157` nach 159.253 s: status done, content "2 plus 2 ist 4.", error null, eine Assistant-Nachricht, keine Werkzeugausfuehrung.
- Kein synthetischer Direktaufruf: vorhandener Admin-Provider, 27 echte Werkzeugdefinitionen und echter Systemprompt. Browserdarstellung selbst nicht beobachtet (Computer Use ausgeschlossen).
- Bridge-request_id `126c02a21eca4673a8c0e0d9d05f4dd1`; Modellstart 5.361 s, Modelltransport 153.667 s, HTTP 200, finish_reason stop, https_write_complete.
- Prompt 11038 Tokens, Promptverarbeitung 150.970 s / 73.11 Tokens/s, Ausgabe 9 Tokens / 2.658 s. Slot task 0 freigegeben, truncated=0.
- Abschliessend Jobs: completed=1, keine laufenden/wartenden/fehlgeschlagenen Jobs. Launcher 29448, Node 15692, llama 41156. Kein weiterer Modellversuch vorgesehen.
- Quellen/Runtime-Hashes und Testvariablen wie oben; kein erneutes Kopieren oder Neustarten bei Wiederaufnahme.
- Naechster Schritt: Benutzer kann dieselbe Frage im normalen Admin-Chat stellen; tatsaechliche Browserdarstellung noch separat bestaetigen. Kalter grosser Prompt braucht rund 2:40 Minuten; Erfolg belegt keine kurze Latenz und noch keinen echten mehrstufigen ioBroker-Werkzeugdialog.

### Wiederaufnahme: Datenbelege und Werkzeuglisten, 2026-11-28

- Untersuchung der echten Benutzeranfragen abgeschlossen. 18:13:39 und 18:21:55 Werkzeuglistenfragen: Modelltransport jeweils nach 210 s abgebrochen. llama task 52/819 generierten mindestens 378/390 Tokens bei ca. 1.89 t/s; keine abschliessenden Timing-/Cachewerte fuer abgebrochene Aufgaben vorhanden.
- Datenpunktfrage 18:17:30 -> get_states -> Ergebnis 18:18:07 -> Antwort 18:19:28. Vier IDs wurden fuer die Abfrage geraten, Werkzeug meldete exists=false; Antwort kennzeichnete sie einzeln als fehlend, behauptete aber im Titel fuenf vorhandene Datenpunkte. Unabhaengige Admin-getState-Pruefung bestaetigt 1 vorhanden / 4 fehlend. Keine privaten Werte hier speichern.
- Geraetefrage 18:20:08 -> list_devices -> Ergebnis 18:20:25 -> Antwort 18:21:41. Fuenf gelieferte Objekt-IDs existieren; enthalten Aliase, keine Garantie verschiedener physischer Geraete. DENON-Eingang ist Objektrolle media.input, Werkzeug klassifizierte ihn als socket. Produktive Adaptermetadaten nicht veraendert.
- Entwicklung: plugin.py SHA256 `6299a96d9897a6273576a8de8192e38faf173c2ee63182c7091d10adaf09bf55`; Tests SHA256 `0cb9fab239906ceedb568b2557e08e5a02cffdf6499d3b25f4bddbf3707a2d21`. 104 Tests bestanden, Syntax und diff --check OK.
- Eng begrenzte Werkzeuglistenfrage wird aus uebergebenen Definitionen beantwortet (kein Modell, kein vorgetaeuschter Backendnachweis); passende get_states-Ergebnisse mit fehlenden IDs erhalten wahrheitsgetreue Zusammenfassung. Zusaetzliche Promptregel: erst IDs suchen, dann lesen; keine physische Geraetezahl aus Aliasliste ableiten.
- Reale gespeicherte Problem-Payloads lokal mit verbotenem Modellstart geprueft: alle 27 Namen vorhanden; 1 lesbarer / 4 fehlende Zustaende korrekt; unter 2 ms. Keine neuen Modelltests.
- Noch NICHT in Runtime uebernommen. Bei Abschlusspruefung neue aktive Benutzeranfrage vorhanden; kein Neustart, keine Unterbrechung. Runtime weiterhin vorheriger 210/360-s-Stand, Profilvariablen zuletzt alle 1.
- Naechster Schritt: exklusive Nutzung und vollstaendiges Aufgabenende pruefen; fuer regulare Uebernahme ist Tray-Beenden noetig (Computer Use ausgeschlossen). Nur plugin.py kopieren, Hash pruefen, mit drei Variablen starten; dann Werkzeugliste und fehlenden Zustand begrenzt ueber echten Admin verifizieren. Promptregel ist noch keine bewiesene Garantie gegen geratenene IDs.

### Wiederaufnahme: Zeitstempel/ack, 2026-11-28

- Node zuletzt idle: completed=12, failed=2; letzte llama-Aufgabe 1313 freigegeben, keine laufenden Jobs. Kein Prozess unterbrochen.
- plugin.py erweitert: zugeordnete einzelne get_states-Ergebnisse werden deterministisch dargestellt, auch ohne fehlende IDs. Unix-Millisekunden per datetime/timedelta in explizites UTC umrechnen; nur vorhandene ts/lc ausgeben; ack ist kein Nachweis physischer Geraeteansteuerung; exists=false erhaelt keine Wert-/Zeit-/ack-Angaben. null bleibt vorhandener Nullwert.
- Regression 1795887147752 = 2026-11-28T17:32:27.752+00:00. 106 Tests bestanden, Syntax/diff --check OK.
- Quelle plugin.py SHA256 `977f3cc014ce6ca5fb8111b47677898f0f1de625e02e05e20d8e03730ce251a5`; Tests `ca03774cdcd477ff0a1468398dfa875f98aa66ae42ea5aef550d0a2127d9153a`. Noch NICHT uebernommen.
- Naechster Schritt: manueller regulaerer Tray-Abschluss der isolierten Node, danach Prozessende/Hashes pruefen, nur plugin.py kopieren und dieselbe EXE mit allen drei Testvariablen starten. Anschliessend echte Admin-Werkzeugliste und gemischte get_states-Abfrage; keine Zustandsaenderungen.

- Uebernahme erfolgt: Runtime-plugin.py 977f3cc014ce6ca5fb8111b47677898f0f1de625e02e05e20d8e03730ce251a5, Launcher 48928 mit allen drei Testvariablen gestartet. Prozessende zuvor nachgewiesen. Naechster Schritt: Bereitschaft/TLS pruefen, dann Werkzeugliste und gemischte Admin-Abfrage. Noch kein Chat gesendet.

- Echter Werkzeuglisten-Test erfolgreich: requestId mediahub-evidence-1795887802589, 0.319 s, done, alle 27 Definitionen, kein Modell. Gemischte Anfrage gestartet: mediahub-evidence-1795887802907, Shell-Session 94857; nicht erneut senden. Node 41372/Launcher 48928.

### Wiederaufnahme 2026-11-29: beide Admin-Tests abgeschlossen

- Keine Tests wiederholt. Ausstehende Shell-Session 94857 lieferte den Abschluss der am 28.11. gestarteten gemischten Abfrage: done, kein Fehler, 181.845 s, Rollen assistant/tool/assistant, ein Werkzeugschritt.
- Werkzeugliste zuvor erfolgreich nach 0.319 s: 27 reale Definitionen, keine Modellgenerierung.
- Gemischte Abfrage: get_states tatsaechlich erzeugt, passendes Werkzeugergebnis eingegangen, abschliessende Darstellung deterministisch aus Werkzeugdaten. Zwei lesbare und eine fehlende ID korrekt getrennt. Zeitstempel UTC korrekt umgerechnet, fehlende Metadaten nicht ergaenzt, ack ohne Behauptung physischer Ansteuerung. Details privater Werte nicht hier protokollieren.
- Bridge IDs: f3fa871240a141ba8114eaf8252b71e9 (Katalog); 71e9c95a27674ec6a58f8011dc545980 (Aufruf); d77c5e51da894f4ea4b0f6ed30bcf92f (Ergebnis). Alle HTTP 200, vollständig ueber Admin-Push empfangen. Modelltransport 175.794 s, Start 5.577 s.
- Istzustand: Launcher 48928, Node 41372, kein llama-Prozess in aktueller Aufnahme. Drei Jobs completed, keine laufenden/wartenden/fehlgeschlagenen Jobs. Alle drei Testvariablen weiterhin 1.
- Quelle/Runtime identisch: plugin.py 977f3cc014ce6ca5fb8111b47677898f0f1de625e02e05e20d8e03730ce251a5; auto_server.py 191c5400cad0a60ccca4dd484cfd76b53a4c4a317a28612581d7ea5dd06d607a; web_bridge.py 9d67adbc2e04fa769002c7b0a795d50d5a09dc953253ccbd047f1a9b83e66e99.
- Kein weiterer Test erforderlich fuer diesen Auftrag. Nullwert-Unterscheidung durch Regressionstests abgedeckt, kein realer Nullzustand erzeugt. Browserdarstellung nicht visuell beobachtet. Offene Grenzen: kalter Prompt langsam; allgemeine Modellaussagen ausserhalb der eng begrenzten belegbasierten Antworten nicht generell abgesichert.


### Wiederaufnahme 2026-11-29: dynamische Werkzeugauswahl vorbereitet

- Neue 504-Ursache belegt: Node 57880 (Launcher 61532) ohne alle drei Testvariablen; Start 12:19:23. Zwei fehlgeschlagene Jobs 12:20:02/12:22:34, Modelltransport jeweils 120 s. llama-log: vier Slots, 40960 Kontexttokens, Abbruch noch waehrend Prefill, Aufgaben 0/5 danach freigegeben. Kein Beleg einer Stage-1-Transportregression; CPU-Profil war deaktiviert.
- Ist-Runtime und urspruengliche Quelle waren identisch: plugin.py 80e8cf3f6fe51eafadf0aabd2d261fce6f97b09ba62afc5a597bcfb7172ca044; web_bridge.py 8db7064b3ebe8a96c275c4002dfaefe4608ee6c7df835d1c37d0eb2d8ef2167f; auto_server.py 191c5400cad0a60ccca4dd484cfd76b53a4c4a317a28612581d7ea5dd06d607a.
- Entwicklung plugin.py: konservative Aufgaben-Gruppen; unklare Aufgaben behalten Vollkatalog. Lokale implementierte mediahub_load_tools-Operation macht nur bereits angebotene Schemas verfuegbar, keine externe Aktion; maximal eine Nachladung innerhalb gleicher Transportfrist und CPU-Sperre. Explizite Auswahl/required/named/none bleiben erhalten. Systemprompt und Historie nicht gekuerzt. Keine neuen festen Antworten.
- 117 isolierte Tests bestanden (21.504 s); Syntax OK. Quellhash plugin.py 974e7bd7d6daa51e429acc421b7153dc911e1e21dcf0072687777c6517775d44; test_native_tools.py 4664f0ab649d57ae77c85f744c2c3f6fcd86e660cc10ffdfd58893e09a549db7.
- Vorhandene Systemstatus-Payloads ohne Modellaufruf vermessen: 27 -> 11 ioBroker-Schemas plus lokaler Schema-Lader; Definitions-JSON 19714 -> 8565 Bytes. Noch KEINE neue Laufzeit-/Tokenmessung. Systemprompt 20751 Zeichen bleibt vollstaendig erhalten; dadurch begrenzte Einsparung. Promptcache bleibt aktiv; Schema-Reihenfolge stabil.
- Noch NICHT in Runtime uebernommen. Letzte Kontrolle: 0 aktive Jobs, kein llama, keine bestehenden Node-Port-Verbindungen. Keine Modellanfragen in dieser Phase.
- Naechster Schritt: Benutzer beendet ausschliesslich isolierte Node regulaer im Tray, Computer Use weiter ausgeschlossen. Danach Ende/Quell- und Zielhashes pruefen, ausschliesslich plugin.py synchronisieren, dieselbe EXE mit TOOL_DIAGNOSTICS=1, CPU_TEST_PROFILE=1 und CPU_MEMORY_TEST_PROFILE=1 starten (jeweils MEDIAHUB_-Praefix). Prozessumgebung und tatsaechliche llama-Parameter verifizieren. Erst danach begrenzte Chat/Systemstatus/Katalog/Lesen/Mehrstufen-Tests, HTTPS/Auth. Keine produktiven Zustandsaenderungen, keine Builds.

- Runtime-plugin.py 974e7bd7d6daa51e429acc421b7153dc911e1e21dcf0072687777c6517775d44 nach vollstaendigem Prozessende kopiert/hashgeprueft. Launcher 52436, Node 52220; alle drei Testvariablen im Prozess = 1. HTTPS-Zertifikat voll geprueft, /models ohne Auth 401, mit Auth 200.
- Einfacher HTTPS-Chat ohne Werkzeuge erfolgreich: 6.993 s inkl. Modellstart, 95 Prompt-/9 Ausgabetokens, HTTP 200, vollstaendig empfangen, Antwort 2 plus 2 ist 4. llama 37836 mit threads4/batch8/parallel1/ctx16384/cache-ram0/cache-prompt/no-context-shift tatsaechlich nachgewiesen. Prompt 0.907 s, Generierung 0.645 s. Nach Start zeitweise wenig verfuegbarer RAM; Paging-Messung fuer Folgeversuch aktiviert.
- Echter Systemstatus-Admin-Test gestartet, requestId mediahub-routing-1795954061287, Shell-Session 39121. NICHT wiederholen; erst Ergebnis und Slotende pruefen. Nur read, keine approvals/autoApprove. Naechste fehlende Tests: Katalog, reale Zustandsabfrage (mehrstufig), Fehlerfaelle bereits Mock-geprueft.

- Erster dynamischer Systemstatus-Test mediahub-routing-1795954061287 beendet: 102.875 s, HTTP 200, Admin done, 8100 Prompt-/13 Ausgabetokens, aber NUR Text-JSON fuer system_info; kein nativer Werkzeugaufruf, keine Statusdaten gelesen. Daher semantisch noch nicht erfolgreich, nicht als fertiger Systemtest werten. Prefill 99.288 s/8097 neue Tokens, Cache 3, Generierung 3.387 s. Systemweite harte Seiteneinlesungen gemessen (Spitzen 2140 Page Reads/s, 46620 Pages Input/s), Commit max 40.476 GB; keine eindeutige Zuordnung ausschliesslich zu llama moeglich. llama RSS max3658 MiB; min verfuegbar591 MiB.
- Neue kleine Korrektur in Entwicklung: natives Format explizit verlangen; exakt als Text beschriebenen angebotenen Aufruf niemals direkt ausfuehren, sondern maximal eine Modell-Formatkorrektur unter derselben Frist/Sperre. Explizite JSON-Beispielanfragen ausgenommen. Schema-Nachladung und Formatkorrektur teilen sich ein einziges Zusatzrundenbudget. Bei wieder falschem Format eindeutiger Fehler. Katalog/Systemprompt beim Formatversuch cache-stabil halten.
- Noch NICHT in Runtime uebernommen; Runtime weiterhin plugin.py 974e7bd7d6daa51e429acc421b7153dc911e1e21dcf0072687777c6517775d44, Node52220/Launcher52436/llama37836. Keine Anfrage unterbrochen. Fuer Uebernahme regulaeres Tray-Beenden noetig. Danach Systemstatus einmal erneut und die noch fehlenden Katalog/Lesen/Mehrstufen-Tests ausfuehren. Einfacher Chat/HTTPS/Auth bereits erfolgreich, nicht wiederholen.

- Zweite Uebernahme nach regulaerem Ende erfolgreich: Runtime plugin.py 89ed57a705d60533d9c05cf2edf3d155dbb0cbd92ceeac3ed94222d659975974. 119 Tests bestanden, Syntax/diff OK. Launcher 18324 mit allen drei Variablen gestartet. Naechster Schritt Bereitschaft und neuer einmaliger Status-Test; vorheriger Test war semantisch unvollstaendig.

- Status-Test nach Formatkorrektur gestartet: mediahub-routing-1795954436966, Shell-Session 71198. Nicht erneut senden. Node55096/Launcher18324, Testvariablen verifiziert; HTTPS ready. Auf regulären Abschluss warten.

- Status-Test mediahub-routing-1795954436966 erfolgreich: 145.625 s, Admin done, assistant/tool/assistant, ein echter system_info-Aufruf. Beide HTTP-Antworten200, Ergebniszuordnung bestaetigt. Runde1: 8140 Prompt/16 Ausgabe, Prefill98.298 s/Gen4.039 s. Runde2:8247 Prompt/132 Ausgabe, Cache8136, nur111 neue Tokens (2.475 s), Gen35.649 s. Keine Format-Nachladung noetig. CPU-Profil real verifiziert; llama50604, Node55096/Launcher18324.
- Systemstatus-Antwort vorhanden; numerische Semantik nicht pauschal garantiert: Werkzeug cpu_load=0.92 ohne Einheit wurde vom Modell als92% bezeichnet; ohne Quellbeleg der Einheit ist diese Umrechnung nicht belastbar. instances=39 wurde als aktiv bezeichnet, Feld allein belegt nicht deren Gesundheitsstatus. Keine Daten/Adapter veraendert.
- Werkzeugliste mediahub-routing-1795954625730 erfolgreich0.211 s, echte27 angebotene Namen, keine Modell-/Werkzeugausfuehrung (vorhandene Metadatendarstellung).
- Abschliessende gemischte Zustandsabfrage gestartet: mediahub-routing-1795954647293, Shell-Session79521. NICHT wiederholen. Ausschliesslich drei bereits verwendete IDs lesen; keine Zustandsaenderung. Nach Abschluss Werte/fehlend/ts/ack pruefen, finale Hashes/Jobs dokumentieren und keine weitere Entwicklungsstufe beginnen.


### Abschluss 2026-11-29: CPU-Routing und echte Admin-Tests

- Geaendert in diesem Auftrag: plugin.py, tests/test_native_tools.py und diese bestehende Dokumentation. Fremde Stage-1-Aenderungen erhalten. web_bridge.py/auto_server.py in diesem Auftrag nicht geaendert; kein Build, keine Konfigurations-/Geraete-/Zustandsaenderungen.
- 119 isolierte Tests bestanden (21.493 s), Python-Syntax und git diff --check OK. Mock-Abdeckung: konservative Gruppen, unbekannte Aufgaben/Tools, Schema-Nachladung, Autorisierungsgrenzen, gleichbleibende Frist/Sperre, begrenzte Formatkorrektur, explizite JSON-Beispiele, required/named/none, deaktivierte Diagnose; bisherige HTTPS/Auth/Timeout/Konkurrenz/fehlende IDs/null/ts/ack-Regressionsfaelle weiterhin bestanden. Fehlende Tools und Timeouts bewusst nicht am echten System provoziert.
- Echte Messungen: einfacher Chat ohne Tools 6.993 s (inkl.Start); Systemstatus nach Korrektur145.625 s inklusive zwei Modellrunden und echtem system_info-Ergebnis; Werkzeugliste0.211 s; gemischte Zustandsabfrage16.625 s mit echtem get_states, zugeordnetem Ergebnis und vorhandener belegbasierter Darstellung. Alle finale HTTP200, Admin done, vollstaendiger Push-Empfang. Browserdarstellung nicht visuell beobachtet.
- Vorher: Systemstatus zweimal120-s-Timeout noch beim Prefill mit deaktivierten Testprofilen. Neuer Statusprompt8140 statt vorher etwa12000 Tokens, 11 statt27 ioBroker-Schemas (zusaetzlich ein lokal implementierter Schema-Lader). Auswahl-JSON19714 ->8565Bytes. Keine Behauptung reiner Routing-Beschleunigung: Startprofil und Cachezustand unterscheiden sich ebenfalls.
- Zustandstest:8160 Prompttokens, Cache8095, 65 neu verarbeitet in2.087 s; 50 Ausgabetokens in14.179 s; Modelltransport16.291 s. Frueher181.845 s mit kaltem groesseren Prompt, daher KEIN kontrollierter identischer Kaltstartvergleich. Zustandsantwort: zwei echte vorhandene Werte samt ts/ack und eine fehlende ID, alle Darstellungspruefungen bestanden. Kein erfundener Zeitstempel fuer fehlende ID, ack ohne physische Erfolgsaussage.
- Werkzeugrunde inklusive Admin/Netzwerk-Overhead: system_info0.522 s, get_states0.144 s (Differenz HTTP-write_complete -> tool_result_received, keine isolierte Werkzeug-CPU-Zeit).
- Systemweite Messung beim Status: RAM verfuegbar min716.7MiB, llama-RSS max3671.9MiB, Commit max40.403GB, CPU-Spitze77.9%, PageReads max3776.93/s, PagesInput max41658.36/s. Paging umfasst auch andere Prozesse/dateigestuetzte Seiten und beweist nicht allein Auslagerung der Modellgewichte. Bei get_states min543.6MiB verfuegbar, CPUmax60.9%, Commit40.498GB. Keine anderen Prozesse veraendert.
- Grenzen: Einheiten-/Bedeutungsinterpretation allgemeiner Modellantworten bleibt fehleranfaellig (cpu_load=0.92 und instances=39 siehe oben). Systemprompt mit allen Sicherheits-/Bestätigungsregeln unverkuerzt; globale Verkürzung ohne Herkunftsvertrag nicht sicher. Schema-Nachladung und Formatkorrektur durch Mocktests belegt, im erfolgreichen echten Dialog nicht erforderlich. Unklare Anfragen behalten alle Tools und koennen weiterhin langsam sein. Fristen unveraendert: CPUtest210s/Bridge360s, sonst120/180s. Kein unbeschraenktes Retry.
- Final: fuenf Jobs completed, keine aktiven/fehlgeschlagenen Jobs im neuen Lauf. Letzter llama-task153 freigegeben, truncated0. Node55096/Launcher18324/llama50604 laufen; CPU-Zugang durch aufeinanderfolgende erfolgreiche Auftraege nachgewiesen. Prozessumgebung alle drei Testvariablen1. SHA256 Quelle/Runtime identisch: plugin.py89ed57a705d60533d9c05cf2edf3d155dbb0cbd92ceeac3ed94222d659975974; auto_server.py191c5400cad0a60ccca4dd484cfd76b53a4c4a317a28612581d7ea5dd06d607a; web_bridge.py8db7064b3ebe8a96c275c4002dfaefe4608ee6c7df835d1c37d0eb2d8ef2167f.
- Keine weiteren Tests oder Entwicklungsstufen starten. Testinstallation bleibt aktiv. Bei spaeterer Wiederaufnahme zuerst Prozesse/Jobs/Hashes pruefen. Normaler EXE-Doppelklick uebernimmt die Testvariablen NICHT automatisch: kontrollierter Neustart muss sie erneut im Startprozess setzen; keine systemweiten Variablen geaendert.

Startkommando nur fuer einen spaeter freigegebenen Neustart, nachdem die eigene Node regulaer beendet und Exklusivitaet geprueft ist:

```powershell
$env:MEDIAHUB_TOOL_DIAGNOSTICS = '1'
$env:MEDIAHUB_CPU_TEST_PROFILE = '1'
$env:MEDIAHUB_CPU_MEMORY_TEST_PROFILE = '1'
$mediaHubTestRoot = 'D:\eigenes program\cheti sicherungs datein\iotest\interaktions_ki_v0.1.14\interaktions_ki_cpu_v0.1.14_20261125_180150_272'
Start-Process -FilePath (Join-Path $mediaHubTestRoot 'MediaHub-Compute-Node.exe') -WorkingDirectory $mediaHubTestRoot -WindowStyle Hidden
```


### 2026-11-29: CPU/GPU-Schemaabweichung, ausschliesslich Entwicklungspruefung

- Aktive GPU-Installation: interaktions_ki_v0.1.13/interaktions_ki_gpu_v0.1.13_20261129_140444_039, Node38800/Launcher59472/llama58156. Kein Neustart, keine Anfrage, kein Build/Installation. Vorhandenes CUDA-Log:29/29 Layer ausgelagert.
- Alle vier gemeinsamen Quelldateien sind byteidentisch mit funktionierender CPU-Runtime: plugin.py4c11040b34af3e0050335756b0908c64e9aef47d6f9a928efb6c1e2a75dbb72e; tool_protocol.py7e37d109108d959a14627f72252e7ae6b8ce1813db39b1900496133a8f369c39; auto_server.py2e8ffdbe5ea84794a3f5720a481d830b88f3fc68c5f9337d65d32bfe876c49be; web_bridge.py8db7064b3ebe8a96c275c4002dfaefe4608ee6c7df835d1c37d0eb2d8ef2167f.
- GPU-Hashes abweichend: plugin.pycf9c21ab4103c26e14aa0d56169fff38d2dc5a2e7035b5da588c50871275cb71; tool_protocol.py2f053590dfee5517b45b36f6e94b33e6b120201f7c9dbe4ada93ba3e5a80c239; auto_server.py8bd1dd0b8ddf9f1fc09cfa6cc6f77093f20133800d0242d2e443ef022811678a; web_bridge.pye1cc6de7ac5074211b715b1c37b6640546321d045d5ee4f0986df4d8fbd2bc87. GPU-plugin hat keine _route_tools-Funktion.
- Exakter Offline-Nachweis am bereits zuvor aus realem Admin8.3.15-Request erfassten system_info-Schema: {"type":"object","properties":{},"$schema":"http://json-schema.org/draft-07/schema#"}. Alter installierter GPU-Validator lehnt mit Nicht unterstuetztes Werkzeug-Schema ab; nur $schema entfernt -> akzeptiert. Gemeinsamer Validator akzeptiert beide. Alte Bridge validiert vor Jobanlage und ordnet ValueError HTTP400 zu; kein CUDA-Inferenzfehler. Die alte GPU-Bridge speichert den vollstaendigen abgelehnten Request nicht, daher ist die erste fehlerhafte Position im letzten gesamten27er-Request nicht nachtraeglich belegt. Keine neue Chatfrage zur Reproduktion ausgeloest.
- Keine Laufzeitkorrektur im Repository erforderlich: die CPU-Korrekturen sind bereits gemeinsamer CPU/CUDA-Code. Validierung NICHT gelockert oder deaktiviert; CPU-Dauerprofil/CUDA-Startlogik byteunveraendert.
- Geaendert nur tests/test_native_tools.py und diese vorhandene Dokumentation. Neue realistische system_info-Regression durch Bridge und gemockten Worker fuer cpu/cuda, inklusive Erhalt des Originalschemas, unbekannte Keywords->HTTP400 ohne Job, falsche Argumenttypen/Metadaten abgelehnt. Explizite CPU-Startwerte und CUDA-Optionen bleiben erhalten.
- Baseline119 Tests hatte bereits7 Fehlpruefungen durch veraltete Opt-in-Erwartungen gegen das inzwischen vorhandene CPU-Dauerprofil. Erwartungen gezielt auf CPU210s/Batch8/Slot1/Kontext16384/Cache-RAM0 angepasst; CUDA120s und unveraenderte CUDA-Argumente bleiben geprueft. Danach122 Tests in21.556s bestanden, Python-Syntax und diff --check OK.
- CPU- und GPU-Installationshashes abschliessend unveraendert. Noch KEINE Behebung im laufenden GPU-Prozess behaupten: dieser verwendet weiterhin den alten Validator. Naechster erforderlicher separater Schritt ist spaeter die kontrollierte Aktualisierung der GPU-Installation auf den gemeinsamen Stand; nicht Teil dieses Auftrags. Kein Raspberry-Installer, keine Pakete oder Katalogdateien bearbeitet.

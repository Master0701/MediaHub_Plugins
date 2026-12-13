# Voice Assistant – third-party review ledger (DEV, not release approval)

These are the preliminary declarations from the existing Voice Assistant README and tested DEV profiles, not an independent legal or upstream audit. No third-party binaries, Python distributions, ONNX models, audio samples or runtime directories are included in this package.

| Component | Source | Declared license / status |
|---|---|---|
| Piper 1.9.0 | https://github.com/OHF-Voice/piper1-gpl ; https://pypi.org/project/piper-tts/1.9.0/ | GPL-3.0 per DEV README; exact distribution terms, source and notices to verify |
| openWakeWord 0.6.0 | https://github.com/dscripka/openWakeWord ; https://pypi.org/project/openwakeword/0.6.0/ | Apache-2.0 per DEV README; exact distribution and notices to verify |
| Hey Jarvis | https://github.com/dscripka/openWakeWord/releases | CC BY-NC-SA 4.0 per DEV README; individual model hashes, feature-model terms and attribution to verify |
| Jarvis High | https://huggingface.co/ufozone/piper-de_DE-jarvis-high | CC BY-NC-SA 4.0 per DEV README; model/config hashes, provenance and rights to verify |
| Jarvis Medium | https://huggingface.co/ufozone/piper-de_DE-jarvis-medium | CC BY-NC-SA 4.0 per DEV README; model/config hashes, provenance and rights to verify |
| ONNX Runtime, NumPy and transitive wheels | exact installed versions and wheel provenance to collect | pending; no blanket redistribution permission |

Python Runtime, Speech-to-Text and Interaktions-KI retain their own licenses, installers and runtime lifecycle. No duplicate provider packages are embedded here. The first-party plugin's MIT declaration is carried forward from plugin.dev.json, consistent with the existing first-party AI-node plugin license text.

Before release: verify exact versions, official upstream sources, each component's original license and copyright/NOTICE text, source obligations for copyleft distributions, model attribution and redistribution rights; integrate required notices in the central repositories and the existing release check. Do not redistribute restricted/unclear assets. Larger redistributable runtime ZIP assets belong in the existing `Master0701/MediaHub_Tools` mechanism, with version, platform, SHA256 and original sources/notices, only after rights review. Direct official-source downloads require explicit approval; no implicit acceptance or downloads at plugin start. No Raspberry Pi changes.


<!-- VA-007f MODEL SOURCES BEGIN -->

## Voice Assistant: festgeschriebene Modellquellen (VA-007f)

Modelle sind getrennte optionale Komponenten. Originalanbieter und deklarierte Lizenzen werden hier dokumentiert; die Lizenz des Programmcodes gilt nicht automatisch fuer die Modellgewichte. Keine Modellveraenderungen durch MediaHub.

Jarvis High / Medium: ufozone; CC BY-NC-SA 4.0 laut Modellkarten. Nichtkommerzielle Nutzung; bei erlaubter Weitergabe Namensnennung, Lizenzlink, Aenderungshinweis und ShareAlike fuer Bearbeitungen beachten. Keine zusaetzliche Rechtefreigabe durch MediaHub.

Lizenz: https://creativecommons.org/licenses/by-nc-sa/4.0/

### jarvis-high

Anbieter: ufozone; Originalseite: https://huggingface.co/ufozone/piper-de_DE-jarvis-high

Festgeschriebene Modellkarte: https://huggingface.co/ufozone/piper-de_DE-jarvis-high/blob/61f75d450b256556ae48f0d7b5b2faa43ccfe93e/README.md

- `tts/jarvis-high/model.onnx` (113800453 Bytes): https://huggingface.co/ufozone/piper-de_DE-jarvis-high/resolve/61f75d450b256556ae48f0d7b5b2faa43ccfe93e/model.onnx
  SHA256: `48a2a52159cf285addde3a316da1633dcf8e10075468b45543945a3278ad2233`; Lizenzangabe: CC-BY-NC-SA-4.0.
- `tts/jarvis-high/config.json` (7650 Bytes): https://huggingface.co/ufozone/piper-de_DE-jarvis-high/resolve/61f75d450b256556ae48f0d7b5b2faa43ccfe93e/config.json
  SHA256: `612000f3db0317bc9040a59be25a0e02df85e2fc79b880ae5bbbcc46ab967feb`; Lizenzangabe: CC-BY-NC-SA-4.0.

### jarvis-medium

Anbieter: ufozone; Originalseite: https://huggingface.co/ufozone/piper-de_DE-jarvis-medium

Festgeschriebene Modellkarte: https://huggingface.co/ufozone/piper-de_DE-jarvis-medium/blob/73dc3f53340f644e9db765e237bc061930779553/README.md

- `tts/jarvis-medium/model.onnx` (63122309 Bytes): https://huggingface.co/ufozone/piper-de_DE-jarvis-medium/resolve/73dc3f53340f644e9db765e237bc061930779553/model.onnx
  SHA256: `e85ba11fefe3e75f378838ae296d094ae19a957cf7301c02ae8397a833903a26`; Lizenzangabe: CC-BY-NC-SA-4.0.
- `tts/jarvis-medium/config.json` (7652 Bytes): https://huggingface.co/ufozone/piper-de_DE-jarvis-medium/resolve/73dc3f53340f644e9db765e237bc061930779553/config.json
  SHA256: `08aae63047b948527cd378ebbd2bddc108e8c2a094aad5b8545fade7bd81350b`; Lizenzangabe: CC-BY-NC-SA-4.0.

### wake-feature-models

Anbieter: dscripka / openWakeWord; Originalseite: https://github.com/dscripka/openWakeWord/releases/tag/v0.5.1

Release v0.5.1; zugehoeriger Tag-Commit: 1eec2158c5c54150ac5f4c15065adacb1003b1e7

- `embedding_model.onnx` (1326578 Bytes): https://github.com/dscripka/openWakeWord/releases/download/v0.5.1/embedding_model.onnx
  SHA256: `70d164290c1d095d1d4ee149bc5e00543250a7316b59f31d056cff7bd3075c1f`; Lizenzangabe: UNRESOLVED.
- `melspectrogram.onnx` (1087958 Bytes): https://github.com/dscripka/openWakeWord/releases/download/v0.5.1/melspectrogram.onnx
  SHA256: `ba2b0e0f8b7b875369a2c89cb13360ff53bac436f2895cced9f479fa65eb176f`; Lizenzangabe: UNRESOLVED.

### hey-jarvis

Anbieter: dscripka / openWakeWord; Originalseite: https://github.com/dscripka/openWakeWord/releases/tag/v0.5.1

Release v0.5.1; zugehoeriger Tag-Commit: 1eec2158c5c54150ac5f4c15065adacb1003b1e7

- `hey_jarvis_v0.1.onnx` (1271370 Bytes): https://github.com/dscripka/openWakeWord/releases/download/v0.5.1/hey_jarvis_v0.1.onnx
  SHA256: `94a13cfe60075b132f6a472e7e462e8123ee70861bc3fb58434a73712ee0d2cb`; Lizenzangabe: CC-BY-NC-SA-4.0.

### Weitere Originalnachweise

- Trainingsdatensatz: https://huggingface.co/datasets/ufozone/piper-de_DE-jarvis/tree/58930ec71eeda079abd6e6adb52ccf15ee8cbc65 (CC BY-NC-ND 4.0 laut Dataset-Karte; Rechtekette nicht separat bestaetigt).
- Basis: https://huggingface.co/Thorsten-Voice/Piper/tree/2c11851a427461f4e6a14b5c389386ffb0b01bc7 (MIT laut Metadaten).
- Dataset-Lizenz: https://creativecommons.org/licenses/by-nc-nd/4.0/
- OpenWakeWord Code: https://github.com/dscripka/openWakeWord/tree/1eec2158c5c54150ac5f4c15065adacb1003b1e7 (Apache-2.0); vortrainierte Modelle laut README CC BY-NC-SA 4.0; genaue Lizenz der beiden Hilfsartefakte nicht abschliessend nachgewiesen.
- Offene Nachweise: https://github.com/dscripka/openWakeWord/issues/338 und https://github.com/dscripka/openWakeWord/issues/348 .

Bereitstellungskonzept: Originalquellen statt eigener Modell-Mirrors. Verweise sind keine automatische Download- oder Weitergabefreigabe. Oeffentliche automatische Bereitstellung, Buendelung und kommerzielle Nutzung bleiben bis zur jeweiligen Rechtepruefung gesperrt. Lokale DEV-Modelle bleiben unveraendert. Keine Lizenzanfragen versendet; fehlende Nachweise bleiben dokumentiert.

<!-- VA-007f MODEL SOURCES END -->

<!-- VA-007j CUDA BEGIN -->

## VA-007j: optionale private Piper-CUDA-Runtime

Separates Windows-x64-venv, keine Buendelung in Plugin oder Release. CPU/Wake bleiben unabhaengig.
ONNX Runtime GPU: https://github.com/microsoft/onnxruntime/tree/v1.20.0 (MIT laut Projekt; zusaetzliche Notices pruefen).
NVIDIA: https://docs.nvidia.com/cuda/eula/index.html ; https://developer.nvidia.com/cudnn ; https://docs.nvidia.com/deeplearning/cudnn/ .
Die genauen Lizenz-/Redistributionsbedingungen der einzelnen Wheels muessen vor oeffentlicher Bereitstellung geprueft werden.
Die Hashes stammen aus dem erfolgreichen privaten VA-007i.1-Fix1-Test, keine Weitergabefreigabe.

- `nvidia_cublas_cu12-12.6.4.1-py3-none-win_amd64.whl` (434535301 Bytes), SHA256 `9e4fa264f4d8a4eb0cdbd34beadc029f453b3bafae02401e999cf3d5a5af75f8`; Original: https://pypi.org/project/nvidia-cublas-cu12/12.6.4.1/
- `nvidia_cuda_runtime_cu12-12.6.77-py3-none-win_amd64.whl` (891773 Bytes), SHA256 `86c58044c824bf3c173c49a2dbc7a6c8b53cb4e4dca50068be0bf64e9dab3f7f`; Original: https://pypi.org/project/nvidia-cuda-runtime-cu12/12.6.77/
- `nvidia_cudnn_cu12-9.10.2.21-py3-none-win_amd64.whl` (692992268 Bytes), SHA256 `c6288de7d63e6cf62988f0923f96dc339cea362decb1bf5b3141883392a7d65e`; Original: https://pypi.org/project/nvidia-cudnn-cu12/9.10.2.21/
- `nvidia_cufft_cu12-11.3.0.4-py3-none-win_amd64.whl` (199356881 Bytes), SHA256 `6048ebddfb90d09d2707efb1fd78d4e3a77cb3ae4dc60e19aab6be0ece2ae464`; Original: https://pypi.org/project/nvidia-cufft-cu12/11.3.0.4/
- `nvidia_curand_cu12-10.3.7.77-py3-none-win_amd64.whl` (55783873 Bytes), SHA256 `6d6d935ffba0f3d439b7cd968192ff068fafd9018dbf1b85b37261b13cfc9905`; Original: https://pypi.org/project/nvidia-curand-cu12/10.3.7.77/
- `onnxruntime_gpu-1.20.0-cp312-cp312-win_amd64.whl` (279686161 Bytes), SHA256 `7b217354ce20911405b9599e73c9fbbfe63047a95289efe72f53e611cf1688af`; Original: https://pypi.org/project/onnxruntime-gpu/1.20.0/
- `nvidia_nvjitlink_cu12-12.6.85-py3-none-win_amd64.whl` (161908572 Bytes), SHA256 `e61120e52ed675747825cdd16febc6a0730537451d867ee58bee3853b1b13d1c`; Original: https://pypi.org/project/nvidia-nvjitlink-cu12/12.6.85/

Die formale Piper-Metadatenabhaengigkeit zu onnxruntime wird im CUDA-venv ausschliesslich durch onnxruntime-gpu ersetzt. Andere pip-check-Fehler blockieren.
<!-- VA-007j CUDA END -->

<!-- VA-007j.1 CUDA LICENSES BEGIN -->
Central original license texts: MediaHub-Tools `licenses/voice-runtime/catalog.json` (37 wheels; 67 pinned files including catalog). The seven CUDA wheels retain their individual pinned sources and terms. No redistribution clearance; all existing DEV gates remain in force.
<!-- VA-007j.1 CUDA LICENSES END -->

<!-- MEDIAHUB RELEASE LICENSES 20261212 BEGIN -->
## Aktuelle Voice-/Speech-/Interaktions-KI-Fremdlizenzen

Die Windows-Runtime-Fremdlizenzen, Originalquellen, Versionsangaben, SHA256 und Originaltexte werden zentral in [MediaHub_Tools / THIRD_PARTY_LICENSES.md](https://github.com/Master0701/MediaHub_Tools/blob/main/THIRD_PARTY_LICENSES.md) geführt. Die Originaltexte der Voice-Runtime stehen in [licenses/voice-runtime/catalog.json](https://github.com/Master0701/MediaHub_Tools/blob/main/licenses/voice-runtime/catalog.json); die Speech-Wheel-Nachweise stehen in [licenses/speech-runtime/catalog.json](https://github.com/Master0701/MediaHub_Tools/blob/main/licenses/speech-runtime/catalog.json). Fremde Runtime-Binärdateien oder Modelle erhalten durch die eigene Plugin-Lizenz keine zusätzliche Freigabe. Windows- und Raspberry-Pi-Lizenzbestände bleiben getrennt. Ungeklärte Rechte: Originalquelle und ausdrücklicher Vorbehalt; keine ungeprüfte Spiegelung.



| Modell | Originalquelle | Deklaration / Hinweis |
|---|---|---|
| Jarvis High | https://huggingface.co/ufozone/piper-de_DE-jarvis-high | Laut lokalem Modellkatalog CC BY-NC-SA 4.0; Datensatzherkunft, Rechte und Einwilligung nicht abschließend belegt. |
| Jarvis Medium | https://huggingface.co/ufozone/piper-de_DE-jarvis-medium | Laut lokalem Modellkatalog CC BY-NC-SA 4.0; dieselben Vorbehalte. |
| Jarvis-Trainingsdatensatz | https://huggingface.co/datasets/ufozone/piper-de_DE-jarvis | Abweichende Datensatz-/Modellbedingungen sind kein Nachweis eines Rechtsverstoßes und kein Nachweis einer Erlaubnis. |
| Hey Jarvis | https://github.com/dscripka/openWakeWord/releases/tag/v0.5.1 | Vortrainierte Modelle: CC BY-NC-SA 4.0 laut Projekt; Namensnennung, nichtkommerziell, Weitergabe unter gleichen Bedingungen bei Bearbeitung. |
| Wake-Feature-Dateien | https://github.com/dscripka/openWakeWord/releases/tag/v0.5.1 ; https://github.com/dscripka/openWakeWord/issues/338 | Exakte Lizenz der beiden ONNX-Artefakte nicht abschließend belegt; nur Originalquelle dokumentieren. |
| Whisper tiny | https://huggingface.co/Systran/faster-whisper-tiny/tree/d90ca5fe260221311c53c58e660288d3deb8d356 | Herausgeber deklariert MIT auf der Modellseite; Original-Lizenz des konkreten Snapshots mitliefern und Herkunft bestätigen. |
| Whisper medium | https://huggingface.co/Systran/faster-whisper-medium/tree/08e178d48790749d25932bbc082711ddcfdfbc4f | Herausgeber deklariert MIT auf der Modellseite; Original-Lizenz des konkreten Snapshots mitliefern und Herkunft bestätigen. |
| Qwen3-1.7B Q8_0 | https://huggingface.co/Qwen/Qwen3-1.7B-GGUF | Herausgeber deklariert Apache-2.0; genaue Herkunft der lokal verwendeten Quantisierung und Revision 90862c4 anhand des Originalarchivs bestätigen. |
<!-- MEDIAHUB RELEASE LICENSES 20261212 END -->

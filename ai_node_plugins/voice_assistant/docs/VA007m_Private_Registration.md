# VA-007m: private Voice package integration

The existing candidate builder, `plugin.package.dev.json`, package stage `inspection_only`, release gates and public install refusal are retained. The candidate contains source only. No public install or publication permission is introduced.

## Local private test lifecycle

- Use a dedicated fresh test Node runtime below the configured development work directory, with `plugins` directly beneath it, not the existing working Node runtime.
- Build the private candidate with the existing `MediaHub_VoicePackageRegression.py --build-candidate` mode; verify its SHA256.
- Install the existing three dependency plugins through their normal installer before Voice; their minimum versions are checked again by the private registration method and the loader.
- With Node stopped and explicit private noncommercial acknowledgment, prepare the bundle with `prepare_voice_dev_bundle` (optional `model_groups`, default all three). `bind_voice_dev_bundle` selects the verified managed layout; `register_voice_private_candidate` checks package and dependency manifests and records the exact package snapshot. The private loader requires an explicit matching `MEDIAHUB_COMPUTE_RUNTIME` and Python without bytecode generation (`-B` / `PYTHONDONTWRITEBYTECODE=1`). No microphone or dialogue is started by package registration.
- Group selection is `jarvis-high`, `jarvis-medium`, `wake`. A voice's ONNX/config pair and all three wake files are indivisible. `change_voice_dev_model_groups` requires a stopped, unbound, exclusively owned store, exact pins and exact ownership snapshot; supply only sources for additions. It does not modify the runtime. Missing, changed, shared and unknown files are not removed.
- Unbind, call `unregister_voice_private_candidate` with approval and stopped Node, then use the existing `release_voice_dev_bundle` with explicit retention choice to release references. The public generic uninstall is refused for the inspection candidate.
- The complete live loader/worker/GUI test and online distribution are NOT established by the private source/fixture tests. Remote changes are not exposed; the existing remote status/plan API remains read-only. License approval and public release remain blocked. The existing DEV runtime remains untouched.

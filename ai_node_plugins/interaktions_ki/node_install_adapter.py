"""Approved local-only installation of llama.cpp runtime and GGUF model.

Both archives must be explicitly supplied and independently checksum-pinned.
No downloads, catalog assumptions, or implicit consent.
"""
from __future__ import annotations
import hashlib
import json
import importlib.util
import os
from pathlib import Path
import re

class InteraktionsKIInstallError(RuntimeError):
    pass

MODEL_FILES = {'qwen3_1_7b_q8_0': 'Qwen3-1.7B-Q8_0.gguf', 'qwen3_4b_q4_k_m': 'Qwen3-4B-Q4_K_M.gguf', 'qwen3_8b_q4_k_m': 'Qwen3-8B-Q4_K_M.gguf', 'qwen3_14b_q4_k_m': 'Qwen3-14B-Q4_K_M.gguf'}
LEGACY_MODEL = "qwen3_1_7b_q8_0"

_PREFIX = "MEDIAHUB_INTERAKTIONS_KI_"
_FIELDS = ("ARCHIVE", "SHA256", "TARGET", "MODEL_ARCHIVE", "MODEL_SHA256", "MODEL_TARGET")

def _validate_input(name: str, value: str) -> None:
    if name.endswith("SHA256") and not re.fullmatch(r"[0-9a-fA-F]{64}", value):
        raise InteraktionsKIInstallError(f"Ungueltige Pruefsumme: {name}")
    if name.endswith("TARGET"):
        target = Path(value)
        if not target.is_absolute() or target == Path(target.anchor):
            raise InteraktionsKIInstallError(f"Installationsziel ungueltig: {name}")
    if name.endswith("ARCHIVE"):
        archive = Path(value)
        if not archive.is_file() or archive.suffix.lower() != ".zip":
            raise InteraktionsKIInstallError(f"Lokales ZIP fehlt: {name}")

def _digest(path: str) -> str:
    with Path(path).open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def _resolve_local_catalog(model_id: str = LEGACY_MODEL) -> dict[str, str]:
    """Resolve pinned local packages; never download or install here."""
    import json
    import shutil
    tools_root = os.environ.get("MEDIAHUB_TOOLS_ROOT", "").strip()
    if not tools_root:
        raise InteraktionsKIInstallError(
            "MEDIAHUB_TOOLS_ROOT fehlt (Pfad zum MediaHub-Tools-Repository)"
        )
    root = Path(tools_root).resolve()
    manifest_path = root / "packages" / "interaktions-ki" / "current" / "manifest.json"
    if not manifest_path.is_file():
        raise InteraktionsKIInstallError("MediaHub-Tools-Manifest fehlt: " + str(manifest_path))
    data = json.loads(manifest_path.read_text(encoding="utf-8-sig"))
    if data.get("tool") != "interaktions-ki" or data.get("installation") != "local-only-explicit-approval":
        raise InteraktionsKIInstallError("Unbekanntes oder nicht freigegebenes Tool-Manifest")
    profile = os.environ.get(_PREFIX + "PROFILE", "auto").strip().lower()
    if profile not in {"auto", "cpu", "cuda"}:
        raise InteraktionsKIInstallError("Ungueltiges Installationsprofil")
    if profile == "auto":
        profile = "cpu"
        # CUDA only when NVIDIA tooling actually reports a usable device.
        if shutil.which("nvidia-smi"):
            import subprocess
            try:
                result = subprocess.run(
                    ["nvidia-smi", "--query-gpu=name", "--format=csv,noheader"],
                    capture_output=True, text=True, timeout=8, check=False,
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)
                )
                if result.returncode == 0 and result.stdout.strip():
                    profile = "cuda"
            except (OSError, subprocess.TimeoutExpired):
                pass
    runtime = data.get("runtime") or {}
    packages = runtime.get("packages") or {}
    chosen = packages.get(profile)
    if model_id not in MODEL_FILES:
        raise InteraktionsKIInstallError("Unbekanntes KI-Modell")
    models = data.get("models")
    model = models.get(model_id) if isinstance(models, dict) else (data.get("model") if model_id == LEGACY_MODEL else None)
    if not isinstance(chosen, dict) or not isinstance(model, dict):
        raise InteraktionsKIInstallError("Runtime- oder Modellpaket fehlt im Manifest")
    archive_root = root / "tools" / "interaktions-ki"
    def archive(item: dict) -> str:
        filename = item.get("package")
        if not isinstance(filename, str) or not re.fullmatch(r"[A-Za-z0-9_.-]+\.zip", filename):
            raise InteraktionsKIInstallError("Ungueltiger Paketname im Manifest")
        return str(archive_root / filename)
    target_root = Path(os.environ.get("MEDIAHUB_COMPUTE_RUNTIME") or
                       (Path.home() / ".mediahub" / "compute_node"))
    return {
        "ARCHIVE": archive(chosen), "SHA256": str(chosen.get("sha256") or ""),
        "MODEL_ARCHIVE": archive(model), "MODEL_SHA256": str(model.get("sha256") or ""),
        "TARGET": str(target_root / "plugin_runtimes" / "interaktions_ki" / ("llama_" + profile)),
        "MODEL_TARGET": str(target_root / "plugin_runtimes" / "interaktions_ki" / "models" / model_id),
    }

def prepare_runtime(manifest: dict, package_root: Path, *, approved: bool,
                    pinned_tools: dict | None = None) -> dict:
    if manifest.get("id") != "mediahub.interaktions_ki" or approved is not True:
        raise InteraktionsKIInstallError("Plugin-ID oder Installationsfreigabe ungueltig")
    if not isinstance(pinned_tools, dict) or pinned_tools.get("profile_selected") not in {"cpu", "cuda"}:
        raise InteraktionsKIInstallError("Bestaetigter Tool-Snapshot fehlt; direkte Installation gesperrt.")
    items = pinned_tools.get("packages") or {}
    if not isinstance(items, dict) or not all(isinstance(items.get(k), dict) for k in ("runtime", "model")):
        raise InteraktionsKIInstallError("Bestaetigter Runtime-/Modell-Snapshot unvollstaendig.")
    target_root = Path(os.environ.get("MEDIAHUB_COMPUTE_RUNTIME") or
                       (Path.home() / ".mediahub" / "compute_node"))
    profile = pinned_tools["profile_selected"]
    model_id = pinned_tools.get("model_id", LEGACY_MODEL)
    if not isinstance(model_id, str) or model_id not in MODEL_FILES:
        raise InteraktionsKIInstallError("Unbekanntes KI-Modell")
    config = {
        "ARCHIVE": str(items["runtime"].get("path") or ""),
        "SHA256": str(items["runtime"].get("sha256") or ""),
        "MODEL_ARCHIVE": str(items["model"].get("path") or ""),
        "MODEL_SHA256": str(items["model"].get("sha256") or ""),
        "TARGET": str(target_root / "plugin_runtimes" / "interaktions_ki" / ("llama_" + profile)),
        "MODEL_TARGET": str(target_root / "plugin_runtimes" / "interaktions_ki" / "models" / model_id),
    }
    missing = [field for field, value in config.items() if not value]
    if missing:
        raise InteraktionsKIInstallError("Runtime UND Modell muessen konfiguriert sein: " + ", ".join(missing))
    for field, value in config.items():
        _validate_input(field, value)
    if Path(config["TARGET"]).resolve() == Path(config["MODEL_TARGET"]).resolve():
        raise InteraktionsKIInstallError("Runtime- und Modellziel duerfen nicht identisch sein")
    if Path(config["TARGET"]).resolve().is_relative_to(Path(config["MODEL_TARGET"]).resolve()) or Path(config["MODEL_TARGET"]).resolve().is_relative_to(Path(config["TARGET"]).resolve()):
        raise InteraktionsKIInstallError("Installationsziele duerfen nicht ineinander liegen")
    # Check BOTH independently pinned archives before any filesystem mutation.
    for archive_field, sha_field in (("ARCHIVE", "SHA256"), ("MODEL_ARCHIVE", "MODEL_SHA256")):
        if _digest(config[archive_field]).lower() != config[sha_field].lower():
            raise InteraktionsKIInstallError("SHA-256-Pruefung fehlgeschlagen: " + archive_field)
    manager_file = Path(package_root) / "safe_install.py"
    if not manager_file.is_file():
        raise InteraktionsKIInstallError("Installationsmodul fehlt")
    spec = importlib.util.spec_from_file_location("mediahub_interaktions_ki_safe_install", manager_file)
    if spec is None or spec.loader is None:
        raise InteraktionsKIInstallError("Installationsmodul nicht ladbar")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    # Validate both archive structures BEFORE modifying either target.
    module.preflight_local_archive(
        archive_path=config["ARCHIVE"], expected_sha256=config["SHA256"], model=False)
    checked_model = module.preflight_local_archive(
        archive_path=config["MODEL_ARCHIVE"], expected_sha256=config["MODEL_SHA256"], model=True)
    if "model_id" in pinned_tools and checked_model["entry"] != MODEL_FILES[model_id]:
        raise InteraktionsKIInstallError("GGUF-Dateiname entspricht nicht dem ausgewaehlten Modell")
    # Compare installed files with the independently SHA-pinned ZIPs before
    # reusing either target. A pre-existing directory is never trusted by name.
    runtime_existing = module.inspect_installed_archive(
        archive_path=config["ARCHIVE"], expected_sha256=config["SHA256"],
        target_dir=config["TARGET"], model=False)
    model_existing = module.inspect_installed_archive(
        archive_path=config["MODEL_ARCHIVE"], expected_sha256=config["MODEL_SHA256"],
        target_dir=config["MODEL_TARGET"], model=True)
    for label, state in (("Runtime", runtime_existing), ("Modell", model_existing)):
        if state["exists"] and not state["ready"]:
            raise InteraktionsKIInstallError(
                label + "-Ziel ist vorhanden, aber nicht identisch mit dem "
                "bestaetigten Paket; keine Ueberschreibung: " + state["root"]
                + " (" + state["error"] + ")")
    # Check both existing targets BEFORE installing anything. Existing verified
    # files remain untouched, even on partial/repeated installations.
    for field in ("TARGET", "MODEL_TARGET"):
        Path(config[field]).parent.mkdir(parents=True, exist_ok=True)
    if model_existing["ready"]:
        model_status = model_existing
    else:
        model_status = module.install_local_model_archive(
            archive_path=config["MODEL_ARCHIVE"], expected_sha256=config["MODEL_SHA256"],
            target_dir=config["MODEL_TARGET"], confirmed=True)
    if runtime_existing["ready"]:
        runtime_status = runtime_existing
    else:
        try:
            runtime_status = module.install_local_archive(
                archive_path=config["ARCHIVE"], expected_sha256=config["SHA256"],
                target_dir=config["TARGET"], confirmed=True)
        except Exception as exc:
            raise InteraktionsKIInstallError(
                "Runtime-Installation fehlgeschlagen; Modell vorhanden unter "
                + str(model_status["root"]) + "; keine automatische Loeschung. Ursache: "
                + str(exc)) from exc
    # Persist only the explicitly approved profile after both installations pass.
    # The worker validates the files again before allowing automatic startup.
    binary = Path(config["TARGET"]) / "llama-server.exe"
    model_file = Path(model_status["model"])
    if not binary.is_file() or not model_file.is_file():
        raise InteraktionsKIInstallError("Installierte llama-Runtime oder Modell fehlt")
    settings_dir = target_root / "plugin_runtimes" / "interaktions_ki"
    settings_dir.mkdir(parents=True, exist_ok=True)
    settings_file = settings_dir / "launch_config.json"
    switch_pending = False
    if settings_file.is_file() and "model_id" in pinned_tools:
        previous = json.loads(settings_file.read_text(encoding="utf-8-sig"))
        switch_pending = (previous.get("model_id", LEGACY_MODEL) != model_id
                          or previous.get("profile") != profile
                          or (settings_dir / "pending_model.json").exists())
        if switch_pending:
            settings_file = settings_dir / "pending_model.json"
    staged = settings_file.with_suffix(".json.tmp")
    try:
        staged.write_text(json.dumps({"schema": 1, "approved": True,
            "profile": profile, **({"model_id": model_id, "model_file": model_file.name}
                               if "model_id" in pinned_tools else {})}, indent=2) + "\n", encoding="utf-8")
        staged.replace(settings_file)
    finally:
        staged.unlink(missing_ok=True)
    return {**runtime_status, "model_status": model_status,
            "model": model_status["model"], "model_id": model_id, "model_load_verified": False,
            "requires_runtime_health_check": True, "switch_pending": switch_pending}

"""Transactional activation primitive; caller must hold exclusive node maintenance.
No automatic deletion of previously installed models.
"""
import json
import os
import tempfile
from pathlib import Path
from node_install_adapter import MODEL_FILES, LEGACY_MODEL


def atomic_write(path, data):
    fd, name = tempfile.mkstemp(dir=path.parent, prefix='.model-switch-')
    try:
        with os.fdopen(fd, 'wb') as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(name, path)
    finally:
        Path(name).unlink(missing_ok=True)


class ModelRollbackError(RuntimeError):
    """Previous configuration restored, but service recovery not verified."""


def activate_pending(root, *, stop, verify, maintenance):
    """verify(config) must start and infer on exact model, returning True.
    maintenance is the existing exclusive maintenance context manager.
    """
    base = Path(root) / 'plugin_runtimes/interaktions_ki'
    active = base / 'launch_config.json'
    pending = base / 'pending_model.json'
    with maintenance:
        previous = active.read_bytes()
        candidate = pending.read_bytes()
        config = json.loads(candidate)
        model_id = config.get('model_id')
        if (not isinstance(model_id, str) or model_id not in MODEL_FILES
                or config.get('model_file') != MODEL_FILES[model_id]
                or config.get('schema') != 1 or config.get('approved') is not True
                or config.get('profile') not in ('cpu', 'cuda')):
            raise ValueError('Ungueltige Modellwechsel-Konfiguration')
        model = base / 'models' / model_id / MODEL_FILES[model_id]
        if not model.is_file():
            raise FileNotFoundError(model)
        previous_config = json.loads(previous)
        stop()
        try:
            atomic_write(active, candidate)
            if verify(config) is not True:
                raise RuntimeError('Modell-Inferenz nicht bestaetigt')
        except BaseException as activation_error:
            stop_error = None
            try:
                stop()
            except Exception as exc:
                stop_error = exc
            finally:
                atomic_write(active, previous)
            try:
                if stop_error is not None:
                    raise stop_error
                if verify(previous_config) is not True:
                    raise RuntimeError('Bisheriges Modell antwortet nicht')
            except Exception as recovery_error:
                raise ModelRollbackError(
                    f'Modellwechsel fehlgeschlagen: {activation_error}; '
                    f'Wiederanlauf nicht bestaetigt: {recovery_error}'
                ) from recovery_error
            raise
        pending.unlink()
        return {'model_id': model_id, 'model_load_verified': True,
                'previous_model_id': json.loads(previous).get('model_id', LEGACY_MODEL)}

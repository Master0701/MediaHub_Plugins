import json
from pathlib import Path
from unittest.mock import patch
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import plugin
from node_install_adapter import MODEL_FILES, LEGACY_MODEL


def test_activation_uses_exact_model_and_rolls_back(tmp_path):
    root = tmp_path
    base = root / 'plugin_runtimes/interaktions_ki'
    base.mkdir(parents=True)
    new = 'qwen3_8b_q4_k_m'
    for mid in (LEGACY_MODEL, new):
        path = base / 'models' / mid / MODEL_FILES[mid]
        path.parent.mkdir(parents=True)
        path.write_bytes(b'GGUF')
    active = base / 'launch_config.json'
    pending = base / 'pending_model.json'
    def config(mid):
        return dict(schema=1, approved=True, profile='cpu', model_id=mid, model_file=MODEL_FILES[mid])
    active.write_text(json.dumps(config(LEGACY_MODEL)))
    pending.write_text(json.dumps(config(new)))
    handler = plugin.create_handler({'plugin_path': root / 'plugins/mediahub.interaktions_ki'})
    # Exercise the actual activation hook, replacing only the inference transport.
    import pytest
    with patch.object(plugin, 'stop_owned'), patch.object(plugin.voice_server, 'stop'), patch.object(plugin, 'configured_mode', return_value='cpu'), patch.object(plugin, 'ensure_running', side_effect=RuntimeError('test transport unavailable')):
        with pytest.raises(RuntimeError):
            handler.activate_model_under_maintenance()
    assert json.loads(active.read_text()) == config(LEGACY_MODEL)
    assert pending.exists()

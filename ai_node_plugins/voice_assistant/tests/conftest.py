"""Expose the pinned AI-Node shared modules to Voice integration tests only."""

import os
from pathlib import Path

import shared


def pytest_configure():
    root = Path(__file__).resolve().parents[3]
    node = Path(os.environ.get("MEDIAHUB_AI_NODE_SOURCE", str(root.parent / "MediaHub-AI-Node"))).resolve()
    node_shared = node / "shared"
    if not (node_shared / "node_activity.py").is_file():
        raise RuntimeError(f"AI-Node shared/node_activity.py missing: {node}")
    if str(node_shared) not in shared.__path__:
        shared.__path__.append(str(node_shared))

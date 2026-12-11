#!/usr/bin/env python3
"""Entrypoint único do FortiAudit SaaS Modular (v3) — 100% local em 127.0.0.1:8000."""

import os
from pathlib import Path
import sys

ROOT_DIR = Path(__file__).resolve().parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

import uvicorn


def main() -> None:
    host = os.environ.get("FORTIAUDIT_HOST", "127.0.0.1")
    port = int(os.environ.get("FORTIAUDIT_PORT", "8000"))
    reload_flag = os.environ.get("FORTIAUDIT_RELOAD", "0") == "1"
    uvicorn.run(
        "backend.main:app",
        host=host,
        port=port,
        reload=reload_flag,
        app_dir=str(ROOT_DIR),
    )


if __name__ == "__main__":
    main()

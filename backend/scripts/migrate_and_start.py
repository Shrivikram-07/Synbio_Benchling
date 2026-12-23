"""
Production startup entrypoint for single-command container hosts (e.g. Render).

1. Runs cluster-safe advisory-locked Alembic migrations (`0001` -> head).
2. Replaces this process with `uvicorn` (PID 1) bound to `0.0.0.0:${PORT:-8000}`
   so SIGTERM shuts down cleanly and no shell quoting issues occur.
"""
import asyncio
import os
import sys

BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

from scripts.run_migrations import main as run_migrations_main


def main() -> int:
    rc = asyncio.run(run_migrations_main())
    if rc != 0:
        return rc

    port = os.environ.get("PORT", "8000").strip() or "8000"
    print(f"Starting uvicorn on 0.0.0.0:{port} ...", flush=True)
    os.execvp(
        "uvicorn",
        ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", port],
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

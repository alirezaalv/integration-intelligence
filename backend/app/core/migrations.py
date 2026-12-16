from __future__ import annotations

from pathlib import Path

from app.core.config import get_settings

BACKEND_DIR = Path(__file__).resolve().parents[2]


def upgrade_head() -> None:
    from alembic.config import Config

    from alembic import command

    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
    cfg.set_main_option("sqlalchemy.url", f"sqlite:///{get_settings().app_db_path}")
    command.upgrade(cfg, "head")

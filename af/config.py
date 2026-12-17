"""Configuracion leida de variables de entorno (y de .env en local)."""
import os
import pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent


def load_env_file(path=None):
    """Carga un .env sin pisar variables ya definidas en el entorno."""
    path = pathlib.Path(path or ROOT / ".env")
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


class Config:
    def __init__(self, env=None):
        env = dict(os.environ if env is None else env)
        g = lambda k, d="": env.get(k, d) or d

        self.fl_key1 = g("FIRELOAD_KEY1")
        self.fl_key2 = g("FIRELOAD_KEY2")

        self.tg_api_id = int(g("TELEGRAM_API_ID", "0"))
        self.tg_api_hash = g("TELEGRAM_API_HASH")
        self.tg_session = g("TELEGRAM_SESSION")
        self.tg_session_file = g("TELEGRAM_SESSION_FILE")
        target = g("TELEGRAM_TARGET", "me").strip().lower()
        self.tg_target = "me" if target in ("", "me", "self", "saved") else int(target)

        self.work_dir = pathlib.Path(g("WORK_DIR") or pathlib.Path(os.environ.get("TEMP", "/tmp")) / "anime-fireload")
        self.registry_path = pathlib.Path(g("REGISTRY_PATH") or ROOT / "data" / "registry.json")

        self.max_uploads = int(g("MAX_UPLOADS_PER_RUN", "2"))
        self.max_renews = int(g("MAX_RENEW_PER_RUN", "30"))
        self.max_checks = int(g("MAX_CHECKS_PER_RUN", "300"))
        self.renew_after_days = int(g("RENEW_AFTER_DAYS", "50"))
        self.max_file_size = int(g("MAX_FILE_SIZE", str(2 ** 31)))

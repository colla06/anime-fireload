"""Registro en disco (JSON) con guardado atomico."""
import json
import os
import pathlib
import tempfile

DEFAULT = {"version": 1, "items": {}, "folders": {}, "skipped": {}}


class Registry:
    def __init__(self, path):
        self.path = pathlib.Path(path)
        self.data = json.loads(json.dumps(DEFAULT))
        if self.path.exists():
            loaded = json.loads(self.path.read_text(encoding="utf-8"))
            for k in DEFAULT:
                if k in loaded:
                    self.data[k] = loaded[k]
            self.data["version"] = loaded.get("version", 1)

    @property
    def items(self):
        return self.data["items"]

    @property
    def folders(self):
        return self.data["folders"]

    @property
    def skipped(self):
        return self.data["skipped"]

    @property
    def moved(self):
        return self.data["moved"]

    def save(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=str(self.path.parent), suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(self.data, f, ensure_ascii=False, indent=1, sort_keys=True)
            os.replace(tmp, self.path)
        except Exception:
            try:
                os.unlink(tmp)
            except OSError:
                pass
            raise

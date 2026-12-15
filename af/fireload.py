"""Cliente de la API de Fireload (v2), con sus rarezas: algunas llamadas devuelven 500 aunque se apliquen."""
import uuid
from pathlib import Path

import requests

API = "https://api.fireload.com/v2/"


class FireloadError(Exception):
    pass


class Fireload:
    def __init__(self, key1, key2, timeout=120):
        self.key1 = key1
        self.key2 = key2
        self.timeout = timeout
        self.token = None
        self.account = None

    # -- transporte -------------------------------------------------------
    def _raw(self, path, data=None, files=None, timeout=None):
        try:
            r = requests.post(API + path, data=data, files=files, timeout=timeout or self.timeout)
        except requests.RequestException as e:
            raise FireloadError(f"{path}: {e}") from e
        try:
            body = r.json()
        except ValueError:
            body = None
        return r.status_code, body, r.text

    def _call(self, path, data=None, files=None, timeout=None, accept=None):
        """accept: texto de error que se devuelve como None, o '@http5xx' para aceptar un 5xx vacio."""
        code, body, text = self._raw(path, data, files, timeout)
        if isinstance(body, dict) and body.get("_status") == "error":
            msg = str(body.get("response", "error"))
            if accept and accept != "@http5xx" and accept in msg:
                return None
            raise FireloadError(f"{path}: {msg}")
        if body is None or code >= 400:
            if accept == "@http5xx" and code >= 500:
                return None
            raise FireloadError(f"{path}: HTTP {code} {text[:200]}")
        return body

    def _auth(self, extra=None):
        d = {"access_token": self.token, "account_id": self.account}
        if extra:
            d.update(extra)
        return d

    # -- sesion -----------------------------------------------------------
    def authorize(self):
        body = self._call("authorize", {"key1": self.key1, "key2": self.key2})
        self.token = body["data"]["access_token"]
        self.account = body["data"]["account_id"]

    def close(self):
        if self.token:
            try:
                self._call("disable_access_token", self._auth())
            except FireloadError:
                pass
            self.token = None

    # -- carpetas ---------------------------------------------------------
    def root_folders(self):
        body = self._call("folder/listing", self._auth())
        allf = (body.get("data") or {}).get("folders") or []
        return [f for f in allf if f.get("status") != "trash"]

    def folder_info(self, folder_id):
        body = self._call("folder/info", self._auth({"folder_id": folder_id}), accept="Could not find folder")
        if not body:
            return None
        d = body.get("data") or None
        if d and d.get("status") == "trash":
            return None
        return d

    def _find_root(self, name):
        for f in self.root_folders():
            if f.get("folderName") == name:
                return f.get("id")
        return None

    def create_folder(self, name, is_public=1):
        """Crea la carpeta y la deja unlisted (1). Devuelve el dict de folder_info.

        El API devuelve 500 vacio pero crea la carpeta; para localizarla se crea primero con
        un nombre temporal que ordena al principio del listado y luego se renombra.
        """
        tmp = "000-" + uuid.uuid4().hex[:14]
        self._call("folder/create", self._auth({"folder_name": tmp, "is_public": is_public}), accept="@http5xx")
        fid = self._find_root(tmp)
        if not fid:
            raise FireloadError(f"no se pudo crear la carpeta {name}")
        self._call("folder/edit", self._auth({"folder_id": fid, "folder_name": name}), accept="@http5xx")
        info = self.folder_info(fid)
        if not info or info.get("folderName") != name:
            info2 = self.folder_info(fid)
            if not info2 or info2.get("folderName") != name:
                raise FireloadError(f"carpeta {name} creada (id {fid}) pero no se pudo renombrar")
            info = info2
        if str(info.get("isPublic")) not in ("1", "2"):
            self._call("folder/edit", self._auth({"folder_id": fid, "public": 1}), accept="@http5xx")
            info2 = self.folder_info(fid)
            if not info2 or str(info2.get("isPublic")) not in ("1", "2"):
                raise FireloadError(f"carpeta {name} creada pero no se pudo hacer publica")
            info = info2
        return info

    def list_folder(self, folder_id):
        body = self._call("folder/listing", self._auth({"parent_folder_id": folder_id}))
        d = body.get("data") or {}
        return d.get("folders") or [], d.get("files") or []

    # -- archivos ---------------------------------------------------------
    def file_info(self, file_id):
        body = self._call("file/info", self._auth({"file_id": file_id}), accept="Could not find file")
        if not body:
            return None
        return body.get("data") or None

    def delete_file(self, file_id):
        self._call("file/delete", self._auth({"file_id": file_id}))

    def upload(self, path, folder_id, filename=None):
        path = Path(path)
        with open(path, "rb") as fh:
            body = self._call(
                "file/upload",
                self._auth({"folder_id": folder_id}),
                files={"upload_file": (filename or path.name, fh, "application/octet-stream")},
                timeout=(30, 7200),
            )
        data = body.get("data") or []
        if not data or data[0].get("error"):
            raise FireloadError(f"upload: {str(body)[:300]}")
        item = data[0]
        short = item.get("short_url") or item.get("shortUrl") or ""
        return {
            "file_id": str(item.get("file_id")),
            "short_url": short,
            "url": item.get("url") or (f"https://www.fireload.com/{short}" if short else ""),
        }

"""Ciclo Telegram -> Fireload: publicar lo nuevo y sustituir enlaces muertos o caducados."""
import hashlib
from datetime import datetime, timezone
from pathlib import Path

import requests

from .config import Config
from .core import is_new_version, link_is_dead, needs_check, needs_renew, now_iso, plan_publish
from .fireload import Fireload, FireloadError
from .registry import Registry
from .tgstore import TelegramStore


class Runner:
    def __init__(self, cfg=None, dry_run=False, log=print):
        self.cfg = cfg or Config()
        self.dry_run = dry_run
        self.log = log
        self.reg = Registry(self.cfg.registry_path)
        self.fl = None
        self.tg = None
        self._sources_cache = None

    async def __aenter__(self):
        if not self.dry_run:
            self.fl = Fireload(self.cfg.fl_key1, self.cfg.fl_key2)
            self.fl.authorize()
        self.tg = TelegramStore(self.cfg)
        await self.tg.connect()
        return self

    async def __aexit__(self, *exc):
        try:
            if self.tg:
                await self.tg.close()
        finally:
            if self.fl:
                self.fl.close()

    # -- helpers ----------------------------------------------------------
    def _ensure_folder(self, folder_name):
        f = self.reg.folders.get(folder_name)
        if f and f.get("id"):
            info = self.fl.folder_info(f["id"])
            if info:
                return str(f["id"])
            self.log(f"[aviso] la carpeta {folder_name} ya no existe en Fireload; se crea otra (cambiara el enlace)")
        info = self.fl.create_folder(folder_name, 1)
        self.reg.folders[folder_name] = {
            "id": str(info["id"]),
            "name": info.get("folderName"),
            "url": info.get("url_folder"),
        }
        self.reg.save()
        return str(info["id"])

    async def _sources(self):
        """Listado de Telegram, cacheado para no pedirlo dos veces en la misma ejecucion."""
        if self._sources_cache is None:
            self._sources_cache = await self.tg.list_sources()
        return self._sources_cache

    def _local_path(self, sub, key, filename):
        safe = Path(filename).name.replace("/", "_").replace("\\", "_") or "archivo"
        return self.cfg.work_dir / sub / hashlib.sha1(key.encode()).hexdigest()[:12] / safe

    # -- publicar ---------------------------------------------------------
    async def publish(self, limit=None):
        limit = self.cfg.max_uploads if limit is None else limit
        sources = await self._sources()
        done_count = sum(1 for it in self.reg.items.values() if it.get("fireload"))
        todo, pending, new_skipped = plan_publish(
            sources, self.reg.items, limit, self.cfg.max_file_size, self.reg.skipped
        )
        if new_skipped:
            self.reg.skipped.update(new_skipped)
            self.reg.save()
        self.log(
            f"Telegram: {len(sources)} archivos | ya en Fireload: {done_count} | pendientes: {pending} | "
            f"este pase: {len(todo)} | saltados por grandes: {len(self.reg.skipped)}"
        )
        if self.dry_run:
            for s in todo:
                self.log(f"  [simulado] {s.anime} :: {s.filename} ({s.size / 2**20:.0f} MB)")
            return {"planned": len(todo), "done": 0, "failed": 0}
        done = failed = 0
        for s in todo:
            try:
                await self._publish_one(s)
                done += 1
                self.log(f"OK  {s.anime} :: {s.filename}")
            except Exception as e:
                failed += 1
                self.log(f"FALLO {s.anime} :: {s.filename}: {e}")
        self.reg.save()
        return {"planned": len(todo), "done": done, "failed": failed}

    async def _publish_one(self, s):
        item = self.reg.items.get(s.key)
        if not item:
            item = {
                "anime": s.anime,
                "filename": s.filename,
                "size": s.size,
                "telegram": {
                    "chat": s.chat, "topic_id": s.topic_id, "message_id": s.message_id,
                    "date": s.date, "doc_id": s.doc_id, "size": s.size,
                },
            }
            self.reg.items[s.key] = item
        folder_id = self._ensure_folder(s.anime)
        local = self._local_path("dl", s.key, s.filename)
        try:
            await self.tg.download(s.chat, s.message_id, local)
            local_size = local.stat().st_size
            if s.size and local_size != s.size:
                raise RuntimeError(f"bajado de Telegram con tamano {local_size} != {s.size}")
            up = self.fl.upload(local, folder_id, s.filename)
            info = self.fl.file_info(up["file_id"])
            if not info or info.get("file_status") != "active":
                raise FireloadError("el archivo subido no aparece activo en Fireload")
            if int(info.get("fileSize") or 0) not in (0, local_size):
                raise FireloadError(f"tamano no coincide con el bajado: {info.get('fileSize')} != {local_size}")
            item["size"] = local_size
            item["fireload"] = {
                "folder_id": str(folder_id),
                "file_id": up["file_id"],
                "short_url": up["short_url"],
                "url": up["url"],
                "uploaded_at": now_iso(),
                "last_checked": now_iso(),
            }
            self.reg.save()
        finally:
            try:
                local.unlink()
            except OSError:
                pass

    # -- revisar y sustituir ----------------------------------------------
    def _dead_reason(self, flp):
        """Devuelve el motivo si el enlace esta muerto, o None si sigue vivo o no se pudo comprobar."""
        try:
            info = self.fl.file_info(flp["file_id"])
        except FireloadError as e:
            self.log(f"[aviso] no se pudo consultar el archivo {flp.get('file_id')}: {e}")
            return None
        if not info or info.get("file_status") != "active":
            return "borrado o caducado en Fireload"
        url = flp.get("url") or (f"https://www.fireload.com/{flp['short_url']}" if flp.get("short_url") else "")
        if url:
            try:
                r = requests.get(url, timeout=40, stream=True)
                code = r.status_code
                r.close()
            except requests.RequestException:
                return None
            if link_is_dead(code):
                return f"el enlace responde {code}"
        return None

    async def renew(self, limit=None):
        limit = self.cfg.max_renews if limit is None else limit
        items = [(k, it) for k, it in sorted(self.reg.items.items()) if it.get("fireload") and it.get("telegram")]
        now = datetime.now(timezone.utc)
        due = []
        checked = 0
        sources = {} if self.dry_run else {s.key: s for s in await self._sources()}
        if self.dry_run:
            for k, it in items:
                if needs_renew(it["fireload"].get("uploaded_at"), now, self.cfg.renew_after_days):
                    due.append((k, it, "caducado"))
        else:
            for k, it in items:
                flp = it["fireload"]
                tg = it["telegram"]
                s = sources.get(k)
                if s is not None and getattr(s, "doc_id", 0):
                    if not tg.get("doc_id"):
                        tg["doc_id"] = s.doc_id   # registro viejo: se apunta el actual sin sustituir
                    elif is_new_version(it, s):
                        due.append((k, it, "nueva version en Telegram"))
                        continue
                if needs_renew(flp.get("uploaded_at"), now, self.cfg.renew_after_days):
                    due.append((k, it, "caducado"))
                    continue
                if needs_check(flp.get("last_checked"), now) and checked < self.cfg.max_checks:
                    checked += 1
                    reason = self._dead_reason(flp)
                    flp["last_checked"] = now_iso()
                    if reason:
                        flp["dead_reason"] = reason
                        due.append((k, it, reason))
            self.reg.save()
        self.log(
            f"Revision: {len(items)} en Fireload | revisados ahora: {checked} | a sustituir: {len(due)} | "
            f"este pase: {min(len(due), limit)}"
        )
        if self.dry_run:
            for k, it, reason in due[:limit]:
                self.log(f"  [simulado] sustituir ({reason}) {it['anime']} :: {it['filename']}")
            return {"planned": min(len(due), limit), "done": 0, "failed": 0}
        done = failed = 0
        for k, it, reason in due[:limit]:
            try:
                await self._replace_one(k, it, sources.get(k))
                done += 1
                self.log(f"SUSTITUIDO ({reason}) {it['anime']} :: {it['filename']}")
            except Exception as e:
                failed += 1
                self.log(f"FALLO sustitucion {it['anime']} :: {it['filename']}: {e}")
        self.reg.save()
        return {"planned": min(len(due), limit), "done": done, "failed": failed}

    async def _replace_one(self, k, it, source=None):
        flp = it["fireload"]
        tg = it["telegram"]
        folder_name = it.get("anime") or "Sin clasificar"
        folder_id = self._ensure_folder(folder_name)
        filename = it.get("filename") or "archivo"
        local = self._local_path("ren", k + now_iso(), filename)
        try:
            await self.tg.download(tg.get("chat"), tg["message_id"], local)
            local_size = local.stat().st_size
            up = self.fl.upload(local, folder_id, filename)
            info = self.fl.file_info(up["file_id"])
            if not info or info.get("file_status") != "active":
                raise FireloadError("el archivo nuevo no aparece activo en Fireload")
            if int(info.get("fileSize") or 0) not in (0, local_size):
                raise FireloadError(f"tamano no coincide con el bajado: {info.get('fileSize')} != {local_size}")
            old_id = flp["file_id"]
            it["size"] = local_size
            if source is not None and getattr(source, "doc_id", 0):
                tg["doc_id"] = source.doc_id
                tg["size"] = source.size
                tg["date"] = source.date
            it["fireload"] = {
                "folder_id": str(folder_id),
                "file_id": up["file_id"],
                "short_url": up["short_url"],
                "url": up["url"],
                "uploaded_at": now_iso(),
                "last_checked": now_iso(),
            }
            self.reg.save()
            try:
                old = self.fl.file_info(old_id)
                if old and old.get("file_status") == "active":
                    self.fl.delete_file(old_id)
            except FireloadError as e:
                self.log(f"[aviso] no se pudo borrar el archivo viejo {old_id}: {e}")
        finally:
            try:
                local.unlink()
            except OSError:
                pass

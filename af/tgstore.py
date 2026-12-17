"""Lectura del almacen en Telegram (Telethon, cuenta ya iniciada). Solo lectura: no escribe nada.

Almacen habitual: TELEGRAM_TARGET = id del canal privado "AYSDO Almacen" (solo .mkv/.mp4, sin temas;
el anime sale del pie de foto o del nombre del archivo). Tambien admite un grupo con temas
(un tema por anime) o Mensajes guardados ("me").
"""
import mimetypes
from dataclasses import dataclass
from datetime import timezone
from pathlib import Path

from telethon import TelegramClient
from telethon.sessions import StringSession
from telethon.tl.functions.messages import GetForumTopicsRequest
from telethon.tl.types import DocumentAttributeFilename, InputMessagesFilterDocument

from .core import anime_from_caption, is_video, item_key


class TelegramStoreError(Exception):
    pass


@dataclass
class SourceItem:
    key: str
    anime: str
    chat: object
    topic_id: object
    message_id: int
    filename: str
    size: int
    date: str
    doc_id: int = 0   # id interno del documento en Telegram; cambia si se reemplaza el archivo
    caption: str = ""  # pie de foto; el bot pone "Titulo · Cap N"


def _iso(dt):
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _filename(msg):
    for a in msg.document.attributes:
        if isinstance(a, DocumentAttributeFilename):
            return a.file_name
    ext = mimetypes.guess_extension(msg.document.mime_type or "") or ""
    return f"video_{msg.id}{ext}"


class TelegramStore:
    def __init__(self, cfg):
        if cfg.tg_session:
            session = StringSession(cfg.tg_session)
        elif cfg.tg_session_file:
            session = cfg.tg_session_file
        else:
            raise TelegramStoreError("falta TELEGRAM_SESSION (o TELEGRAM_SESSION_FILE en local)")
        self.client = TelegramClient(session, cfg.tg_api_id, cfg.tg_api_hash)
        self.entity = "me" if cfg.tg_target == "me" else int(cfg.tg_target)
        self.chat_id = "me" if self.entity == "me" else int(self.entity)

    async def connect(self):
        await self.client.connect()
        if not await self.client.is_user_authorized():
            raise TelegramStoreError("la sesion de Telegram no es valida; genera otra")

    async def close(self):
        await self.client.disconnect()

    # -- temas del grupo ------------------------------------------------
    async def topics(self):
        if self.entity == "me":
            raise TelegramStoreError("los temas solo existen en un grupo (TELEGRAM_TARGET debe ser el grupo)")
        ent = await self.client.get_input_entity(self.entity)
        out = {}
        offset = 0
        while True:
            res = await self.client(
                GetForumTopicsRequest(peer=ent, offset_date=None, offset_id=0, offset_topic=offset, limit=100, q=None)
            )
            for t in res.topics:
                out.setdefault(t.title, t.id)
            if len(res.topics) < 100:
                return out
            offset = res.topics[-1].id

    async def entity_obj(self):
        try:
            return await self.client.get_entity(self.entity)
        except ValueError:
            async for d in self.client.iter_dialogs():
                if d.id == self.entity:
                    return d.entity
            raise TelegramStoreError(f"no encuentro el chat {self.entity} en tu cuenta")

    async def is_forum(self):
        if self.entity == "me":
            return False
        return bool(getattr(await self.entity_obj(), "forum", False))

    # -- listados ---------------------------------------------------------
    async def _list_saved(self):
        out = []
        async for msg in self.client.iter_messages("me", filter=InputMessagesFilterDocument):
            if not msg.document:
                continue
            fn = _filename(msg)
            if not is_video(fn):
                continue
            out.append(SourceItem(
                item_key("me", msg.id),
                anime_from_caption(msg.message, fn),
                "me", None, msg.id, fn, msg.document.size, _iso(msg.date),
                doc_id=msg.document.id, caption=msg.message or "",
            ))
        return out

    async def list_saved(self):
        return await self._list_saved()

    async def list_sources(self):
        """Todos los videos del almacen, con su anime.

        - Mensajes guardados: el anime sale del pie o del nombre del archivo.
        - Grupo con temas: un tema por anime (el titulo del tema es el anime).
        - Canal o grupo sin temas: el anime sale del pie o del nombre del archivo.
        """
        if self.entity == "me":
            return await self._list_saved()
        out = []
        ent = await self.client.get_input_entity(self.entity)
        if await self.is_forum():
            for title, tid in sorted((await self.topics()).items(), key=lambda kv: kv[0].lower()):
                async for msg in self.client.iter_messages(ent, reply_to=tid, filter=InputMessagesFilterDocument):
                    if msg.document and is_video(_filename(msg)):
                        out.append(SourceItem(
                            item_key(self.chat_id, msg.id),
                            title,
                            self.chat_id, tid, msg.id, _filename(msg), msg.document.size, _iso(msg.date),
                            doc_id=msg.document.id, caption=msg.message or "",
                        ))
            return out
        async for msg in self.client.iter_messages(ent, filter=InputMessagesFilterDocument):
            if not msg.document:
                continue
            fn = _filename(msg)
            if not is_video(fn):
                continue
            out.append(SourceItem(
                item_key(self.chat_id, msg.id),
                anime_from_caption(msg.message, fn),
                self.chat_id, None, msg.id, fn, msg.document.size, _iso(msg.date),
                doc_id=msg.document.id, caption=msg.message or "",
            ))
        return out

    async def download(self, chat, message_id, dest):
        chat = "me" if chat in ("me", None) else chat
        msgs = await self.client.get_messages(chat, ids=message_id)
        msg = msgs[0] if isinstance(msgs, list) else msgs
        if not msg or not msg.document:
            raise TelegramStoreError(f"el mensaje {message_id} ya no esta en Telegram (borrado o sin archivo)")
        dest = Path(dest)
        dest.parent.mkdir(parents=True, exist_ok=True)
        out = await self.client.download_media(msg, file=str(dest))
        if not out:
            raise TelegramStoreError(f"no se pudo bajar el mensaje {message_id} de Telegram")
        return Path(out)

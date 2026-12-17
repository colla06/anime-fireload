"""Logica pura (sin red): claves de Telegram, nombres de anime, plan y decisiones de sustitucion."""
import re
from datetime import datetime, timezone
from pathlib import Path

VIDEO_EXTS = (".mkv", ".mp4")
_BRACKETS = re.compile(r"[\[\(（【][^\]\)）】]*[\]\)）】]")
_EPISODE = re.compile(
    r"[\s._\-]+(?:S\d{1,2}E\d{1,3}|EP?\.?\s?\d{1,4}|C\d{1,4}|\d{1,4}(?:v\d)?)(?=[\s._\-\[\]\(\)]|$)",
    re.IGNORECASE,
)
_LEAD_EP = re.compile(r"^\s*\d{1,3}\s*[-–._]\s*")
_CAP_TAIL = re.compile(r"\s*·\s*(?:Cap|Ep|Episodio|Cap[ií]tulo|Temporada)\b.*$", re.IGNORECASE)


def item_key(chat, message_id):
    return f"tg:{chat}:{message_id}"


def now_iso():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def parse_iso(s):
    return datetime.strptime(s, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)


def is_video(filename):
    return filename.lower().endswith(VIDEO_EXTS)


def anime_from_filename(name):
    """Saca el nombre del anime de un nombre de archivo o pie de foto tipo release.

    Ejemplo: '[Ozz30] Isekai Meikyuu de Harem wo - 01 [BD 1080p].mkv'
             -> 'Isekai Meikyuu de Harem wo'
    """
    stem = Path(name).name
    low = stem.lower()
    for ext in VIDEO_EXTS:
        if low.endswith(ext):
            stem = stem[: -len(ext)]
            break
    stem = _BRACKETS.sub(" ", stem)
    stem = _LEAD_EP.sub("", stem)
    m = _EPISODE.search(stem)
    if m and m.start() > 0:
        stem = stem[: m.start()]
    stem = re.sub(r"[\s._\-]+", " ", stem).strip(" -_.")
    if not stem or re.fullmatch(r"[\d\s._\-v]+", stem, re.IGNORECASE):
        return "Sin clasificar"
    return stem


def anime_from_caption(text, filename=""):
    """Modo canal o Mensajes guardados: el anime sale del pie del archivo o del nombre del archivo.

    Acepta 'Anime:: Nombre', un pie tipo 'Titulo · Cap 3' (o 'Titulo\\n2024 · 12 caps'),
    o un nombre tipo release. Si el pie no sirve, usa el nombre del archivo.
    """
    t = (text or "").strip()
    if not t:
        return anime_from_filename(filename)
    if t.lower().startswith("anime::"):
        return t.split("::", 1)[1].strip()[:80] or anime_from_filename(filename)
    first = _CAP_TAIL.sub("", t.splitlines()[0].strip()).strip()
    if not first or len(first) > 80:
        return anime_from_filename(filename)
    low = first.lower()
    if low.startswith(("http://", "https://")):
        return anime_from_filename(filename)
    if "[" in first or "]" in first or low.endswith(VIDEO_EXTS):
        return anime_from_filename(first)
    return re.sub(r"\s+", " ", first).strip(" -_.")


def plan_publish(sources, items, limit, max_size=None, skipped=None):
    """Elige que archivos de Telegram publicar en Fireload en este pase.

    Devuelve (a_publicar, total_pendientes, nuevos_saltados). Omite los que ya tienen fireload,
    salta los de mas de max_size (apuntandolos) y pone primero los que se quedaron a medias.
    """
    skipped = skipped or {}
    pending = []
    new_skipped = {}
    for s in sources:
        it = items.get(s.key)
        if it and it.get("fireload"):
            continue
        if max_size and s.size > max_size:
            if skipped.get(s.key) != "grande":
                new_skipped[s.key] = "grande"
            continue
        pending.append(s)
    pending.sort(key=lambda s: (0 if s.key in items else 1, s.date or "", s.message_id))
    return pending[:limit], len(pending), new_skipped


def is_new_version(item, source):
    """True si el archivo del mensaje de Telegram ya no es el mismo que se subio a Fireload.

    Compara el id interno del documento en Telegram (doc_id), que cambia al reemplazar el archivo
    aunque conserve el nombre y el tamano. Los registros viejos sin doc_id se dan por buenos: el
    primer pase apunta el actual sin sustituir.
    """
    if not item or not item.get("fireload"):
        return False
    old = (item.get("telegram") or {}).get("doc_id")
    new = getattr(source, "doc_id", 0)
    return bool(old and new and str(old) != str(new))


def needs_renew(uploaded_at, now, days):
    if not uploaded_at:
        return True
    return (now - parse_iso(uploaded_at)).days >= days


def needs_check(last_checked, now):
    if not last_checked:
        return True
    return (now - parse_iso(last_checked)).total_seconds() >= 86400


def link_is_dead(http_status):
    return http_status >= 400

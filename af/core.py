"""Logica pura (sin red): claves de Telegram, nombres de anime, plan y decisiones de sustitucion."""
import re
import unicodedata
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


def norm_titulo(texto):
    """Titulo en minusculas, sin acentos ni signos, para comparar entre canal y registro."""
    t = unicodedata.normalize("NFKD", texto or "")
    t = "".join(c for c in t if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9]+", " ", t.lower()).strip()


_S_E = re.compile(r"\bS\d{1,2}\s*E(\d{1,4})\b", re.IGNORECASE)
_CAP_TXT = re.compile(r"\b(?:cap[ií]tulo|cap|episodio|epis|ep)\s*\.?\s*(\d{1,4})\b", re.IGNORECASE)
_LEAD_NUM = re.compile(r"^\s*(\d{1,4})(?:v\d)?\s*[-–._ ]")
_TRAIL_NUM = re.compile(r"[-–]\s*(\d{1,4})(?:v\d)?\s*$")
_EP_LETTER = re.compile(r"\bEP?\.?\s?(\d{1,4})(?:v\d)?\b", re.IGNORECASE)


def episodio_de(caption, filename=""):
    """Saca el numero de capitulo del pie de foto ('Titulo · Cap 5') o del nombre del archivo."""
    t = (caption or "").strip()
    if t:
        m = _S_E.search(t) or _CAP_TXT.search(t)
        if m:
            return int(m.group(1))
    stem = Path(filename or "").name
    low = stem.lower()
    for ext in VIDEO_EXTS:
        if low.endswith(ext):
            stem = stem[: -len(ext)]
            break
    stem = _BRACKETS.sub(" ", stem)
    m = _S_E.search(stem) or _CAP_TXT.search(stem) or _LEAD_NUM.match(stem)
    if not m:
        m = _TRAIL_NUM.search(stem) or _EP_LETTER.search(stem)
    if m:
        return int(m.group(1))
    return None


def clave_de_identidad(anime, caption, filename):
    """Lo que identifica a un capitulo aunque cambie el mensaje de Telegram o el nombre del archivo."""
    ep = episodio_de(caption, filename)
    titulo = norm_titulo(anime)
    if ep is not None:
        return f"{titulo}#cap:{ep}"
    return f"{titulo}#archivo:{norm_titulo(filename)}"


def plan_reconciliacion(items, sources, skipped=None):
    """Casa los apuntes cuyo mensaje de Telegram ya no existe con los mensajes nuevos.

    El bot de AySDO, al reemplazar un archivo en el canal, borra el mensaje viejo y sube otro
    con otro id: el apunte del registro tiene que pasar al mensaje nuevo sin perder lo publicado
    en Fireload. Devuelve (cambios, retirados): cambios = [(clave_vieja, fuente_nueva), ...] y
    retirados = claves que ya no estan en Telegram y no tienen sustituto.
    """
    skipped = skipped or {}
    claves_fuente = {s.key for s in sources}
    huerfanos = [
        k for k, it in items.items()
        if it.get("fireload") and k not in claves_fuente
    ]
    candidatos = [s for s in sources if s.key not in items and s.key not in skipped]
    cambios = []
    usados = set()
    retirados = []

    def clave_item(it):
        tg = it.get("telegram") or {}
        return clave_de_identidad(it.get("anime") or "", tg.get("caption") or "", it.get("filename") or "")

    def clave_fuente(s):
        return clave_de_identidad(s.anime or "", getattr(s, "caption", "") or "", s.filename or "")

    # 1) misma anime y mismo capitulo (o mismo nombre si no hay capitulo)
    for k in list(huerfanos):
        if k in [c[0] for c in cambios]:
            continue
        it = items[k]
        mia = clave_item(it)
        posibles = [s for s in candidatos if s.key not in usados and clave_fuente(s) == mia]
        gemelos = [
            j for j in huerfanos
            if j != k and j not in [c[0] for c in cambios] and clave_item(items[j]) == mia
        ]
        if len(posibles) == 1 and not gemelos:
            cambios.append((k, posibles[0]))
            usados.add(posibles[0].key)

    # 2) si no hay capitulo claro, misma anime y solo uno viejo y uno nuevo
    for k in list(huerfanos):
        if k in [c[0] for c in cambios]:
            continue
        it = items[k]
        titulo = norm_titulo(it.get("anime") or "")
        viejos = [
            j for j in huerfanos
            if j not in [c[0] for c in cambios] and norm_titulo(items[j].get("anime") or "") == titulo
        ]
        nuevos = [
            s for s in candidatos if s.key not in usados and norm_titulo(s.anime or "") == titulo
        ]
        if titulo and len(viejos) == 1 and len(nuevos) == 1:
            cambios.append((k, nuevos[0]))
            usados.add(nuevos[0].key)

    adoptados = [c[0] for c in cambios]
    # Un apunte solo se da por retirado si en el canal no queda nada de esa anime.
    # Si hay mensajes nuevos de la misma anime que no se han podido emparejar con
    # seguridad (dos capitulos iguales, etc.), se deja quieto y se reintenta luego.
    animes_nuevas = {norm_titulo(s.anime or "") for s in candidatos}
    retirados = [
        k for k in huerfanos
        if k not in adoptados and norm_titulo(items[k].get("anime") or "") not in animes_nuevas
    ]
    return cambios, retirados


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

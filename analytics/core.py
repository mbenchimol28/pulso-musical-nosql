import csv
import hashlib
import json
import re
import unicodedata
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import parse_qs, urlsplit
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError


ROOT = Path(__file__).resolve().parent.parent
VIDEO_ID = re.compile(r"^[A-Za-z0-9_-]{11}$")
HOSTS = {"www.youtube.com", "youtube.com", "m.youtube.com", "music.youtube.com", "youtu.be"}
SOURCE_TAKEOUT = {"name": "Google Takeout", "url": "https://github.com/google/takeout/blob/main/README.md"}


def norm(text):
    return "".join(c for c in unicodedata.normalize("NFKD", text.casefold()) if c.isalnum())


def directory(root, *names):
    folders = [p for p in root.iterdir() if p.is_dir() and norm(p.name) in names]
    if len(folders) > 1:
        raise ValueError("Pastas equivalentes duplicadas na exportação.")
    if folders and not folders[0].resolve().is_relative_to(root.resolve()):
        raise ValueError("Pasta da exportação aponta para fora da origem.")
    return folders[0] if folders else None


def tables(root, *names):
    folder = directory(root, *names)
    if not folder:
        return
    for path in sorted(folder.glob("*.csv")):
        if not path.resolve().is_relative_to(root.resolve()):
            raise ValueError("CSV aponta para fora da exportação.")
        with path.open(encoding="utf-8-sig", newline="") as reader:
            csv_reader = csv.DictReader(reader, strict=True)
            rows = [{norm(key): value for key, value in row.items() if key} for row in csv_reader]
        yield path, {norm(key) for key in csv_reader.fieldnames or []}, rows


def get(row, *keys):
    return next((row[key].strip() for key in keys if isinstance(row.get(key), str) and row[key].strip()), None)


def video_id(url):
    parts = urlsplit(url or "")
    if parts.scheme not in {"http", "https"} or parts.hostname not in HOSTS:
        return None
    if parts.hostname == "youtu.be":
        value = parts.path.strip("/")
    elif parts.path.startswith(("/shorts/", "/live/", "/embed/")):
        value = parts.path.split("/")[2]
    else:
        value = parse_qs(parts.query).get("v", [""])[0] if parts.path == "/watch" else ""
    return value if VIDEO_ID.fullmatch(value) else None


def csv_video_id(row):
    value = get(row, "iddovideo", "videoid")
    return value if value and VIDEO_ID.fullmatch(value) else None


def timestamp(value):
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
    except (ValueError, AttributeError):
        return None
    return parsed.replace(tzinfo=timezone.utc) if parsed.tzinfo is None else parsed.astimezone(timezone.utc)


def sao_paulo():
    try:
        return ZoneInfo("America/Sao_Paulo")
    except ZoneInfoNotFoundError as exc:
        raise ValueError("Instale tzdata para converter horários em America/Sao_Paulo.") from exc


def named(text, prefixes):
    if not isinstance(text, str):
        return None
    lowered = text.casefold()
    for prefix in prefixes:
        if lowered.startswith(prefix):
            return text[len(prefix):].strip() or None
    return text.strip() or None


def history(root):
    folder = directory(root, "historico", "history")
    if not folder:
        raise ValueError("Pasta de histórico JSON ausente no Takeout.")
    aliases = {
        "historicodevisualizacao": "watch", "historicodevisualizacoes": "watch", "watchhistory": "watch",
        "historicodepesquisa": "search", "searchhistory": "search",
    }
    seen = set()
    for path in sorted(folder.glob("*.json")):
        kind = aliases.get(norm(path.stem))
        if not kind:
            continue
        if kind in seen or not path.resolve().is_relative_to(root.resolve()):
            raise ValueError("Histórico duplicado ou fora da origem.")
        seen.add(kind)
        rows = json.loads(path.read_text(encoding="utf-8-sig"))
        if not isinstance(rows, list):
            raise ValueError("Histórico precisa conter uma lista JSON.")
        for index, row in enumerate(rows, start=1):
            if not isinstance(row, dict):
                yield {"kind": kind, "status": "invalid", "platform": "unknown"}
                continue
            url = row.get("titleUrl")
            url = url if isinstance(url, str) else ""
            try:
                host = urlsplit(url).hostname
                vid = video_id(url)
            except ValueError:
                host = vid = None
            hdr = row.get("header")
            if hdr == "YouTube Music" or host == "music.youtube.com":
                platform = "music"
            elif hdr == "YouTube" or host in HOSTS:
                platform = "video"
            else:
                platform = "unknown"
            at = timestamp(row.get("time"))
            details = row.get("details")
            ads = isinstance(details, list) and any(
                isinstance(item, dict) and item.get("name") == "From Google Ads" for item in details
            )
            raw_title = row.get("title")
            prefixes = ("assistiu a ", "assistiu ", "watched ", "listened to ") if kind == "watch" else (
                "pesquisou por ", "searched for "
            )
            recognized = isinstance(raw_title, str) and raw_title.casefold().startswith(prefixes)
            if at is None:
                status = "invalid"
            elif ads:
                status = "ads"
            elif platform == "unknown" or not (recognized or (kind == "watch" and vid)):
                status = "excluded"
            else:
                status = "valid"
            notes = row.get("subtitles")
            subtitle = notes[0] if isinstance(notes, list) and notes and isinstance(notes[0], dict) else {}
            channel = subtitle.get("name") if isinstance(subtitle.get("name"), str) else None
            channel_url = subtitle.get("url") if isinstance(subtitle.get("url"), str) else None
            yield {
                "id": f"{kind}:{index}", "kind": kind, "status": status, "platform": platform,
                "at": at, "video_id": vid, "title": named(raw_title, prefixes), "channel": channel,
                "channel_url": channel_url,
            }
    if "watch" not in seen:
        raise ValueError("Arquivo JSON de visualização ausente ou com nome incompatível.")


def playlists(root):
    sources = list(tables(root, "playlists"))
    metadata = {}
    titles = {}
    for _, fields, rows in sources:
        if "codigodaplaylist" not in fields and "playlistid" not in fields:
            continue
        for row in rows:
            key = get(row, "codigodaplaylist", "playlistid")
            title = get(row, "titulodaplaylistoriginal", "playlisttitleoriginal")
            if key:
                metadata[key] = (key, title, get(row, "visibilidadedaplaylist", "playlistvisibility"))
                if title:
                    titles.setdefault(norm(title), []).append(key)
    members = []
    unresolved = 0
    for path, fields, rows in sources:
        if not fields.intersection({"iddovideo", "videoid"}):
            continue
        key = norm(path.stem)
        for prefix in ("videosdaplaylist", "playlistvideos", "playlistitems"):
            if key.startswith(prefix):
                key = key[len(prefix):]
                break
        matches = titles.get(key, [])
        playlist_key = matches[0] if len(matches) == 1 else None
        unresolved += playlist_key is None
        for row_number, row in enumerate(rows, 1):
            vid = csv_video_id(row)
            at = timestamp(get(row, "carimbodedatahoradacriacaodovideodaplaylist", "playlistvideocreationtimestamp"))
            members.append((playlist_key, vid, at.isoformat() if at else None, row_number))
    return list(metadata.values()), members, unresolved


def integers(value):
    try:
        parsed = int(str(value).strip())
        return parsed if parsed >= 0 else None
    except (TypeError, ValueError):
        return None


def safe_output(path, source=None):
    target = path.resolve()
    if any((ancestor / ".git").exists() for ancestor in (target, *target.parents)):
        raise ValueError("Use uma pasta de saída fora de repositórios Git.")
    if target.is_relative_to(ROOT):
        raise ValueError("Use uma pasta de saída fora do projeto.")
    if source is not None and (target.is_relative_to(source) or source.is_relative_to(target)):
        raise ValueError("Use uma pasta de saída separada da origem.")
    return target


def public_manifest(source):
    manifest = json.loads((ROOT / "data" / "source.json").read_text(encoding="utf-8"))
    with source.open("rb") as handle:
        digest = hashlib.file_digest(handle, "sha256").hexdigest()
    if digest != manifest["sha256"]:
        raise ValueError("Checksum da fonte pública diverge do manifesto versionado.")
    return manifest

import argparse
import csv
import hashlib
import json
import re
import shutil
import tempfile
import unicodedata
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit
from uuid import uuid4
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


def local_time(value):
    parsed = timestamp(value)
    return parsed.astimezone(sao_paulo()) if parsed else None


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


def write_json(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, allow_nan=False, separators=(",", ":")), encoding="utf-8")


def series(title, label, measure, rows):
    return {"title": title, "columns": [label, measure], "rows": [list(r) for r in rows]}


def report(project, theme, mode, source, caption, metrics, charts, tables_, audit):
    return {
        "version": 1, "project": project, "theme": theme, "kind": mode, "source": source,
        "caption": caption, "metrics": metrics, "charts": charts, "tables": tables_, "audit": audit,
    }


def table(title, columns, rows):
    return {"title": title, "columns": columns, "rows": [list(r) for r in rows]}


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


def current(output):
    root = safe_output(output)
    run_id = (root / "current.txt").read_text(encoding="ascii").strip()
    if not re.fullmatch(r"[0-9a-f]{32}", run_id):
        raise ValueError("Identificador de execução inválido.")
    snapshot = (root / run_id).resolve()
    if snapshot.parent != root or not (snapshot / "report.json").is_file():
        raise ValueError("Execução local incompleta.")
    return snapshot


ASSETS = ("index.html", "styles.css", "app.js", "report.json", "relatorio.xlsx")
MIME = {"html": "text/html; charset=utf-8", "css": "text/css; charset=utf-8",
        "js": "text/javascript; charset=utf-8", "json": "application/json; charset=utf-8",
        "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"}


def serve(output, port):
    snapshot = current(output)

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            return

        def do_GET(self):
            if (self.headers.get("Host") != f"127.0.0.1:{port}"
                or self.headers.get("Sec-Fetch-Site") == "cross-site"):
                self.send_error(403)
                return
            name = urlsplit(self.path).path.strip("/") or "index.html"
            if name not in ASSETS or not (snapshot / name).is_file():
                self.send_error(404)
                return
            data = (snapshot / name).read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", MIME[name.rsplit(".", 1)[1]])
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("X-Frame-Options", "DENY")
            self.send_header("Referrer-Policy", "no-referrer")
            self.end_headers()
            self.wfile.write(data)

    with ThreadingHTTPServer(("127.0.0.1", port), Handler) as server:
        print(f"http://127.0.0.1:{port}/", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


def main(build, default_port):
    parser = argparse.ArgumentParser()
    subcommands = parser.add_subparsers(dest="command", required=True)
    new = subcommands.add_parser("build")
    new.add_argument("--mode", choices=("takeout", "demo"), required=True)
    new.add_argument("--source", type=Path, required=True)
    new.add_argument("--out", type=Path, required=True)
    web = subcommands.add_parser("serve")
    web.add_argument("--out", type=Path, required=True)
    web.add_argument("--port", type=int, default=default_port)
    locate = subcommands.add_parser("current")
    locate.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    try:
        if args.command == "serve":
            serve(args.out, args.port)
            return
        if args.command == "current":
            print(current(args.out))
            return
        source = args.source.resolve(strict=True)
        if args.mode == "takeout" and not source.is_dir():
            raise ValueError("O modo takeout requer uma pasta extraída.")
        manifest = public_manifest(source) if args.mode == "demo" else None
        out = safe_output(args.out, source)
        out.mkdir(parents=True, exist_ok=True)
        run_id = uuid4().hex
        with tempfile.TemporaryDirectory(prefix=".stage-", dir=out) as stage:
            staged = Path(stage) / run_id
            staged.mkdir()
            result = build(source, staged, args.mode, manifest)
            for name in ASSETS[:3]:
                shutil.copyfile(ROOT / "web" / name, staged / name)
            write_json(staged / "report.json", result)
            staged.rename(out / run_id)
            pointer = Path(stage) / "current.txt"
            pointer.write_text(run_id + "\n", encoding="ascii")
            pointer.replace(out / "current.txt")
        print(out / run_id)
    except (ValueError, OSError, csv.Error) as exc:
        parser.exit(2, f"Falha na execução ({type(exc).__name__}). {exc if type(exc) is ValueError else 'Confira origem, dependências e permissões.'}\n")

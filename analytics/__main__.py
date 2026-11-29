from collections import Counter
import csv
import io
import os
import re
from urllib.parse import urlsplit
from zipfile import ZipFile

from .core import (
    SOURCE_TAKEOUT, csv_video_id, get, history, integers, main, playlists, report,
    sao_paulo, series, table, tables, timestamp,
)


def database(mode):
    from pymongo import MongoClient

    uri = os.environ.get(f"MONGO_URI_{mode.upper()}", "")
    try:
        parsed = urlsplit(uri)
        is_local = (parsed.scheme == "mongodb" and parsed.hostname == "127.0.0.1"
                    and parsed.port and parsed.username and parsed.password
                    and parsed.path == f"/pulso_{mode}" and not parsed.query and not parsed.fragment)
    except ValueError:
        is_local = False
    if not is_local:
        raise ValueError(f"Configure MONGO_URI_{mode.upper()} autenticada em 127.0.0.1 para pulso_{mode}.")
    client = MongoClient(uri, serverSelectionTimeoutMS=6000, tz_aware=True, directConnection=True)
    return client, client[f"pulso_{mode}"]


SCHEMAS = {
    "plays": {
        "required": ["run", "source_id", "played_utc", "date_local", "hour"],
        "properties": {"run": {"bsonType": "string"}, "source_id": {"bsonType": "string"},
                       "played_utc": {"bsonType": "date"}, "date_local": {"bsonType": "string"},
                       "hour": {"bsonType": "int", "minimum": 0, "maximum": 23}},
    },
    "tracks": {
        "required": ["run", "video_id", "artists"],
        "properties": {"run": {"bsonType": "string"}, "video_id": {"bsonType": "string"},
                       "artists": {"bsonType": "array", "items": {"bsonType": "string"}}},
    },
    "playlist_items": {
        "required": ["run", "playlist", "video_id"],
        "properties": {"run": {"bsonType": "string"}, "playlist": {"bsonType": "string"},
                       "video_id": {"bsonType": "string"}},
    },
    "catalog": {
        "required": ["run", "track_id", "genres"],
        "properties": {"run": {"bsonType": "string"}, "track_id": {"bsonType": "int"},
                       "genres": {"bsonType": "array", "items": {"bsonType": "string"}}},
    },
}


def configure(db, names):
    existing = set(db.list_collection_names())
    for name in names:
        if name not in existing:
            db.create_collection(name, validator={"$jsonSchema": {"bsonType": "object", **SCHEMAS[name]}})
    indexes = {
        "plays": [("source_id", True), ("date_local", False), ("video_id", False)],
        "tracks": [("video_id", True)],
        "playlist_items": [("video_id", False)],
        "catalog": [("track_id", True), ("year", False), ("genre", False)],
    }
    for name in names:
        for field, unique in indexes[name]:
            db[name].create_index([("run", 1), (field, 1)], unique=unique)


def add(collection, rows):
    if rows:
        collection.insert_many(rows)


def subset(collection, run, *stages):
    return collection.aggregate([{"$match": {"run": run}}, *stages], allowDiskUse=True)


def group_by(collection, run, key, ordered=False, limit=None):
    stages = [
        {"$match": {key: {"$ne": None}}},
        {"$group": {"_id": "$" + key, "events": {"$sum": 1}}},
        {"$sort": {"_id": 1} if ordered else {"events": -1, "_id": 1}},
    ]
    if limit:
        stages.append({"$limit": limit})
    return [(row["_id"], row["events"]) for row in subset(collection, run, *stages)]


def load_takeout(db, run, root):
    audit = Counter()
    zone = sao_paulo()
    plays = []
    for row in history(root):
        kind = row["kind"]
        audit[f"history.{kind}.input"] += 1
        if row["platform"] != "music":
            audit[f"history.{kind}.{row['platform']}"] += 1
            continue
        audit[f"history.{kind}.{row['status']}"] += 1
        if row["status"] != "valid" or kind != "watch":
            continue
        at = row["at"].astimezone(zone)
        plays.append({"run": run, "source_id": row["id"], "played_utc": row["at"],
                      "date_local": at.date().isoformat(), "month": at.strftime("%Y-%m"),
                      "hour": at.hour, "video_id": row["video_id"], "title": row["title"], "channel": row["channel"]})
        if not row["video_id"]:
            audit["history.watch.music_without_video_id"] += 1
    add(db.plays, plays)
    library = {}
    for _, _, rows in tables(root, "musiclibraryanduploads", "musicbibliotecaeenvios"):
        audit["library.input"] += len(rows)
        for row in rows:
            key = csv_video_id(row)
            if not key:
                audit["library.invalid"] += 1
                continue
            if key in library:
                audit["library.duplicate"] += 1
                continue
            artists = [v.strip() for k, v in row.items() if
                       re.fullmatch(r"artistname\d+", k) and v and v.strip()]
            library[key] = {"run": run, "video_id": key, "title": get(row, "songtitle", "titulodamusica"),
                            "album": get(row, "albumtitle", "titulodoalbum"), "artists": list(dict.fromkeys(artists))}
    add(db.tracks, list(library.values()))
    known = set(library) | {p["video_id"] for p in plays if p["video_id"]}
    metadata, members, unresolved = playlists(root)
    by_id = {playlist_id: title or "Playlist sem título" for playlist_id, title, _ in metadata}
    items = [{"run": run, "playlist": by_id[key], "video_id": vid}
             for key, vid, _, _ in members if key and vid in known]
    add(db.playlist_items, items)
    audit["playlists.items_total"] = len(members)
    audit["playlists.unresolved_files"] = unresolved
    audit["playlists.music_items"] = len(items)
    return audit


def personal_report(db, run, audit):
    plays = db.plays.count_documents({"run": run})
    titles = list(subset(db.plays, run,
        {"$match": {"video_id": {"$ne": None}}},
        {"$group": {"_id": "$video_id", "title": {"$first": "$title"}, "events": {"$sum": 1}}},
        {"$sort": {"events": -1, "_id": 1}},
    ))
    linked = list(subset(db.plays, run,
        {"$lookup": {"from": "tracks", "let": {"key": "$video_id"}, "pipeline": [
            {"$match": {"$expr": {"$and": [{"$eq": ["$run", run]}, {"$eq": ["$video_id", "$$key"]}]}}}
        ], "as": "track"}},
        {"$unwind": "$track"},
        {"$group": {"_id": None, "events": {"$sum": 1}, "tracks": {"$addToSet": "$video_id"}}},
    ))
    matched_events = linked[0]["events"] if linked else 0
    audit["library.linked_events"] = matched_events
    audit["library.unlinked_events"] = plays - matched_events
    distinct_library = db.tracks.count_documents({"run": run})
    dates = list(subset(db.plays, run,
        {"$group": {"_id": None, "lo": {"$min": "$date_local"}, "hi": {"$max": "$date_local"}}}))
    period = f"{dates[0]['lo']} a {dates[0]['hi']}" if dates else "Período indisponível"
    metrics = [
        ["Eventos de escuta", plays],
        ["Faixas identificadas", len(titles)],
        ["Reproduções repetidas", sum(row["events"] - 1 for row in titles)],
        ["Faixas na biblioteca", distinct_library],
        ["Faixas da biblioteca ouvidas", len(linked[0]["tracks"]) if linked else 0],
        ["Eventos ligados à biblioteca (%)", round(100 * matched_events / plays, 1) if plays else None],
    ]
    month_rows = group_by(db.plays, run, "month", ordered=True)
    hour_rows = [(f"{hour:02}:00", count) for hour, count in group_by(db.plays, run, "hour", ordered=True)]
    charts = [
        series("Escutas por mês", "Mês", "Eventos", month_rows),
        series("Horários de escuta", "Hora local", "Eventos", hour_rows),
        series("Canais mais ouvidos", "Canal", "Eventos", group_by(db.plays, run, "channel", limit=10)),
    ]
    artists = subset(db.tracks, run,
        {"$unwind": "$artists"},
        {"$group": {"_id": "$artists", "count": {"$sum": 1}}},
        {"$sort": {"count": -1, "_id": 1}},
    )
    tables_ = [
        table("Faixas mais ouvidas", ["Faixa", "Eventos"],
              [(r["title"] or "Faixa sem título", r["events"]) for r in titles[:100]]),
        table("Biblioteca musical", ["Faixa", "Álbum", "Artistas"],
              [(r["title"], r["album"], ", ".join(r["artists"])) for r in
               db.tracks.find({"run": run}, sort=[("title", 1), ("video_id", 1)])]),
        table("Artistas na biblioteca", ["Artista", "Faixas"], [(r["_id"], r["count"]) for r in artists]),
        table("Playlists com faixas identificadas", ["Playlist", "Itens associados"],
              group_by(db.playlist_items, run, "playlist")),
    ]
    return report("Pulso Musical", "music", "takeout", {**SOURCE_TAKEOUT, "period": period},
                  "Veja o que você ouviu, quando voltou a uma faixa e como o histórico se conecta à sua biblioteca.",
                  metrics, charts, tables_, sorted(audit.items()))


def catalog_docs(source, run, audit):
    with ZipFile(source) as archive:
        with archive.open("fma_metadata/genres.csv") as raw:
            genres = {row["genre_id"]: row["title"] for row in csv.DictReader(io.TextIOWrapper(raw, encoding="utf-8"))}
        with archive.open("fma_metadata/tracks.csv") as raw:
            rows = csv.reader(io.TextIOWrapper(raw, encoding="utf-8", newline=""))
            fields = {key: index for index, key in enumerate(zip(next(rows), next(rows)))}
            next(rows)
            seen = set()

            def field(row, group, key):
                return row[fields[(group, key)]].strip() or None

            for row in rows:
                audit["Linhas da fonte"] += 1
                track_id = integers(row[0])
                if track_id is None or track_id in seen:
                    audit["IDs inválidos ou duplicados"] += 1
                    continue
                seen.add(track_id)
                date = timestamp(field(row, "album", "date_released"))
                top_genre = field(row, "track", "genre_top")
                all_genres = field(row, "track", "genres_all") or ""
                tags = [genres[key] for key in re.findall(r"\d+", all_genres) if key in genres]
                yield {"run": run, "track_id": track_id, "title": field(row, "track", "title"),
                       "artist": field(row, "artist", "name"), "artist_id": integers(field(row, "artist", "id")),
                       "album": field(row, "album", "title"), "album_id": integers(field(row, "album", "id")),
                       "genre": top_genre, "genres": tags, "year": date.year if date else None,
                       "duration": integers(field(row, "track", "duration")),
                       "listens": integers(field(row, "track", "listens"))}


def load_demo(db, run, source):
    audit = Counter()
    batch = []
    for doc in catalog_docs(source, run, audit):
        batch.append(doc)
        if len(batch) == 2000:
            add(db.catalog, batch)
            batch.clear()
    add(db.catalog, batch)
    return audit


def demo_report(db, run, audit, manifest):
    cat = db.catalog
    totals = next(subset(cat, run, {"$group": {
        "_id": None, "tracks": {"$sum": 1}, "artists": {"$addToSet": "$artist_id"},
        "albums": {"$addToSet": "$album_id"}, "seconds": {"$avg": "$duration"},
    }}), None)
    if totals is None:
        raise ValueError("Catálogo FMA vazio.")
    audit["Faixas importadas"] = totals["tracks"]
    for key, label in (("genre", "gênero principal"), ("year", "ano"), ("artist", "artista"),
                       ("duration", "duração"), ("listens", "reproduções")):
        audit[f"Faixas sem {label}"] = cat.count_documents({"run": run, key: None})
    metrics = [
        ["Faixas no catálogo", totals["tracks"]],
        ["Artistas identificados", sum(value is not None for value in totals["artists"])],
        ["Álbuns identificados", sum(value is not None for value in totals["albums"])],
        ["Duração média (min)", round(totals["seconds"] / 60, 1) if totals["seconds"] is not None else None],
    ]
    by_genre = list(subset(cat, run,
        {"$group": {"_id": {"$ifNull": ["$genre", "Gênero indisponível"]},
                    "tracks": {"$sum": 1}, "seconds": {"$avg": "$duration"}, "listens": {"$sum": "$listens"}}},
        {"$sort": {"tracks": -1, "_id": 1}},
    ))
    years = group_by(cat, run, "year", ordered=True)
    duration = list(subset(cat, run, {"$match": {"duration": {"$ne": None}}},
        {"$bucket": {"groupBy": "$duration", "boundaries": [0, 120, 240, 360, 600],
                     "default": "600+", "output": {"tracks": {"$sum": 1}}}}))
    duration_labels = {0: "Até 1:59", 120: "2:00 a 3:59", 240: "4:00 a 5:59", 360: "6:00 a 9:59", "600+": "10:00 ou mais"}
    charts = [
        series("Catálogo por gênero", "Gênero", "Faixas",
               [(r["_id"], r["tracks"]) for r in by_genre if r["_id"] != "Gênero indisponível"][:12]),
        series("Faixas por ano do álbum", "Ano", "Faixas", years),
        series("Faixas por duração", "Duração", "Faixas", [(duration_labels[r["_id"]], r["tracks"]) for r in duration]),
    ]
    top = cat.find({"run": run, "listens": {"$ne": None}}, sort=[("listens", -1), ("track_id", 1)], limit=100)
    tables_ = [
        table("Análise por gênero", ["Gênero", "Faixas", "Duração média (min)", "Reproduções no FMA"],
              [(r["_id"], r["tracks"], round(r["seconds"] / 60, 1) if r["seconds"] is not None else None,
                r["listens"]) for r in by_genre]),
        table("Faixas mais reproduzidas no FMA", ["Faixa", "Artista", "Álbum", "Gênero", "Reproduções"],
              [(r["title"], r["artist"], r["album"], r["genre"], r["listens"]) for r in top]),
        table("Artistas por volume de catálogo", ["Artista", "Faixas"], group_by(cat, run, "artist", limit=100)),
        table("Álbuns em destaque", ["Álbum", "Artista", "Faixas"],
              [(r["_id"]["album"], r["_id"]["artist"], r["tracks"]) for r in subset(cat, run,
               {"$match": {"album_id": {"$ne": None}, "album": {"$ne": None}}},
               {"$group": {"_id": {"id": "$album_id", "album": "$album", "artist": "$artist"},
                           "tracks": {"$sum": 1}}},
               {"$sort": {"tracks": -1, "_id.album": 1, "_id.id": 1}}, {"$limit": 100})]),
    ]
    return report("Pulso Musical", "music", "demo", manifest,
                  "Explore a diversidade de faixas, artistas e gêneros do Free Music Archive.",
                  metrics, charts, tables_, sorted(audit.items()))


def build(source, staged, mode, manifest):
    from pymongo.errors import PyMongoError

    run = staged.name
    names = ("plays", "tracks", "playlist_items") if mode == "takeout" else ("catalog",)
    client, db = database(mode)
    try:
        configure(db, names)
        if mode == "takeout":
            return personal_report(db, run, load_takeout(db, run, source))
        return demo_report(db, run, load_demo(db, run, source), manifest)
    except Exception as exc:
        for name in names:
            try:
                db[name].delete_many({"run": run})
            except PyMongoError:
                break
        if isinstance(exc, PyMongoError):
            raise ValueError("Falha no MongoDB local. Verifique o serviço, as permissões e as credenciais.") from None
        raise
    finally:
        client.close()


if __name__ == "__main__":
    main(build, 8766)

from collections import Counter
from datetime import date
import re
from uuid import uuid4

from .source_files import catalog_docs
from .bi_data import COLUMNS, event, extract
from .core import csv_video_id, get, history, playlists, tables


STATUS = {"valid": "Válido", "ads": "Google Ads", "invalid": "Inválido", "excluded": "Fora da análise"}


def takeout(source):
    rows = []
    audit = Counter()
    library = {}
    for _, _, data in tables(source, "musiclibraryanduploads", "musicbibliotecaeenvios"):
        audit["Linhas originais da biblioteca"] += len(data)
        for row in data:
            key = csv_video_id(row)
            if not key or key in library:
                audit["Linhas de biblioteca sem ID único"] += 1
                continue
            artists = list(dict.fromkeys(v.strip() for k, v in row.items()
                                         if re.fullmatch(r"artistname\d+", k) and v and v.strip()))
            library[key] = (get(row, "songtitle"), get(row, "albumtitle"), ", ".join(artists) or None)
            title, album, artist = library[key]
            event(rows, "Faixa salva", ConteudoID=key, Titulo=title, Origem=artist, Artista=artist, Album=album, Categoria="Biblioteca")
    tracks = dict(library)
    known = set(library)
    for row in history(source):
        if row["kind"] != "watch":
            continue
        audit["Entradas de visualização na origem"] += 1
        if row["platform"] != "music":
            audit["Entradas de outras plataformas"] += 1
            continue
        key = row.get("video_id")
        if key:
            known.add(key)
        title, album, artist = library.get(key, (None, None, None))
        channel = row.get("channel")
        if key and key not in tracks:
            tracks[key] = (row.get("title"), None, None)
        event(rows, "Escuta", at=row.get("at"), state=STATUS[row["status"]], ConteudoID=key,
              Titulo=title or row.get("title"), Origem=artist or channel, Artista=artist, Canal=channel,
              Album=album, Categoria="Na biblioteca" if key in library else "Fora da biblioteca",
              NaBiblioteca=int(key in library))
    metadata, members, unresolved = playlists(source)
    names = {key: title for key, title, _ in metadata}
    audit["Arquivos de playlist sem vínculo"] = unresolved
    for key, vid, _, _ in members:
        if key and vid in known:
            title, album, artist = tracks[vid]
            event(rows, "Faixa em playlist", ConteudoID=vid, Titulo=title, Album=album,
                  Artista=artist, Origem=names[key], Categoria="Playlists do Takeout")
    return rows, dict(audit)


def demo(source):
    rows = []
    audit = Counter()
    for row in catalog_docs(source, "public", audit):
        year = row["year"]
        day = date(year, 1, 1) if year and 1800 <= year <= 2026 else None
        event(rows, "Faixa de catálogo", day=day, ConteudoID=str(row["track_id"]),
              Titulo=row["title"], Origem=row["artist"], Artista=row["artist"], Album=row["album"],
              Categoria=row["genre"] or "Gênero indisponível", Tema=row["genre"],
              Visualizacoes=row["listens"], Duracao=row["duration"])
    return rows, dict(audit)


def prepare(source, mode):
    rows, audit = demo(source) if mode == "demo" else takeout(source)
    return rows, {"project": "Pulso Musical", "theme": "music", "engine": "MongoDB", "audit": audit}


def in_mongo(rows, mode, config):
    from pymongo import MongoClient, ASCENDING
    db_name = "portfolio_" + mode
    options = dict(host="127.0.0.1", port=17066, authSource=db_name,
                   directConnection=True, serverSelectionTimeoutMS=6000)
    run = uuid4().hex
    with MongoClient(**options, username="loader_" + mode, password=config[f"DB_{mode.upper()}_LOADER"]) as client:
        db = client[db_name]
        if "fato" not in db.list_collection_names():
            db.create_collection("fato", validator={"$jsonSchema": {
                "bsonType": "object", "required": ["run", "Linha", "Tipo", "Estado"],
                "properties": {"run": {"bsonType": "string"}, "Linha": {"bsonType": "int"},
                               "Tipo": {"bsonType": "string"}, "Estado": {"bsonType": "string"}},
            }})
        db.fato.create_index([("run", ASCENDING), ("Linha", ASCENDING)], unique=True)
        db.fato.create_index([("run", ASCENDING), ("Tipo", ASCENDING), ("Data", ASCENDING)])
        try:
            for first in range(0, len(rows), 1500):
                db.fato.insert_many([dict(row, run=run) for row in rows[first:first+1500]])
            groups = {doc["_id"]: doc["registros"] for doc in db.fato.aggregate([
                {"$match": {"run": run}},
                {"$group": {"_id": "$Tipo", "registros": {"$sum": 1}}},
            ])}
            if sum(groups.values()) != len(rows):
                raise RuntimeError("Quantidade da importação MongoDB diverge da origem.")
            db.atual.replace_one({"_id": "dataset"}, {"_id": "dataset", "run": run}, upsert=True)
        except Exception:
            db.fato.delete_many({"run": run})
            raise
    with MongoClient(**options, username="reader_" + mode, password=config[f"DB_{mode.upper()}_READER"]) as client:
        query = {"run": run}
        projection = {"_id": 0, **{key: 1 for key in COLUMNS}}
        extracted = list(client[db_name].fato.find(query, projection, sort=[("Linha", ASCENDING)]))
    return extracted, groups


if __name__ == "__main__":
    extract(prepare, in_mongo)

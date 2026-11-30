import csv
import io
import re
from zipfile import ZipFile

from .core import integers, timestamp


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

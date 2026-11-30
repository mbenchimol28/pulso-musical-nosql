import argparse
from collections import Counter
import csv
from datetime import date
import json
import os
from pathlib import Path
import re
import tempfile
import time

from analytics.core import ROOT, SOURCE_TAKEOUT, public_manifest, safe_output, sao_paulo, timestamp


COLUMNS = {
    "Linha": "int64", "Data": "dateTime", "Hora": "int64", "DiaSemana": "string",
    "Tipo": "string", "Estado": "string", "ConteudoID": "string", "Titulo": "string",
    "Origem": "string", "Artista": "string", "Canal": "string", "Tema": "string",
    "Album": "string", "Categoria": "string", "Visualizacoes": "int64",
    "Curtidas": "int64", "Comentarios": "int64", "Duracao": "int64", "NaBiblioteca": "int64",
    "Quantidade": "int64",
}
DAYS = ("Seg", "Ter", "Qua", "Qui", "Sex", "Sáb", "Dom")
SCHEMA = ROOT / "data" / "source.json"


def event(rows, kind, *, at=None, day=None, state="Válido", **details):
    if isinstance(at, str):
        at = timestamp(at)
    local = at.astimezone(sao_paulo()) if at else None
    day = local.date() if local else day
    entry = {
        "Linha": len(rows) + 1, "Data": day.isoformat() if day else None,
        "Hora": local.hour if local else None, "DiaSemana": DAYS[day.weekday()] if day else None,
        "Tipo": kind, "Estado": state, "Quantidade": 1, **details,
    }
    rows.append({key: entry.get(key) for key in COLUMNS})


def runtime_values(path):
    config = {}
    for line in (path / "stack.env").read_text(encoding="utf-8-sig").splitlines():
        key, sep, value = line.partition("=")
        if sep and key.startswith("DB_"):
            config[key] = value
    for key in ("DB_DEMO_LOADER", "DB_DEMO_READER", "DB_TAKEOUT_LOADER", "DB_TAKEOUT_READER"):
        if not re.fullmatch(r"[0-9a-f]{48}", config.get(key, "")):
            raise ValueError("Configure o banco e o túnel com tools/start-stack.ps1.")
    return config


def aggregate(rows, group, measure=lambda row: 1, *, predicate=lambda row: True):
    buckets = Counter()
    for row in rows:
        if predicate(row):
            value = group(row)
            if value is not None:
                buckets[value] += measure(row) or 0
    return buckets


def extract(prepare, database):
    parser = argparse.ArgumentParser(description="Importa dados, reconcilia o banco e gera Power BI + análise.")
    parser.add_argument("--mode", choices=("demo", "takeout"), required=True)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--runtime", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--offline", action="store_true", help="Prévia do código enquanto o Docker é iniciado.")
    args = parser.parse_args()
    if not args.offline and not args.runtime:
        parser.error("--runtime é obrigatório para ler pelo túnel SSH.")
    source = args.source.resolve(strict=True)
    out = safe_output(args.out, source)
    if out.exists():
        parser.error("Indique um novo diretório de saída para manter versões anteriores.")
    identity = public_manifest(source) if args.mode == "demo" else SOURCE_TAKEOUT
    rows, info = prepare(source, args.mode)
    counts = dict(Counter(row["Tipo"] for row in rows))
    if not args.offline:
        rows, from_db = database(rows, args.mode, runtime_values(args.runtime.resolve()))
        if {str(k): int(v) for k, v in from_db.items()} != counts:
            raise RuntimeError("O banco e a origem divergem por tipo de registro.")
    if not rows or len(set(row["Linha"] for row in rows)) != len(rows):
        raise ValueError("A extração precisa conter linhas identificadas e únicas.")
    meta = {
        **info, "source": identity, "mode": args.mode, "connection": not args.offline, "counts": counts,
    }
    out.parent.mkdir(parents=True, exist_ok=True)
    from analytics.powerbi import write_project
    from analytics.editorial import write_editorial
    with tempfile.TemporaryDirectory(prefix=".bi-stage-", dir=out.parent) as tmp:
        stage = Path(tmp) / "entrega"
        stage.mkdir()
        with (stage / "dados.csv").open("w", encoding="utf-8-sig", newline="") as handle:
            writer = csv.DictWriter(handle, COLUMNS)
            writer.writeheader()
            writer.writerows(rows)
        (stage / "controles.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
        write_project(stage, rows, meta)
        write_editorial(stage, rows, meta)
        for attempt in range(5):
            try:
                stage.rename(out)
                break
            except PermissionError:
                if os.name != "nt" or attempt == 4 or out.exists():
                    raise
                time.sleep(0.15 * (attempt + 1))
    print("Projeto gerado e dados reconciliados." if not args.offline else "Prévia offline gerada.")
    print(out)

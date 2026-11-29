"""Promote the reviewed public snapshot into the GitHub Pages artifact."""
import argparse
import hashlib
import json
import re
import shutil
from pathlib import Path
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parent.parent
PAYLOAD = ("report.json", "relatorio.xlsx")
WEB = ("index.html", "styles.css", "app.js")
PRIVATE = re.compile(rb"Google Takeout|mongodb(?:\+srv)?://|history\.(?:watch|search)\.|[A-Za-z]:\\(?:Users|takeout)", re.I)


def digest(path):
    with path.open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def validate(source, manifest, hashes):
    report = json.loads((source / "report.json").read_text(encoding="utf-8"))
    if report.get("kind") != "demo" or report.get("source") != manifest:
        raise ValueError("A publicação aceita apenas o relatório da fonte pública oficial.")
    if set(hashes) != set(PAYLOAD) or any(digest(source / name) != hashes[name] for name in PAYLOAD):
        raise ValueError("Os artefatos precisam corresponder aos hashes públicos revisados.")
    if PRIVATE.search((source / "report.json").read_bytes()):
        raise ValueError("O JSON contém uma marca de dados pessoais.")
    with ZipFile(source / "relatorio.xlsx") as archive:
        if "[Content_Types].xml" not in archive.namelist() or not any(
            re.fullmatch(r"xl/(?:drawings/)?charts/chart\d+\.xml", name) for name in archive.namelist()
        ):
            raise ValueError("A planilha pública precisa ser um XLSX com gráfico.")
        for name in archive.namelist():
            if name.startswith(("xl/externalLinks/", "xl/connections", "xl/vbaProject")):
                raise ValueError("Vínculo externo ou macro no Excel público.")
            if name.endswith(".rels") and b'TargetMode="External"' in archive.read(name):
                raise ValueError("Relacionamento externo no Excel público.")
            if name.endswith(".xml") and PRIVATE.search(archive.read(name)):
                raise ValueError("O Excel contém uma marca de dados pessoais.")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    source = ROOT / "demo"
    manifest = json.loads((ROOT / "data" / "source.json").read_text(encoding="utf-8"))
    hashes = json.loads((source / "sha256.json").read_text(encoding="utf-8"))
    validate(source, manifest, hashes)
    destination = args.destination.resolve()
    if destination.exists():
        raise ValueError("Use um destino novo para empacotar o site.")
    destination.mkdir(parents=True)
    for name in WEB:
        shutil.copyfile(ROOT / "web" / name, destination / name)
    for name in PAYLOAD:
        shutil.copyfile(source / name, destination / name)
    (destination / ".nojekyll").touch()
    print("Demonstração pública verificada e empacotada.")


if __name__ == "__main__":
    main()

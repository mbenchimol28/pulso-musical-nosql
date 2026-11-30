"""Build the GitHub Pages payload from the validated public reports."""
import argparse
from base64 import b64decode
import hashlib
import json
from pathlib import Path, PurePosixPath
import re
import shutil
from zipfile import ZIP_DEFLATED, ZipFile
import zlib


ROOT = Path(__file__).resolve().parent.parent
FILES = ("Relatorio.html", "power-bi.zip", "reconciliacao-r.csv", "serie-r.png", "controles.json")
PRIVATE = re.compile(rb"Google Takeout|mongodb(?:\+srv)?://|[A-Z]:\\(?:\\)?takeout|_analytics-data", re.I)
EXPECTED = {"Foco Vídeo": ("Vídeo público", 3951), "Pulso Musical": ("Faixa de catálogo", 106574)}


def hash_file(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def public_control(path, approved):
    info = json.loads((path / "controles.json").read_text(encoding="utf-8"))
    if info.get("mode") != "demo" or info.get("source") != approved or info.get("connection") is not True:
        raise ValueError("A publicação exige a base pública aprovada e reconciliada pelo Docker.")
    project = EXPECTED.get(info.get("project"))
    if not project or info.get("counts") != {project[0]: project[1]}:
        raise ValueError("A contagem da base pública diverge da origem.")
    return project


def inspect_powerbi(file, expected):
    kind, count = expected
    with ZipFile(file) as archive:
        names = archive.namelist()
        if len(names) != len(set(names)) or not any(name.endswith(".pbip") for name in names):
            raise ValueError("O pacote deve conter um projeto Power BI completo.")
        for name in names:
            rel = PurePosixPath(name)
            if rel.is_absolute() or ".." in rel.parts or "\\" in name or ".pbi" in rel.parts:
                raise ValueError("Caminho de arquivo incompatível com o pacote público.")
            if PRIVATE.search(archive.read(name)):
                raise ValueError("Marca de origem pessoal em um recurso do Power BI.")
        model = json.loads(archive.read("Painel.SemanticModel/model.bim"))
        fact = next(table for table in model["model"]["tables"] if table["name"] == "Fato")
        index = next(i for i, col in enumerate(fact["columns"]) if col["name"] == "Tipo")
        expression = "\n".join(fact["partitions"][0]["source"]["expression"])
        chunks = re.findall(r'"([A-Za-z0-9+/=]+)"', expression.split("}),", 1)[0])
        rows = json.loads(zlib.decompress(b64decode("".join(chunks), validate=True), wbits=-15))
        if len(rows) != count or any(row[index] != kind for row in rows):
            raise ValueError("O modelo contém registros fora da base pública permitida.")


def validate(path, approved, hashes):
    expected = public_control(path, approved)
    if set(hashes) != set(FILES) or any(hash_file(path / name) != hashes[name] for name in FILES):
        raise ValueError("Arquivos da demonstração divergentes dos hashes aprovados.")
    for name in ("controles.json", "Relatorio.html", "reconciliacao-r.csv"):
        if PRIVATE.search((path / name).read_bytes()):
            raise ValueError("Marca de dados pessoais no pacote público.")
    inspect_powerbi(path / "power-bi.zip", expected)


def release(snapshot, demo, approved):
    expected = public_control(snapshot, approved)
    demo.mkdir(exist_ok=True)
    with ZipFile(demo / "power-bi.zip", "w", ZIP_DEFLATED, compresslevel=7) as archive:
        for notice in ("LICENSE-Microsoft.txt", "NOTICE-Microsoft.txt"):
            archive.write(ROOT / "powerbi" / notice, notice)
        for path in sorted(snapshot.rglob("*")):
            rel = path.relative_to(snapshot)
            if not path.is_file() or ".pbi" in rel.parts or path.suffix in {".pbix", ".abf"}:
                continue
            if rel.parts[0] in {"Painel.Report", "Painel.SemanticModel"} or path.suffix == ".pbip":
                archive.write(path, rel.as_posix())
    inspect_powerbi(demo / "power-bi.zip", expected)
    for name in FILES:
        if name != "power-bi.zip":
            source = snapshot / name
            if source.suffix in {".html", ".csv", ".json"}:
                (demo / name).write_bytes(source.read_bytes().replace(b"\r\n", b"\n"))
            else:
                shutil.copyfile(source, demo / name)
    hashes = {name: hash_file(demo / name) for name in FILES}
    validate(demo, approved, hashes)
    (demo / "sha256.json").write_text(json.dumps(hashes, indent=2) + "\n", encoding="utf-8", newline="\n")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("directory", type=Path)
    parser.add_argument("--release", action="store_true")
    args = parser.parse_args()
    approved = json.loads((ROOT / "data" / "source.json").read_text(encoding="utf-8"))
    demo = ROOT / "demo"
    if args.release:
        release(args.directory, demo, approved)
    else:
        hashes = json.loads((demo / "sha256.json").read_text(encoding="utf-8"))
        validate(demo, approved, hashes)
        args.directory.mkdir(parents=True, exist_ok=False)
        for name in FILES:
            shutil.copyfile(demo / name, args.directory / ("index.html" if name == "Relatorio.html" else name))
        (args.directory / ".nojekyll").touch()
    print("Projeto Power BI e relatório público validados.")


if __name__ == "__main__":
    main()

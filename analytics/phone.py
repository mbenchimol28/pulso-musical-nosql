"""Add portrait layouts to existing native PBIR visuals."""
import argparse
import json
from pathlib import Path


SCHEMA = "https://developer.microsoft.com/json-schemas/fabric/item/report/definition/visualContainerMobileState/2.4.0/schema.json"
WIDTH, HALF, GAP = 323, 158, 7
CARDS = {"card", "cardVisual"}
TABLES = {"tableEx", "pivotTable"}


def literal(value):
    return {"expr": {"Literal": {"Value": value}}}


def phone_format(file, visual, width):
    definition = visual["visual"]
    kind = definition["visualType"]
    if kind == "cardVisual" and width == HALF:
        return {"objects": {"label": [{"selector": {"id": "default"}, "properties": {"fontSize": literal("9D")}}]}}
    if kind == "tableEx":
        query = definition.get("query", {})
        projections = query.get("queryState", {}).get("Values", {}).get("projections", [])
        sort = query.get("sortDefinition", {}).get("sort", [])
        if sort and any(item["queryRef"].startswith("Fato.") for item in projections):
            original = list(projections)
            primary = sort[0]["field"]
            if "Measure" in primary:
                projections.sort(key=lambda item: item["field"] != primary)
            else:
                # Keep the date and the title visible together in the record list.
                projections.sort(key=lambda item: 0 if item["field"] == primary else
                                 1 if item.get("queryRef") == "Fato.Titulo" else 2)
            if projections != original:
                file.write_text(json.dumps(visual, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
            sizes = [88, 177] + [110] * max(0, len(projections) - 2)
            return {"objects": {
                "columnHeaders": [{"properties": {
                    "autoSizeColumnWidth": literal("false"), "customColumnWidth": literal("true")
                }}],
                "columnWidth": [
                    {"selector": {"metadata": p["queryRef"]}, "properties": {"value": literal(f"{size}D")}}
                    for p, size in zip(projections, sizes)
                ],
            }}
    if kind.endswith("Chart"):
        return {"visualContainerObjects": {"subTitle": [{"properties": {"show": literal("false")}}]}}
    return {}


def load(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def rows_for_page(visuals):
    def kind(item):
        return item[1]["visual"]["visualType"]

    def box(item):
        return item[1]["position"]

    # Keep the existing title, filters and analysis visuals, omitting the desktop sidebar.
    desktop = [item for item in visuals if box(item)["x"] >= 230]
    headers = [item for item in desktop if kind(item) == "textbox"]
    slicers = [item for item in desktop if kind(item) == "slicer"]
    cards = [item for item in desktop if kind(item) in CARDS]
    charts = [item for item in desktop if kind(item) not in CARDS | {"textbox", "slicer", "actionButton"}]
    reset = [item for item in desktop if kind(item) == "actionButton"]
    if headers:
        yield headers[:1], 54
    if slicers:
        yield slicers[:2], 80
        if len(slicers) >= 3:
            yield slicers[2:4], 80
    if cards:
        yield cards[:1], 92
        if len(cards) > 1:
            yield cards[1:3], 96
    if not slicers and not cards:
        # Methodology contains the source, author credit and the import audit.
        for item in headers[2:]:
            text = item[1]["visual"]["objects"]["general"][0]["properties"]["paragraphs"]
            lengths = [sum(len(run["value"]) for run in paragraph["textRuns"]) for paragraph in text]
            height = 13 + 29 * sum(max(1, (length + 27) // 28) for length in lengths)
            yield [item], height
    for item in charts:
        yield [item], 310 if kind(item) in TABLES else 242
    if len(cards) > 3:
        yield cards[3:5], 96
    if reset:
        yield reset, 48


def place(rows, root):
    position_y = 0
    order = 0
    for items, height in rows:
        if not 1 <= len(items) <= 2 or height <= 0:
            raise ValueError("Cada linha móvel deve ter um ou dois visuais e altura positiva.")
        width = WIDTH if len(items) == 1 else HALF
        for index, (file, visual) in enumerate(items):
            target = file.with_name("mobile.json")
            if not target.is_relative_to(root):
                raise ValueError("Visual fora do relatório.")
            mobile = {
                "$schema": SCHEMA,
                "position": {"x": index * (HALF + GAP), "y": position_y, "z": order * 1000,
                             "width": width, "height": height, "tabOrder": order * 1000},
                **phone_format(file, visual, width),
            }
            target.write_text(json.dumps(mobile, indent=2) + "\n", encoding="utf-8")
            order += 1
        position_y += height + GAP
    if not order:
        raise ValueError("Página sem visuais para o layout móvel.")
    return order


def write_phone_layout(report):
    root = report / "definition" / "pages"
    page_names = load(root / "pages.json")["pageOrder"]
    totals = {}
    for page in page_names:
        paths = (root / page / "visuals").glob("*/visual.json")
        visuals = [(path, load(path)) for path in paths]
        visuals.sort(key=lambda item: item[1]["position"]["tabOrder"])
        totals[page] = place(rows_for_page(visuals), root)
    return totals


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report", type=Path)
    print(write_phone_layout(parser.parse_args().report))

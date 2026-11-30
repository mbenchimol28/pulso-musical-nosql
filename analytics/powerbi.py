"""Build a native PBIP report and a portable Power Query snapshot."""
from base64 import b64encode
from datetime import date, timedelta
from hashlib import sha256
import json
from pathlib import Path
import shutil
from uuid import NAMESPACE_URL, uuid5
import zlib

from .bi_data import COLUMNS
from .core import ROOT
from .phone import write_phone_layout


FABRIC = "https://developer.microsoft.com/json-schemas/fabric/"
DEFINITION = FABRIC + "item/report/definition/"
VISUAL_SCHEMA = DEFINITION + "visualContainer/2.9.0/schema.json"
PAGE_WIDTH, PAGE_HEIGHT = 1600, 900
NAV_WIDTH = 195
MAIN_LEFT, MAIN_WIDTH = 240, 1335
WHITE = "#FFFFFF"
INK = "#171924"
MUTED = "#585B70"
GRAY = "#F1F2F6"
EDGE = "#D7DBE5"
FONT = "Segoe UI"

PALETTES = {
    "video": {"accent": "#D22D44", "highlight": "#FFA0AD", "ink": "#251A26", "side": "#201A25",
              "tile": "#392634", "selected": "#FFE6EA", "hues": ["#D22D44", "#6472AB", "#392634", "#C98460", "#439A9B"]},
    "music": {"accent": "#AE2358", "highlight": "#FDA3C6", "ink": "#21192A", "side": "#191624",
              "tile": "#362239", "selected": "#FFEAF3", "hues": ["#AE2358", "#765DA9", "#38887D", "#BB7359", "#414979"]},
}

DESCRIPTIONS = {
    "Eventos": "Linhas do extrato no contexto atual, incluindo categorias de controle quando selecionadas.",
    "Vídeos únicos": "IDs válidos de vídeo distintos, com remoção de valores ausentes.",
    "Faixas únicas": "IDs válidos de faixa distintos, com remoção de valores ausentes.",
    "Cobertura de data": "Proporção das linhas selecionadas com data conhecida.",
    "Curtidas por 100 views": "Razão entre curtidas e visualizações das linhas elegíveis. Exibição em percentual.",
    "Cobertura da biblioteca": "Escutas vinculadas por ID divididas pelas escutas válidas no contexto.",
    "Repetições": "Escutas com ID conhecido menos o número de IDs distintos no recorte.",
}


def write_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def m_string(value):
    return '"' + value.replace('"', '""') + '"'


def m_expression(rows, schema):
    values = [[row.get(key) for key in schema] for row in rows]
    binary = json.dumps(values, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode()
    deflater = zlib.compressobj(level=9, wbits=-15)
    data = b64encode(deflater.compress(binary) + deflater.flush()).decode("ascii")
    blocks = [m_string(data[i:i+16000]) for i in range(0, len(data), 16000)]
    keys = ", ".join(m_string(key) for key in schema)
    formats = {"string": "type text", "int64": "Int64.Type", "dateTime": "type date"}
    types = ", ".join("{" + m_string(key) + ", " + formats[kind] + "}" for key, kind in schema.items())
    return [
        "let", "    Snapshot = Text.Combine({",
        "        " + ",\n        ".join(blocks),
        "    }),",
        "    Data = Json.Document(Binary.Decompress(Binary.FromText(Snapshot, BinaryEncoding.Base64), Compression.Deflate)),",
        "    Linhas = Table.FromRows(Data, {" + keys + "}),",
        '    Tipos = Table.TransformColumnTypes(Linhas, {' + types + '}, "en-CA")',
        "in", "    Tipos",
    ]


def tabular(name, rows, types, *, hidden=(), descriptions=None, measures=None, date_key=False):
    columns = []
    for key, kind in types.items():
        col = {"name": key, "dataType": kind, "sourceColumn": key, "summarizeBy": "none"}
        if key in hidden:
            col["isHidden"] = True
        if kind == "dateTime":
            col["formatString"] = "dd/MM/yyyy"
        if date_key and key == "Data":
            col["isKey"] = True
        if key == "DiaSemana":
            col["sortByColumn"] = "Ordem"
        if descriptions and key in descriptions:
            col["description"] = descriptions[key]
        columns.append(col)
    result = {
        "name": name, "columns": columns,
        "partitions": [{"name": name, "mode": "import", "source": {"type": "m", "expression": m_expression(rows, types)}}],
    }
    if date_key:
        result["dataCategory"] = "Time"
    if measures:
        result["measures"] = measures
    return result


def filter_type(kind):
    return 'KEEPFILTERS(Fato[Tipo] = "' + kind + '")'


def count_kind(kind, valid=True):
    filters = [filter_type(kind)]
    if valid:
        filters.append('KEEPFILTERS(Fato[Estado] = "Válido")')
    return "CALCULATE([Eventos], " + ", ".join(filters) + ")"


def config(meta):
    public = meta["mode"] == "demo"
    music = meta["theme"] == "music"
    number = "#,0"
    percent = "0.0%"
    dec = "0.0"
    metrics = {
        "Eventos": ("COUNTROWS(Fato)", number),
        "Origens identificadas": ("DISTINCTCOUNTNOBLANK(Fato[Origem])", number),
        "Cobertura de data": ("DIVIDE(COUNT(Fato[Data]), [Eventos])", percent),
        "Duração mediana (min)": ("DIVIDE(MEDIAN(Fato[Duracao]), 60)", dec),
        "Duração média (min)": ("DIVIDE(AVERAGE(Fato[Duracao]), 60)", dec),
        "Linhas auditadas": ("SUM(Qualidade[Quantidade])", number),
    }
    if music and public:
        main, alt = "Faixas", "Reproduções FMA"
        metrics.update({
            main: (count_kind("Faixa de catálogo"), number),
            alt: ("SUM(Fato[Visualizacoes])", number),
            "Nomes de artista": ("DISTINCTCOUNTNOBLANK(Fato[Artista])", number),
            "Títulos de álbum": ("DISTINCTCOUNTNOBLANK(Fato[Album])", number),
        })
        cards = [main, "Nomes de artista", "Títulos de álbum", "Duração média (min)", "Cobertura de data"]
        info = "O eixo temporal usa o ano do álbum. Durações são características do catálogo. Reproduções se referem ao histórico registrado pelo FMA."
    elif music:
        main, alt = "Escutas", "Escutas com vínculo"
        mfilter = filter_type("Escuta")
        metrics.update({
            main: (count_kind("Escuta"), number),
            "Faixas únicas": ('CALCULATE(DISTINCTCOUNTNOBLANK(Fato[ConteudoID]), ' + mfilter + ', KEEPFILTERS(Fato[Estado] = "Válido"))', number),
            "Escutas com artista": ('CALCULATE([Escutas], KEEPFILTERS(Fato[Artista] <> BLANK()))', number),
            "Artistas na coleção": ('CALCULATE(DISTINCTCOUNTNOBLANK(Fato[Artista]), ' + filter_type("Faixa salva") + ')', number),
            "Escutas identificadas": ('CALCULATE([Escutas], KEEPFILTERS(Fato[ConteudoID] <> BLANK()))', number),
            "Repetições": ("[Escutas identificadas] - [Faixas únicas]", number),
            "Faixas salvas": (count_kind("Faixa salva"), number),
            "Itens de playlists": (count_kind("Faixa em playlist"), number),
            alt: ('CALCULATE([Escutas], KEEPFILTERS(Fato[NaBiblioteca] = 1))', number),
            "Cobertura da biblioteca": ("DIVIDE([Escutas com vínculo], [Escutas])", percent),
        })
        cards = [main, "Faixas únicas", "Artistas na coleção", "Faixas salvas", "Escutas com artista"]
        info = "Uma escuta é um evento registrado. O artista vem da biblioteca quando há vínculo por ID. Os canais do histórico têm um campo próprio. O Takeout musical não fornece gêneros."
    elif public:
        main, alt = "Visualizações no recorte", "Curtidas por 100 views"
        metrics.update({
            "Vídeos": (count_kind("Vídeo público"), number),
            main: ("SUM(Fato[Visualizacoes])", number),
            "Curtidas no recorte": ("SUM(Fato[Curtidas])", number),
            "Comentários públicos": ("SUM(Fato[Comentarios])", number),
            alt: (
                "VAR Elegiveis = FILTER(Fato, Fato[Visualizacoes] > 0 && NOT ISBLANK(Fato[Curtidas])) "
                "RETURN DIVIDE(SUMX(Elegiveis, Fato[Curtidas]), SUMX(Elegiveis, Fato[Visualizacoes]))", percent
            ),
        })
        cards = ["Vídeos", "Origens identificadas", main, "Curtidas no recorte", alt]
        info = "A amostra compara vídeos por data de publicação. As visualizações são contagens acumuladas coletadas pela autora e refletem o recorte do estudo."
    else:
        main, alt = "Visualizações registradas", "Pesquisas registradas"
        metrics.update({
            main: (count_kind("Visualização"), number),
            alt: (count_kind("Pesquisa"), number),
            "Vídeos únicos": ('CALCULATE(DISTINCTCOUNTNOBLANK(Fato[ConteudoID]), ' + filter_type("Visualização")
                              + ', KEEPFILTERS(Fato[Estado] = "Válido"))', number),
            "Canais assistidos": ('CALCULATE(DISTINCTCOUNTNOBLANK(Fato[Canal]), ' + filter_type("Visualização") + ')', number),
            "Inscrições": (count_kind("Inscrição"), number),
            "Vídeos próprios": (count_kind("Vídeo próprio"), number),
            "Eventos Google Ads": ('CALCULATE([Eventos], KEEPFILTERS(Fato[Estado] = "Google Ads"))', number),
            "Comentários": (count_kind("Comentário"), number),
            "Chats": (count_kind("Chat"), number),
            "Playlists": (count_kind("Playlist"), number),
            "Itens de playlists": ("CALCULATE(SUM(Fato[Quantidade]), " + filter_type("Playlist") + ")", number),
            "MP4 (GiB)": ("DIVIDE(CALCULATE(SUM(Fato[Quantidade]), " + filter_type("MP4") + "), 1073741824)", dec),
        })
        cards = [main, "Vídeos únicos", "Canais assistidos", alt, "Inscrições"]
        info = "Cada visualização representa uma ocorrência no histórico. Os temas pessoais são hipóteses por palavras no título. Os grupos sem evidência suficiente ficam sem classificação."
    metrics["Participação da categoria"] = (
        "DIVIDE([" + main + "], CALCULATE([" + main + "], REMOVEFILTERS(Categorias)))", percent
    )
    if not public:
        focus = "Escuta" if music else "Visualização"
        scope = f'REMOVEFILTERS(Calendario), Fato[Tipo] = "{focus}", Fato[Estado] = "Válido"'
        metrics["Média móvel 7 dias"] = (
            f"VAR Dia = MAX(Calendario[Data]) VAR Primeiro = CALCULATE(MIN(Fato[Data]), {scope}) "
            f"VAR Ultimo = CALCULATE(MAX(Fato[Data]), {scope}) "
            "RETURN IF(NOT ISBLANK(Primeiro) && Dia >= Primeiro && Dia <= Ultimo, "
            f"AVERAGEX(DATESINPERIOD(Calendario[Data], Dia, -7, DAY), COALESCE([{main}], 0)))", dec
        )
    metrics["Variação no período"] = (
        "VAR Dia = MAX(Calendario[Data]) VAR Inicio = DATE(YEAR(Dia), MONTH(Dia), 1) "
        "VAR Anterior = EDATE(Inicio, -1) VAR Atual = CALCULATE([" + main + "], REMOVEFILTERS(Calendario), "
        "DATESBETWEEN(Calendario[Data], Inicio, EOMONTH(Inicio, 0))) VAR Base = CALCULATE(["
        + main + "], REMOVEFILTERS(Calendario), DATESBETWEEN(Calendario[Data], Anterior, Inicio - 1)) "
        "RETURN DIVIDE(Atual - Base, Base)", percent
    )
    return dict(metrics=metrics, cards=cards, main=main, alt=alt, detail=info, public=public, music=music)


def build_model(model_dir, rows, meta, cfg):
    days = [date.fromisoformat(row["Data"]) for row in rows if row["Data"]]
    first, last = (min(days), max(days)) if days else (date(2000, 1, 1), date(2000, 1, 1))
    first, last = date(first.year, 1, 1), date(last.year, 12, 31)
    calendar = []
    pt_days = ("Seg", "Ter", "Qua", "Qui", "Sex", "Sáb", "Dom")
    for step in range((last-first).days + 1):
        day = first + timedelta(days=step)
        calendar.append({"Data": day.isoformat(), "Ano": day.year, "Mes": day.strftime("%Y-%m"),
                         "Trimestre": f"{day.year} T{(day.month - 1)//3 + 1}", "DiaSemana": pt_days[day.weekday()],
                         "Ordem": day.weekday() + 1})
    calendar_types = {"Data": "dateTime", "Ano": "int64", "Mes": "string", "Trimestre": "string",
                      "DiaSemana": "string", "Ordem": "int64"}
    categories = [{"Categoria": value} for value in sorted({row["Categoria"] for row in rows if row["Categoria"]})]
    audit = [{"Controle": key, "Quantidade": value} for key, value in sorted(meta["audit"].items())]
    audit.extend({"Controle": "Carregado · " + key, "Quantidade": value} for key, value in sorted(meta["counts"].items()))
    measures = [
        {"name": name, "expression": expression, "formatString": typ,
         "displayFolder": "Tempo" if name in {"Variação no período", "Média móvel 7 dias"} else "Indicadores",
         "description": DESCRIPTIONS.get(name, name + " no contexto de filtros selecionado.")}
        for name, (expression, typ) in cfg["metrics"].items()
    ]
    fact_cols = {key: kind for key, kind in COLUMNS.items() if key != "DiaSemana"}
    tables = [
        tabular("Fato", rows, fact_cols, hidden=("Linha", "Data", "Categoria", "NaBiblioteca", "Quantidade", "ConteudoID"),
                descriptions={"Artista": "Crédito da biblioteca ou do catálogo. Vazio quando não informado.",
                              "Canal": "Canal publicado no registro de atividade ou no catálogo de vídeos.",
                              "Tema": "Categoria da base pública ou tema inferido do título no Takeout de vídeo."},
                measures=measures),
        tabular("Calendario", calendar, calendar_types, hidden=("Ordem",), date_key=True),
        tabular("Categorias", categories, {"Categoria": "string"}),
        tabular("Qualidade", audit, {"Controle": "string", "Quantidade": "int64"}),
    ]
    relationships = [
        {"name": str(uuid5(NAMESPACE_URL, meta["theme"] + "-calendar")),
         "fromTable": "Fato", "fromColumn": "Data", "toTable": "Calendario", "toColumn": "Data"},
        {"name": str(uuid5(NAMESPACE_URL, meta["theme"] + "-category")),
         "fromTable": "Fato", "fromColumn": "Categoria", "toTable": "Categorias", "toColumn": "Categoria"},
    ]
    write_json(model_dir / "model.bim", {
        "name": "Painel", "compatibilityLevel": 1600,
        "model": {
            "culture": "pt-BR", "sourceQueryCulture": "pt-BR", "defaultPowerBIDataSourceVersion": "powerBI_V3",
            "dataAccessOptions": {"legacyRedirects": True, "returnErrorValuesAsNull": False},
            "tables": tables, "relationships": relationships,
            "annotations": [{"name": "PBI_QueryOrder", "value": json.dumps([t["name"] for t in tables])}],
        },
    })
    write_json(model_dir / "definition.pbism", {
        "$schema": FABRIC + "item/semanticModel/definitionProperties/1.0.0/schema.json",
        "version": "1.0", "settings": {"qnaEnabled": False},
    })
    query = model_dir / "DAXQueries" / "Conferência.dax"
    query.parent.mkdir()
    values = ",\n    ".join(f'"{name}", [{name}]' for name in dict.fromkeys(["Eventos", *cfg["cards"], "Cobertura de data"])
                           if name in cfg["metrics"])
    query.write_text("EVALUATE\nROW (\n    " + values + "\n)\n", encoding="utf-8")


def expr(value):
    if isinstance(value, bool):
        literal = str(value).lower()
    elif isinstance(value, (int, float)):
        literal = f"{value}D"
    else:
        literal = "'" + value.replace("'", "''") + "'"
    return {"expr": {"Literal": {"Value": literal}}}


def solid(color):
    return {"solid": {"color": expr(color)}}


def props(*, default=False, **values):
    result = {"properties": values}
    if default:
        result["selector"] = {"id": "default"}
    return [result]


def field(table, column, *, measure=False, label=None):
    kind = "Measure" if measure else "Column"
    result = {"field": {kind: {"Expression": {"SourceRef": {"Entity": table}}, "Property": column}},
              "queryRef": table + "." + column, "nativeQueryRef": label or column}
    if label:
        result["displayName"] = label
    return result


def measure(name):
    return field("Fato", name, measure=True)


def key(name):
    return field("Fato", name)


def chrome(title=None, color=WHITE, *, text_color=INK, inset=14):
    result = {
        "background": props(show=expr(bool(color)), **({"color": solid(color), "transparency": expr(0)} if color else {})),
        "border": props(show=expr(bool(color)), color=solid(EDGE if color == WHITE else color or EDGE), radius=expr(14), width=expr(1)),
        "padding": props(top=expr(inset), bottom=expr(inset), left=expr(inset), right=expr(inset)),
    }
    if title:
        result["title"] = props(show=expr(True), text=expr(title), fontColor=solid(text_color),
                                fontSize=expr(13), bold=expr(True), alignment=expr("left"))
    return result


class Page:
    def __init__(self, root, page_id):
        self.root = root / page_id
        self.page_id = page_id
        self.index = 0

    def add(self, visual_type, box, *, roles=None, objects=None, container=None, sort=None, alt=None):
        self.index += 1
        visual_id = sha256(f"{self.page_id}:{self.index}".encode()).hexdigest()[:20]
        x, y, width, height = box
        if not 0 <= x <= PAGE_WIDTH-width or not 0 <= y <= PAGE_HEIGHT-height:
            raise ValueError(f"Visual fora da página {visual_type} {box}")
        visual = {"visualType": visual_type, "drillFilterOtherVisuals": True}
        if roles:
            visual["query"] = {"queryState": {role: {"projections": fields} for role, fields in roles.items()}}
            if sort:
                projection, direction = sort
                visual["query"]["sortDefinition"] = {"sort": [{"field": projection["field"], "direction": direction}]}
        if objects:
            visual["objects"] = objects
        if container:
            if alt:
                container["general"] = props(altText=expr(alt))
            visual["visualContainerObjects"] = container
        write_json(self.root / "visuals" / visual_id / "visual.json", {
            "$schema": VISUAL_SCHEMA, "name": visual_id, "position": {
                "x": x, "y": y, "width": width, "height": height,
                "z": self.index * 1000, "tabOrder": self.index * 1000,
            }, "visual": visual,
        })

    def text(self, value, box, *, size=18, color=INK, weight="normal", background=None):
        text_style = {"fontFamily": FONT if weight == "normal" else "Segoe UI Semibold",
                      "fontSize": str(size) + "px", "color": color}
        paragraphs = [{"textRuns": [{"value": line, "textStyle": text_style}], "horizontalTextAlignment": "left"}
                      for line in value.split("\n")]
        container = chrome(color=background, inset=0)
        if background:
            container["border"] = props(show=expr(False))
        self.add("textbox", box, container=container, objects={"general": [{"properties": {"paragraphs": paragraphs}}]})

    def button(self, title, box, palette, action, *, target=None, active=False):
        background = palette["selected"] if active else palette["tile"]
        fg = palette["ink"] if active else WHITE
        link = {"show": expr(True), "type": expr(action)}
        if target:
            link["navigationSection"] = expr(target)
        self.add("actionButton", box, objects={
            "text": props(show=expr(True)) + props(default=True, text=expr(title), fontSize=expr(12),
                                                  fontColor=solid(fg), horizontalAlignment=expr("center")),
            "fill": props(show=expr(True)) + props(default=True, fillColor=solid(background)),
            "shape": props(tileShape=expr("rectangleRounded"), roundEdge={"expr": {"Literal": {"Value": "9L"}}})
                     + props(default=True, tileShape=expr("rectangleRounded")),
            "outline": props(show=expr(False)),
            "icon": props(show=expr(False)),
        }, container={**chrome(color=None, inset=0), "visualLink": props(**link)}, alt=title)

    def card(self, metric, box, palette):
        unit = "0" if metric in {"Visualizações no recorte", "Curtidas no recorte", "Reproduções FMA"} else "1"
        self.add("cardVisual", box, roles={"Data": [measure(metric)]}, objects={
            "value": props(default=True, fontSize=expr(27), bold=expr(True), fontColor=solid(palette["highlight"]),
                           horizontalAlignment=expr("left"), labelDisplayUnits=expr(unit)),
            "label": props(default=True, fontSize=expr(11), show=expr(True), fontColor=solid(WHITE),
                           horizontalAlignment=expr("left"), textWrap=expr(True)),
            "fillCustom": props(default=True, show=expr(True), fillColor=solid(palette["tile"]), transparency=expr(0)),
            "padding": props(default=True, paddingUniform=expr(6)),
            "layout": props(default=True, paddingUniform=expr(0)),
        }, container=chrome(color=palette["tile"], inset=12), alt=metric)

    def slicer(self, title, projection, x, y=126, width=255):
        self.add("slicer", (x, y, width, 78), roles={"Values": [projection]}, objects={
            "data": props(mode=expr("Dropdown")),
            "header": props(show=expr(True), text=expr(title)),
        }, container=chrome(color=WHITE, inset=8), alt=title)

    def chart(self, variant, title, box, category, *metrics, sorted_by="category"):
        projection = [measure(metric) for metric in metrics]
        if variant == "lineClusteredColumnComboChart":
            category = {**category, "active": True}
            roles = {"Category": [category], "Y": [projection[0]], "Y2": [projection[1]]}
        else:
            roles = {"Category": [{**category, "active": True}], "Y": projection}
        if sorted_by == "metric":
            order = (projection[0], "Descending")
        else:
            order = (category, "Ascending")
        self.add(variant, box, roles=roles, sort=order, container=chrome(title), alt=title)

    def table(self, title, box, projections, sort=None):
        self.add("tableEx", box, roles={"Values": projections}, sort=sort,
                 container=chrome(title), alt=title)


def nav(page, pages, active, meta, palette):
    page.text(" ", (14, 14, NAV_WIDTH, 872), background=palette["side"])
    page.text(meta["project"], (31, 37, 164, 41), size=25, color=WHITE, weight="bold")
    page.text("YOUTUBE MUSIC" if meta["theme"] == "music" else "YOUTUBE", (32, 89, 166, 30),
              size=12, color=palette["highlight"], weight="bold")
    for index, (name, page_id) in enumerate(pages):
        page.button(name, (30, 150 + index*58, 162, 43), palette, "PageNavigation", target=page_id, active=name == active)
    page.text("Michel Benchimol", (32, 740, 160, 28), size=14, color=WHITE, weight="bold")
    page.text(meta["engine"] + "\n" + ("Base pública" if meta["mode"] == "demo" else "Takeout pessoal"),
              (32, 777, 160, 68), size=14, color="#E6D9E5")
    page.text(active, (MAIN_LEFT, 20, 760, 56), size=35, color=palette["ink"], weight="bold")


def body(page, section, cfg, meta, palette):
    tabs = {
        "Visão geral": "Resumo do recorte e comparação entre volume, frequência e cobertura.",
        "Tendências": "Observe o ritmo do período e compare intervalos equivalentes.",
        "Conteúdo": "Compare os títulos, os canais e a distribuição por tema ou categoria.",
        "Biblioteca": "Compare faixas, artistas e os créditos disponíveis na coleção.",
        "Detalhamento": "Consulte os registros do recorte e investigue resultados específicos.",
        "Metodologia": "Rastreie definições, cobertura, origem e controles da importação.",
    }
    page.text(tabs[section], (MAIN_LEFT, 78, 770, 30), size=17, color=MUTED)
    public, music = cfg["public"], cfg["music"]
    main, alt = cfg["main"], cfg["alt"]
    time_field = field("Calendario", "Ano" if public and music else "Mes")
    date_field = field("Calendario", "Data")
    category = field("Categorias", "Categoria")
    origin = key("Artista" if music else "Canal")
    rank_origin = "Artista" if music else "Canal"
    origin_label = "Artista" if music else "Canal"
    theme = key("Tema")
    rank_metric = "Reproduções FMA" if music and public else main
    title_label = "Faixas" if music else "Vídeos"
    title_fields = [key("Titulo"), origin] + ([key("Canal")] if music and not public else [])
    group_slicer = category if music and not public else theme
    group_label = "Vínculo" if music and not public else "Gênero" if music else "Categoria do vídeo" if public else "Tema inferido"
    if section != "Metodologia":
        page.button("Limpar filtros", (1376, 42, 190, 43), palette, "ClearAllSlicers")
    if section in {"Tendências", "Conteúdo", "Biblioteca", "Detalhamento"}:
        page.slicer("Ano do álbum" if public and music else "Mês", time_field, 240)
        page.slicer(group_label, group_slicer, 510)
        page.slicer(origin_label, origin, 780)
    if section == "Visão geral":
        page.slicer("Ano" if public and music else "Mês", time_field, 1037, y=26, width=153)
        page.slicer(group_label, group_slicer, 1205, y=26, width=155)
        card_width = 252
        for i, metric in enumerate(cfg["cards"]):
            page.card(metric, (MAIN_LEFT + i*(card_width+19), 128, card_width, 125), palette)
        overview_period = field("Calendario", "Trimestre") if public and not music else time_field
        page.chart("lineClusteredColumnComboChart", "Volume e indicador complementar no período",
                   (240, 280, 860, 334), overview_period, main, alt)
        page.chart("donutChart", "Escutas e vínculo com a biblioteca" if music and not public else group_label + " · distribuição",
                   (1120, 280, 455, 334), group_slicer, main, sorted_by="metric")
        page.table(title_label + " em destaque", (240, 634, 795, 238), [*title_fields, measure(rank_metric)],
                   sort=(measure(rank_metric), "Descending"))
        by_origin_title = "Artistas das faixas salvas" if music and not public else origin_label + " · ranking"
        by_origin_metric = "Faixas salvas" if music and not public else rank_metric
        page.table(by_origin_title, (1055, 634, 520, 238), [origin, measure(by_origin_metric)],
                   sort=(measure(by_origin_metric), "Descending"))
    elif section == "Tendências":
        if public:
            page.chart("lineClusteredColumnComboChart", "Evolução por publicação" if not music else "Evolução por ano do álbum",
                       (240, 228, 1335, 373), time_field, main, alt)
        else:
            page.chart("lineChart", "Atividade diária e média móvel de 7 dias",
                       (240, 228, 1335, 373), date_field, main, "Média móvel 7 dias")
        detail = category if public else field("Calendario", "DiaSemana")
        page.chart("clusteredColumnChart", "Categorias" if public else "Dia da semana",
                   (240, 620, 658, 250), detail, main)
        page.chart("clusteredBarChart", "Cobertura por categoria" if public else "Horários de ocorrência",
                   (917, 620, 658, 250), category if public else key("Hora"), "Cobertura de data" if public else main,
                   sorted_by="metric")
    elif section in {"Conteúdo", "Biblioteca"}:
        info_fields = [key("Album")] if music else [theme]
        page.table(title_label + " por " + rank_metric.lower(), (240, 228, 825, 642),
                   [*title_fields, *info_fields, measure(rank_metric)], sort=(measure(rank_metric), "Descending"))
        if music and not public:
            page.table("Artistas da biblioteca", (1085, 228, 490, 308), [origin, measure("Faixas salvas"), measure("Escutas com artista")],
                       sort=(measure("Faixas salvas"), "Descending"))
            page.table("Canais nas escutas", (1085, 556, 490, 314), [key("Canal"), measure(main)],
                       sort=(measure(main), "Descending"))
        else:
            page.table(origin_label + " · ranking", (1085, 228, 490, 308), [origin, measure(rank_metric)],
                       sort=(measure(rank_metric), "Descending"))
            page.chart("clusteredBarChart", group_label + " por " + main.lower(),
                       (1085, 556, 490, 314), group_slicer, main, sorted_by="metric")
    elif section == "Detalhamento":
        page.slicer("Tipo de registro", key("Tipo"), 1050)
        columns = [date_field, key("Tipo"), key("Estado"), key("Titulo"), origin, category]
        if music:
            columns += [key("Album"), theme] if public else [key("Album"), key("Canal")]
        else:
            columns += [theme]
        if public:
            columns += [key("Duracao"), measure(main)]
        else:
            columns += [key("Hora"), measure(main)]
        page.table("Registros e atributos do recorte", (240, 228, 1335, 640), columns,
                   sort=(date_field, "Descending"))
    else:
        mode = "Amostra pública" if public else "Exportação pessoal"
        page.text(mode, (270, 160, 570, 50), size=29, color=palette["ink"], weight="bold")
        page.text(cfg["detail"], (270, 218, 560, 155), size=19, color=INK)
        page.text("Análise e design", (270, 393, 560, 34), size=21, color=palette["ink"], weight="bold")
        page.text("Michel Benchimol", (270, 430, 560, 36), size=19, color=INK)
        page.text("Fonte dos dados", (270, 489, 560, 34), size=21, color=palette["ink"], weight="bold")
        source = meta["source"]
        page.text("\n".join(filter(None, (source["name"], source.get("author"), source.get("license"), source.get("url")))),
                  (270, 529, 580, 112), size=16, color=MUTED)
        page.text("Leitura do painel", (270, 649, 530, 34), size=21, weight="bold")
        page.text("Os cartões usam DAX e respondem aos filtros da página. A análise em HTML explica o recorte e os limites de interpretação.",
                  (270, 694, 555, 110), size=17, color=MUTED)
        page.table("Reconciliação da origem e da carga", (873, 145, 702, 720),
                   [field("Qualidade", "Controle"), measure("Linhas auditadas")])


def write_project(target, rows, meta):
    cfg = config(meta)
    template = ROOT / "powerbi" / "template"
    report_dir = target / "Painel.Report"
    shutil.copytree(template / "Painel.Report", report_dir)
    path = target / ("Foco-Video.pbip" if meta["theme"] == "video" else "Pulso-Musical.pbip")
    shutil.copyfile(template / "Painel.pbip", path)
    definition = report_dir / "definition"
    report_file = definition / "report.json"
    report = json.loads(report_file.read_text(encoding="utf-8"))
    palette = PALETTES[meta["theme"]]
    theme_name = ("FocoVideo" if meta["theme"] == "video" else "PulsoMusical") + "-analytics.json"
    theme = {
        "name": theme_name, "dataColors": palette["hues"], "background": WHITE, "foreground": INK,
        "tableAccent": palette["accent"], "good": "#166B5F", "neutral": "#705839", "bad": "#9B2941",
        "textClasses": {
            "label": {"fontFace": FONT, "fontSize": 11, "color": INK},
            "title": {"fontFace": "Segoe UI Semibold", "fontSize": 13, "color": INK},
            "callout": {"fontFace": "Segoe UI Semibold", "fontSize": 27, "color": INK},
        },
    }
    write_json(report_dir / "StaticResources" / "RegisteredResources" / theme_name, theme)
    report["themeCollection"]["customTheme"] = {
        "name": theme_name, "type": "RegisteredResources",
        "reportVersionAtImport": report["themeCollection"]["baseTheme"]["reportVersionAtImport"],
    }
    report["resourcePackages"].append({
        "name": "RegisteredResources", "type": "RegisteredResources",
        "items": [{"name": theme_name, "path": theme_name, "type": "CustomTheme"}],
    })
    report["settings"]["exportDataMode"] = "AllowSummarized"
    write_json(report_file, report)
    names = ["Visão geral", "Tendências", "Biblioteca" if cfg["music"] else "Conteúdo", "Detalhamento", "Metodologia"]
    pages = [(name, sha256((meta["theme"] + name).encode()).hexdigest()[:20]) for name in names]
    page_dir = definition / "pages"
    write_json(page_dir / "pages.json", {
        "$schema": DEFINITION + "pagesMetadata/1.1.0/schema.json",
        "pageOrder": [page for _, page in pages], "activePageName": pages[0][1],
    })
    for section, page_id in pages:
        write_json(page_dir / page_id / "page.json", {
            "$schema": DEFINITION + "page/2.1.0/schema.json", "name": page_id,
            "displayName": section, "displayOption": "FitToPage", "height": PAGE_HEIGHT, "width": PAGE_WIDTH,
            "objects": {"background": props(color=solid(GRAY), transparency=expr(0)),
                        "outspace": props(color=solid(GRAY), transparency=expr(0))},
        })
        page = Page(page_dir, page_id)
        nav(page, pages, section, meta, palette)
        body(page, section, cfg, meta, palette)
    write_phone_layout(report_dir)
    platform_file = report_dir / ".platform"
    platform = json.loads(platform_file.read_text(encoding="utf-8"))
    platform["metadata"]["displayName"] = meta["project"]
    platform["config"]["logicalId"] = str(uuid5(NAMESPACE_URL, "portfolio:" + meta["theme"] + ":" + meta["mode"]))
    write_json(platform_file, platform)
    build_model(target / "Painel.SemanticModel", rows, meta, cfg)

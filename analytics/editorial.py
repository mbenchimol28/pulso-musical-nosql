"""Create a standalone HTML analytical report from the reconciled dataset."""
from collections import Counter
from html import escape
from statistics import median

from .powerbi import PALETTES, config
from .bi_data import aggregate


def pt(value):
    if value is None:
        return "—"
    if isinstance(value, int):
        return f"{value:,}".replace(",", ".")
    return f"{value:,.1f}".replace(",", "_").replace(".", ",").replace("_", ".")


def bars(entries, unit):
    maximum = max((value for _, value in entries), default=1) or 1
    return "\n".join(
        '<div class="bar-row"><span>' + escape(str(label)) + '</span><strong>' + pt(value) + ' ' + unit
        + '</strong><div class="track"><i style="width:' + str(round(value / maximum * 100, 2)) + '%"></i></div></div>'
        for label, value in entries
    )


CSS = """
:root{color-scheme:light;font:16px/1.5 'Segoe UI',Arial,sans-serif;color:#20222f;background:#f0f1f6}
*{box-sizing:border-box}body{display:grid;grid-template-columns:210px minmax(0,1fr);min-height:100vh;margin:0}
aside{position:sticky;top:0;height:100vh;background:#201a2d;color:#f9edf5;padding:32px 22px}
aside a{display:block;padding:11px 0;color:#f8e4ee;text-decoration:none;font-weight:600}
aside .name{font-size:23px;letter-spacing:-.035em;margin:0 0 28px;font-weight:750}
aside a:hover{text-decoration:underline}a:focus-visible{outline:3px solid #f1a3ba;outline-offset:4px}
main{padding:31px 34px;max-width:1550px;width:100%;margin:auto}
.masthead{min-height:190px;padding:28px 32px;display:flex;flex-direction:column;justify-content:center;
background:linear-gradient(116deg,#2c1b33,#4a2840 63%,var(--accent));border-radius:20px;color:#fff}
.masthead p{margin:4px 0;color:#f5d6e7}.masthead .source{font-size:13px;font-weight:750;text-transform:uppercase;letter-spacing:.10em}
h1{margin:3px 0;font-size:clamp(2.25rem,6vw,4.3rem);line-height:1.03;letter-spacing:-.06em}
h2{line-height:1.17;letter-spacing:-.025em;font-size:24px;margin:0 0 14px}
h3{font-size:17px;margin-bottom:5px}.cards{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:12px;margin-top:16px}
.tile{padding:16px 17px;min-height:104px;background:#2f2436;color:#fff;border-radius:13px;display:grid;gap:7px}
.tile strong{align-self:end;font-size:clamp(1.37rem,2.6vw,2.15rem);color:#ffb0cb;letter-spacing:-.04em}
.pair{display:grid;grid-template-columns:minmax(0,1.25fr) minmax(0,1fr);gap:16px;margin:16px 0}
.panel{background:#fff;border:1px solid #dde0ea;border-radius:15px;padding:20px 22px;margin-bottom:16px}
.pair .panel{margin-bottom:0}.panel p{color:#4e5366;margin:8px 0 14px}
.bar-row{display:grid;grid-template-columns:minmax(0,1fr) auto;gap:3px 8px;margin:9px 0}
.bar-row strong{font-size:13px;font-variant-numeric:tabular-nums}.bar-row span{font-size:13px;overflow-wrap:anywhere}
.track{grid-column:1/-1;background:#eee8f0;border-radius:6px;height:7px;overflow:hidden}
.track i{display:block;background:var(--accent);height:100%;border-radius:6px}
table{width:100%;border-collapse:collapse;text-align:left;font-size:14px}td,th{padding:8px;border-bottom:1px solid #e5e5eb}
th{color:#4e5366}td:nth-child(2),th:nth-child(2){text-align:right}li{margin:7px 0}
.toolbar{display:flex;flex-wrap:wrap;gap:12px;margin:15px 0}
.toolbar a{border:1px solid #dfd8e1;color:#24152a;padding:8px 13px;border-radius:9px;background:white;text-decoration:none;font-weight:650}
footer{font-size:13px;color:#5c5a6b}
@media(max-width:930px){body{grid-template-columns:165px minmax(0,1fr)} main{padding:22px}.cards{grid-template-columns:repeat(2,1fr)}}
@media(max-width:675px){body{display:block}aside{position:static;height:auto;padding:14px 18px;display:flex;gap:8px 16px;flex-wrap:wrap}aside .name{width:100%;margin:0}
aside a{padding:0}.pair{display:block}.pair .panel{margin-bottom:12px}main{padding:17px}.masthead{min-height:150px;padding:19px}}
"""


def row_table(entries):
    return "<table><thead><tr><th scope='col'>Controle</th><th scope='col'>Registros</th></tr></thead><tbody>" + "".join(
        "<tr><td>" + escape(key) + "</td><td>" + pt(value) + "</td></tr>" for key, value in entries
    ) + "</tbody></table>"


def write_editorial(target, rows, meta):
    cfg = config(meta)
    music, public = cfg["music"], cfg["public"]
    kind = ("Faixa de catálogo" if public else "Escuta") if music else ("Vídeo público" if public else "Visualização")
    focus = [r for r in rows if r["Tipo"] == kind and r["Estado"] == "Válido"]
    distinct = len({r["ConteudoID"] for r in focus if r["ConteudoID"]})
    origin_key = "Artista" if music else "Canal"
    origin_label = "Artistas" if music else "Canais"
    by_origin = aggregate(focus, lambda r: r[origin_key])
    group_key = "Categoria" if music and not public else "Tema"
    group_label = "Vínculo com a biblioteca" if music and not public else "Gêneros" if music else "Categorias" if public else "Temas inferidos"
    by_type = aggregate(focus, lambda r: r[group_key])
    if music and not public:
        by_library_artist = aggregate(rows, lambda r: r["Artista"], predicate=lambda r: r["Tipo"] == "Faixa salva")
    days = sorted(r["Data"] for r in focus if r["Data"])
    label = "ano do álbum" if public and music else "mês de publicação" if public else "mês do evento"
    period = (days[0][:4] + " a " + days[-1][:4]) if public and music and days else (
        days[0] + " a " + days[-1] if days else "data indisponível")
    using_public_views = public and not music
    numeric = lambda r: (r["Visualizacoes"] or 0) if using_public_views else 1
    rank_weight = (lambda r: r["Visualizacoes"] or 0) if public else (lambda r: 1)
    rank_unit = "views" if using_public_views else "reproduções" if public else "escutas" if music else "reg."
    titles = aggregate(focus, lambda r: " — ".join(filter(None, (r["Titulo"], r[origin_key] or r["Canal"])))
                       if r["Titulo"] else None, rank_weight)
    ranked_origins = aggregate(focus, lambda r: r[origin_key], rank_weight)
    if music and not public:
        ranked_origins = by_library_artist
        origin_label = "Artistas na biblioteca"
    time = aggregate(focus, lambda r: r["Data"][:4 if public and music else 7] if r["Data"] else None, numeric)
    time_rows = sorted(time.items())[-12:]
    duration = [r["Duracao"]/60 for r in focus if r["Duracao"] is not None]
    if public and music:
        last_tile = ("Duração mediana", (pt(median(duration)) + " min") if duration else "—")
    elif using_public_views:
        last_tile = ("Visualizações no recorte", pt(sum(numeric(r) for r in focus)))
    elif music:
        last_tile = ("Escutas na biblioteca", pt(sum(r["NaBiblioteca"] or 0 for r in focus)))
    else:
        last_tile = ("Inscrições no arquivo", pt(meta["counts"].get("Inscrição", 0)))
    cards = [(kind, pt(len(focus))), ("IDs distintos", pt(distinct)), (origin_label, pt(len(ranked_origins))), last_tile]
    coverage = len(days) / len(focus) if focus else 0
    rounded_coverage = pt(100 * coverage)
    facts = [f"{rounded_coverage}% dos registros analisados têm data informada."]
    if time:
        when, value = max(time.items(), key=lambda item: (item[1], item[0]))
        facts.append(f"O intervalo com maior volume foi {when}, com {pt(value)} " +
                     ("visualizações acumuladas dos vídeos publicados nesse mês." if using_public_views else "registros."))
    if by_origin:
        source, count = by_origin.most_common(1)[0]
        share = pt(100 * count / len(focus))
        facts.append(f"{source} aparece em {pt(count)} registros, o equivalente a {share}% do recorte.")
    if not public:
        if music:
            credited = sum(bool(r["Artista"]) for r in focus)
            facts.append(f"{pt(credited)} escutas têm artista creditado por vínculo com uma faixa da biblioteca.")
            repeat = sum(r["ConteudoID"] is not None for r in focus) - distinct
            facts.append(f"Foram registradas {pt(repeat)} repetições de faixas identificadas.")
        else:
            themed = len(focus) - by_type.get("Sem classificação", 0)
            facts.append(f"{pt(themed)} visualizações têm tema inferido pelo título, entre {pt(len(focus))} visualizações.")
    if duration:
        facts.append(f"A duração mediana entre as {pt(len(duration))} entradas com duração informada é de {pt(median(duration))} minutos.")
    src = meta["source"]
    accent = PALETTES[meta["theme"]]["accent"]
    part = ("\n".join(f"<li>{escape(item)}</li>" for item in facts))
    controls = sorted(meta["audit"].items()) + [(f"Carga · {name}", val) for name, val in sorted(meta["counts"].items())]
    mode = "Demonstração com dados públicos" if public else "Análise pessoal do Google Takeout"
    extraction = ("Snapshot extraído do " + meta["engine"] + " por SSH com usuário de leitura."
                  if meta["connection"] else "Prévia gerada da origem enquanto o banco é preparado.")
    nav_link = '<a href="./power-bi.zip">Baixar projeto Power BI</a>' if public else ""
    html = f"""<!doctype html>
<html lang="pt-BR"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="referrer" content="no-referrer"><title>{escape(meta["project"])} · Relatório analítico</title>
<style>{CSS} body{{--accent:{accent}}}</style>
<body><aside><p class="name">{escape(meta["project"])}</p><nav aria-label="Seções">
<a href="#resumo">Resumo</a><a href="#evidencia">Evidências</a><a href="#qualidade">Qualidade</a>
<a href="#metodo">Metodologia</a></nav></aside>
<main><header class="masthead" id="resumo"><p class="source">{escape(mode)}</p>
<h1>Relatório analítico</h1><p>Análise e design por Michel Benchimol</p><p>{escape(src["name"])} · {escape(period)}</p></header>
<div class="toolbar">{nav_link}<a href="#qualidade">Ver reconciliação</a></div>
<section class="cards" aria-label="Indicadores">{''.join(f'<div class="tile"><span>{escape(k)}</span><strong>{escape(v)}</strong></div>' for k,v in cards)}</section>
<div class="pair" id="evidencia">
<section class="panel"><h2>Evolução do recorte</h2><p>Últimos intervalos com data disponível, por {label}.</p>
{bars(time_rows, "views" if using_public_views else "reg.")}</section>
<section class="panel"><h2>Leituras principais</h2><ul>{part}</ul><h3>{escape(group_label)}</h3>{bars(by_type.most_common(7), "reg.")}</section>
</div>
<div class="pair">
<section class="panel"><h2>{"Faixas" if music else "Vídeos"} em destaque</h2>{bars(titles.most_common(10), rank_unit)}</section>
<section class="panel"><h2>{escape(origin_label)}</h2>{bars(ranked_origins.most_common(10), "faixas salvas" if music and not public else rank_unit)}</section>
</div>
<section class="panel" id="qualidade"><h2>Origem e reconciliação</h2><p>{escape(extraction)}</p>{row_table(controls)}</section>
<section class="panel" id="metodo"><h2>Metodologia</h2><p>{escape(cfg["detail"])}</p>
<p>O relatório descreve o arquivo analisado. Sem data informada, uma linha pode contribuir para totais gerais e fica fora das séries temporais.</p>
<h3>Créditos</h3><p>Relatório, modelagem e design por Michel Benchimol.</p>
<p>Dados de {escape(src.get("author") or src["name"])}{(" · " + escape(src["license"])) if src.get("license") else ""}.
<a href="{escape(src.get("url", ""), quote=True)}">Documentação da fonte</a>{' · <a href="https://creativecommons.org/licenses/by/4.0/">Licença dos dados</a>' if src.get("license") == "CC BY 4.0" else ""}.</p></section>
<footer>{escape(meta["project"])} · {escape(meta["engine"])} · Power BI e análise reprodutível</footer>
</main></body></html>
"""
    (target / "Relatorio.html").write_text(html, encoding="utf-8")

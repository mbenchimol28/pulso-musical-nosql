"use strict";

const format = new Intl.NumberFormat("pt-BR", {maximumFractionDigits: 2});
const compact = new Intl.NumberFormat("pt-BR", {notation: "compact", maximumFractionDigits: 1});
const el = (id) => document.getElementById(id);

function node(tag, text, className) {
  const element = document.createElement(tag);
  if (text != null) element.textContent = text;
  if (className) element.className = className;
  return element;
}

function display(value) {
  return typeof value === "number" ? format.format(value) : value ?? "—";
}

function dataTable(columns, rows) {
  if (!rows.length) return node("p", "Nenhum resultado para exibir.", "empty");
  const parent = node("div", null, "table-wrap");
  const table = node("table");
  const header = table.createTHead().insertRow();
  columns.forEach((label) => {
    const cell = node("th", label);
    cell.scope = "col";
    header.append(cell);
  });
  const body = table.createTBody();
  for (const row of rows) {
    const tr = body.insertRow();
    row.forEach((value) => tr.append(node("td", display(value), typeof value === "number" ? "num" : "")));
  }
  parent.append(table);
  return parent;
}

function chart(section) {
  const card = node("article", null, "surface chart");
  card.append(node("h2", section.title));
  if (!section.rows.length) {
    card.append(node("p", "Dados indisponíveis nesta fonte.", "empty"));
    return card;
  }
  const list = node("ul");
  const max = Math.max(1, ...section.rows.map((row) => row[1]));
  const ordered = section.columns[0] === "Hora local"
    ? [...section.rows].sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0]))
    : section.rows;
  const visible = /semana|ano/i.test(section.title) ? ordered.slice(-10) : ordered.slice(0, 10);
  for (const [label, value] of visible) {
    const item = node("li");
    const labelNode = node("span", label);
    labelNode.title = label;
    const text = node("strong", compact.format(value));
    text.title = display(value);
    text.setAttribute("aria-label", display(value));
    item.append(labelNode, text);
    const bar = node("progress");
    bar.max = max;
    bar.value = value;
    bar.setAttribute("aria-hidden", "true");
    item.append(bar);
    list.append(item);
  }
  const details = node("details");
  details.append(node("summary", "Ver valores"), dataTable(section.columns, section.rows));
  card.append(list, details);
  return card;
}

const auditLabels = {
  "history.watch.input": "Registros recebidos no histórico de visualização",
  "history.search.input": "Registros recebidos no histórico de pesquisa",
  "history.watch.valid": "Visualizações incluídas",
  "history.search.valid": "Pesquisas incluídas",
  "history.watch.ads": "Visualizações associadas ao Google Ads",
  "history.search.ads": "Entradas de pesquisa associadas ao Google Ads",
  "history.watch.music": "Reproduções atribuídas ao YouTube Music",
  "history.watch.video": "Registros atribuídos ao YouTube",
  "history.search.video": "Pesquisas atribuídas ao YouTube",
  "history.watch.valid_music": "Escutas incluídas",
  "history.watch.music_without_video_id": "Eventos de escuta sem ID de faixa",
  "history.watch.unknown": "Registros com plataforma desconhecida",
  "history.watch.excluded": "Atividade de visualização fora dos indicadores",
  "history.search.excluded": "Atividade de pesquisa fora dos indicadores",
  "library.input": "Linhas da biblioteca na origem",
  "library.linked_events": "Eventos vinculados à biblioteca",
  "library.unlinked_events": "Eventos sem vínculo com a biblioteca",
  "playlists.metadata": "Playlists identificadas",
  "playlists.items": "Itens de playlist na origem",
  "playlists.unresolved_file": "Arquivos de playlist sem associação",
  "playlists.unresolved_item": "Itens de playlist sem associação",
  "subscriptions.input": "Inscrições na origem",
  "video_metadata.input": "Linhas dos metadados de vídeo",
  "video_metadata.auxiliary": "Linhas de metadados auxiliares",
  "channels.input": "Linhas de dados de canais",
  "comment.input": "Comentários na origem",
  "comment.loaded": "Comentários importados",
  "chat.input": "Mensagens de chat na origem",
  "chat.loaded": "Mensagens de chat importadas",
  "media.files": "Arquivos MP4 inventariados",
  "playlists.items_total": "Itens de playlist na origem",
  "playlists.unresolved_files": "Arquivos de playlist sem associação",
  "playlists.music_items": "Itens vinculados a faixas identificadas",
};

function load(report) {
  el("mode").textContent = report.kind === "demo" ? "Demonstração pública" : "Takeout local";
  el("period").textContent = report.source.period ?? "";
  el("source-name").textContent = report.source.name;
  el("caption").textContent = report.caption;
  for (const [label, value] of report.metrics) {
    const card = node("div", null, "metric");
    card.append(node("span", label), node("strong", display(value)));
    el("metrics").append(card);
  }
  el("charts").replaceChildren(...report.charts.map(chart));
  const select = el("table-select");
  report.tables.forEach(({title}, i) => {
    const option = node("option", title);
    option.value = String(i);
    select.append(option);
  });
  function filterTable() {
    const section = report.tables[Number(select.value)];
    const query = el("filter").value.trim().toLocaleLowerCase("pt-BR");
    const filtered = section.rows.filter((row) => row.some((value) =>
      display(value).toLocaleLowerCase("pt-BR").includes(query)));
    el("results").textContent = format.format(filtered.length) + " linhas";
    el("table").replaceChildren(dataTable(section.columns, filtered));
  }
  select.addEventListener("change", filterTable);
  el("filter").addEventListener("input", filterTable);
  filterTable();
  el("audit-table").append(dataTable(["Registro de qualidade", "Quantidade"],
    report.audit.map(([key, count]) => [auditLabels[key] ?? key, count])));
  el("attribution").textContent = [report.source.name, report.source.author, report.source.license]
    .filter(Boolean).join(" · ");
}

async function initialize() {
  try {
    const response = await fetch("./report.json", {cache: "no-store"});
    if (!response.ok) throw new Error("Snapshot indisponível");
    const report = await response.json();
    if (report.version !== 1) throw new Error("Versão do relatório indisponível");
    load(report);
  } catch {
    el("error").textContent = "O relatório não pôde ser carregado. Confira a geração dos dados e recarregue a página.";
    el("error").hidden = false;
  }
}
initialize();

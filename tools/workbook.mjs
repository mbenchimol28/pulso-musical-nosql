import fs from "node:fs/promises";
import path from "node:path";
import { Workbook, SpreadsheetFile } from "@oai/artifact-tool";

const [folder, previewFlag] = process.argv.slice(2);
if (!folder) throw new Error("Informe a pasta do snapshot.");
const report = JSON.parse(await fs.readFile(path.join(folder, "report.json"), "utf8"));
if (report.version !== 1) throw new Error("Versão de relatório desconhecida.");

const palette = report.theme === "music"
  ? {dark: "#231124", accent: "#A4214D", soft: "#F8E8F0"}
  : {dark: "#241315", accent: "#AE2333", soft: "#FAE9EB"};
const book = Workbook.create();
const cover = book.worksheets.add("Resumo");
const trends = book.worksheets.add("Séries");
const detail = report.tables.map((section, i) => [
  book.worksheets.add((i + 1) + " " + section.title.replace(/[:\\/?*\[\]]/g, "").slice(0, 28)), section,
]);
const audit = book.worksheets.add("Qualidade");

function literal(value) {
  if (typeof value !== "string") return value;
  if (/^[\s\u200b]*[=+@-]/.test(value) || /^[\t\r\n]/.test(value)) return "'" + value;
  return value;
}

function paintTitle(sheet, title, subtitle, columns) {
  sheet.showGridLines = false;
  sheet.tabColor = palette.accent;
  const heading = sheet.getRangeByIndexes(0, 0, 1, columns);
  heading.merge();
  heading.values = [[title]];
  heading.format.fill = palette.dark;
  heading.format.font.color = "#FFFFFF";
  heading.format.font.bold = true;
  heading.format.font.size = 17;
  heading.format.rowHeight = 35;
  const desc = sheet.getRangeByIndexes(1, 0, 1, columns);
  desc.merge();
  desc.values = [[literal(subtitle)]];
  desc.format.fill = palette.soft;
  desc.format.font.color = "#41212B";
  desc.format.rowHeight = 25;
}

function writeGrid(sheet, top, left, headers, rows) {
  const range = sheet.getRangeByIndexes(top, left, rows.length + 1, headers.length);
  const dateColumns = headers.map((label) => /^(Semana a partir de|Publicação UTC)$/.test(label));
  range.values = [headers, ...rows.map((row) => row.map((value, i) =>
    dateColumns[i] && value ? Date.parse(value) / 86400000 + 25569 : literal(value)))];
  const h = sheet.getRangeByIndexes(top, left, 1, headers.length);
  h.format.fill = palette.accent;
  h.format.font.color = "#FFFFFF";
  h.format.font.bold = true;
  h.format.wrapText = true;
  h.format.rowHeight = 28;
  if (rows.length) {
    const body = sheet.getRangeByIndexes(top + 1, left, rows.length, headers.length);
    body.format.rowHeight = 20;
    body.format.font.color = "#271D24";
    body.format.font.size = 10;
    for (let i = 0; i < headers.length; i++) {
      const sample = rows.map((row) => row[i]).find((v) => v != null);
      if (typeof sample === "number") {
        const decimals = rows.some((row) => typeof row[i] === "number" && !Number.isInteger(row[i]));
        sheet.getRangeByIndexes(top + 1, left + i, rows.length, 1).setNumberFormat(decimals ? "#,##0.00" : "#,##0");
      } else if (dateColumns[i]) {
        sheet.getRangeByIndexes(top + 1, left + i, rows.length, 1).setNumberFormat(
          headers[i].includes("UTC") ? "yyyy-mm-dd hh:mm" : "yyyy-mm-dd");
      }
    }
    for (let i = 0; i < rows.length; i += 2) {
      sheet.getRangeByIndexes(top + i + 1, left, 1, headers.length).format.fill = "#F9F5F7";
    }
  }
  return range;
}

function columnWidths(sheet, left, headers, rows) {
  headers.forEach((name, i) => {
    const longest = Math.max(name.length, ...rows.map((r) => String(r[i] ?? "").length));
    sheet.getRangeByIndexes(0, left + i, 1, 1).format.columnWidth = Math.min(53, Math.max(15, longest + 3));
    if (longest > 50 && rows.length) {
      const longColumn = sheet.getRangeByIndexes(5, left + i, rows.length, 1);
      longColumn.format.wrapText = true;
      for (let row = 0; row < rows.length; row++) {
        const current = String(rows[row][i] ?? "").length;
        if (current > 45) {
          const cell = sheet.getRangeByIndexes(5 + row, left + i, 1, 1);
          const height = Math.min(88, Math.ceil(current / 42) * 15 + 4);
          cell.format.rowHeight = Math.max(height, Number(cell.format.rowHeight) || 20);
        }
      }
    }
  });
}

const sourceLabel = [report.source.name, report.source.period].filter(Boolean).join(" · ");
paintTitle(cover, report.project, sourceLabel, 10);
cover.getRange("A:A").format.columnWidth = 38;
cover.getRange("B:B").format.columnWidth = 19;
cover.getRange("C:C").format.columnWidth = 4;
cover.getRange("D:J").format.columnWidth = 12;
writeGrid(cover, 4, 0, ["Indicador", "Resultado"], report.metrics);
report.metrics.forEach(([, value], i) => {
  cover.getCell(5 + i, 1).setNumberFormat(Number.isInteger(value) ? "#,##0" : "#,##0.0");
});
const notes = cover.getRange("A13:B15");
notes.merge();
notes.values = [[report.caption]];
notes.format.wrapText = true;
notes.format.verticalAlignment = "center";
notes.format.fill = palette.soft;

paintTitle(trends, "Séries analíticas", sourceLabel, 8);
report.charts.forEach((section, i) => {
  const offset = i * 3;
  trends.getRangeByIndexes(3, offset, 1, 2).merge();
  const title = trends.getRangeByIndexes(3, offset, 1, 2);
  title.values = [[section.title]];
  title.format.font.bold = true;
  writeGrid(trends, 4, offset, section.columns, section.rows);
  columnWidths(trends, offset, section.columns, section.rows);
});
trends.freezePanes.freezeRows(5);
const first = report.charts[0];
if (first?.rows.length) {
  const chartRows = first.rows.slice(-12).map(([label, value]) => [String(label), value]);
  const plotSource = cover.getRangeByIndexes(28, 0, chartRows.length + 1, 2);
  plotSource.values = [first.columns, ...chartRows.map((row) => row.map(literal))];
  plotSource.setNumberFormat("#,##0");
  const chart = cover.charts.add("bar", plotSource);
  chart.setPosition("D5", "K24");
  chart.title = first.title;
  chart.titleTextStyle.fontSize = 14;
  chart.titleTextStyle.typeface = "Calibri";
  chart.hasLegend = false;
  const peak = Math.max(...chartRows.map(([, value]) => value));
  chart.yAxis = {
    numberFormatCode: peak >= 1000000000 ? '0.0,,," bi"' : peak >= 1000000 ? '0.0,," mi"' : '#,##0',
    numberFormatSourceLinked: false,
  };
  chart.series.items[0].fill = palette.accent;
}

for (const [sheet, section] of detail) {
  paintTitle(sheet, section.title, sourceLabel, Math.max(2, section.columns.length));
  writeGrid(sheet, 4, 0, section.columns, section.rows);
  columnWidths(sheet, 0, section.columns, section.rows);
  sheet.freezePanes.freezeRows(5);
}
paintTitle(audit, "Qualidade e procedência", sourceLabel, 3);
writeGrid(audit, 4, 0, ["Registro de qualidade", "Quantidade"], report.audit);
columnWidths(audit, 0, ["Registro de qualidade", "Quantidade"], report.audit);
const origin = [report.source.name, report.source.author, report.source.license].filter(Boolean).join(" · ");
audit.getRange("D5").values = [["Fonte"]];
audit.getRange("D6").values = [[literal(origin)]];
audit.getRange("D7").values = [[literal(report.source.url)]];
audit.getRange("D:D").format.columnWidth = 79;
audit.freezePanes.freezeRows(5);

book.recalculate();
const actual = cover.getRangeByIndexes(5, 0, report.metrics.length, 2).values;
if (JSON.stringify(actual) !== JSON.stringify(report.metrics)) {
  throw new Error("Os indicadores da planilha divergem do relatório.");
}
const error = await book.inspect({
  kind: "match", searchTerm: "#REF!|#DIV/0!|#VALUE!|#NAME\\?|#N/A|#NUM!|#NULL!",
  options: {useRegex: true, maxResults: 20}, summary: "Erros de fórmula",
});
if (error.ndjson.split("\n").some((line) => line.includes('"kind":"match"'))) {
  throw new Error("Erro detectado na planilha.");
}
if (previewFlag === "--preview") {
  for (const sheet of [cover, trends, ...detail.map(([item]) => item), audit]) {
    const range = sheet === cover ? "A1:K25" : sheet === trends ? "A1:H18" : "A1:D16";
    const preview = await book.render({sheetName: sheet.name, range, scale: 1, format: "png"});
    await fs.writeFile(path.join(folder, "preview-" + book.worksheets.items.indexOf(sheet) + ".png"),
      new Uint8Array(await preview.arrayBuffer()));
  }
}
const file = await SpreadsheetFile.exportXlsx(book);
await file.save(path.join(folder, ".relatorio-stage.xlsx"));
await fs.rename(path.join(folder, ".relatorio-stage.xlsx"), path.join(folder, "relatorio.xlsx"));

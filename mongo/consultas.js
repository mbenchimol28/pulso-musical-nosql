// Execute no banco portfolio_demo ou portfolio_takeout com o usuário reader.
const snapshot = db.atual.findOne({_id: "dataset"});
if (!snapshot) throw new Error("Execute a carga antes da consulta.");

db.fato.aggregate([
  {$match: {run: snapshot.run, Estado: "Válido"}},
  {$group: {
    _id: {tipo: "$Tipo", categoria: "$Categoria"},
    registros: {$sum: 1},
    reproducoesFMA: {$sum: "$Visualizacoes"},
    escutasVinculadas: {$sum: "$NaBiblioteca"}
  }},
  {$sort: {registros: -1, "_id.tipo": 1, "_id.categoria": 1}},
]).forEach(printjson);

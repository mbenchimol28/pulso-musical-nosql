# Dados e medidas

| Objeto | Granularidade |
|---|---|
| Fato | Uma unidade de informação da fonte, com tipo, estado, ID disponível, data, origem e medidas da unidade |
| Calendario | Um dia por ano abrangido pela fonte, com mês, trimestre e dia da semana ordenado |
| Categorias | Uma linha por categoria, usada como dimensão |
| Qualidade | Uma linha por controle da origem ou da carga |

As dimensões de data e categoria filtram o fato. A tabela de qualidade permanece independente para conservar as contagens da origem.

| Medida | Regra |
|---|---|
| Eventos | `COUNTROWS(Fato)` no contexto de filtros |
| IDs distintos | `DISTINCTCOUNTNOBLANK` para eventos elegíveis |
| Média móvel de 7 dias | Média diária com dias sem eventos incluídos, entre a primeira e a última ocorrência observada |
| Cobertura | Número de registros com atributo observado dividido pelo total elegível |
| Participação da categoria | Volume do contexto sobre o total ao remover apenas a dimensão de categoria |
| Duração | Duração registrada convertida de segundos para minutos |

**Escuta** é uma ocorrência registrada no Takeout. **Repetição** conta ocorrências identificadas além da primeira por faixa. **Vínculo** exige ID idêntico ao da biblioteca. Quando só há canal, a coluna de origem o identifica como tal. No FMA, ano se refere ao álbum, e os agrupamentos por nome podem reunir artistas ou álbuns homônimos.

O fuso para os eventos pessoais é `America/Sao_Paulo`. Os indicadores representam a fonte efetivamente disponível. A consulta DAX de conferência está em `Painel.SemanticModel/DAXQueries` e pode ser confrontada com a saída do R.

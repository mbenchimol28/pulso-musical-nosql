# Pulso Musical

O Pulso Musical analisa histórico e biblioteca do **YouTube Music** com MongoDB. O painel tem superfícies escuras, degradês em vermelho e cards orientados à descoberta musical.

[Dashboard público](https://mbenchimol28.github.io/pulso-musical-nosql/) · [Excel da demonstração](demo/relatorio.xlsx)

## Perguntas e resultados

| Pergunta | Análise |
|---|---|
| Quais faixas ouvi e voltei a ouvir? | Eventos, faixas únicas, repetições e rankings |
| Quando escuto mais? | Eventos por mês e hora local |
| Quanto do histórico aparece na biblioteca? | Vínculo exato por ID, faixas ouvidas e cobertura do vínculo |
| Como se distribui um catálogo musical aberto? | Distribuição por gênero, ano do álbum e duração, com artistas e álbuns em destaque |

A demonstração usa **106.574 faixas de 16.341 artistas identificados**, com duração média registrada de **4,6 minutos**. Gênero, duração e reprodução na plataforma de origem descrevem o catálogo do arquivo de pesquisa. [Free Music Archive](https://github.com/mdeff/fma)

## Fluxo

```mermaid
flowchart LR
  E["Takeout local ou FMA"] --> P["Validação e carga Python"]
  P --> M["MongoDB: documentos, validação e índices"]
  M --> G["Pipelines: group, lookup, unwind e bucket"]
  G --> R["Snapshot report.json"]
  R --> D["Dashboard responsivo"]
  R --> X["Excel"]
```

A biblioteca guarda artistas como uma lista. A agregação usa `$lookup` no ID da faixa e no identificador da execução. O catálogo público roda em um banco próprio. Cada execução tem espaço independente em suas coleções, e a publicação local do snapshot ocorre ao final.

## Rodar no Windows

Use Python 3.12+ e MongoDB 8 local. O Compose provisiona um usuário de importação para cada banco. Os nomes e portas abaixo também servem para a instalação nativa.

```powershell
python -m pip install -r requirements.txt
$env:MONGO_ROOT_PASSWORD = python -c "import secrets; print(secrets.token_urlsafe(30))"
$env:MONGO_TAKEOUT_PASSWORD = python -c "import secrets; print(secrets.token_urlsafe(30))"
$env:MONGO_DEMO_PASSWORD = python -c "import secrets; print(secrets.token_urlsafe(30))"
docker compose up -d
$env:MONGO_URI_TAKEOUT = "mongodb://builder_takeout:${env:MONGO_TAKEOUT_PASSWORD}@127.0.0.1:27128/pulso_takeout"
$env:MONGO_URI_DEMO = "mongodb://builder_demo:${env:MONGO_DEMO_PASSWORD}@127.0.0.1:27128/pulso_demo"

$origem = 'D:\caminho\Takeout\YouTube e YouTube Music'
python -m analytics build --mode takeout --source $origem --out ../pulso-musical-privado
python -m analytics serve --out ../pulso-musical-privado
```

Guarde as senhas separadamente em um gerenciador. O Compose aplica as senhas na primeira inicialização do volume. Em volumes existentes, recupere as senhas usadas na configuração original ou faça a rotação pelo administrador. Abra `http://127.0.0.1:8766/` para ver os resultados. Para reproduzir a demonstração, baixe apenas os metadados do FMA.

```powershell
$fonte = Get-Content data/source.json -Raw | ConvertFrom-Json
Invoke-WebRequest -Uri $fonte.download -OutFile ../fma_metadata.zip
python -m analytics build --mode demo --source ../fma_metadata.zip --out ../pulso-musical-demo
python -m analytics serve --out ../pulso-musical-demo --port 8768
```

## Planilha e painel

O comando `build` grava um snapshot completo e retorna o caminho. `current` devolve esse caminho depois. `serve` disponibiliza o painel no endereço local mostrado no terminal. A planilha da demonstração também pode ser baixada [diretamente](demo/relatorio.xlsx).

O gerador opcional `tools/workbook.mjs` lê o `report.json` do snapshot e cria `relatorio.xlsx` no mesmo diretório. Use Node.js com o runtime `@oai/artifact-tool` do Codex. No Windows, copie o gerador para um diretório de trabalho externo ao Git e crie ali uma junção `node_modules` para a pasta de módulos indicada por **Workspace Dependencies**.

```powershell
node <diretorio-do-gerador>/workbook.mjs <pasta-do-snapshot>
```

O painel e o Excel usam os mesmos indicadores. O Excel tem resumo, gráfico com dados vinculados à planilha, séries, tabelas e auditoria. A busca do painel filtra a tabela selecionada. Os cartões resumem a importação completa. Horários pessoais são exibidos em `America/Sao_Paulo`.

## Testes e publicação

```powershell
python -m unittest discover -s tests -v
python tools/stage_demo.py ../site-demo-verificado
```

O GitHub Actions verifica a origem e os hashes, empacota o site e faz o deploy. Ao atualizar a fonte, revise a licença, versione o manifesto, reproduza o relatório público e a planilha e só então atualize `demo/sha256.json`. Ative **GitHub Actions** como origem em **Settings > Pages** ao criar um fork publicável.

O código usa a licença [MIT](LICENSE). Os dados públicos derivados seguem a atribuição em [DATA_LICENSE.md](DATA_LICENSE.md). Veja também [Dicionário de dados e metodologia](docs/dados.md) e [Segurança](SECURITY.md).

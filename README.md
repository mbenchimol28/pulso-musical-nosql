# Pulso Musical

Projeto de análise de YouTube Music em **MongoDB**, com modelo semântico e cinco páginas nativas em Power BI Desktop.

[Relatório para celular e demonstração pública](https://mbenchimol28.github.io/pulso-musical-nosql/) · [Projeto Power BI público](demo/power-bi.zip)

As cinco páginas do Power BI também têm layout de telefone. A versão vertical mostra primeiro as escutas e os indicadores da coleção, seguidos por tendências, rankings por faixa e créditos de artistas.

Análise, modelagem e design por **Michel Benchimol**. O painel mostra títulos, artistas e álbuns quando a fonte os informa. Os gêneros da demonstração vêm do [Free Music Archive](https://github.com/mdeff/fma).

No relatório pessoal, os créditos de artista das escutas usam vínculos por ID com a biblioteca. O relatório apresenta os canais do histórico em uma coluna própria e contabiliza a cobertura dos créditos.

## Painel

| Página | Pergunta |
|---|---|
| Visão geral | Quais indicadores descrevem o recorte e onde se concentra o volume? |
| Tendências | Como o volume muda ao longo do tempo e por dia, horário ou categoria? |
| Biblioteca | Quais origens se destacam e como comparar seus indicadores? |
| Detalhamento | Quais registros explicam o resultado no contexto dos filtros? |
| Metodologia | O que foi medido e como reconciliar a carga com a fonte? |

A versão pública usa 106.574 faixas de **Free Music Archive**. A versão pessoal é gerada localmente do Google Takeout. A demonstração redistribui metadados selecionados e agregações com atribuição. [Fonte pública](https://github.com/mdeff/fma#data)

## Fluxo de dados

```mermaid
flowchart LR
  A["Takeout ou base pública"] --> B["Normalização em Python"]
  B --> S["SSH Ed25519 em loopback"]
  S --> D["MongoDB em rede interna Docker"]
  D --> L["Leitura e reconciliação"]
  L --> P["Power Query, DAX e Power BI"]
  L --> H["Relatório analítico em HTML"]
  L --> R["Validação independente em R"]
```

O modelo relaciona fatos, calendário e categorias. O Power BI importa um snapshot portátil da extração. Para incorporar uma fonte nova, execute o pipeline novamente em outra pasta.

## Executar no Windows

Use Docker Desktop com motor Linux ativo, PowerShell 7, Python 3.12+ e Power BI Desktop atualizado. Na raiz do projeto, execute:

```powershell
python -m pip install -r requirements.txt
$runtime = '../pulso-musical-nosql-runtime'
pwsh -NoProfile -File ./tools/start-stack.ps1 -Runtime $runtime
$origem = 'D:\caminho\Takeout\YouTube e YouTube Music'
python -m analytics.refresh_bi --mode takeout --source $origem --runtime $runtime --out ../pulso-musical-nosql-pessoal
```

Abra o arquivo `.pbip` gerado. Na primeira abertura, use **Página Inicial → Atualizar** para carregar o snapshot. Use **Arquivo → Salvar como** para gravar um `.pbix` com o modelo processado. Abra `Relatorio.html` para ler conclusões, evidências e limites.

Para reproduzir o recorte público:

```powershell
$fonte = Get-Content ./data/source.json -Raw | ConvertFrom-Json
Invoke-WebRequest -Uri $fonte.download -OutFile ../fma.zip
python -m analytics.refresh_bi --mode demo --source ../fma.zip --runtime $runtime --out ../pulso-musical-nosql-demo
Rscript ./analysis/perfil.R ../pulso-musical-nosql-demo
```

Em Docker, execute R com a imagem oficial `r-base:4.5.1` e `--network none`. Monte `analysis/perfil.R` em `/perfil.R` como somente leitura e o diretório da saída em `/entrega`. O comando do contêiner é `Rscript /perfil.R /entrega`.

## Verificação e publicação

```powershell
python -m unittest discover -s tests -v
python tools/publish_bi.py ../site-verificado
```

Para atualizar a demonstração, execute `python tools/publish_bi.py <pasta-publica> --release` após o R. A CI confere procedência, contagens do modelo e hashes antes do deploy. O ZIP abre como projeto nativo no Desktop.

[Dados e DAX](docs/dados.md) · [Plano de segurança](SECURITY.md) · [Licença MIT](LICENSE) · [Atribuição das bases](DATA_LICENSE.md)

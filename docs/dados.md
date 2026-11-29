# Dados e metodologia

| Coleção | Unidade | Campos analíticos |
|---|---|---|
| `plays` | Um evento válido de escuta | execução, ID da origem, instante UTC, data local, mês, hora, ID da faixa, título e canal |
| `tracks` | Uma faixa na biblioteca | execução, ID do vídeo, título, álbum e array de artistas |
| `playlist_items` | Um item de playlist com faixa conhecida | execução, título da playlist, ID do vídeo |
| `catalog` | Uma faixa no catálogo FMA | IDs, título, artista, álbum, gênero principal, gêneros secundários, ano do álbum, duração em segundos e reproduções no FMA |

- **Evento de escuta** é um registro válido de visualização atribuído a YouTube Music. Cada evento é mantido e a contagem de faixas únicas exige ID.
- **Reproduções repetidas** somam todas as ocorrências posteriores à primeira por ID de faixa. **Cobertura da biblioteca** usa a quantidade de eventos com ID presente no CSV dividida pelo total de eventos válidos.
- **Artistas na biblioteca** vêm do CSV. Uma faixa pode contribuir para vários artistas. O canal identificado no histórico tem uma classificação própria.
- **Playlists** incluem itens cujo ID foi localizado na biblioteca ou no histórico musical. A auditoria mostra itens da origem e arquivos de associação pendente.
- **Anos** representam o ano do álbum registrado no FMA. A média de duração usa faixas com duração conhecida. O agrupamento por gênero inclui os gêneros principais faltantes em uma linha separada. Os gráficos de catálogo usam as observações da fonte e suas taxas de cobertura.
- Cada rodada grava documentos com uma chave de execução. Os pipelines sempre filtram por essa chave. O arquivo `current.txt` identifica o snapshot acessível pelo painel web.

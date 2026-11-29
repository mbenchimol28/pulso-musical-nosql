# Segurança e privacidade

## Superfícies e responsabilidades

| Superfície | Ameaça | Controle |
|---|---|---|
| Exportação do Google | Conteúdo identificável, arquivos malformados ou links locais | Entrada somente leitura, formatos conhecidos, checagem de caminhos resolvidos, validação de timestamps e IDs |
| Banco e relatórios locais | Leitura por outro processo ou usuário, importação incompleta | Permissões de arquivo, pasta fora do Git, snapshots completos, servidor web exclusivamente em loopback |
| Painel local | XSS, leitura a partir de outro site e acesso à pasta | Texto inserido pelo DOM, CSP, validação de Host e do contexto de navegação, lista explícita de arquivos servidos e cache desabilitado |
| Planilha | Fórmulas vindas de texto da origem | Valores com prefixos de fórmula neutralizados, células tipadas para números, verificação de links externos e macros antes da publicação |
| Git e GitHub Pages | Exposição de histórico e resultados pessoais | Modo público com fonte fixada por SHA-256, artefatos aprovados por hash, lista explícita de arquivos e teste de rejeição de um relatório pessoal |
| Dependências e CI | Substituição de ação ou uso indevido de token | Dependências versionadas, ações fixadas por commit, permissões de leitura na verificação e publicação restrita à branch principal |

O operador local controla a importação, permissões, cópias e exclusão. O mantenedor revisa diffs e novos hashes de demonstrações. O GitHub hospeda resultados públicos e código.

MongoDB deve executar com autenticação e portas publicadas apenas em loopback. O modo pessoal e a demonstração usam bancos e usuários distintos. A conta administrativa só provisiona usuários. O dashboard lê o snapshot e dispensa conexão ao banco.

## Dados retidos

Os resultados pessoais podem revelar padrões de consumo e títulos. Trate o banco, o JSON, o XLSX, as capturas e as cópias como dados privados. O pipeline usa os campos necessários à análise. Textos de chats e comentários, e-mails, geolocalização e descrições livres ficam na origem. Logs da aplicação registram diagnóstico e contagens. A demonstração funciona com uma publicação de pesquisa licenciada, identificada em `data/source.json`.

## Operação e recuperação

1. Use uma pasta local fora de repositórios e de pastas sincronizadas, sob permissões da sua conta, administradores e sistema. Mantenha o disco com criptografia habilitada ou use uma pasta num volume cifrado. Revise permissões após copiar os relatórios.
2. Conserve a execução atual. Revise a necessidade das anteriores após cada atualização e remova as que perderem utilidade, incluindo planilhas, JSON, imagens e cópias. Faça a exclusão apenas na pasta de execução correspondente, preservando a origem. No MongoDB, confirme que a chave de execução é antiga e remova somente os documentos com a mesma chave em cada coleção do banco correspondente.
3. Guarde o Takeout original e, se necessário, o snapshot completo em contêiner cifrado, com chave guardada separadamente e acesso limitado. Para testar a recuperação, restaure em pasta nova, valide os totais de `report.json` e abra o Excel. Reimporte a origem no modo pessoal para reconstruir o banco em um ambiente novo.
4. Em caso de exposição, interrompa o servidor ou o deploy, revise o commit e os artefatos afetados, preserve evidências de acesso e rotacione credenciais afetadas. Remova os artefatos públicos indevidos e peça ao GitHub a limpeza de referências ou caches quando necessário. Refaça a publicação a partir de uma cópia limpa e verifique o URL.
5. Comunique falhas de segurança pelo canal privado de contato do mantenedor, sem anexar exportações, credenciais ou dados identificáveis a issues públicas.

Antes de publicar, revise `git diff --cached --stat` e o conteúdo novo, execute os testes e gere o pacote com `python tools/stage_demo.py <destino-novo>`. Se alterar a demonstração, recalcule os hashes somente depois de confirmar origem, planilha e relatório.

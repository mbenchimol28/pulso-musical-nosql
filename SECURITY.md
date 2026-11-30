# Plano de segurança

| Risco | Controle |
|---|---|
| Exposição do Takeout | Origem somente leitura, minimização de atributos e saídas pessoais fora do Git. O modelo pessoal contém um snapshot dos dados. |
| Acesso ao banco | Rede Docker interna, banco sem porta publicada, bases e perfis de demo e Takeout separados. Carga e consulta usam credenciais distintas. |
| Acesso ao túnel | O gateway publica somente `127.0.0.1:22266`. O túnel local em `127.0.0.1:17066` encaminha somente para a porta do MongoDB, via chave Ed25519 e chave de servidor fixada. |
| Abuso de SSH | Autenticação apenas por chave, shell bloqueado, sem terminal, encaminhamento de agente, reverso ou X11. |
| Exposição de segredos | ACL da conta atual, administradores e sistema para chave privada e arquivo de ambiente. Operação e segredos com arquivos locais fora do Git. |
| Acesso ao extrato | Dados pessoais em pasta local, com a conta de leitura no pipeline. A conferência em R pode rodar em contêiner sem rede. O HTML escapa valores da fonte. |
| Publicação acidental | A CI valida origem pública, contagens e tipos do modelo, ausência de cache e hashes, com permissões restritas e ações fixadas. |

## Operação e recuperação

1. Guarde exportações, modelo pessoal, caches, CSV e HTML em volume cifrado com acesso restrito. O consumo pessoal é identificável e exige o mesmo tratamento que o Takeout.
2. Use `tools/start-stack.ps1` para manter a autenticação e a verificação de chave. Se a chave do servidor mudar, investigue o volume antes de registrar outra. Para revogar o acesso, substitua a chave autorizada e reinicie o gateway.
3. Mantenha o Takeout e um snapshot recente em backup cifrado. Teste restauração em pasta local nova e reconcilie as contagens dos bancos antes de usar os resultados restaurados.
4. Revise a retenção das saídas e caches quando uma nova versão for produzida. Remova apenas os snapshots escolhidos. No MongoDB, a chave de execução permite remover versões antigas individualmente.
5. Em caso de exposição, interrompa o deploy ou o gateway, preserve o registro do ocorrido, faça rotação de credenciais afetadas e revise cópias e caches públicos. Comunique falhas por canal privado, com dados sintéticos ou redigidos.

O SSH cifra o trecho do Windows ao gateway. O trecho final segue pela rede interna Docker ao único banco permitido. Um cenário de acesso remoto exige regras próprias de rede, identidade e TLS.

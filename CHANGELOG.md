# Histórico de alterações

Todas as mudanças relevantes deste projeto serão documentadas neste arquivo.

Este projeto segue o padrão Keep a Changelog.

O versionamento segue Semantic Versioning (SemVer).

## [Não lançado]

### Adicionado

- Casos operacionais iniciais e roadmap read-only para evolução do NOC.
- Horários com fuso, início/fim e métricas normalizadas no histórico.
- Comparação de métricas de ping e DNS, além do status.
- Campos temporais e códigos de erro no JSON de ping e DNS.
- Proteção contra duplicação ao importar novamente o mesmo backup.
- Classificação da rota como FAIL quando o destino não aparece no rastreamento.

### Alterado

- Interface humana e README alinhados ao português brasileiro.
- Mensagens de rota explicam que ausência do destino não localiza sozinha a falha.

## [0.1.0-dev] - 2026-06-30

### Adicionado

- Estrutura inicial do projeto.
- Organização dos diretórios.
- README inicial.
- Licença GPLv3.
- Configuração inicial do Git.
- Arquivos de padronização (.editorconfig, .gitattributes e .shellcheckrc).
- Scripts legados movidos para `legacy/`.

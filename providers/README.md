# Contrato futuro de Device Providers

Este diretório documenta a extensão planejada; nenhum provider executável está implementado no MVP.

## Princípios

- O core solicita capacidades abstratas; o provider traduz para a sintaxe do fabricante.
- Toda operação começa em modo estritamente read-only e usa uma allowlist explícita.
- Comandos de configuração/remediação são proibidos, não apenas escondidos da CLI.
- O provider devolve um resultado comum: tipo do diagnóstico, origem/equipamento, destino/parâmetros, horários, evidência bruta, métricas normalizadas, status `PASS`/`FAIL`/`ERROR`, código de erro e limitações.
- Falha de autenticação, timeout e erro de parsing resultam em `ERROR`; uma observação negativa de rede pode resultar em `FAIL`.
- Credenciais vêm de mecanismo externo seguro; nunca são armazenadas no inventário, backup, log ou código.
- Parsing deve preservar a saída original e ter testes determinísticos com exemplos sanitizados.

## Capacidades futuras candidatas

Ping, consulta de interface, rota e estado BGP. Nokia, Huawei, Datacom e MikroTik são candidatos a providers, não suporte atual anunciado.

Uma PoC SSH só deve começar após autorização de acesso, revisão do modelo de credenciais e validação do contrato de resultado. Estudar outro sistema não autoriza copiar código nem dados proprietários.

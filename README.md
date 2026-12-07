# NOC Tools

O NOC Tools é uma CLI open source, read-only e Linux-first para executar diagnósticos de rede, apresentar evidências e, quando o operador desejar, manter histórico local transferível.

## Estado do projeto

- Versão: `0.1.0-dev`
- Estado: MVP em desenvolvimento; ainda não recomendado como ferramenta de produção crítica.
- Interface: CLI primeiro; interface gráfica fica para depois.
- Fluxo: coletar → validar → armazenar opcionalmente → comparar → apresentar.
- Destinos: sempre informados pelo operador; nenhum IP é predefinido.
- Segurança: não configura equipamentos nem altera rotas, BGP ou serviços.

## Funcionalidades

- Ping ICMP com interpretação de perda parcial e métricas de latência.
- DNS A para domínio e PTR reverso para endereço IP.
- Rota/traceroute usando `traceroute` ou `tracepath`.
- Endereços locais e consulta opcional separada de IP público IPv4/IPv6.
- Monitor ao vivo de RX/TX por interface, com seleção de interface e histórico gráfico curto.
- Menu interativo, além dos comandos diretos.
- Salvamento opcional em SQLite, consulta e comparação do histórico.
- Exportação/importação JSON para levar o histórico a outro computador.
- Verificação de dependências e suíte de testes determinística.

## Requisitos

Runtime: Bash, Python 3 com SQLite, `ping`, `dig`, `ip` (iproute2) e `traceroute` ou `tracepath`. `curl` é opcional e necessário somente para consultar os IPs públicos. Não há instalador de dependências.

```bash
./noc.sh doctor
```

## Uso rápido

Execute da pasta do projeto. Sem argumentos, abre a interface de tela cheia no terminal quando o Python possui suporte a `curses`; navegue com ↑/↓ e pressione Enter. Se esse suporte não estiver disponível, o NOC Tools usa o menu textual compatível. Os campos de destino aparecem no painel principal; resultados também são exibidos ali, sem sair para o terminal. Para ping, DNS, rota e IP, a interface pergunta se deseja salvar antes de executar. O monitor usa sua tela ao vivo e retorna ao menu quando você sai.

```bash
./noc.sh
```

Comandos diretos:

```bash
./noc.sh ping <IP-ou-host>
./noc.sh ping <IP-ou-host> --count 10
./noc.sh ping <IP-ou-host> --save
./noc.sh ping <IP-ou-host> --format json
./noc.sh dns <domínio-ou-IP>
./noc.sh route <IP-ou-host> --save
./noc.sh ip
./noc.sh ip --no-public
./noc.sh monitor
./noc.sh monitor wlp44s0
./noc.sh test list
./noc.sh test show <id>
./noc.sh test compare <id1> <id2>
./noc.sh test delete <id>
./noc.sh test clear
./noc.sh backup export noc-tools-backup.json
./noc.sh backup import noc-tools-backup.json
```

O salvamento é opcional. No menu, a pergunta aparece depois de mostrar o resultado; na linha de comando, acrescente `--save`. Os aliases `run ping`, `run dns` e `run route` continuam disponíveis. A aplicação não instala um comando global `noc`; use `./noc.sh` ou o caminho completo do checkout.

O banco fica em `${XDG_DATA_HOME:-~/.local/share}/noc-tools/tests.db`. Defina `NOC_DATA_DIR` para escolher outra pasta. Exporte o histórico para um arquivo JSON, copie esse arquivo e o código para o outro computador e importe-o lá. Importações repetidas do mesmo backup ignoram registros duplicados. A exportação não sobrescreve arquivo existente.

## Diagnósticos e interpretação

### Ping

`ping` envia três solicitações ICMP por padrão. Use `--count N` (ou `-c N`) para escolher de 1 a 100 pacotes; a TUI também pergunta a quantidade, com 3 como padrão. `PASS` significa 0% de perda; perda entre 1% e 100% é `FAIL`; falha de execução ou saída impossível de interpretar é `ERROR`. O número selecionado é guardado nos parâmetros do teste salvo. O resultado local só descreve o caminho a partir da estação do operador: não substitui teste originado em PE ou outro equipamento. ICMP sem resposta, sozinho, não prova que o host esteja offline.

### DNS

Domínio consulta A; IPv4/IPv6 consulta PTR. Usa o resolvedor configurado no sistema, com timeout de dois segundos e uma tentativa. `NOERROR` com resposta é `PASS`; resposta vazia, `NXDOMAIN` ou outro status DNS negativo é `FAIL`; erro operacional ou de parsing é `ERROR`. O resultado não prova conectividade ao serviço. Não há seleção de resolver, A/AAAA selecionável, DNSSEC, EDE ou comparação de resolvedores.

### Rota

Usa `traceroute` ou `tracepath`, com limite padrão de 30 saltos, sem alterar rotas. Saltos sem resposta podem coexistir com saltos posteriores que respondem; uma estrela intermediária isolada não prova falha de encaminhamento.

### Monitor de tráfego

`monitor` lê os contadores RX/TX e de pacotes da interface em `/sys/class/net`, atualizando as taxas a cada segundo. Sem argumento, prioriza a interface da rota padrão IPv4/IPv6; setas esquerda/direita permitem trocar de interface. Espaço pausa/retoma e `q` encerra. A leitura é local, somente leitura, não exige root, não envia probes, não salva tráfego e não captura nem decodifica pacotes. Os totais são os contadores cumulativos informados pelo sistema desde a ativação/reset da interface. Isso não equivale a captura Wireshark e não mostra o tráfego privado de outros dispositivos que a interface não recebe.

### IP local e público

`ip` lista endereços locais e a origem escolhida para a rota padrão. Opcionalmente consulta `api.ipify.org` via IPv4 e `api6.ipify.org` via IPv6. Esses serviços externos podem observar os endereços públicos de origem. Use `--no-public` para não contatá-los.

## Histórico e comparação

Cada registro guarda ID, data/hora com offset local explícito, tipo, origem, destino, parâmetros, saída bruta, resultado normalizado, status, duração e observações. `show` exibe evidência e métricas. `compare` apresenta status e métricas em comum (por exemplo, perda e latência de ping ou dados da consulta DNS). Registros antigos continuam legíveis; os horários históricos sem offset não podem ser corrigidos retroativamente.

`test delete <id>` remove um único registro após confirmação. `test clear` remove todo o histórico somente depois de digitar `APAGAR`. Em automações não interativas, use explicitamente `test delete <id> --yes` ou `test clear --confirm APAGAR`; revise o destino de dados antes de usar essas opções.

## Contrato operacional

- `PASS`: diagnóstico executado e observação positiva para o teste específico.
- `FAIL`: diagnóstico executado corretamente, mas encontrou condição negativa.
- `ERROR`: não foi possível medir ou interpretar com confiabilidade.

Exit codes: `0` sucesso/resultado positivo; `1` erro de execução, dependência ou runtime; `2` uso incorreto; `3` diagnóstico concluído com resultado negativo; `4` registro solicitado não encontrado.

O modo `--format json` de ping e DNS mantém um documento JSON limpo em stdout e o mesmo exit code da saída humana. O schema `1.0` inclui diagnóstico, destino tipado, origem, `status`, `exit_code`, `error_code`, horários ISO 8601 com offset local, duração, evidência, interpretação, limitações e métricas. `error_code` é nulo quando não houve erro de medição; valores atuais incluem `DEPENDENCY_MISSING`, `COMMAND_FAILED` e `OUTPUT_PARSE_ERROR`.

As evidências originais de `ping`, `dig` e ferramentas de rota são mantidas como emitidas pelo sistema (`LC_ALL=C`); a interpretação e a interface do NOC Tools ficam em português brasileiro.

## Arquitetura atual e direção

Hoje, `noc.sh` valida/despacha comandos, módulos Bash coletam diagnósticos, e `lib/` normaliza/apresenta resultados e mantém o repositório SQLite por meio da biblioteca padrão do Python. A separação ainda é parcial; a arquitetura futura visa CLI → Command → Executor/Collector → Parser/Validator → Test Result → Repository → SQLite. Não há providers, SSH, inventário de equipamentos nem integração EdgeData implementados.

Os casos operacionais e os incrementos futuros estão em [`docs/use-cases/`](docs/use-cases/README.md) e [`docs/ROADMAP-NOC.md`](docs/ROADMAP-NOC.md). Estudo do EdgeData depende de autorização e nunca deve copiar código, credenciais, dados de clientes ou material proprietário.

## Desenvolvimento e validação

```bash
./scripts/dev/check.sh
./tests/smoke.sh
```

A suíte usa ferramentas de rede simuladas e não executa tráfego diagnóstico real. O quality gate verifica ShellCheck, shfmt, sintaxe Bash e espaços em branco do diff. Arquivos em `legacy/` são referência histórica, não parte da superfície suportada.

## Limitações atuais

- Linux/Bash-first; outros sistemas operacionais ainda não foram validados.
- Diagnósticos locais apenas; sem SSH ou consulta a equipamentos.
- DNS usa o resolver do sistema e cobre A/PTR, sem comparação avançada.
- Sem providers/plugins, inventário, configuração, API, GUI, dashboard ou remediação automática.
- Ainda não é um sistema de monitoramento contínuo nem substitui Zabbix, Grafana ou ferramentas nativas.

## Licença

Distribuído sob GNU GPL v3. Consulte [`LICENSE`](LICENSE).

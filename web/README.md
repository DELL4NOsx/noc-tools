# NOC Tools Web

Interface de diagnósticos somente leitura. As medições partem do PC que roda
o servidor, com o contexto de rede e DNS daquele PC.

## Pacote piloto e publicação

Em Linux Mint ou Ubuntu, gere o pacote na raiz do projeto com
`bash packaging/build-deb.sh`. A pasta `dist/` recebe o pacote `.deb` e o
manifesto oficial de atualizações. Instale o pacote com o instalador da
distribuição e abra **NOC Tools** pelo menu para usar a janela própria. No
Cinnamon, clique com o botão direito no ícone do NOC Tools para fixá-lo
no painel. Para usar o navegador, escolha **Abrir no navegador** na janela
ou execute `noc-tools --browser`. O histórico local é compartilhado entre
os dois modos. As evidências que ainda estão na sessão pertencem à janela
ou aba onde o teste foi executado.

O pacote consulta o manifesto da última release estável do GitHub.
Em **Atualizações**, baixe o `.deb` e abra-o no instalador do Linux.
Salve ou exporte as evidências das abas abertas e depois use
**Reiniciar NOC Tools** no mesmo painel. Esse botão é oferecido pela instância
local iniciada com o novo atalho. Ao sair de uma instalação anterior à
`0.2.0-dev.3`, encerre a sessão do Linux uma vez e abra o atalho ao entrar
novamente.

Para preparar uma release, atualize `web/releases.json`, faça commit
e envie uma tag que corresponda à versão, como `v0.2.0`. O workflow
executa os testes e cria um rascunho com `noc-tools_all.deb`, o manifesto e os
checksums. Revise o rascunho no GitHub antes de publicá-lo. Tags de
pré-release geram rascunhos marcados como pré-release. O canal estável
consulta releases estáveis publicadas.

### Distribuir pelo Gerenciador de Atualizações

O botão de download da página pública oferece um único `.deb`. Ele instala o
NOC Tools e cadastra sua fonte APT. As próximas versões aparecem no
**Gerenciador de Atualizações** do Linux Mint após clicar em **Atualizar**.
O pacote APT tem o sufixo Debian `.apt1` para que quem já instalou o pacote
avulso da mesma versão também possa migrar pelo instalador gráfico.
Para publicar uma revisão só do empacotamento, passe o número da revisão
como terceiro argumento de `build-apt-site.sh` (por exemplo, `2` para `.apt2`).
O histórico fica no diretório de dados do operador.

Na estação que publica o piloto, gere uma chave dedicada uma única vez.
Use a impressão digital completa da chave, mantenha a chave privada no
GnuPG da estação e reutilize a mesma chave nas próximas publicações.

```bash
sudo apt install apt-utils gnupg
export GPG_TTY=$(tty)
gpg --quick-generate-key 'NOC Tools APT' ed25519 sign
gpg --list-keys --fingerprint 'NOC Tools APT'
```

Para cada publicação, atualize a versão em `web/releases.json` e execute
os comandos abaixo na raiz deste projeto. Substitua a impressão digital
pelo valor que o GnuPG mostrou, sem espaços.

```bash
fingerprint='SUBSTITUA_PELA_IMPRESSAO_DIGITAL'
saida=$(mktemp -d)
bash packaging/build-apt-site.sh "$fingerprint" "$saida/site" &&
  npx --yes wrangler@4 pages deploy "$saida/site" \
    --project-name noc-tools --branch main
```

O diretório gerado já contém a página, o índice APT assinado e o
instalador. Publique esse diretório completo. O card do SFHub segue
apontando para `https://noc-tools.pages.dev/`.

No primeiro PC do piloto, abra o `.deb` da página e clique em **Instalar**.
Depois, no Gerenciador de Atualizações, clique em **Atualizar**. Para
confirmar a fonte e a versão candidata, execute `apt-cache policy noc-tools`.
Para validar a oferta de uma atualização na interface, publique uma versão
superior enquanto esse PC ainda estiver com a anterior instalada.

## Rodar localmente no Linux

Na raiz do NOC Tools, como usuário comum:

```bash
./noc.sh doctor
python3 web/server.py
```

Abra <http://127.0.0.1:8765/>. Para encerrar, pressione Ctrl+C.
Use `--port 8766` se a porta padrão estiver ocupada.
A cada atualização, exporte sua sessão, encerre o servidor com Ctrl+C e
execute `python3 web/server.py` novamente. O servidor carrega a interface
e os diagnósticos juntos na inicialização.
O MTR precisa de `mtr` (por exemplo, o pacote `mtr-tiny` no Mint/Debian).
HTTP/TLS usa `curl`. A verificação de validade do certificado depende da
versão do curl e do backend TLS. As demais dependências são as da CLI.

## Proteção do histórico e publicação

O modo padrão atende em loopback. Para uso de outro PC, configure somente
o IP autorizado no modo LAN. Para uso via proxy, autentique a interface
inteira e configure a origem HTTPS exata. Os comandos partem do coletor
e podem alcançar destinos visíveis para ele. O modo LAN e o modo proxy
mantêm o histórico local desativado.

O GitHub guarda o código. O SQLite guarda evidências, destinos e
observações no PC do operador. Guarde os backups de histórico fora do
repositório e em local de acesso restrito.

```bash
./noc.sh backup export "$HOME/noc-tools-backup-$(date +%F-%H%M%S).json"
```

A exportação verifica a integridade do banco e falha se já houver arquivo
com o mesmo nome. Para validar uma restauração, use outra pasta temporária
em `NOC_DATA_DIR` e compare os resultados com `./noc.sh history`. A importação
de um backup inválido não grava registros parciais.

Revise as mudanças por pull request no GitHub. A publicação de pacotes
APT usa a chave já configurada no sistema e a assinatura é verificada
antes do deploy. Mantenha o bloqueio de force push nas branches usadas
para releases.

## Temas e atualizações da interface

O seletor **Tema** oferece Escuro, Claro, Sistema, Azul oceano, Verde floresta,
Roxo aurora e Areia, e guarda a preferência no navegador. **Atualizações** mostra a versão da interface, as notas e
a situação do serviço. O servidor lê `web/releases.json` na inicialização
e verifica o arquivo em disco quando a interface consulta atualizações.

Um operador pode apontar `--release-manifest /caminho/release.json` para um
manifesto local com o mesmo formato que anuncie a versão publicada no canal
da equipe. O manifesto informa versões. A instalação dos arquivos continua
sob responsabilidade do canal de distribuição. Se somente os arquivos
mudaram, a interface orienta reiniciar o serviço. Se o servidor já estiver
na nova versão, a página pode ser recarregada após preservar as evidências.

**DNS comparativo** consulta 2 a 4 resolvedores a partir da própria estação.
Use `sistema` para consultar o resolvedor predefinido. Compare códigos, dados,
TTL e tempo de resposta. O TTL e a ordem das respostas não participam do
veredito de equivalência. **Meu IP** também mostra hostname, rotas padrão e
os IPs de resolvedores em `/etc/resolv.conf`.

## Teste temporário com um colega na LAN

Identifique o IPv4 de cada PC com `ip -br -4 address` no Linux ou
`ipconfig` no Windows. Use o IPv4 da interface Ethernet ou Wi-Fi da rede
pela qual os dois se comunicam. Exporte evidências abertas antes de recarregar
a página e encerre a instância atual com Ctrl+C.

```bash
python3 web/server.py --lan-ip 192.168.1.20 --allow-ip 192.168.1.35
```

Troque `192.168.1.20` pelo IP do PC servidor e `192.168.1.35` pelo IP
do colega. Ambos abrem `http://192.168.1.20:8765/` com o IP real do servidor.
O servidor aceita conexões somente desses dois IPs e os testes continuam
saindo do PC que hospeda o NOC Tools. Use uma LAN confiável e autorizada,
pois esta sessão usa HTTP e identifica o colega pelo IP de origem. A
exportação TXT/JSON funciona sem HTTPS. O botão de copiar pode depender
de HTTPS quando a página é aberta pela LAN.

Para encerrar o compartilhamento, pressione Ctrl+C. Para voltar ao uso
local, inicie novamente com `python3 web/server.py`.

## Identificação da saída pública

O cabeçalho consulta automaticamente IPv4 e IPv6 públicos do PC servidor
ao abrir a página. O ipify identifica os endereços, e o RIPEstat consulta
os ASNs de origem e o titular quando há um único ASN para aquele IP. A
identificação fica em cache por cinco minutos no servidor quando há IPs
disponíveis. A consulta do cabeçalho não entra na sessão.
Os contadores aparecem em **Evidências da sessão** após o primeiro teste.

## Evidências

Cada resultado tem identificação, origem, horários, duração, parâmetros,
status, métricas, interpretação e saída disponível. A tela destaca os dados
estruturados, incluindo saltos de rota e sondas ICMP. Abra a seção de evidência
bruta quando precisar consultar a saída completa. A exportação inclui essa saída. Abra **Evidências da
sessão**, selecione os resultados, informe a O.S. ou referência e exporte TXT
ou JSON. A seleção, os campos e os resultados da sessão ficam em memória na
aba. Exporte antes de atualizar a página ou fechá-la.

## Ferramentas

- Ping, traceroute, MTR e série ICMP de dez sondas.
- MTU IPv4 de tamanho informado com proibição de fragmentação. A resposta
  confirma o tamanho testado; perda de ICMP tem outras possíveis causas.
- DNS A, AAAA, PTR, CNAME, MX, NS, SOA e TXT com escolha opcional de resolvedor.
- HTTP/TLS com HEAD na raiz, validação de certificado e redação dos resultados
  com código, IP remoto, tempo e redirecionamento observado. O redirecionamento
  não é seguido.
- Uma conexão a um IP e porta TCP por teste, com tempo limite de três segundos.
- Endereços do PC servidor, com consulta pública via ipify habilitada por seleção.
- Calculadora IPv4/IPv6 com rede, divisão em sub-redes, super-rede e conversão
  de intervalo em blocos CIDR. Em divisões grandes, a evidência lista os
  primeiros 64 blocos e informa a quantidade total.
- Extrator IPv4/IPv6. O relatório do extrator guarda os
  endereços encontrados, sem guardar o texto fornecido como evidência.

## Histórico web no PC

Abra a versão local em `http://127.0.0.1:8765/`. Em **Evidências da sessão**,
selecione os resultados, inclua a referência da O.S. e uma observação e clique
em **Salvar selecionados**. **Histórico local** pesquisa por destino ou O.S.,
abre resultados anteriores e compara métricas comuns entre dois testes.

A CLI e a web usam o mesmo arquivo SQLite, por padrão
`~/.local/share/noc-tools/tests.db`, com os mesmos ajustes `XDG_DATA_HOME`,
`NOC_DATA_DIR` ou `NOC_DATABASE`. A aba guarda resultados provisórios.
O botão Salvar grava o resultado coletado pelo servidor no banco. Salve ou
exporte antes de reiniciar. A aplicação mantém até 128 resultados recentes
disponíveis para salvamento por processo. O histórico web local fica
indisponível no modo LAN e no modo proxy. A exportação da sessão continua
disponível nesses modos.

## Looking Glass BGP

**Consulta direta** lê a tabela unicast padrão de um FRRouting local.
Digite um prefixo IPv4 ou IPv6 exato. O painel mostra os caminhos presentes
na tabela do coletor e destaca o caminho selecionado pelo FRRouting.
A sessão conserva a origem, a hora e o JSON bruto.

Em um coletor dedicado que já receba as rotas autorizadas, inicie o NOC Tools
com o nome que deve aparecer nas evidências:

```bash
python3 web/server.py --bgp-frr "Coletor NOC"
```

O usuário que executa o servidor precisa ter acesso ao `vtysh` e ao socket
do `bgpd` nesse coletor. Essa permissão também pode permitir alterações
de configuração via FRR. Mantenha esse acesso em um coletor dedicado.
O NOC Tools usa apenas `show bgp ipv4|ipv6 unicast PREFIXO json`.
Verifique uma consulta manual com a mesma conta antes de ativar o servidor.

Para o teste local com a rota de documentação, um administrador pode
autorizar somente o comando exato com `sudo visudo -f /etc/sudoers.d/noc-tools-bgp-lab`.
Substitua `dell` pelo usuário que executa a aplicação, se necessário.

```sudoers
dell ALL=(root) NOPASSWD: /usr/bin/vtysh -d bgpd -c show bgp ipv4 unicast 192.0.2.0/24 json
```

Na conta do usuário, valide com:

```bash
sudo -n -k -- /usr/bin/vtysh -d bgpd -c 'show bgp ipv4 unicast 192.0.2.0/24 json'
python3 web/server.py --bgp-frr "Coletor Lab" --bgp-frr-sudo
```

A regra acima autoriza um só prefixo. `-n -k` dispensa interação e ignora
credenciais em cache. A conta e a política do sudo devem ser configuradas
pelo administrador no PC que hospeda o coletor.

O menu **Laboratório** permite comparar amostras simuladas de Rio Branco
e São Paulo. Use `192.0.2.0/24` ou `2001:db8:120::/48`.
A opção **Importar saída do Arelion** registra uma captura existente.

## Integração posterior com o SFHub

Por padrão, o servidor escuta em `127.0.0.1`. Para acesso da equipe, coloque-o atrás de
um proxy HTTPS interno e autentique a interface inteira, incluindo o endpoint
`/api/diagnostics`. Configure o repasse do cabeçalho `Origin` e inicie o
servidor com `--origin https://<hostname-interno>`. Use a porta nessa opção
somente se for diferente de 443. Cadastre no SFHub um link para esse endereço.

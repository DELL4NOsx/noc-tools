const groups = [
  ["Conectividade", ["ping", "route", "mtr", "series", "mtu"]],
  ["Roteamento", ["bgp"]],
  ["Serviços", ["dns", "dns-compare", "http", "tcp"]],
  ["Endereçamento", ["ip", "cidr", "extract"]],
];
const tools = {
  ping: ["Ping", "⌁", "Latência e perda de pacotes ICMP."],
  route: ["Traceroute", "↗", "Saltos observados até o destino."],
  mtr: ["MTR", "⇄", "Perda e latência por salto em cinco ciclos."],
  series: ["Série ICMP", "▥", "Latência e perda em dez sondas consecutivas."],
  mtu: ["MTU IPv4", "↔", "Teste um tamanho de pacote sem fragmentação."],
  bgp: ["Looking Glass", "⇆", "Consulte a tabela BGP do próprio coletor."],
  dns: ["DNS", "◎", "Consulte registros no resolvedor escolhido."],
  "dns-compare": ["DNS comparativo", "≋", "Compare respostas de até quatro resolvedores na mesma tela."],
  http: ["HTTP / TLS", "◇", "Verifique resposta HTTP, redirecionamento e validação TLS."],
  tcp: ["Porta TCP", "⊡", "Verifique uma porta por vez, via TCP ou UDP."],
  udp: ["Porta UDP", "⊡", "Envie uma sonda e veja se a porta UDP responde."],
  ip: ["Meu IP", "▤", "Confira interfaces, endereços, rotas padrão e DNS da estação."],
  cidr: ["Calculadora IP", "⊞", "Calcule redes, divida blocos ou converta intervalos em CIDR."],
  extract: ["Extrator de IP", "⌗", "Extraia e deduplique IPv4 e IPv6 de um texto."],
};

const toolHelp = {
  ping: "Mede latência e perda com ICMP. Alguns destinos bloqueiam ICMP e continuam acessíveis por outros protocolos.",
  route: "Mostra os saltos que responderam no caminho até o destino. Um salto sem resposta ainda pode estar encaminhando tráfego.",
  mtr: "Combina traceroute com medições por salto. Compare a perda intermediária com a perda no destino antes de concluir que há falha.",
  series: "Envia dez sondas ICMP seguidas. Use a sequência para observar variações de latência e perdas durante uma janela curta.",
  mtu: "Envia ICMP IPv4 com o bit de não fragmentar. Uma resposta confirma que o tamanho indicado passou pelo caminho testado.",
  bgp: "Consulta um prefixo na tabela BGP do coletor FRRouting. Também permite simular o laboratório ou interpretar uma captura do Arelion.",
  dns: "Consulta um registro DNS no resolvedor escolhido. Em Auto, o tipo é definido pelo destino, como PTR para um endereço IP.",
  "dns-compare": "Consulta o mesmo registro em até quatro resolvedores e compara os registros retornados, ignorando a ordem e o TTL.",
  http: "Verifica a resposta do serviço web. Em HTTPS, também mostra a validação TLS feita pela estação.",
  tcp: "Tenta uma conexão TCP no IP e na porta informados. Um handshake confirma a conexão. Tempo excedido indica que a conexão não foi concluída.",
  udp: "Envia um datagrama vazio para um IP e uma porta. Resposta confirma comunicação. Silêncio é inconclusivo. Para validar um serviço como DNS, use o diagnóstico do próprio protocolo.",
  ip: "Mostra endereços, interfaces, rota padrão e DNS da estação. Ative a consulta pública para ver também os IPs vistos da internet.",
  cidr: "Calcula os limites de uma rede, divide um prefixo ou converte um intervalo de endereços em blocos CIDR.",
  extract: "Identifica IPv4 e IPv6 em um texto, elimina repetições e organiza os endereços encontrados.",
};

const publicResolvers = ["8.8.8.8", "1.1.1.1", "9.9.9.9"];
const pingCounts = [3, 10, 25, 50, 100].map(String);

const byId = (id) => document.getElementById(id);
const compactMenu = matchMedia("(max-width: 700px)");
const toolMenu = byId("tool-menu");
toolMenu.open = !compactMenu.matches;
compactMenu.addEventListener("change", () => { toolMenu.open = !compactMenu.matches; });
const sections = ["overview", "diagnostic", "session", "history"];
const localHistory = ["127.0.0.1", "localhost"].includes(location.hostname);
const sessionKey = "noc-tools-evidence-v1";
const entries = [];
const latest = new Map();
const pending = new Set();
const liveStates = new Map();
const liveTools = new Set(["ping", "series", "route", "mtr"]);
let tableSerial = 0;
const messages = new Map();
const drafts = new Map();
let currentTool = "";
let savingHistory = false;
let restartingApp = false;
let historyCursor = null;
let historySearch = "";
let historyRows = [];
let historyLoad = 0;
let historyView = 0;
const historySelection = new Set();
let bgpSource;

function node(tag, text, className) {
  const element = document.createElement(tag);
  if (text != null) element.textContent = text;
  if (className) element.className = className;
  return element;
}

function button(label, className, action) {
  const element = node("button", label, className);
  element.type = "button";
  element.addEventListener("click", action);
  return element;
}

function badge(status) {
  const element = node("span", status, "state");
  element.dataset.state = status;
  return element;
}

function displayStatus(result) {
  return result.error_code === "udp_no_response" ? "Inconclusivo" : result.status;
}

function openSection(section) {
  for (const id of sections) byId(id).hidden = id !== section;
  for (const item of document.querySelectorAll(".nav-tool")) {
    if (section === "diagnostic" && item.dataset.tool === (currentTool === "udp" ? "tcp" : currentTool)) {
      item.setAttribute("aria-current", "true");
    } else {
      item.removeAttribute("aria-current");
    }
  }
  if (section === "session") renderSession();
  if (section === "history") loadHistory();
  const heading = byId(section).querySelector("h1");
  heading.tabIndex = -1;
  heading.focus();
}

function buildCatalog() {
  for (const [name, keys] of groups) {
    const links = node("div", null, "nav-group");
    links.append(node("h2", name));
    const group = node("section", null, "catalog-group");
    const cards = node("div", null, "cards");
    group.append(node("h2", name), cards);
    for (const key of keys) {
      const [toolTitle, icon, description] = tools[key];
      const title = key === "tcp" ? "Portas TCP/UDP" : toolTitle;
      const nav = button(null, "nav-tool", () => {
        if (compactMenu.matches) toolMenu.open = false;
        openTool(key);
      });
      nav.dataset.tool = key;
      const symbol = node("span", icon, "icon");
      symbol.setAttribute("aria-hidden", "true");
      nav.append(symbol, node("span", title));
      links.append(nav);
      const card = button(null, "card", () => openTool(key));
      card.dataset.search = [title, description, name, key === "tcp" ? "porta teste" : ""].join(" ").toLocaleLowerCase("pt-BR");
      card.append(symbol.cloneNode(true), node("strong", title), node("small", description));
      cards.append(card);
    }
    byId("navigation").append(links);
    byId("catalog").append(group);
  }
}

function field(name, label, settings = {}) {
  const wrapper = node("label", label);
  wrapper.dataset.field = name;
  const control = node(settings.tag || "input");
  control.name = name;
  if (settings.choices) {
    for (const choice of settings.choices) {
      const [value, text] = Array.isArray(choice) ? choice : [choice, choice];
      const option = node("option", text);
      option.value = value;
      control.append(option);
    }
  }
  Object.assign(control, settings.attributes);
  const saved = drafts.get(currentTool)?.[name];
  if (saved != null) control.value = saved;
  control.addEventListener("input", () => {
    const draft = drafts.get(currentTool) || {};
    draft[name] = control.value;
    drafts.set(currentTool, draft);
  });
  wrapper.append(control);
  (settings.container || byId("fields")).append(wrapper);
  return control;
}

function resolverValues(value) {
  return value.split(/[\s,;]+/).filter(Boolean);
}

function fieldShortcuts(label, control, choices, multiple = false) {
  const group = node("div", null, "field-shortcuts");
  group.setAttribute("role", "group");
  group.setAttribute("aria-label", label);
  group.append(node("span", label));

  const buttons = choices.map((value) => {
    const shortcut = button(value === "sistema" ? "Sistema" : value, "secondary", () => {
      if (multiple) {
        const selected = resolverValues(control.value);
        control.value = (selected.includes(value) ? selected.filter((item) => item !== value)
          : [...selected, value]).join("\n");
      } else {
        control.value = value;
      }
      control.dispatchEvent(new Event("input", { bubbles: true }));
    });
    group.append(shortcut);
    return shortcut;
  });

  function syncShortcuts() {
    const selected = multiple ? resolverValues(control.value) : [control.value.trim()];
    for (const [index, shortcut] of buttons.entries()) {
      const active = selected.includes(choices[index]);
      shortcut.setAttribute("aria-pressed", String(active));
      shortcut.disabled = multiple && !active && selected.length >= 4;
    }
    if (multiple) control.setCustomValidity(selected.length >= 2 && selected.length <= 4
      ? "" : "Informe de dois a quatro resolvedores.");
  }

  control.addEventListener("input", syncShortcuts);
  syncShortcuts();
  return group;
}

function cidrFields() {
  const mode = drafts.get("cidr")?.mode || "block";
  const choices = node("div", null, "calc-modes");
  choices.setAttribute("role", "group");
  choices.setAttribute("aria-label", "Modo da calculadora");
  for (const [value, label] of [["block", "Calcular rede"], ["range", "Intervalo para CIDR"]]) {
    const item = button(label, "secondary", () => {
      drafts.set("cidr", { ...drafts.get("cidr"), mode: value });
      openTool("cidr");
      byId("fields").querySelector("input:not([type=hidden])").focus();
    });
    item.setAttribute("aria-pressed", value === mode);
    choices.append(item);
  }
  const modeField = node("input");
  modeField.type = "hidden";
  modeField.name = "mode";
  modeField.value = mode;
  const columns = node("div", null, "calc-fields");
  const left = node("div", null, "calc-field");
  const right = node("div", null, "calc-field");
  columns.append(left, right);
  byId("fields").append(choices, modeField, columns);

  const attributes = { maxLength: 64, required: true, spellcheck: false, autocomplete: "off" };
  if (mode === "range") {
    field("first", "Primeiro endereço IP", { container: left, attributes: { ...attributes, placeholder: "192.0.2.10" } });
    field("last", "Último endereço IP", { container: right, attributes: { ...attributes, placeholder: "192.0.2.30" } });
    return;
  }
  const target = field("target", "Endereço IP / CIDR", {
    container: left, attributes: { ...attributes, placeholder: "192.0.2.20/27 ou 2001:db8::1/64" },
  });
  const prefix = field("prefix", "Prefixo adicional (opcional)", {
    container: right, attributes: { type: "number", min: 0, max: 128, placeholder: "Ex.: 28" },
  });
  const help = node("p", "Maior divide o bloco. Menor calcula a super-rede.", "calc-help");
  const common = node("div", null, "calc-shortcuts");
  const increments = node("div", null, "calc-shortcuts");
  left.append(common);
  right.append(increments, help);
  function setValue(input, value) {
    input.value = value;
    input.dispatchEvent(new Event("input", { bubbles: true }));
    input.focus();
  }
  function syncShortcuts() {
    const ipv6 = target.value.includes(":");
    const prefixes = ipv6 ? [32, 48, 56, 64, 80, 96, 112, 127, 128] : [8, 16, 24, 25, 26, 27, 28, 30, 31, 32];
    const [address, current] = target.value.trim().split("/");
    const limit = ipv6 ? 128 : 32;
    prefix.max = limit;
    common.replaceChildren(...prefixes.map((bits) => {
      const shortcut = button("/" + bits, "secondary", () => setValue(target, address + "/" + bits));
      shortcut.disabled = !address;
      shortcut.setAttribute("aria-pressed", Number(current) === bits && current !== "");
      return shortcut;
    }));
    increments.replaceChildren(...[1, 2, 3, 4].map((delta) => {
      const next = Number(current) + delta;
      const shortcut = button("+" + delta, "secondary", () => setValue(prefix, next));
      shortcut.disabled = !address || !/^\d+$/.test(current || "") || next > limit;
      shortcut.setAttribute("aria-label", "Aumentar o prefixo em " + delta);
      return shortcut;
    }));
  }
  target.addEventListener("input", syncShortcuts);
  syncShortcuts();
}

function openTool(tool) {
  currentTool = tool;
  const [title, , description] = tools[tool];
  const portTool = tool === "tcp" || tool === "udp";
  byId("tool-title").textContent = portTool ? "Portas TCP/UDP" : title;
  byId("tool-description").textContent = portTool ? "Consulte um endereço IP e uma porta por teste." : description;
  byId("tool-help").open = false;
  byId("tool-help-copy").textContent = toolHelp[tool];
  byId("fields").replaceChildren();
  byId("fields").classList.toggle("is-calculator", tool === "cidr");
  byId("fields").classList.toggle("port-fields", portTool);
  byId("port-protocols").hidden = !portTool;
  for (const protocol of ["tcp", "udp"]) {
    byId("port-" + protocol).setAttribute("aria-pressed", String(tool === protocol));
  }
  const shortcuts = node("div", null, "shortcut-groups");
  if (tool === "cidr") {
    cidrFields();
  } else if (tool === "bgp") {
    const mode = field("mode", "Modo", { tag: "select", choices: [
      ["live", "Consulta direta"], ["lab", "Laboratório"], ["capture", "Importar saída do Arelion"],
    ] });
    mode.addEventListener("change", () => {
      drafts.set("bgp", { ...drafts.get("bgp"), mode: mode.value });
      openTool("bgp");
      byId("fields").querySelector('select[name="mode"]').focus();
    });
    if (mode.value === "capture") {
      field("capture", "Saída do Looking Glass Arelion", {
        tag: "textarea", attributes: { rows: 8, maxLength: 20000, required: true, spellcheck: false,
          placeholder: "Cole o resultado com Router, BGP routing table entry, Paths e os blocos Path #." },
      });
    } else {
      field("target", "Prefixo IPv4 ou IPv6", {
        attributes: { placeholder: "192.0.2.0/24 ou 2001:db8:120::/48", maxLength: 64,
          required: true, spellcheck: false, autocomplete: "off" },
      });
      if (mode.value === "lab") {
        field("source", "Roteador de origem", { tag: "select", choices: [
          ["rbr-lab", "PE laboratório · Rio Branco"], ["spo-lab", "PE laboratório · São Paulo"],
        ] });
        byId("fields").append(node("p", "Dados simulados. Prefixos disponíveis: 192.0.2.0/24 e 2001:db8:120::/48.", "bgp-preview-note"));
      } else {
        const note = node("p", null, "bgp-preview-note");
        note.id = "bgp-source-status";
        note.setAttribute("role", "status");
        byId("fields").append(note);
        if (bgpSource === undefined) loadBgpSource();
      }
    }
  } else if (tool === "extract") {
    field("source", "Texto para extrair endereços", {
      tag: "textarea", attributes: { rows: 6, maxLength: 12000, required: true, spellcheck: false },
    });
  } else if (tool !== "ip") {
    const target = field("target", "Destino", {
      attributes: { placeholder: portTool ? "IPv4 ou IPv6" : "IPv4, IPv6 ou hostname",
        maxLength: portTool ? 45 : 254, required: true, spellcheck: false, autocomplete: "off" },
    });
    if (["ping", "series", "route", "mtr", "mtu"].includes(tool)) {
      shortcuts.append(fieldShortcuts("Destinos de teste", target, publicResolvers));
    } else if (tool === "dns" || tool === "dns-compare") {
      shortcuts.append(fieldShortcuts("Domínios de teste", target, ["example.com", "google.com"]));
    }
  }
  if (tool === "ip") {
    field("mode", "Consulta", { tag: "select", choices: [["local", "Endereços locais"], ["public", "Local e público (ipify)"]] });
  }
  if (portTool) {
    field("port", "Porta " + tool.toUpperCase(),
      { attributes: { type: "number", min: 1, max: 65535, required: true } });
  }
  if (tool === "ping") {
    const count = field("count", "Pacotes (1–100)", {
      attributes: { type: "number", min: 1, max: 100, step: 1, value: 3, required: true },
    });
    shortcuts.append(fieldShortcuts("Contagens rápidas", count, pingCounts));
  }
  if (tool === "ping" || tool === "mtr") {
    const mode = field("measure", "Modo de coleta", { tag: "select", choices: [
      ["fixed", tool === "ping" ? "Quantidade de pacotes" : "5 ciclos"],
      ["continuous", tool === "ping" ? "Contínuo (até 300 pacotes)" : "Contínuo (até 60 ciclos)"],
    ] });
    const countField = byId("fields").querySelector('[data-field="count"]');
    if (countField) {
      const syncCount = () => {
        const continuous = mode.value === "continuous";
        countField.hidden = continuous;
        countField.querySelector("input").disabled = continuous;
        shortcuts.querySelector('[aria-label="Contagens rápidas"]').hidden = continuous;
      };
      mode.addEventListener("input", syncCount);
      syncCount();
    }
  }
  if (tool === "mtu") {
    field("size", "Tamanho IPv4 (bytes)", { attributes: { type: "number", value: 1500, min: 1280, max: 9000, required: true } });
  }
  if (tool === "dns" || tool === "dns-compare") {
    field("record", "Registro", { tag: "select", choices: ["Auto", "A", "AAAA", "PTR", "CNAME", "MX", "NS", "SOA", "TXT"] });
    if (tool === "dns") {
      const resolver = field("resolver", "Resolvedor (opcional)", {
        attributes: { placeholder: "DNS do sistema", maxLength: 45 },
      });
      shortcuts.append(fieldShortcuts("Resolvedores rápidos", resolver, publicResolvers));
    } else {
      const resolvers = field("resolvers", "Resolvedores · de 2 a 4, um por linha", {
        tag: "textarea", attributes: { rows: 4, maxLength: 220, required: true, spellcheck: false, value: "sistema\n" },
      });
      shortcuts.append(fieldShortcuts("Resolvedores rápidos", resolvers, ["sistema", ...publicResolvers], true));
      byId("fields").append(node("p", "Use sistema para o DNS local. Para consultas externas, informe somente domínios públicos.", "field-note"));
    }
  }
  if (tool === "http") field("scheme", "Protocolo", { tag: "select", choices: ["https", "http"] });
  if (shortcuts.childElementCount) byId("fields").append(shortcuts);
  byId("diagnostic").querySelector('[type="submit"]').textContent = tool === "cidr" ? "Calcular" : tool === "extract" ? "Extrair IPs" : tool === "bgp" ? (drafts.get("bgp")?.mode === "capture" ? "Importar captura" : "Consultar BGP") : "Executar teste";
  openSection("diagnostic");
  updateTool();
}

for (const protocol of ["tcp", "udp"]) {
  byId("port-" + protocol).addEventListener("click", (event) => {
    if (currentTool === protocol) return;
    const previous = drafts.get(currentTool);
    if (previous?.target) drafts.set(protocol, { ...drafts.get(protocol), target: previous.target });
    openTool(protocol);
    event.currentTarget.focus();
  });
}

function updateTool() {
  const result = latest.get(currentTool);
  const display = byId("result");
  const waiting = pending.has(currentTool);
  const submit = byId("diagnostic").querySelector('[type="submit"]');
  const sourceNote = currentTool === "bgp" && byId("bgp-source-status");
  submit.disabled = waiting || Boolean(sourceNote && !bgpSource);
  if (sourceNote) {
    sourceNote.textContent = bgpSource === undefined ? "Buscando fonte BGP…"
      : bgpSource ? "Fonte BGP: " + bgpSource
        : "Fonte BGP indisponível. Configure o coletor FRRouting no servidor.";
  }
  byId("activity").textContent = waiting ? "Executando no PC servidor…" : "";
  const message = messages.get(currentTool);
  byId("live-result").hidden = !waiting || !liveStates.has(currentTool);
  if (!byId("live-result").hidden) renderLive(liveStates.get(currentTool));
  display.hidden = (!result && !message) || waiting;
  if (waiting) return;
  if (message) {
    display.replaceChildren(node("p", message));
  } else if (result) {
    renderResult(display, result);
  }
}

async function loadBgpSource() {
  try {
    const response = await fetch("/api/bgp-source");
    bgpSource = response.ok ? (await response.json()).source : null;
  } catch {
    bgpSource = null;
  }
  if (currentTool === "bgp") updateTool();
}

async function requestDiagnostic(payload) {
  const response = await fetch("/api/diagnostics", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  const data = await response.json();
  const legacyError = response.status === 400 && data.error === "Selecione um diagnóstico disponível.";
  const legacyResult = response.ok && !data.id;
  if (legacyError || legacyResult) {
    throw new Error("O servidor ainda está rodando uma versão anterior do NOC Tools. Exporte as evidências da sessão, reinicie o servidor no terminal e tente de novo.");
  }
  if (!response.ok) throw new Error(data.error);
  return data;
}

async function requestLive(payload) {
  const tool = payload.diagnostic;
  const state = { target: payload.target, metrics: {} };
  liveStates.set(tool, state);
  const refresh = () => {
    if (currentTool === tool && !byId("diagnostic").hidden) renderLive(state);
  };
  refresh();
  const response = await fetch("/api/live", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  if (!response.ok) throw new Error((await response.json()).error || "Não foi possível iniciar a medição ao vivo.");
  if (!response.body?.getReader) throw new Error("A leitura em tempo real não está disponível nesta interface.");

  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  try {
    while (true) {
      const { done, value } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      const lines = buffer.split("\n");
      buffer = lines.pop();
      for (const line of lines) {
        const event = JSON.parse(line);
        if (event.type === "result") return event.result;
        Object.assign(state, event);
        refresh();
      }
    }
  } finally {
    await reader.cancel().catch(() => {});
  }
  throw new Error("A transmissão terminou antes do relatório final.");
}

byId("live-stop").addEventListener("click", async () => {
  const tool = currentTool;
  const state = liveStates.get(tool);
  if (!state?.job || state.stopping) return;
  state.stopping = true;
  state.stopError = "";
  renderLive(state);
  try {
    const response = await fetch("/api/live/stop", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ job: state.job }),
    });
    if (!response.ok && response.status !== 404) throw new Error();
  } catch {
    state.stopping = false;
    state.stopError = "Não foi possível interromper a coleta. Tente novamente.";
    if (currentTool === tool && liveStates.get(tool) === state) renderLive(state);
  }
});

byId("diagnostic").querySelector("form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const tool = currentTool;
  if (pending.has(tool) || restartingApp) return;
  const payload = Object.fromEntries(new FormData(event.currentTarget));
  payload.diagnostic = tool;
  if (liveTools.has(tool)) {
    payload.continuous = payload.measure === "continuous";
    delete payload.measure;
  }
  for (const key of ["target", "resolver", "first", "last"]) {
    if (key in payload) payload[key] = payload[key].trim();
  }
  for (const key of ["count", "size", "port"]) {
    if (key in payload) payload[key] = Number(payload[key]);
  }
  if (payload.prefix) payload.prefix = Number(payload.prefix);
  if (typeof payload.resolvers === "string") {
    payload.resolvers = resolverValues(payload.resolvers);
  }
  messages.delete(tool);
  pending.add(tool);
  updateTool();
  try {
    const result = await (liveTools.has(tool) ? requestLive(payload) : requestDiagnostic(payload));
    latest.set(tool, result);
    entries.unshift({ result, selected: false });
    rememberSession();
    updateCounters();
    if (!byId("session").hidden) renderSession();
  } catch (error) {
    messages.set(tool, error.message || "Falha ao obter o resultado.");
  } finally {
    liveStates.delete(tool);
    pending.delete(tool);
    if (currentTool === tool && !byId("diagnostic").hidden) {
      updateTool();
    }
  }
});

const names = {
  packets_sent: "Pacotes enviados", packets_transmitted: "Pacotes enviados",
  packets_received: "Pacotes recebidos", packet_loss_percent: "Perda (%)",
  packets_lost: "Pacotes perdidos",
  latency_ms: "Latência em ms", record_type: "Registro", dns_status: "Status DNS",
  resolver: "Resolvedor", answer_count: "Respostas DNS", response_time_ms: "Tempo DNS (ms)",
};

function fieldsList(metrics) {
  return Object.entries(metrics || {}).filter(([, value]) => value != null).map(([key, value]) => [
    names[key] || key,
    typeof value === "object"
      ? Object.entries(value).filter(([, number]) => number != null).map(([part, number]) => part + " " + number).join(" · ")
      : value,
  ]);
}

function metricCards(items) {
  const list = node("dl", null, "metrics result-metrics");
  for (const [label, value] of items) {
    const group = node("div");
    group.append(node("dt", label), node("dd", value));
    list.append(group);
  }
  return list;
}

function summaryMetrics(metrics) {
  const { latency_ms: latency, ...other } = metrics;
  const items = fieldsList(other);
  if (latency) {
    const parts = [["avg", "Latência média"], ["min", "Latência mínima"],
                   ["max", "Latência máxima"], ["mdev", "Desvio (mdev)"]];
    for (const [key, label] of parts) {
      if (latency[key] != null) items.push([label, latency[key] + " ms"]);
    }
  }
  return items;
}

function samplesPanel(samples, unconfirmed = new Set()) {
  const section = node("section", null, "structured-result");
  section.append(node("h3", "Latência por sonda"));
  const list = node("dl", null, "probe-list");
  samples.forEach((value, index) => {
    const probe = node("div");
    const pendingSample = unconfirmed.has(index + 1);
    probe.append(node("dt", "Sonda " + (index + 1)), node("dd",
      pendingSample ? "Sem confirmação" : value == null ? "Sem resposta" : value + " ms"));
    if (value == null && !pendingSample) probe.dataset.state = "FAIL";
    list.append(probe);
  });
  section.append(list);
  return section;
}

function latencyChart(recent, section = node("section", null, "latency-chart")) {
  const namespace = "http://www.w3.org/2000/svg";
  if (!section.firstChild) {
    const graph = node("div", null, "latency-graph");
    const axis = node("div", null, "latency-axis");
    axis.setAttribute("aria-hidden", "true");
    axis.append(node("span"), node("span"), node("span"));
    const plot = document.createElementNS(namespace, "svg");
    plot.setAttribute("viewBox", "0 0 480 120");
    plot.setAttribute("preserveAspectRatio", "none");
    plot.setAttribute("role", "img");
    for (let index = 0; index < 48; index++) {
      const bar = document.createElementNS(namespace, "rect");
      bar.setAttribute("rx", "2");
      bar.append(document.createElementNS(namespace, "title"));
      plot.append(bar);
    }
    graph.append(axis, plot);
    section.append(node("h3", "Latência por sonda"), graph, node("p", null, "result-meta"));
  }
  const times = recent.map(({ ms }) => ms).filter(Number.isFinite).sort((a, b) => a - b);
  const reference = times.length ? times[Math.floor((times.length - 1) * .8)] : 0;
  const scale = Math.max(1, reference * 1.15);
  const unit = 10 ** Math.floor(Math.log10(scale));
  const ceiling = Math.ceil(scale / unit) * unit;
  const peak = times.at(-1);
  const slots = recent.length <= 12 ? 12 : recent.length <= 24 ? 24 : 48;
  const spacing = 480 / slots;
  const axis = section.querySelector(".latency-axis");
  axis.children[0].textContent = ceiling + " ms";
  axis.children[1].textContent = ceiling / 2 + " ms";
  axis.children[2].textContent = "0";
  const plot = section.querySelector("svg");
  const first = recent[0].sequence;
  const last = recent.at(-1).sequence;
  plot.setAttribute("aria-label", "Sondas " + first + " a " + last +
    (peak == null ? "" : ", maior latência " + peak + " ms"));
  for (const [index, bar] of [...plot.children].entries()) {
    const sample = recent[index];
    bar.setAttribute("display", sample ? "inline" : "none");
    if (!sample) continue;
    const { sequence, ms, lost } = sample;
    const height = ms == null ? 5 : Math.max(4, Math.min(110, ms / ceiling * 110));
    bar.setAttribute("x", String(index * spacing + spacing * .14));
    bar.setAttribute("y", String(119 - height));
    bar.setAttribute("width", String(spacing * .72));
    bar.setAttribute("height", String(height));
    bar.setAttribute("class", ms == null ? lost ? "lost" : "unmeasured" : ms > ceiling ? "peak" : "reply");
    bar.firstChild.textContent = "Sonda " + sequence + " · " +
      (ms == null ? lost ? "Sem resposta" : "Aguardando" : ms + " ms");
  }
  section.lastChild.textContent = "Sondas " + first + "–" + last +
    (peak > ceiling ? " · Pico " + peak + " ms (barra contornada)" : "") +
    (recent.some(({ lost }) => lost) ? " · Amarelo na base: sem resposta" : "");
  return section;
}

const routeColumns = [["number", "Salto"], ["address", "IP / Hostname"], ["latency_ms", "Latência (ms)"]];
const mtrColumns = [
  ["number", "Salto"], ["address", "IP / Hostname"], ["loss_percent", "Perda (%)"],
  ["sent", "Enviados"], ["received", "Recebidos"], ["last_ms", "Última (ms)"],
  ["avg_ms", "Média (ms)"], ["best_ms", "Mín. (ms)"], ["worst_ms", "Máx. (ms)"],
  ["stdev_ms", "Desvio (ms)"], ["jitter_ms", "Jitter (ms)"],
];

function hopValue(hop, key) {
  return hop[key] ?? (key === "address" ? "Sem resposta" : "—");
}

const mtrOverviewColumns = [
  ["number", "#"], ["address", "IP / Hostname"], ["loss_percent", "Perda (%)"],
  ["responses", "Receb./Env."], ["last_ms", "Última (ms)"], ["avg_ms", "Média (ms)"],
];
const mtrLiveColumns = [
  ...mtrOverviewColumns.slice(0, 2), ["responses", "Receb./Env."],
  ["unanswered", "Sem retorno"], ...mtrOverviewColumns.slice(-2),
];

function mtrValue(hop, key) {
  if (key === "responses") return (hop.received ?? "—") + "/" + (hop.sent ?? "—");
  return hopValue(hop, key);
}

function renderLive(state) {
  byId("live-result").hidden = false;
  const title = byId("live-target");
  const target = [state.target, state.origin].filter(Boolean).join(" · ");
  if (title.textContent !== target) title.textContent = target;
  const label = state.stopping ? "Parando…" : state.job ? "Ao vivo" : "Iniciando";
  if (byId("live-state").textContent !== label) byId("live-state").textContent = label;
  byId("live-stop").disabled = !state.job || !!state.stopping;
  const note = byId("live-note");
  const message = state.stopError || state.note || (currentTool === "mtr"
    ? "Sondas sem retorno podem estar em trânsito."
    : currentTool === "route" ? "Saltos sem resposta ainda podem encaminhar tráfego."
      : "Respostas atrasadas podem alterar a perda parcial.");
  if (note.textContent !== message) note.textContent = message;
  note.hidden = !message;

  const tracker = byId("live-progress");
  tracker.hidden = !state.limit;
  tracker.max = state.limit || 1;
  tracker.value = state.sent || 0;
  const progressText = byId("live-progress-text");
  progressText.hidden = !state.limit;
  progressText.textContent = state.limit ? (state.sent || 0) + " de " + state.limit + " pacotes observados" : "";
  const metrics = byId("live-metrics");
  const signature = JSON.stringify(state.metrics);
  if (metrics.dataset.signature !== signature) {
    metrics.dataset.signature = signature;
    const summary = summaryMetrics(state.metrics);
    metrics.replaceChildren(summary.length ? metricCards(summary)
      : node("p", "Aguardando as primeiras observações…", "result-meta"));
  }
  const chart = byId("live-chart");
  const samples = JSON.stringify(state.recent || []);
  if (chart.dataset.signature !== samples) {
    chart.dataset.signature = samples;
    if (state.recent?.length) {
      const plot = chart.firstChild || latencyChart(state.recent);
      if (chart.firstChild) latencyChart(state.recent, plot);
      else chart.append(plot);
    } else chart.replaceChildren();
  }
  const table = byId("live-hops");
  const hops = JSON.stringify([currentTool, state.hops || []]);
  if (table.dataset.signature !== hops) {
    table.dataset.signature = hops;
    const mtr = currentTool === "mtr";
    const columns = mtr ? mtrLiveColumns : routeColumns;
    const value = mtr ? mtrValue : hopValue;
    const body = table.querySelector("tbody");
    if (!state.hops?.length) {
      table.replaceChildren();
    } else if (!body || table.dataset.tool !== currentTool) {
      table.replaceChildren(detailsTable("Saltos observados", state.hops, columns, value, false, true));
      table.dataset.tool = currentTool;
    } else {
      const existing = new Map([...body.rows].map((line) => [line.dataset.hop, line]));
      for (const [index, hop] of state.hops.entries()) {
        const number = String(hop.number);
        const line = existing.get(number) || node("tr");
        line.dataset.hop = number;
        if (body.children[index] !== line) body.insertBefore(line, body.children[index] || null);
        updateTableRow(line, hop, columns, value, true);
      }
      while (body.children.length > state.hops.length) body.lastChild.remove();
    }
  }
}

function detailsTable(title, rows, columns, value, wide = false, route = false) {
  const section = node("section", null, "structured-result");
  const heading = node("h3", title);
  heading.id = "detail-table-" + (++tableSerial);
  const scroll = node("div", null, "result-table-wrap");
  if (wide || route) {
    scroll.tabIndex = 0;
    scroll.setAttribute("role", "region");
    scroll.setAttribute("aria-labelledby", heading.id);
  }
  const table = node("table", null, "result-table" + (wide ? " wide" : "") + (route ? " hop-table" : ""));
  table.setAttribute("aria-labelledby", heading.id);
  const head = node("tr");
  for (const [, title] of columns) {
    const cell = node("th", title);
    cell.scope = "col";
    head.append(cell);
  }
  table.createTHead().append(head);
  const body = table.createTBody();
  for (const row of rows) {
    const line = node("tr");
    if (route) line.dataset.hop = String(row.number);
    updateTableRow(line, row, columns, value, route);
    body.append(line);
  }
  scroll.append(table);
  section.append(heading, scroll);
  return section;
}

function updateTableRow(line, row, columns, value, route) {
  for (const [index, [key]] of columns.entries()) {
    const cell = line.cells[index] || line.insertCell();
    const text = String(value(row, key) ?? "");
    if (cell.textContent !== text) cell.textContent = text;
    if (route && key === "address") {
      cell.classList.add("hop-address");
      cell.title = row.address || "";
    }
    const problem = (key === "address" && !row.address && row.number) ||
      (key === "unanswered" && row.unanswered > 0) ||
      (route && key === "loss_percent" && row.loss_percent > 0);
    if (problem) cell.dataset.state = "FAIL";
    else if (cell.dataset.state) delete cell.dataset.state;
  }
}

function ipAddressGroup(title, addresses, className = "") {
  const section = node("section", null, "ip-group " + className);
  section.append(node("h3", title));
  const list = node("dl");
  for (const [family, value] of Object.entries(addresses)) {
    const item = node("div");
    item.append(node("dt", family), node("dd", value));
    list.append(item);
  }
  section.append(list);
  return section;
}

function ipDetails(details) {
  const content = node("div", null, "ip-details");
  const hasPublic = Object.keys(details.public || {}).length > 0;
  const hasOutbound = Object.keys(details.outbound).length > 0;
  if (hasPublic || hasOutbound) {
    const cards = node("div", null, "ip-grid");
    if (hasPublic) cards.append(ipAddressGroup("IP público", details.public, "ip-public"));
    if (hasOutbound) cards.append(ipAddressGroup("Origem de saída", details.outbound));
    content.append(cards);
  }
  if (details.local.length) {
    const local = node("section", null, "ip-group");
    local.append(node("h3", "Endereços por interface"));
    const list = node("dl", null, "ip-interfaces");
    for (const entry of details.local) {
      const item = node("div");
      item.append(node("dt", entry.interface + " · " + entry.family), node("dd", entry.address));
      list.append(item);
    }
    local.append(list);
    content.append(local);
  }
  return content;
}

function cidrDetails(result) {
  const { metrics, cidr_details: data } = result;
  const content = node("div", null, "calc-results");
  const cards = node("dl", null, "metrics calc-summary");
  const keys = data.mode === "range"
    ? ["Primeiro endereço", "Último endereço", "Total de endereços", "Blocos CIDR"]
    : ["Rede", "Broadcast", "Primeiro host", "Último host", "Hosts utilizáveis", "Máscara", "Total de endereços"];
  const visibleKeys = keys.filter((key) => key in metrics);
  for (const key of visibleKeys) {
    const item = node("div");
    item.append(node("dt", key), node("dd", key === "Rede" ? data.network : metrics[key]));
    cards.append(item);
  }
  content.append(cards);
  if (data.mode === "block") {
    const detail = node("section", null, "calc-detail");
    detail.append(node("h3", "Detalhes · " + data.family));
    if (data.family === "IPv4") {
      const legend = node("p", null, "calc-help");
      legend.append(node("span", "Bits de rede", "calc-network-bits"), " · Bits de host");
      detail.append(legend);
    }
    const list = node("dl", null, "calc-rows");
    const rows = [["IP informado", data.input], ...Object.entries(metrics)];
    for (const [key, value] of rows) {
      const label = key === "Prefixo" ? "/" + value : key === "Rede" ? data.network : value;
      const reading = node("dd", label);
      if (data.family === "IPv4" && typeof value === "string" && /^\d+\.\d+\.\d+\.\d+$/.test(value)) {
        const bits = value.split(".").map((part) => Number(part).toString(2).padStart(8, "0")).join("");
        const binary = node("code", null, "calc-binary");
        binary.append(node("span", bits.slice(0, metrics.Prefixo)), node("span", bits.slice(metrics.Prefixo)));
        reading.append(binary);
      }
      const line = node("div");
      line.append(node("dt", key), reading);
      list.append(line);
    }
    detail.append(list);
    content.append(detail);
  }
  if (data.blocks?.length) {
    const detail = node("section", null, "calc-detail");
    detail.append(node("h3", data.kind + " · " + data.count));
    if (BigInt(data.count) > BigInt(data.blocks.length)) {
      detail.append(node("p", "Primeiros " + data.blocks.length + " blocos.", "calc-help"));
    }
    const list = node("ol", null, "calc-blocks");
    for (const block of data.blocks) list.append(node("li", block));
    detail.append(list);
    content.append(detail);
  }
  return content;
}

function dnsExplanation(data) {
  if (data.status === "NOERROR") {
    if (data.answer_count === 0) return "O resolvedor respondeu sem erro de protocolo, mas a seção de respostas veio vazia. O registro solicitado pode não estar publicado.";
    const hasRequested = data.answers.some((answer) => answer.type === data.record_type);
    if (data.record_type && data.answers.length && !hasRequested) {
      return "O resolvedor respondeu sem erro de protocolo. Há registros na resposta, mas nenhum deles é do tipo " + data.record_type + " solicitado.";
    }
    if (hasRequested) return "O resolvedor respondeu sem erro de protocolo e retornou o tipo " + data.record_type + " solicitado.";
    return "O resolvedor respondeu sem erro de protocolo. Confira os registros retornados para identificar o tipo consultado.";
  }
  return {
    NXDOMAIN: "O resolvedor informou que o nome consultado não existe.",
    SERVFAIL: "O resolvedor encontrou uma falha ao processar a consulta.",
    REFUSED: "O resolvedor recusou a consulta. Isso pode decorrer da política de acesso do servidor.",
  }[data.status];
}

function dnsDetails(data) {
  const content = node("div", null, "dns-results");
  const metrics = node("dl", null, "metrics dns-metrics");
  const values = [
    ["Código DNS", data.status],
    ["Tipo consultado", data.record_type],
    ["Registros retornados", data.answer_count],
    ["Tempo da consulta", data.response_time_ms == null ? null : data.response_time_ms + " ms"],
  ];
  for (const [label, value] of values) {
    if (value == null) continue;
    const card = node("div");
    card.append(node("dt", label), node("dd", value));
    metrics.append(card);
  }
  if (metrics.childElementCount) content.append(metrics);
  if (data.answers.length) {
    const records = node("section", null, "dns-answers");
    records.append(node("h3", "Registros retornados"));
    for (const answer of data.answers) {
      const record = node("dl", null, "dns-answer");
      for (const [label, value] of [["Valor", answer.data], ["Nome", answer.name],
                                     ["Tipo", answer.type], ["TTL", answer.ttl + " s"]]) {
        const cell = node("div");
        cell.append(node("dt", label), node("dd", value));
        record.append(cell);
      }
      records.append(record);
    }
    content.append(records);
  }
  if (data.resolver) {
    const resolver = node("dl", null, "dns-resolver");
    resolver.append(node("dt", "Resolvedor utilizado"), node("dd", data.resolver.address),
      node("dt", "Porta"), node("dd", data.resolver.port));
    content.append(resolver);
  }
  const explanation = dnsExplanation(data);
  if (explanation) {
    const note = node("details", null, "dns-note");
    note.append(node("summary", "O que significa " + data.status + "?"), node("p", explanation));
    content.append(note);
  }
  return content;
}

const bgpColumns = [
  ["best", "Seleção"], ["next_hop", "Next hop"], ["as_path", "AS Path"],
  ["local_preference", "Local Preference"], ["communities", "Communities"],
];
const detailedBgpColumns = [
  ["number", "#"], ...bgpColumns.slice(0, 2), ["peer", "Recebido de"],
  ...bgpColumns.slice(2), ["rpki", "RPKI informado"], ["flags", "Marcas"],
];
function bgpValue(path, field) {
  if (field === "best") {
    if (path.best) return "Melhor caminho";
    return path.received_only ? "Received-only" : path.number ? "Outro caminho" : "Alternativo";
  }
  const value = path[field];
  if (Array.isArray(value)) return value.join(" ") || "—";
  return value ?? "—";
}

function stationPanel(details) {
  const panel = node("section", null, "structured-result");
  panel.append(node("h3", "Ficha da estação"));
  const gateways = details.gateways.map((gateway) =>
    [gateway.family, gateway.address || "Rota direta", gateway.interface, gateway.metric == null ? null : "métrica " + gateway.metric]
      .filter(Boolean).join(" · "));
  panel.append(metricCards([
    ["Hostname", details.hostname],
    ["Rotas padrão", gateways.join(" | ") || "Nenhuma disponível"],
    ["DNS em /etc/resolv.conf", details.dns.join(" · ") || "Nenhum informado"],
  ]));
  return panel;
}

function dnsComparison(rows) {
  const section = node("section", null, "structured-result");
  section.append(node("h3", "Respostas por resolvedor"));
  const list = node("div", null, "resolver-grid");
  for (const row of rows) {
    const panel = node("section", null, "resolver-card");
    const heading = node("div", null, "result-heading");
    heading.append(node("h4", row.resolver === "sistema" ? "DNS do sistema" : row.resolver), badge(row.status));
    const endpoint = row.endpoint ? [row.endpoint.address, row.endpoint.port && "porta " + row.endpoint.port].filter(Boolean).join(" · ") : "";
    panel.append(heading);
    if (endpoint) panel.append(node("p", endpoint, "result-meta"));
    panel.append(node("p", [row.dns_code || "Sem resposta DNS", row.time_ms == null ? null : row.time_ms + " ms"].filter(Boolean).join(" · "), "resolver-code"));
    if (row.answers.length) {
      const answers = node("ul", null, "resolver-answers");
      for (const answer of row.answers) {
        const item = node("li");
        item.append(node("strong", answer.type + " · " + answer.data), node("small", answer.name + " · TTL " + answer.ttl + " s"));
        answers.append(item);
      }
      panel.append(answers);
    } else {
      panel.append(node("p", row.interpretation, "result-meta"));
    }
    list.append(panel);
  }
  section.append(list);
  return section;
}

function renderResult(display, result, context) {
  const heading = node("div", null, "result-heading");
  const portResult = result.diagnostic === "tcp" || result.diagnostic === "udp";
  heading.append(node("h2", result.partial ? "Resultado parcial"
    : portResult ? "Resultado " + result.diagnostic.toUpperCase() : "Resultado"),
    badge(displayStatus(result)));
  const meta = [
    result.target.value, originLabel(result),
    timestamp(result.started_at), result.duration_ms == null ? null : result.duration_ms + " ms",
  ].filter(Boolean);
  display.replaceChildren(heading, node("p", meta.join(" · "), "result-meta"));
  if (!result.dns_details || !dnsExplanation(result.dns_details)) {
    display.append(node("p", result.interpretation || "Consulte a evidência disponível."));
  }
  if (result.station_details) display.append(stationPanel(result.station_details));
  if (result.ip_details) display.append(ipDetails(result.ip_details));
  if (result.dns_comparison) display.append(dnsComparison(result.dns_comparison));
  if (result.cidr_details) display.append(cidrDetails(result));
  if (result.dns_details) display.append(dnsDetails(result.dns_details));
  const items = result.cidr_details || result.dns_details ? [] : summaryMetrics(result.metrics || {});
  if (items.length) display.append(metricCards(items));
  if (result.bgp_details) {
    display.append(node("p", "Tabela BGP · " + result.bgp_details.table, "result-meta"));
    if (result.bgp_details.paths.length) {
      const detailed = result.origin.kind !== "simulation";
      const paths = [...result.bgp_details.paths].sort((a, b) => Number(b.best) - Number(a.best));
      display.append(detailsTable("Caminhos BGP", paths,
        detailed ? detailedBgpColumns : bgpColumns, bgpValue, true));
    }
  }
  if (result.samples?.length) {
    const offset = Math.max(0, result.samples.length - 48);
    const unconfirmed = new Set(result.pending_samples || []);
    const recent = result.samples.slice(offset).map((sample, index) => ({
      sequence: offset + index + 1, ms: sample == null ? null : Number(String(sample).replace(/^</, "")),
      lost: sample == null && !unconfirmed.has(offset + index + 1),
    }));
    display.append(latencyChart(recent));
    const probes = node("details", null, "raw-evidence");
    probes.append(node("summary", "Lista de sondas"), samplesPanel(result.samples, unconfirmed));
    display.append(probes);
  }
  if (result.hops?.length) {
    const mtr = result.diagnostic === "mtr";
    display.append(detailsTable("Saltos da rota", result.hops,
      mtr ? mtrOverviewColumns : routeColumns, mtr ? mtrValue : hopValue, false, true));
    if (mtr) {
      const details = node("details", null, "raw-evidence");
      details.append(node("summary", "Métricas detalhadas por salto"),
        detailsTable("Mínima, máxima, desvio e jitter", result.hops,
          [mtrColumns[0], mtrColumns[1], ...mtrColumns.slice(7)], hopValue, false, true));
      display.append(details);
    }
  }
  if (result.addresses?.length) {
    display.append(detailsTable("Endereços encontrados", result.addresses,
      [["address", "Endereço"], ["family", "Versão"]], (row, key) => row[key]));
  }
  for (const text of result.limitations || []) {
    if (text !== "Processado no PC que hospeda o NOC Tools.") {
      display.append(node("p", text, "limitation"));
    }
  }
  if (result.evidence) {
    const details = node("details", null, "raw-evidence");
    details.append(node("summary", ["dns", "dns-compare"].includes(result.diagnostic) ? "Saída bruta do dig" : "Evidência bruta"),
      node("pre", result.evidence));
    display.append(details);
  }
  const actions = node("div", null, "actions");
  actions.append(button("Copiar resultado", "secondary", (event) => {
    const text = context ? reportText({ ...context, results: [result] }) : resultText(result);
    copyText(text, event.currentTarget);
  }), button("Ver evidências da sessão", "secondary", () => openSection("session")));
  display.append(actions);
}

function timestamp(value) {
  return value.replace("T", " ");
}

function originLabel(result) {
  if (result.origin.kind === "simulation") {
    return result.origin.source ? result.origin.source + " · Simulação" : "Simulação";
  }
  if (result.origin.kind === "capture") return result.origin.source + " · Captura importada";
  if (result.origin.kind === "bgp-source" || result.origin.kind === "cli-history") return result.origin.source;
  return result.origin.hostname || "PC servidor";
}

function showNetworkIdentity(networks) {
  const values = byId("network-values");
  values.replaceChildren();
  const families = ["IPv4", "IPv6"];
  const addresses = families.filter((family) => networks[family]?.address);
  for (const family of families) {
    values.append(node("dt", family), node("dd", networks[family]?.address || "Indisponível"));
  }
  const asnSignature = (entry) => [...(entry.asns || [])].sort().join(" · ");
  const groups = new Map();
  for (const family of addresses) {
    const network = networks[family];
    const asns = asnSignature(network);
    const group = groups.get(asns);
    if (group) {
      group.families.push(family);
      group.holder ||= network.holder;
    } else {
      groups.set(asns, { families: [family], holder: network.holder });
    }
  }
  for (const [asns, group] of groups) {
    const label = groups.size > 1 ? "ASN " + group.families[0] : "ASN";
    const text = asns ? [asns, group.holder].filter(Boolean).join(" · ") : "Indisponível";
    values.append(node("dt", label), node("dd", text, "network-asn"));
  }
  values.hidden = !addresses.length;
  return addresses.length > 0;
}

async function loadNetworkIdentity() {
  const lookup = byId("network-lookup");
  const status = byId("network-status");
  lookup.hidden = true;
  status.textContent = "Consultando IPv4, IPv6 e ASN…";
  try {
    const result = await requestDiagnostic({ diagnostic: "ip", mode: "identity" });
    const found = showNetworkIdentity(result.network_identity || {});
    status.textContent = found ? "" : "IPs públicos indisponíveis.";
    lookup.hidden = found;
  } catch {
    status.textContent = "Falha ao consultar a saída pública.";
    lookup.hidden = false;
  }
}

byId("network-lookup").addEventListener("click", loadNetworkIdentity);

function updateCounters() {
  const counts = { PASS: 0, FAIL: 0, ERROR: 0 };
  for (const { result } of entries) counts[result.status]++;
  for (const [status, value] of Object.entries(counts)) byId(status.toLowerCase() + "-total").textContent = value;
  byId("total").textContent = entries.length;
  const count = byId("header-count");
  count.textContent = entries.length;
  count.hidden = !entries.length;
  byId("session-stats").hidden = !entries.length;
}

function restoreSession() {
  try {
    const session = JSON.parse(sessionStorage.getItem(sessionKey));
    if (!session || !Array.isArray(session.entries)) return;
    for (const entry of session.entries) {
      const result = entry?.result;
      if (result && Object.hasOwn(tools, result.diagnostic) && typeof result.id === "string" &&
          ["PASS", "FAIL", "ERROR"].includes(result.status) && typeof result.started_at === "string" &&
          typeof result.target?.value === "string") {
        entries.push(entry);
        if (!latest.has(result.diagnostic)) latest.set(result.diagnostic, result);
      }
    }
    byId("reference").value = session.reference || "";
    byId("notes").value = session.notes || "";
    updateCounters();
  } catch {}
}

function rememberSession() {
  const warning = byId("session-storage-warning");
  try {
    sessionStorage.setItem(sessionKey, JSON.stringify({
      entries,
      reference: byId("reference").value,
      notes: byId("notes").value,
    }));
    warning.hidden = true;
  } catch {
    warning.hidden = false;
  }
}

function hasUnpreservedEvidence() {
  return entries.some((entry) => !entry.savedId && !entry.exported);
}

function renderSession() {
  const list = byId("session-list");
  list.replaceChildren();
  if (!entries.length) list.append(node("p", "A sessão ainda não tem resultados.", "empty"));
  for (const entry of entries) {
    const { result } = entry;
    const row = node("div", null, "event");
    const label = node("label", null, "event-label");
    const check = node("input");
    check.type = "checkbox";
    check.checked = entry.selected;
    check.addEventListener("change", (event) => {
      entry.selected = event.currentTarget.checked;
      rememberSession();
      updateExportButtons();
    });
    label.append(check, node("span", tools[result.diagnostic][0] + " · " + result.target.value));
    const view = button("Ver resultado", "secondary", () => {
      messages.delete(result.diagnostic);
      latest.set(result.diagnostic, result);
      openTool(result.diagnostic);
    });
    row.append(label, badge(displayStatus(result)), node("span", timestamp(result.started_at), "event-meta"));
    if (entry.savedId) row.append(node("span", "Salvo #" + entry.savedId, "event-meta"));
    row.append(view);
    list.append(row);
  }
  updateExportButtons();
}

function updateExportButtons() {
  const selected = entries.filter((entry) => entry.selected);
  const disabled = !selected.length;
  byId("session-selection").hidden = !entries.length;
  byId("select-all-evidence").disabled = selected.length === entries.length;
  byId("clear-evidence-selection").disabled = disabled;
  byId("evidence-selection-count").textContent = selected.length + " de " + entries.length + " selecionados";
  for (const id of ["export-txt", "export-json", "copy-session"]) byId(id).disabled = disabled;
  byId("save-history").disabled = savingHistory || !selected.some((entry) => !entry.savedId);
  byId("export-status").textContent = "";
}

function selectSessionEntries(selected) {
  for (const entry of entries) entry.selected = selected;
  rememberSession();
  renderSession();
}

async function historyApi(path = "", options) {
  const response = await fetch("/api/history" + path, options);
  const data = await response.json();
  if (!response.ok) throw new Error(data.error || "Histórico indisponível.");
  return data;
}

async function saveSelected() {
  if (savingHistory || restartingApp) return;
  const selected = entries.filter((entry) => entry.selected && !entry.savedId).reverse();
  if (!selected.length) return;
  savingHistory = true;
  updateExportButtons();
  let feedback;
  try {
    const data = await historyApi("", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        ids: selected.map(({ result }) => result.id),
        reference: byId("reference").value.trim(),
        notes: byId("notes").value.trim(),
      }),
    });
    for (const entry of selected) entry.savedId = data.saved[entry.result.id];
    rememberSession();
    feedback = selected.length + (selected.length === 1 ? " teste salvo." : " testes salvos.");
  } catch (error) {
    feedback = error.message;
  } finally {
    savingHistory = false;
    renderSession();
    byId("export-status").textContent = feedback;
  }
}

async function loadHistory(more = false) {
  const generation = ++historyLoad;
  const status = byId("history-status");
  const next = byId("history-more");
  status.textContent = "Carregando…";
  next.disabled = true;
  if (!more) {
    historySearch = byId("history-search").value.trim();
    historyRows = [];
    historySelection.clear();
    historyCursor = null;
    byId("history-detail").hidden = true;
    ++historyView;
    renderHistory();
  }
  const query = new URLSearchParams({ search: historySearch });
  if (more && historyCursor) query.set("before", historyCursor);
  try {
    const data = await historyApi("?" + query);
    if (generation !== historyLoad) return;
    historyRows.push(...data.tests);
    historyCursor = data.next;
    renderHistory();
    status.textContent = historyRows.length ? "" : "Nenhum teste encontrado.";
  } catch (error) {
    if (generation === historyLoad) status.textContent = error.message;
  } finally {
    if (generation === historyLoad) next.disabled = false;
  }
}

function renderHistory() {
  const list = byId("history-list");
  list.replaceChildren();
  for (const record of historyRows) {
    const row = node("div", null, "event");
    const label = node("label", null, "event-label");
    const check = node("input");
    check.type = "checkbox";
    check.checked = historySelection.has(record.id);
    check.addEventListener("change", () => {
      if (check.checked && historySelection.size >= 2) {
        check.checked = false;
        byId("history-status").textContent = "Selecione apenas dois testes.";
        return;
      }
      if (check.checked) historySelection.add(record.id);
      else historySelection.delete(record.id);
      byId("history-status").textContent = "";
      byId("history-compare").disabled = historySelection.size !== 2;
    });
    const name = tools[record.test_type]?.[0] || record.test_type;
    label.append(check, node("span", "#" + record.id + " · " + name + " · " + record.destination));
    row.append(label, badge(displayStatus(record)),
      node("span", [timestamp(record.timestamp), record.reference].filter(Boolean).join(" · "), "event-meta"),
      button("Ver teste", "secondary", () => viewHistory([record.id])));
    list.append(row);
  }
  byId("history-compare").disabled = historySelection.size !== 2;
  byId("history-more").hidden = !historyCursor;
}

async function viewHistory(ids) {
  const generation = ++historyView;
  const display = byId("history-detail");
  display.hidden = false;
  display.replaceChildren(node("p", "Carregando…"));
  try {
    const records = await Promise.all(ids.map((id) => historyApi("/" + id)));
    if (generation !== historyView) return;
    if (records.length === 1) {
      const [record] = records;
      renderResult(display, record.result, { reference: record.reference, notes: record.notes });
      const details = [record.reference && "O.S. " + record.reference, record.notes].filter(Boolean);
      if (details.length) display.querySelector(".result-meta").after(node("p", details.join(" · "), "result-meta"));
    } else {
      const [first, second] = records;
      const label = (record) => "#" + record.id + " · " + record.result.target.value;
      const values = records.map(({ result }) => new Map(summaryMetrics(result.metrics || {})));
      const rows = [{ label: "Status", first: displayStatus(first.result), second: displayStatus(second.result) },
                    { label: "Origem", first: originLabel(first.result), second: originLabel(second.result) }];
      const common = [...values[0]].filter(([name]) => values[1].has(name));
      for (const [name, value] of common) rows.push({ label: name, first: value, second: values[1].get(name) });
      display.replaceChildren(detailsTable("Comparar testes", rows,
        [["label", "Métrica"], ["first", label(first)], ["second", label(second)]], (row, key) => row[key]));
      if (!common.length) display.append(node("p", "Os dois testes não têm métricas em comum.", "limitation"));
    }
  } catch (error) {
    if (generation === historyView) display.replaceChildren(node("p", error.message));
  }
}

function resultText(result) {
  const lines = [
    (tools[result.diagnostic]?.[0] || result.diagnostic) + " · " + displayStatus(result),
    "ID: " + result.id,
    "Alvo: " + result.target.value,
    "Origem: " + originLabel(result),
    "Início: " + timestamp(result.started_at), "Fim: " + timestamp(result.finished_at),
    "Duração: " + (result.duration_ms == null ? "indisponível" : result.duration_ms + " ms"),
  ];
  for (const [key, value] of fieldsList(result.parameters)) lines.push(key + ": " + value);
  for (const [key, value] of fieldsList(result.metrics)) lines.push(key + ": " + value);
  if (result.samples) {
    const unconfirmed = new Set(result.pending_samples || []);
    lines.push("Sondas (ms): " + result.samples.map((value, index) =>
      unconfirmed.has(index + 1) ? "sem confirmação" : value ?? "sem resposta").join(" | "));
  }
  if (result.bgp_details?.paths.length) {
    const columns = result.origin.kind === "simulation" ? bgpColumns : detailedBgpColumns;
    lines.push("", columns.map(([, title]) => title).join(" | "));
    for (const path of result.bgp_details.paths) {
      lines.push(columns.map(([key]) => bgpValue(path, key)).join(" | "));
    }
  }
  if (result.hops?.length) {
    const columns = result.diagnostic === "mtr" ? mtrColumns : routeColumns;
    lines.push("", columns.map(([, title]) => title).join(" | "));
    for (const hop of result.hops) lines.push(columns.map(([key]) => hopValue(hop, key)).join(" | "));
  }
  const interpretation = (result.dns_details && dnsExplanation(result.dns_details)) || result.interpretation;
  if (interpretation) lines.push("Interpretação: " + interpretation);
  for (const text of result.limitations) lines.push("Limitação: " + text);
  if (result.evidence) lines.push("", "Evidência coletada", result.evidence);
  return lines.join("\n");
}

function report() {
  return {
    schema_version: "1.0",
    exported_at: new Date().toISOString(),
    reference: byId("reference").value.trim(),
    notes: byId("notes").value.trim(),
    results: entries.filter((entry) => entry.selected).map((entry) => entry.result).reverse(),
  };
}

function reportText(data) {
  const header = ["NOC Tools | Evidências de diagnóstico"];
  if (data.reference) header.push("O.S. / Referência: " + data.reference);
  if (data.notes) header.push("Observação: " + data.notes);
  return [header.join("\n"), ...data.results.map(resultText)].join("\n\n");
}

function download(format) {
  const data = report();
  const body = format === "json" ? JSON.stringify(data, null, 2) : reportText(data);
  const mime = format === "json" ? "application/json" : "text/plain";
  const url = URL.createObjectURL(new Blob([body + "\n"], { type: mime + "; charset=utf-8" }));
  const element = node("a");
  element.href = url;
  element.download = "noc-tools-" + data.exported_at.slice(0, 10) + "." + format;
  document.body.append(element);
  element.click();
  for (const entry of entries) {
    if (entry.selected) entry.exported = true;
  }
  rememberSession();
  element.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

async function copyText(value, feedback) {
  try {
    await navigator.clipboard.writeText(value);
    feedback.textContent = "Copiado";
  } catch {
    feedback.textContent = "Falha ao copiar. Use a opção de baixar TXT.";
  }
}

byId("header-log").addEventListener("click", () => openSection("session"));
document.querySelector(".brand").addEventListener("click", (event) => {
  event.preventDefault();
  openSection("overview");
});
for (const element of document.querySelectorAll("[data-show]")) {
  element.addEventListener("click", () => openSection(element.dataset.show));
}
if (localHistory) {
  byId("header-history").hidden = false;
  byId("save-history").hidden = false;
}
byId("save-history").addEventListener("click", saveSelected);
byId("select-all-evidence").addEventListener("click", () => selectSessionEntries(true));
byId("clear-evidence-selection").addEventListener("click", () => selectSessionEntries(false));
byId("reference").addEventListener("input", rememberSession);
byId("notes").addEventListener("input", rememberSession);
window.addEventListener("beforeunload", (event) => {
  if (pending.size || savingHistory || hasUnpreservedEvidence()) event.preventDefault();
});
byId("history-search-form").addEventListener("submit", (event) => {
  event.preventDefault();
  loadHistory();
});
byId("history-more").addEventListener("click", () => loadHistory(true));
byId("history-compare").addEventListener("click", () => viewHistory([...historySelection]));
byId("export-txt").addEventListener("click", () => download("txt"));
byId("export-json").addEventListener("click", () => download("json"));
byId("copy-session").addEventListener("click", () => copyText(reportText(report()), byId("export-status")));
restoreSession();
buildCatalog();
loadNetworkIdentity();


byId("tool-search").addEventListener("input", (event) => {
  const terms = event.currentTarget.value.trim().toLocaleLowerCase("pt-BR").split(/\s+/).filter(Boolean);
  let matches = 0;
  for (const group of byId("catalog").querySelectorAll(".catalog-group")) {
    let count = 0;
    for (const card of group.querySelectorAll(".card")) {
      card.hidden = !terms.every((term) => card.dataset.search.includes(term));
      if (!card.hidden) count++;
    }
    group.hidden = count === 0;
    matches += count;
  }
  byId("catalog-empty").hidden = matches > 0;
});

const themePicker = byId("theme-picker");
const systemTheme = matchMedia("(prefers-color-scheme: light)");

function applyTheme(theme) {
  document.documentElement.dataset.theme = theme === "system" ? (systemTheme.matches ? "light" : "dark") : theme;
}

try {
  const savedTheme = localStorage.getItem("noc-tools-theme");
  if (Array.from(themePicker.options).some((option) => option.value === savedTheme)) themePicker.value = savedTheme;
} catch {}
applyTheme(themePicker.value);
themePicker.addEventListener("change", () => {
  applyTheme(themePicker.value);
  try {
    localStorage.setItem("noc-tools-theme", themePicker.value);
  } catch {}
});
systemTheme.addEventListener("change", () => applyTheme(themePicker.value));

const webVersion = document.querySelector('meta[name="noc-version"]').content;
let releaseInfo;
let renderedReleaseNotes;

function newerVersion(candidate, installed) {
  const parse = (value) => /^(\d+)\.(\d+)\.(\d+)(?:-([0-9A-Za-z.-]+))?$/.exec(value);
  const a = parse(candidate);
  const b = parse(installed);
  if (!a || !b) return false;
  for (let i = 1; i <= 3; i++) {
    if (a[i] !== b[i]) return Number(a[i]) > Number(b[i]);
  }
  if (!a[4] || !b[4]) return !a[4] && Boolean(b[4]);
  const left = a[4].split(".");
  const right = b[4].split(".");
  const common = Math.min(left.length, right.length);
  for (let i = 0; i < common; i++) {
    if (left[i] === right[i]) continue;
    const leftNumeric = /^\d+$/.test(left[i]);
    const rightNumeric = /^\d+$/.test(right[i]);
    if (leftNumeric && rightNumeric) return Number(left[i]) > Number(right[i]);
    if (leftNumeric !== rightNumeric) return !leftNumeric;
    return left[i] > right[i];
  }
  return left.length > right.length;
}

function renderReleaseNotes(releases, latest, installed) {
  const signature = JSON.stringify([releases, latest, installed]);
  if (renderedReleaseNotes === signature) return;
  renderedReleaseNotes = signature;
  const list = byId("updates-releases");
  const valid = releases.filter((release) => release && typeof release.version === "string");
  valid.sort((a, b) => newerVersion(a.version, b.version) ? -1 : newerVersion(b.version, a.version) ? 1 : 0);
  list.replaceChildren();
  for (const release of valid) {
    const item = node("details", null, "release-item");
    const active = release.version === webVersion;
    const available = release.version === latest && newerVersion(latest, installed);
    item.open = active || available || release === valid[0];
    const summary = node("summary");
    summary.append(node("strong", "Versão " + release.version, "release-version"));
    if (typeof release.title === "string") summary.append(node("span", release.title, "release-title"));
    if (active || available) summary.append(node("span", active ? "Em execução" : "Disponível", "state"));
    item.append(summary);
    if (Array.isArray(release.notes)) {
      const notes = node("ul");
      for (const note of release.notes) {
        if (typeof note === "string") notes.append(node("li", note));
      }
      item.append(notes);
    }
    list.append(item);
  }
}

function renderUpdates() {
  const status = byId("updates-status");
  if (!releaseInfo) {
    status.textContent = "Não foi possível consultar as versões.";
    byId("updates-actions").hidden = true;
    return;
  }
  const { running, installed, latest, releases, download, directDownload, canRestart, channelUnavailable } = releaseInfo;
  const reload = running !== webVersion;
  const restart = installed !== running;
  const available = newerVersion(latest, installed);
  const downloadLink = byId("download-update");
  const canDownload = available && Boolean(download);
  downloadLink.hidden = !canDownload;
  if (canDownload) {
    downloadLink.href = download;
    downloadLink.textContent = directDownload ? "Baixar instalador (.deb)" : "Ver versão no GitHub";
  }
  byId("updates-dot").hidden = !reload && !restart && !available;
  const hint = reload ? "A versão em execução mudou. Atualize a página."
    : restart ? "Instalação concluída. Salve as evidências nas abas abertas e reinicie o NOC Tools."
      : available ? "Versão disponível: " + latest + ". Abra o .deb baixado com o instalador do Linux."
        : channelUnavailable ? "O canal de atualização não respondeu. Tente novamente mais tarde."
        : "Você está na versão disponível neste canal.";
  status.textContent = "Sua versão: " + webVersion + " · " + hint;
  byId("updates-actions").hidden = !reload && !restart && !canDownload;
  byId("reload-update").hidden = !reload;
  byId("restart-update").hidden = reload || !restart || !canRestart;
  byId("updates-evidence").hidden = !reload && !restart;
  renderReleaseNotes(releases, latest, installed);
}

async function checkUpdates() {
  if (restartingApp) return;
  try {
    const response = await fetch("/api/updates", { cache: "no-store" });
    if (!response.ok) throw new Error();
    const info = await response.json();
    if (restartingApp) return;
    releaseInfo = info;
  } catch {
    if (restartingApp) return;
    releaseInfo = null;
  }
  renderUpdates();
}

byId("footer-version").textContent = " · v" + webVersion;
byId("updates-button").addEventListener("click", () => {
  byId("updates-dialog").showModal();
  checkUpdates();
});
byId("updates-evidence").addEventListener("click", () => {
  byId("updates-dialog").close();
  openSection("session");
});
function canRefreshApp() {
  if (pending.size || savingHistory || hasUnpreservedEvidence()) {
    byId("updates-status").textContent = "Conclua os testes e salve ou exporte as evidências antes de continuar.";
    return false;
  }
  return true;
}

byId("reload-update").addEventListener("click", () => {
  if (canRefreshApp()) location.reload();
});

byId("restart-update").addEventListener("click", async (event) => {
  if (restartingApp || !canRefreshApp()) return;
  restartingApp = true;
  const button = event.currentTarget;
  const status = byId("updates-status");
  button.disabled = true;
  status.textContent = "Reiniciando o NOC Tools…";
  try {
    const response = await fetch("/api/restart", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: "{}"
    });
    const result = await response.json();
    if (!response.ok) throw new Error(result.error);
    for (let attempt = 0; attempt < 20; attempt++) {
      await new Promise((resolve) => setTimeout(resolve, 500));
      try {
        const check = await fetch("/api/updates", { cache: "no-store", signal: AbortSignal.timeout(4000) });
        if (check.ok && (await check.json()).running === result.version) {
          location.reload();
          return;
        }
      } catch {}
    }
    throw new Error("O NOC Tools ainda está iniciando. Abra o aplicativo pelo menu e tente novamente.");
  } catch (error) {
    status.textContent = error.message || "Não foi possível reiniciar o NOC Tools.";
  } finally {
    restartingApp = false;
    button.disabled = false;
  }
});
checkUpdates();
setInterval(checkUpdates, 60000);

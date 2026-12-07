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
  tcp: ["Porta TCP", "⊡", "Verifique se uma porta específica aceita conexão."],
  ip: ["Meu IP", "▤", "Confira interfaces, endereços, rotas padrão e DNS da estação."],
  cidr: ["Calculadora IP", "⊞", "Calcule redes, divida blocos ou converta intervalos em CIDR."],
  extract: ["Extrator de IP", "⌗", "Extraia e deduplique IPv4 e IPv6 de um texto."],
};

const byId = (id) => document.getElementById(id);
const sections = ["overview", "diagnostic", "session", "history"];
const localHistory = ["127.0.0.1", "localhost"].includes(location.hostname);
const entries = [];
const latest = new Map();
const pending = new Set();
const messages = new Map();
const drafts = new Map();
let currentTool = "";
let savingHistory = false;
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

function openSection(section) {
  for (const id of sections) byId(id).hidden = id !== section;
  for (const item of document.querySelectorAll(".nav-tool")) {
    if (section === "diagnostic" && item.dataset.tool === currentTool) {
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
      const [title, icon, description] = tools[key];
      const nav = button(null, "nav-tool", () => openTool(key));
      nav.dataset.tool = key;
      const symbol = node("span", icon, "icon");
      symbol.setAttribute("aria-hidden", "true");
      nav.append(symbol, node("span", title));
      links.append(nav);
      const card = button(null, "card", () => openTool(key));
      card.dataset.search = [title, description, name].join(" ").toLocaleLowerCase("pt-BR");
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
  byId("tool-title").textContent = title;
  byId("tool-description").textContent = description;
  byId("fields").replaceChildren();
  byId("fields").classList.toggle("is-calculator", tool === "cidr");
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
    field("target", "Destino", {
      attributes: { placeholder: "IPv4, IPv6 ou hostname", maxLength: 254, required: true, spellcheck: false, autocomplete: "off" },
    });
  }
  if (tool === "ip") {
    field("mode", "Consulta", { tag: "select", choices: [["local", "Endereços locais"], ["public", "Local e público (ipify)"]] });
  }
  if (tool === "tcp") {
    field("port", "Porta TCP", { attributes: { type: "number", min: 1, max: 65535, required: true } });
  }
  if (tool === "ping") field("count", "Pacotes", { tag: "select", choices: ["3", "5", "10"] });
  if (tool === "mtu") {
    field("size", "Tamanho IPv4 (bytes)", { attributes: { type: "number", value: 1500, min: 1280, max: 9000, required: true } });
  }
  if (tool === "dns" || tool === "dns-compare") {
    field("record", "Registro", { tag: "select", choices: ["Auto", "A", "AAAA", "PTR", "CNAME", "MX", "NS", "SOA", "TXT"] });
    if (tool === "dns") {
      field("resolver", "Resolvedor (opcional)", { attributes: { placeholder: "IP do resolvedor", maxLength: 45 } });
    } else {
      field("resolvers", "Resolvedores · de 2 a 4, um por linha", {
        tag: "textarea", attributes: { rows: 4, maxLength: 220, required: true, spellcheck: false, value: "sistema\n" },
      });
      byId("fields").append(node("p", "Use sistema para o DNS local. Para consultas externas, informe somente domínios públicos.", "field-note"));
    }
  }
  if (tool === "http") field("scheme", "Protocolo", { tag: "select", choices: ["https", "http"] });
  byId("diagnostic").querySelector('[type="submit"]').textContent = tool === "cidr" ? "Calcular" : tool === "extract" ? "Extrair IPs" : tool === "bgp" ? (drafts.get("bgp")?.mode === "capture" ? "Importar captura" : "Consultar BGP") : "Executar teste";
  openSection("diagnostic");
  updateTool();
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

byId("diagnostic").querySelector("form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const tool = currentTool;
  if (pending.has(tool)) return;
  const payload = Object.fromEntries(new FormData(event.currentTarget));
  payload.diagnostic = tool;
  for (const key of ["target", "resolver", "first", "last"]) {
    if (key in payload) payload[key] = payload[key].trim();
  }
  for (const key of ["count", "size", "port"]) {
    if (key in payload) payload[key] = Number(payload[key]);
  }
  if (payload.prefix) payload.prefix = Number(payload.prefix);
  if (typeof payload.resolvers === "string") {
    payload.resolvers = payload.resolvers.split(/[\s,;]+/).filter(Boolean);
  }
  messages.delete(tool);
  pending.add(tool);
  updateTool();
  try {
    const result = await requestDiagnostic(payload);
    latest.set(tool, result);
    entries.unshift({ result, selected: true });
    updateCounters();
    if (!byId("session").hidden) renderSession();
  } catch (error) {
    messages.set(tool, error.message || "Falha ao obter o resultado.");
  } finally {
    pending.delete(tool);
    if (currentTool === tool && !byId("diagnostic").hidden) {
      updateTool();
    }
  }
});

const names = {
  packets_sent: "Pacotes enviados", packets_transmitted: "Pacotes enviados",
  packets_received: "Pacotes recebidos", packet_loss_percent: "Perda (%)",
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

function samplesPanel(samples) {
  const section = node("section", null, "structured-result");
  section.append(node("h3", "Latência por sonda"));
  const list = node("dl", null, "probe-list");
  samples.forEach((value, index) => {
    const probe = node("div");
    probe.append(node("dt", "Sonda " + (index + 1)), node("dd", value == null ? "Sem resposta" : value + " ms"));
    if (value == null) probe.dataset.state = "FAIL";
    list.append(probe);
  });
  section.append(list);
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

function detailsTable(title, rows, columns, value, wide = false) {
  const section = node("section", null, "structured-result");
  const heading = node("h3", title);
  heading.id = "detail-table-title";
  const scroll = node("div", null, "result-table-wrap");
  if (wide) {
    scroll.tabIndex = 0;
    scroll.setAttribute("role", "region");
    scroll.setAttribute("aria-labelledby", heading.id);
  }
  const table = node("table", null, wide ? "result-table wide" : "result-table");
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
    for (const [key] of columns) line.append(node("td", value(row, key)));
    body.append(line);
  }
  scroll.append(table);
  section.append(heading, scroll);
  return section;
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
  heading.append(node("h2", "Resultado"), badge(result.status));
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
  if (result.samples?.length) display.append(samplesPanel(result.samples));
  if (result.hops?.length) {
    const mtr = result.diagnostic === "mtr";
    display.append(detailsTable("Saltos da rota", result.hops, mtr ? mtrColumns : routeColumns, hopValue, mtr));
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
    check.addEventListener("change", () => {
      entry.selected = check.checked;
      updateExportButtons();
    });
    label.append(check, node("span", tools[result.diagnostic][0] + " · " + result.target.value));
    const view = button("Ver resultado", "secondary", () => {
      messages.delete(result.diagnostic);
      latest.set(result.diagnostic, result);
      openTool(result.diagnostic);
    });
    row.append(label, badge(result.status), node("span", timestamp(result.started_at), "event-meta"));
    if (entry.savedId) row.append(node("span", "Salvo #" + entry.savedId, "event-meta"));
    row.append(view);
    list.append(row);
  }
  updateExportButtons();
}

function updateExportButtons() {
  const disabled = !entries.some((entry) => entry.selected);
  for (const id of ["export-txt", "export-json", "copy-session"]) byId(id).disabled = disabled;
  byId("save-history").disabled = savingHistory || !entries.some((entry) => entry.selected && !entry.savedId);
  byId("export-status").textContent = "";
}

async function historyApi(path = "", options) {
  const response = await fetch("/api/history" + path, options);
  const data = await response.json();
  if (!response.ok) throw new Error(data.error || "Histórico indisponível.");
  return data;
}

async function saveSelected() {
  if (savingHistory) return;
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
    row.append(label, badge(record.status),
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
      const rows = [{ label: "Status", first: first.result.status, second: second.result.status },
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
    (tools[result.diagnostic]?.[0] || result.diagnostic) + " · " + result.status,
    "ID: " + result.id,
    "Alvo: " + result.target.value,
    "Origem: " + originLabel(result),
    "Início: " + timestamp(result.started_at), "Fim: " + timestamp(result.finished_at),
    "Duração: " + (result.duration_ms == null ? "indisponível" : result.duration_ms + " ms"),
  ];
  for (const [key, value] of fieldsList(result.parameters)) lines.push(key + ": " + value);
  for (const [key, value] of fieldsList(result.metrics)) lines.push(key + ": " + value);
  if (result.samples) lines.push("Sondas (ms): " + result.samples.map((value) => value ?? "sem resposta").join(" | "));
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
byId("history-search-form").addEventListener("submit", (event) => {
  event.preventDefault();
  loadHistory();
});
byId("history-more").addEventListener("click", () => loadHistory(true));
byId("history-compare").addEventListener("click", () => viewHistory([...historySelection]));
byId("export-txt").addEventListener("click", () => download("txt"));
byId("export-json").addEventListener("click", () => download("json"));
byId("copy-session").addEventListener("click", () => copyText(reportText(report()), byId("export-status")));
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
  if (["light", "dark", "system"].includes(savedTheme)) themePicker.value = savedTheme;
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

function renderUpdates() {
  const status = byId("updates-status");
  const list = byId("updates-releases");
  list.replaceChildren();
  if (!releaseInfo) {
    status.textContent = "Não foi possível consultar as versões.";
    byId("updates-actions").hidden = true;
    return;
  }
  const { running, installed, latest, releases, download, channelUnavailable } = releaseInfo;
  const reload = running !== webVersion;
  const restart = installed !== running;
  const available = newerVersion(latest, installed);
  const downloadLink = byId("download-update");
  const canDownload = available && Boolean(download);
  downloadLink.hidden = !canDownload;
  if (canDownload) downloadLink.href = download;
  byId("updates-dot").hidden = !reload && !restart && !available;
  const hint = reload ? "A versão em execução mudou. Atualize a página."
    : restart ? "Arquivos atualizados. Salve suas evidências e reinicie o serviço do NOC Tools."
      : available ? "Versão publicada: " + latest + ". Instale a versão distribuída pelo seu canal de atualização."
        : channelUnavailable ? "O canal de atualização não respondeu. Tente novamente mais tarde."
        : "Você está na versão disponível neste canal.";
  status.textContent = "Sua versão: " + webVersion + " · " + hint;
  byId("updates-actions").hidden = !reload && !restart && !canDownload;
  byId("reload-update").hidden = !reload;
  byId("updates-evidence").hidden = !reload && !restart;
  for (const release of releases) {
    if (!release || typeof release.version !== "string") continue;
    const item = node("article", null, "release-item");
    const top = node("div", null, "result-heading");
    top.append(node("h3", "Versão " + release.version));
    if (release.version === webVersion) top.append(node("span", "Sua versão", "state"));
    item.append(top);
    if (typeof release.title === "string") item.append(node("p", release.title));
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

async function checkUpdates() {
  try {
    const response = await fetch("/api/updates", { cache: "no-store" });
    if (!response.ok) throw new Error();
    releaseInfo = await response.json();
  } catch {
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
byId("reload-update").addEventListener("click", () => {
  if (pending.size || savingHistory || entries.some((entry) => !entry.savedId && !entry.exported)) {
    byId("updates-status").textContent = "Conclua os testes e salve ou exporte todas as evidências antes de recarregar.";
    return;
  }
  location.reload();
});
checkUpdates();
setInterval(checkUpdates, 60000);

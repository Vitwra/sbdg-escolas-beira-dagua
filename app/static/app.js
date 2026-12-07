// SBDG "Escolas à beira d'água" - interface web (Leaflet + API FastAPI/PostGIS)

const CLASSES = [
  { rot: "até 100 m", cor: "#7a1f0a", r: 9 },
  { rot: "100 a 250 m", cor: "#c8461b", r: 8 },
  { rot: "250 a 500 m", cor: "#f08a4b", r: 7 },
  { rot: "mais de 500 m", cor: "#8c8c8c", r: 5.5 },
];
const classeDe = (rot) => CLASSES.find((c) => c.rot === rot) || CLASSES[3];
const $ = (s) => document.querySelector(s);
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const fmtM = (m) => (m == null ? "—" : m >= 1000 ? `${(m / 1000).toFixed(2).replace(".", ",")} km` : `${Math.round(m)} m`);

async function api(url, opts) {
  const r = await fetch(url, opts);
  const corpo = await r.json().catch(() => ({}));
  if (!r.ok) {
    const d = corpo.detail;
    throw new Error(Array.isArray(d) ? d.map((x) => `${x.loc.at(-1)}: ${x.msg}`).join("; ") : d || r.statusText);
  }
  return corpo;
}

// ------------------------------------------------------------------ mapa
const mapa = L.map("mapa", { zoomControl: true }).setView([-19.81, -43.17], 12);
const fundos = {
  "Mapa claro": L.tileLayer("https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Light_Gray_Base/MapServer/tile/{z}/{y}/{x}", {
    attribution: "Base © Esri, HERE, Garmin, © OpenStreetMap contributors", maxZoom: 16 }),
  "OpenStreetMap": L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
    attribution: "© OpenStreetMap contributors", maxZoom: 19 }),
  "Satélite (Esri)": L.tileLayer("https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}", {
    attribution: "Imagens © Esri", maxZoom: 19 }),
};
fundos["Mapa claro"].addTo(mapa);
L.control.layers(fundos, null, { position: "topright" }).addTo(mapa);
L.control.scale({ imperial: false }).addTo(mapa);

mapa.createPane("setores").style.zIndex = 350;
mapa.createPane("faixa").style.zIndex = 360;
mapa.createPane("rios").style.zIndex = 370;
mapa.createPane("limites").style.zIndex = 380;

const camadas = { setores: null, rios: null, faixa: null, escolas: L.layerGroup().addTo(mapa), limites: null, raio: L.layerGroup().addTo(mapa) };
const marcadores = new Map();
let municipios = [];

// legenda
const legenda = L.control({ position: "bottomright" });
legenda.onAdd = () => {
  const d = L.DomUtil.create("div", "legenda");
  d.innerHTML = "<b>Distância da escola à água</b>" +
    CLASSES.map((c) => `<div><i class="bola" style="background:${c.cor};width:${c.r * 1.6}px;height:${c.r * 1.6}px"></i>${c.rot}</div>`).join("") +
    `<div style="margin-top:4px"><i class="ln" style="border-color:#1757ac;border-top-width:3px"></i>Rio</div>
     <div><i class="ln" style="border-color:#519ced"></i>Córrego</div>
     <div><i class="ar" style="background:#a9c6ea"></i>Faixa de proximidade</div>
     <div><i class="ar" style="background:#e2dfd6;border:1px solid #c9c4b8"></i>Setor urbano</div>
     <div><i class="ar" style="background:#fff;border:1px solid #c9c4b8"></i>Setor rural</div>`;
  return d;
};
legenda.addTo(mapa);

// ------------------------------------------------------------------ filtros
const filtros = () => {
  const p = new URLSearchParams();
  if ($("#f-mun").value) p.set("mun", $("#f-mun").value);
  const d = +$("#f-dist").value;
  if (d < 2000) p.set("dist_max", d);
  if ($("#f-busca").value.trim()) p.set("busca", $("#f-busca").value.trim());
  return p;
};
const munParam = () => ($("#f-mun").value ? `?mun=${$("#f-mun").value}` : "");

async function carregarSetores() {
  if (camadas.setores) mapa.removeLayer(camadas.setores);
  if (!$("#c-setores").checked) return;
  const gj = await api(`/api/camadas/setores${munParam()}`);
  camadas.setores = L.geoJSON(gj, {
    pane: "setores",
    style: (f) => ({ color: "#b9b4a8", weight: 0.6, fillColor: f.properties.situacao === "Urbana" ? "#e2dfd6" : "#ffffff", fillOpacity: 0.55 }),
    onEachFeature: (f, l) => {
      const p = f.properties;
      l.bindTooltip(`<b>Setor ${esc(p.cd_setor)}</b><br>${esc(p.municipio)} · ${esc(p.distrito)}<br>${esc(p.situacao)} · ${(+p.area_km2).toFixed(2).replace(".", ",")} km² · ${p.n_escolas} escola(s)`, { sticky: true });
    },
  }).addTo(mapa);
}

async function carregarRios() {
  if (camadas.rios) mapa.removeLayer(camadas.rios);
  if (!$("#c-rios").checked) return;
  const gj = await api(`/api/camadas/rios${munParam()}`);
  camadas.rios = L.geoJSON(gj, {
    pane: "rios",
    style: (f) => (f.properties.tipo === "RIO" ? { color: "#1757ac", weight: 3 } : { color: "#519ced", weight: 1.4 }),
    onEachFeature: (f, l) => l.bindTooltip(`<b>${esc(f.properties.nome)}</b><br>${f.properties.tipo === "RIO" ? "Rio" : "Córrego"} · trecho de ${String(f.properties.extensao_km).replace(".", ",")} km`, { sticky: true }),
  }).addTo(mapa);
}

async function carregarFaixa() {
  if (camadas.faixa) mapa.removeLayer(camadas.faixa);
  if (!$("#c-faixa").checked) return;
  const p = new URLSearchParams({ d: $("#c-faixa-d").value });
  if ($("#f-mun").value) p.set("mun", $("#f-mun").value);
  const gj = await api(`/api/camadas/faixa?${p}`);
  camadas.faixa = L.geoJSON(gj, { pane: "faixa", style: { stroke: false, fillColor: "#7fa9df", fillOpacity: 0.35 }, interactive: false }).addTo(mapa);
}

async function carregarLimites() {
  const gj = await api("/api/camadas/municipios");
  camadas.limites = L.geoJSON(gj, { pane: "limites", interactive: false, style: { color: "#555", weight: 1.5, dashArray: "6 4", fill: false } }).addTo(mapa);
}

async function carregarEscolas() {
  camadas.escolas.clearLayers();
  marcadores.clear();
  const gj = await api(`/api/escolas?${filtros()}`);
  const feats = gj.features;
  if ($("#c-escolas").checked) {
    // as mais distantes primeiro, para as mais expostas ficarem por cima
    [...feats].reverse().forEach((f) => {
      const p = f.properties, c = classeDe(p.classe);
      const [lon, lat] = f.geometry.coordinates;
      const m = L.circleMarker([lat, lon], { radius: c.r, color: "#fff", weight: 1.5, fillColor: c.cor, fillOpacity: 1 })
        .bindTooltip(`${esc(p.nome)} · ${fmtM(p.dist_m)}`)
        .on("click", () => abrirEscola(p.id_escola, m));
      m.addTo(camadas.escolas);
      marcadores.set(p.id_escola, m);
    });
  }
  // lista lateral
  const n500 = feats.filter((f) => f.properties.dist_m <= 500).length;
  $("#contagem").textContent = `${feats.length} escola(s) exibida(s) · ${n500} a até 500 m de um curso d'água`;
  $("#lista").innerHTML = feats.map((f) => {
    const p = f.properties;
    return `<li data-id="${p.id_escola}"><span class="bola" style="background:${classeDe(p.classe).cor}"></span>
      <span class="nome">${esc(p.nome)}<small>${esc(p.municipio)} · ${esc(p.rio_nome)}</small></span>
      <span class="dist">${fmtM(p.dist_m)}</span></li>`;
  }).join("");
}

$("#lista").addEventListener("click", (ev) => {
  const li = ev.target.closest("li");
  if (!li) return;
  const m = marcadores.get(+li.dataset.id);
  if (m) { mapa.setView(m.getLatLng(), Math.max(mapa.getZoom(), 15)); abrirEscola(+li.dataset.id, m); }
});

// ------------------------------------------------------------------ popup da escola
async function abrirEscola(id, marcador) {
  const e = await api(`/api/escolas/${id}`);
  const c = classeDe(e.classe);
  const html = `<div class="pop">
    <h4>${esc(e.nome)}</h4>
    <div><span class="dist" style="color:${c.cor}">${fmtM(e.dist_m)}</span> até <b>${esc(e.rio_nome)}</b></div>
    <table>
      <tr><td>Município</td><td>${esc(e.municipio)}${e.distrito && e.distrito !== e.municipio ? " · distrito " + esc(e.distrito) : ""}</td></tr>
      <tr><td>Setor</td><td>${esc(e.cd_setor)} (${esc(e.situacao)})</td></tr>
      <tr><td>Endereço</td><td>${esc([e.logradouro, e.bairro].filter(Boolean).join(", ") || "não informado")}</td></tr>
      <tr><td>INEP</td><td>${esc(e.cod_inep || "não informado")}</td></tr>
      <tr><td>Rios próximos</td><td>${e.rios_proximos.map((r) => `${esc(r.nome)} (${fmtM(r.dist_m)})`).join("<br>")}</td></tr>
      <tr><td>Escolas a 1 km</td><td>${e.vizinhas.length ? e.vizinhas.map((v) => `${esc(v.nome)} (${fmtM(v.dist_m)})`).join("<br>") : "nenhuma"}</td></tr>
      <tr><td>Origem</td><td>${esc(e.osm_id)} · ${esc(e.dt_coleta)}</td></tr>
    </table>
    <div class="acoes"><button class="secundario" data-acao="editar">Editar</button>
      <button class="perigo" data-acao="excluir">Excluir</button></div></div>`;
  const pop = L.popup({ maxWidth: 360 }).setLatLng([e.lat, e.lon]).setContent(html).openOn(mapa);
  const el = pop.getElement();
  el.querySelector('[data-acao="editar"]').onclick = () => { mapa.closePopup(); editarEscola(e); };
  el.querySelector('[data-acao="excluir"]').onclick = async (ev) => {
    const b = ev.target;
    if (b.dataset.confirma !== "1") { b.dataset.confirma = "1"; b.textContent = "Confirmar exclusão"; return; }
    await api(`/api/escolas/${id}`, { method: "DELETE" });
    mapa.closePopup();
    await atualizarTudo();
  };
}

// ------------------------------------------------------------------ busca por raio
let modo = null; // null | "raio" | "cadastro"
function definirModo(novo) {
  modo = novo;
  $("#b-raio").classList.toggle("ativo", modo === "raio");
  mapa.getContainer().classList.toggle("modo-clique", modo !== null);
}
$("#b-raio").onclick = () => definirModo(modo === "raio" ? null : "raio");

async function buscaRaio(latlng) {
  const r = +$("#b-raio-r").value;
  const res = await api(`/api/raio?lat=${latlng.lat}&lon=${latlng.lng}&r=${r}`);
  camadas.raio.clearLayers();
  L.circle(latlng, { radius: r, color: "#1757ac", weight: 1.5, dashArray: "4 4", fillOpacity: 0.05 }).addTo(camadas.raio);
  const html = `<div class="pop"><h4>Num raio de ${fmtM(r)}</h4>
    ${res.setor ? `<div style="color:#5a5a5a;font-size:12px">Ponto no setor ${esc(res.setor.cd_setor)} · ${esc(res.setor.municipio)} (${esc(res.setor.situacao)})</div>` : '<div style="color:#5a5a5a;font-size:12px">Ponto fora do recorte</div>'}
    <p style="margin:6px 0 2px"><b>${res.escolas.length}</b> escola(s)</p>
    <div class="rolagem"><table>${res.escolas.map((e) => `<tr><td><span class="bola" style="display:inline-block;background:${classeDe(e.classe).cor}"></span></td><td>${esc(e.nome)}</td><td>${fmtM(e.dist_ponto_m)}</td></tr>`).join("")}</table></div>
    <p style="margin:6px 0 2px"><b>${res.rios.length}</b> trecho(s) de curso d'água${res.rios.length === 10 ? " (10 mais próximos)" : ""}</p>
    <table>${res.rios.map((c) => `<tr><td>${esc(c.nome)}</td><td>${fmtM(c.dist_ponto_m)}</td></tr>`).join("")}</table></div>`;
  L.popup({ maxWidth: 360 }).setLatLng(latlng).setContent(html).openOn(mapa);
}

// ------------------------------------------------------------------ cadastro / edição
let marcadorNovo = null;
function posicionarNovo(latlng) {
  $("#e-lat").value = latlng.lat.toFixed(6);
  $("#e-lon").value = latlng.lng.toFixed(6);
  if (marcadorNovo) marcadorNovo.setLatLng(latlng);
  else marcadorNovo = L.marker(latlng, { draggable: true }).addTo(mapa).on("dragend", (ev) => posicionarNovo(ev.target.getLatLng()));
}
function limparForm() {
  $("#form-escola").reset();
  $("#e-id").value = "";
  $("#e-salvar").textContent = "Salvar escola";
  if (marcadorNovo) { mapa.removeLayer(marcadorNovo); marcadorNovo = null; }
}
function editarEscola(e) {
  trocarAba("cadastro");
  $("#e-id").value = e.id_escola;
  $("#e-nome").value = e.nome;
  $("#e-inep").value = e.cod_inep || "";
  $("#e-logradouro").value = e.logradouro || "";
  $("#e-bairro").value = e.bairro || "";
  $("#e-dep").value = e.dependencia;
  $("#e-salvar").textContent = "Salvar alterações";
  $("#e-msg").textContent = `Editando "${e.nome}". Arraste o marcador ou clique no mapa para mudar a posição.`;
  $("#e-msg").className = "msg";
  posicionarNovo(L.latLng(e.lat, e.lon));
  mapa.setView([e.lat, e.lon], Math.max(mapa.getZoom(), 15));
}
["#e-lat", "#e-lon"].forEach((s) => $(s).addEventListener("change", () => {
  const lat = +$("#e-lat").value, lon = +$("#e-lon").value;
  if (lat && lon) posicionarNovo(L.latLng(lat, lon));
}));
$("#e-cancelar").onclick = () => { limparForm(); $("#e-msg").textContent = ""; };
$("#form-escola").addEventListener("submit", async (ev) => {
  ev.preventDefault();
  const id = $("#e-id").value;
  const corpo = {
    nome: $("#e-nome").value.trim(), cod_inep: $("#e-inep").value, logradouro: $("#e-logradouro").value,
    bairro: $("#e-bairro").value, dependencia: $("#e-dep").value, lat: +$("#e-lat").value, lon: +$("#e-lon").value,
  };
  const msg = $("#e-msg");
  try {
    const e = await api(id ? `/api/escolas/${id}` : "/api/escolas", {
      method: id ? "PUT" : "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(corpo),
    });
    msg.className = "msg ok";
    msg.textContent = `${id ? "Atualizada" : "Cadastrada"}: ${e.nome}, ${e.municipio}, setor ${e.cd_setor}. ` +
      `Curso d'água mais próximo: ${e.rio_nome}, a ${fmtM(e.dist_m)} (${e.classe}).`;
    limparForm();
    await atualizarTudo();
  } catch (err) {
    msg.className = "msg erro";
    msg.textContent = "Não foi possível salvar: " + err.message;
  }
});

// ------------------------------------------------------------------ estatísticas
async function carregarEstatisticas() {
  const s = await api(`/api/estatisticas${munParam()}`);
  const r = s.resumo;
  $("#est-cards").innerHTML = [
    [r.total, "escolas no filtro"], [r.ate_500, "a até 500 m da água"],
    [r.ate_100, "a até 100 m da água"], [fmtM(r.mediana_m), "distância mediana"],
  ].map(([v, t]) => `<div class="card"><b>${v ?? "—"}</b><span>${t}</span></div>`).join("");
  const n = Object.fromEntries(s.por_classe.map((c) => [c.classe, c.n]));
  const max = Math.max(1, ...Object.values(n));
  $("#est-barras").innerHTML = CLASSES.map((c) => `<div class="linha"><span class="rot">${c.rot}</span>
    <span class="barra" style="width:${((n[c.rot] || 0) / max) * 170}px;background:${c.cor}"></span><span>${n[c.rot] || 0}</span></div>`).join("");
  $("#est-tabela").innerHTML = `<tr><th>Município</th><th>Escolas</th><th>≤500 m</th><th>Média</th><th>Setores</th><th>Rede km</th></tr>` +
    s.por_municipio.map((m) => `<tr><td>${esc(m.municipio)}</td><td>${m.escolas}</td><td>${m.ate_500}</td>
      <td>${m.media_m == null ? "—" : fmtM(m.media_m)}</td><td>${m.setores}</td><td>${String(m.rede_km ?? "—").replace(".", ",")}</td></tr>`).join("");
}

// ------------------------------------------------------------------ abas e eventos
function trocarAba(nome) {
  document.querySelectorAll(".abas button").forEach((b) => b.classList.toggle("ativa", b.dataset.aba === nome));
  document.querySelectorAll(".aba").forEach((a) => a.classList.toggle("ativa", a.id === `aba-${nome}`));
  definirModo(nome === "cadastro" ? "cadastro" : null);
  if (nome === "estatisticas") carregarEstatisticas();
  if (nome !== "cadastro" && marcadorNovo) limparForm();
}
document.querySelectorAll(".abas button").forEach((b) => (b.onclick = () => trocarAba(b.dataset.aba)));

mapa.on("click", (ev) => {
  if (modo === "raio") buscaRaio(ev.latlng);
  else if (modo === "cadastro") posicionarNovo(ev.latlng);
});

async function atualizarTudo() {
  await Promise.all([carregarEscolas(), carregarEstatisticas()]);
}

$("#f-mun").addEventListener("change", async () => {
  const m = municipios.find((x) => String(x.cod_ibge) === $("#f-mun").value);
  if (m) mapa.fitBounds([[m.sul, m.oeste], [m.norte, m.leste]]);
  else mapa.fitBounds(camadas.limites.getBounds());
  await Promise.all([carregarSetores(), carregarRios(), carregarFaixa(), atualizarTudo()]);
});
$("#f-dist").addEventListener("input", () => {
  const d = +$("#f-dist").value;
  $("#f-dist-txt").textContent = d >= 2000 ? "sem limite" : `${d} m`;
});
$("#f-dist").addEventListener("change", carregarEscolas);
let tBusca;
$("#f-busca").addEventListener("input", () => { clearTimeout(tBusca); tBusca = setTimeout(carregarEscolas, 300); });
$("#c-setores").onchange = carregarSetores;
$("#c-rios").onchange = carregarRios;
$("#c-faixa").onchange = carregarFaixa;
$("#c-faixa-d").onchange = () => { $("#c-faixa").checked = true; carregarFaixa(); };
$("#c-escolas").onchange = carregarEscolas;

// ------------------------------------------------------------------ início
(async function iniciar() {
  municipios = await api("/api/municipios");
  $("#f-mun").innerHTML += municipios.map((m) => `<option value="${m.cod_ibge}">${esc(m.nome)}</option>`).join("");
  const deps = await api("/api/dependencias");
  $("#e-dep").innerHTML = deps.map((d) => `<option value="${esc(d.codigo)}">${esc(d.descricao)}</option>`).join("");
  $("#e-dep").value = "NAO_INFORMADA";
  await carregarLimites();
  mapa.fitBounds(camadas.limites.getBounds());
  await Promise.all([carregarSetores(), carregarRios(), carregarEscolas()]);
})();

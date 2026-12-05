"use strict";
/* On-spot RTRWH assessment UI. Plain JS, no build step. All text is inserted with
   textContent (never innerHTML) so user-entered names cannot inject markup. */

const $ = (id) => document.getElementById(id);
const NS = "http://www.w3.org/2000/svg";

function el(tag, props, ...kids) {
  const n = document.createElement(tag);
  for (const [k, v] of Object.entries(props || {})) {
    if (k === "class") n.className = v;
    else if (k === "text") n.textContent = v;
    else if (k.startsWith("on")) n.addEventListener(k.slice(2), v);
    else n.setAttribute(k, v);
  }
  for (const kid of kids.flat()) if (kid != null) n.append(kid.nodeType ? kid : document.createTextNode(String(kid)));
  return n;
}
function svg(tag, attrs, text) {
  const n = document.createElementNS(NS, tag);
  for (const [k, v] of Object.entries(attrs || {})) n.setAttribute(k, v);
  if (text != null) n.textContent = text;
  return n;
}
const num = (id) => { const v = $(id).value.trim().replace(",", "."); return v === "" || isNaN(+v) ? null : +v; };
const fmt = (x, d = 1) => (x == null ? "-" : (+x).toLocaleString("en-IN", { maximumFractionDigits: d }));

/* ------------------------------------------------------------- status */
function setStatus(msg, kind) {
  const n = $("geostatus");
  n.textContent = msg || "";
  n.className = "status " + (kind || "");
  n.hidden = !msg;
}
function flash(id) {
  const n = $(id);
  n.classList.remove("flash");
  void n.offsetWidth;               // restart the animation
  n.classList.add("flash");
}

/* ------------------------------------------------------------------ map */
let map, marker, drawing = false, pts = [], polyLayer = null, vertexLayer = null;

function geodesicArea(ll) {            // spherical polygon area in m2
  if (ll.length < 3) return 0;
  const d2r = Math.PI / 180, R = 6378137;
  let a = 0;
  for (let i = 0; i < ll.length; i++) {
    const p1 = ll[i], p2 = ll[(i + 1) % ll.length];
    a += (p2.lng - p1.lng) * d2r * (2 + Math.sin(p1.lat * d2r) + Math.sin(p2.lat * d2r));
  }
  return Math.abs(a * R * R / 2);
}

function initMap() {
  if (!window.L) { $("map").hidden = true; $("mapnote").hidden = false; $("draw").disabled = true; return; }
  map = L.map("map").setView([19.076, 72.8777], 13);
  const osm = L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", { maxZoom: 19, attribution: "&copy; OpenStreetMap contributors" });
  const sat = L.tileLayer("https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}",
    { maxZoom: 19, attribution: "Imagery &copy; Esri" });
  osm.addTo(map);
  L.control.layers({ Street: osm, Satellite: sat }).addTo(map);
  map.on("click", (e) => {
    if (drawing) return addVertex(e.latlng);
    setLocation(e.latlng.lat, e.latlng.lng, false);
    setStatus(`Pin dropped: ${e.latlng.lat.toFixed(5)}, ${e.latlng.lng.toFixed(5)}.`, "ok");
  });
}

function setLocation(lat, lon, pan) {
  $("lat").value = lat.toFixed(5);
  $("lon").value = lon.toFixed(5);
  flash("lat"); flash("lon");
  if (map) {
    if (marker) marker.setLatLng([lat, lon]); else marker = L.marker([lat, lon]).addTo(map);
    if (pan) map.setView([lat, lon], 18);
  }
  lookupRain();
}

function addVertex(latlng) {
  pts.push(latlng);
  redrawPoly();
}
function redrawPoly() {
  if (polyLayer) map.removeLayer(polyLayer);
  if (vertexLayer) map.removeLayer(vertexLayer);
  vertexLayer = L.layerGroup(pts.map((p) => L.circleMarker(p, { radius: 5, color: "#0e7490" }))).addTo(map);
  if (pts.length >= 3) polyLayer = L.polygon(pts, { color: "#0e7490", weight: 2 }).addTo(map);
  const a = geodesicArea(pts);
  if (a > 0) {
    $("roof_area").value = a.toFixed(1);
    $("areahint").hidden = false;
    $("areahint").textContent = `Drawn outline: ${a.toFixed(1)} m². Edit the area above if the outline is rough.`;
    flash("roof_area");
    setStatus(`Roof outline: ${pts.length} corners, about ${a.toFixed(1)} m². It has been entered as the roof area in step 2.`, "ok");
  } else {
    setStatus(`Corner ${pts.length} placed. Tap at least 3 corners of the roof to get its area.`, "busy");
  }
}
function toggleDraw() {
  drawing = !drawing;
  $("draw").classList.toggle("on", drawing);
  $("draw").textContent = drawing ? "Finish outline" : "Draw roof on map";
  $("drawhint").hidden = !drawing;
  if (drawing) setStatus("Drawing mode on: tap each corner of the roof on the map.", "busy");
  else if (pts.length < 3) setStatus("");
  $("clearpoly").hidden = !(drawing || pts.length);
  if (drawing && pts.length === 0 && marker) map.setView(marker.getLatLng(), 19);
}
function clearPoly() {
  pts = [];
  if (polyLayer) map.removeLayer(polyLayer);
  if (vertexLayer) map.removeLayer(vertexLayer);
  polyLayer = vertexLayer = null;
  $("clearpoly").hidden = true;
  $("areahint").hidden = true;
}

/* ------------------------------------------------------------------ GPS */
function geoErrorText(err) {
  if (err && err.code === 1) return "Location permission is blocked. Click the lock icon in the address bar, set Location to Allow for this site, then press the button again.";
  if (err && err.code === 2) return "This device could not work out its position. On Windows, turn on Settings > Privacy & security > Location (including 'Let desktop apps access your location'). You can also tap the map to drop a pin.";
  return "Finding the location took too long. Try again, or tap the map to drop a pin, or type the coordinates.";
}
function getPosition(opts) {
  return new Promise((resolve, reject) => navigator.geolocation.getCurrentPosition(resolve, reject, opts));
}
async function useGps() {
  if (!navigator.geolocation) return setStatus("This browser has no location support. Tap the map to drop a pin.", "bad");
  if (!window.isSecureContext) {
    return setStatus(`This browser blocks GPS on plain http pages (${location.origin}). Tap the map to drop a pin instead, or open the app over https (README, section "GPS on a phone").`, "bad");
  }
  setStatus("Finding your location... allow the permission prompt if one appears.", "busy");
  $("gps").disabled = true;
  try {
    let pos;
    try { pos = await getPosition({ enableHighAccuracy: true, timeout: 8000, maximumAge: 0 }); }
    catch (e) {
      if (e && e.code === 1) throw e;           // permission denied: retrying will not help
      pos = await getPosition({ enableHighAccuracy: false, timeout: 12000, maximumAge: 60000 });
    }
    const { latitude, longitude, accuracy } = pos.coords;
    setLocation(latitude, longitude, true);
    setStatus(`Location set: ${latitude.toFixed(5)}, ${longitude.toFixed(5)} (accuracy about ${Math.round(accuracy)} m). Tap the map to move the pin if it is off.`, "ok");
  } catch (e) {
    setStatus(geoErrorText(e), "bad");
  } finally {
    $("gps").disabled = false;
  }
}

/* ------------------------------------------------------------- rainfall */
let rainTimer = null;
function lookupRain() {
  clearTimeout(rainTimer);
  rainTimer = setTimeout(async () => {
    const lat = num("lat"), lon = num("lon"), box = $("rainbox");
    if (lat == null || lon == null) { box.hidden = true; return; }
    box.hidden = false;
    box.textContent = "Looking up rainfall...";
    try {
      const r = await fetch(`/api/rainfall?lat=${lat}&lon=${lon}`);
      const d = await r.json();
      if (!r.ok) throw new Error(d.detail || "Lookup failed");
      box.textContent = `Annual rainfall about ${fmt(d.annual_mm, 0)} mm. Source: ${d.source}.` +
        (d.max_daily_mm ? ` Wettest day on record: ${fmt(d.max_daily_mm, 0)} mm.` : "");
    } catch (err) {
      box.textContent = `${err.message} Type the annual rainfall in the override box.`;
    }
  }, 350);
}

/* ---------------------------------------------------------------- charts */
function monthlyChart(monthly) {
  const W = 640, H = 230, L = 44, R = 10, T = 14, B = 34;
  const maxV = Math.max(1, ...monthly.map((m) => Math.max(m.net_m3, m.demand_m3)));
  const slot = (W - L - R) / 12, bw = slot * 0.36;
  const y = (v) => T + (H - T - B) * (1 - v / maxV);
  const s = svg("svg", { viewBox: `0 0 ${W} ${H}`, width: "100%", role: "img", "aria-label": "Monthly harvest versus demand" });
  for (let i = 0; i <= 4; i++) {
    const v = (maxV * i) / 4;
    s.append(svg("line", { x1: L, x2: W - R, y1: y(v), y2: y(v), stroke: "#e2eef1" }));
    s.append(svg("text", { x: L - 6, y: y(v) + 4, "text-anchor": "end", "font-size": 10, fill: "#5b7780" }, fmt(v, v < 10 ? 1 : 0)));
  }
  monthly.forEach((m, i) => {
    const x = L + i * slot + slot * 0.1;
    s.append(svg("rect", { x, y: y(m.net_m3), width: bw, height: Math.max(0, H - B - y(m.net_m3)), fill: "#0e7490", rx: 2 }));
    s.append(svg("rect", { x: x + bw + 2, y: y(m.demand_m3), width: bw, height: Math.max(0, H - B - y(m.demand_m3)), fill: "#f59e0b", rx: 2 }));
    s.append(svg("text", { x: x + bw, y: H - B + 14, "text-anchor": "middle", "font-size": 10, fill: "#5b7780" }, m.month));
  });
  s.append(svg("rect", { x: L, y: H - 12, width: 10, height: 10, fill: "#0e7490" }));
  s.append(svg("text", { x: L + 14, y: H - 3, "font-size": 11, fill: "#16313a" }, "Net harvest (m³)"));
  s.append(svg("rect", { x: L + 130, y: H - 12, width: 10, height: 10, fill: "#f59e0b" }));
  s.append(svg("text", { x: L + 144, y: H - 3, "font-size": 11, fill: "#16313a" }, "Demand (m³)"));
  return s;
}

/* --------------------------------------------------------------- results */
let scene = null;
function kpi(v, label, sub) { return el("div", { class: "kpi" }, el("b", { text: v }), el("span", { text: label }), sub ? el("i", { text: sub }) : null); }

const PLAIN = {
  pit: "A recharge pit is a square hole packed with stones. Rain from your roof is cleaned and poured in, then slowly soaks down and refills the water under your land.",
  trench: "A recharge trench is a long, narrow ditch packed with stones. It works like a pit but spreads the water over a longer strip so more can soak in.",
  trench_with_well: "Your ground has hard clay on top, so water cannot soak in by itself. A stone-filled trench holds the water, and a narrow well in the middle carries it down to the sandy layer below.",
  dugwell: "You already have an open well. Cleaned roof water is piped into it so the well and the groundwater around it get refilled instead of the water running away.",
  tubewell: "You already have a borewell. Cleaned roof water is piped into it to top up the deep water layers.",
};

function plainSummary(r) {
  const rec = r.recommendation, run = r.runoff, litres = Math.round(run.gross_m3_per_year * 1000).toLocaleString("en-IN");
  const rech = rec.components.find((c) => c.type === "recharge"), stor = rec.components.find((c) => c.type === "storage");
  let t = `In a normal year about ${litres} litres of rain falls on your roof. `;
  if (rech && stor) t += `We suggest keeping some in a ${stor.size_m3} m³ tank for daily use, and sending the overflow into a ${rech.name.toLowerCase()} to refill the groundwater.`;
  else if (rech) t += `We suggest sending it into a ${rech.name.toLowerCase()} so it refills the groundwater instead of running down the drain.`;
  else if (stor) t += `We suggest saving it in a ${stor.size_m3} m³ tank and using it at home.`;
  else t += "With the details given, no structure could be recommended.";
  return t;
}

function flowBar(f) {
  const total = Math.max(0.0001, f.gross);
  const seg = [["loss", f.first_flush_loss, "Thrown away"], ["tank", f.used_from_tank, "Used at home"], ["rech", f.to_recharge, "Refills groundwater"], ["spill", f.spilled, "Overflow"]]
    .filter((x) => x[1] > 0.005);
  const bar = el("div", { class: "flow", role: "img", "aria-label": "Where the harvested water goes" },
    seg.map(([cls, v, name]) => el("div", { class: cls, style: `flex:${v}`, title: `${name}: ${fmt(v)} m³`, text: v / total > 0.12 ? `${Math.round((100 * v) / total)}%` : "" })));
  const key = el("div", { class: "key" }, seg.map(([cls, v, name]) => {
    const col = { loss: "#94a3b8", tank: "#f59e0b", rech: "#0a84ff", spill: "#cbd5e1" }[cls];
    const i = el("i"); i.style.background = col;
    return el("span", {}, i, `${name} ${fmt(v)} m³`);
  }));
  return el("div", {}, bar, key);
}

function sceneConfig(r) {
  const rec = r.recommendation;
  const rech = rec.components.find((c) => c.type === "recharge");
  const stor = rec.components.find((c) => c.type === "storage");
  return {
    structure: rech ? { key: rech.key, dimensions: rech.dimensions || {} } : null,
    tank: stor ? stor.dimensions : null,
    soil: r.inputs.soil, waterLevel: r.inputs.water_level_m, depthPerm: r.inputs.depth_to_permeable_m,
    roofType: r.inputs.roof_type, grossM3: r.runoff.gross_m3_per_year,
  };
}

function render(data) {
  const r = data.result, run = r.runoff, dem = r.demand, rec = r.recommendation, flow = rec.annual_flow_m3;
  const box = $("results");
  if (scene) { scene.destroy(); scene = null; }
  box.replaceChildren();
  $("placeholder").hidden = true;
  const add = (n) => { n.classList.add("reveal"); box.append(n); return n; };

  add(el("div", { class: "reco" },
    el("small", { text: "Recommended for this site" }),
    el("strong", { text: rec.summary }),
    el("p", { text: plainSummary(r) })));

  add(el("div", { class: "kpis" },
    kpi(`${fmt(run.gross_m3_per_year)} m³`, "water from your roof each year", `${fmt(run.gross_litres_per_year, 0)} litres`),
    kpi(`${fmt(run.net_m3_per_year)} m³`, "usable after the first dirty rain is thrown away"),
    kpi(dem.coverage_gross_pct == null ? "-" : `${fmt(dem.coverage_gross_pct, 0)}%`, "of the household's yearly water need", dem.rating === "high" ? "high potential" : dem.rating === "moderate" ? "moderate potential" : dem.rating === "low" ? "low potential" : ""),
    kpi(`${fmt(flow.to_recharge)} m³`, "refilling groundwater each year")));

  /* 3D stage */
  const cfg = sceneConfig(r);
  if (cfg.structure || cfg.tank) {
    const host = el("div");
    const auto = el("button", { class: "chip", type: "button", text: "Pause spin" });
    const gl = el("button", { class: "chip", type: "button", text: "See-through ground" });
    const reset = el("button", { class: "chip", type: "button", text: "Reset view" });
    const stage = el("div", { class: "stage" },
      el("div", { class: "bar" }, el("div", { class: "t", text: "How it works, in 3D" }), el("div", { class: "tools" }, auto, gl, reset)),
      host, el("div", { class: "drag", text: "Drag to rotate" }));
    add(stage);
    scene = RTScene.mount(host, cfg);
    auto.addEventListener("click", () => { const on = scene.setAuto(!scene.isAuto()); auto.textContent = on ? "Pause spin" : "Spin"; });
    gl.addEventListener("click", () => { const solid = scene.toggleGround(); gl.textContent = solid ? "See-through ground" : "Solid ground"; });
    reset.addEventListener("click", () => scene.reset());

    const rc = rec.components.find((c) => c.type === "recharge");
    const sc = rec.components.find((c) => c.type === "storage");
    add(el("div", { class: "card" }, el("h2", { text: "What you are looking at" }),
      rc ? el("p", { class: "plain", text: PLAIN[rc.key] || "" }) : null,
      sc ? el("p", { class: "plain", text: "A buried storage tank keeps clean rainwater for flushing, washing and gardening. It is sized so it fills during the rains and is used up through the dry months." }) : null,
      el("ul", { class: "legend" }, scene.legend.map((l) => el("li", {}, el("span", { class: "num", text: l.n }), el("div", {}, el("b", { text: l.title }), el("p", { text: l.text })))))));
  }

  /* size facts */
  for (const c of rec.components) {
    const dim = c.dimensions || {};
    let facts = [];
    if (c.type === "storage") facts = [[`${c.size_m3} m³`, "tank capacity"], [`${dim.side_m} × ${dim.side_m} × ${dim.depth_m} m`, "approx. size"], [`${dim.days_of_demand} days`, "of household use"]];
    else if (dim.unit_length_m) facts = [[`${dim.unit_width_m} × ${dim.unit_depth_m} × ${dim.unit_length_m} m`, "width × depth × length"], [`${dim.units}`, dim.units > 1 ? "units needed" : "unit needed"], [`${fmt(c.footprint_m2)} m²`, "ground space used"]];
    else if (dim.settling_tank_m3) facts = [[`${dim.settling_tank_m3} m³`, "settling tank"], [`${dim.filter_area_m2} m²`, "filter area"], [`${fmt(c.footprint_m2)} m²`, "ground space used"]];
    add(el("div", { class: "card" }, el("h2", { text: `${c.name}: size` }),
      el("div", { class: "facts" }, facts.map(([v, l]) => el("div", { class: "fact" }, el("b", { text: v }), el("span", { text: l })))),
      el("ul", { class: "spec" }, c.spec.map((t) => el("li", { text: t }))),
      c.notes ? c.notes.map((n) => el("p", { class: "hint", text: n })) : null));
  }
  if (rec.common_parts.length) {
    add(el("div", { class: "card" }, el("h2", { text: "Parts every system needs" }),
      el("ul", { class: "spec" }, rec.common_parts.map((t) => el("li", { text: t })))));
  }

  add(el("div", { class: "card" },
    el("h2", { text: "Where the water goes each year" }),
    flowBar(Object.assign({ gross: flow.gross }, flow)),
    el("p", { class: "hint", text: `Rainfall ${fmt(r.rainfall.annual_mm, 0)} mm × roof ${fmt(r.inputs.roof_area_m2)} m² × collection factor ${run.coefficient} (${run.coefficient_basis}) = ${fmt(run.gross_m3_per_year)} m³. ` +
      (dem.annual_m3 > 0 ? `Household need: ${fmt(dem.annual_m3)} m³ a year.` : "") }),
    monthlyChart(r.monthly),
    el("p", { class: "hint", text: `Rainfall source: ${r.rainfall.source}. ${r.rainfall.source_note || ""}` })));

  const ds = r.design_storm;
  add(el("div", { class: "card" },
    el("h2", { text: "Why this size?" }),
    el("p", { class: "hint", text: `We plan for a heavy shower of ${ds.intensity_mm_hr} mm/h lasting ${ds.retention_min} minutes (${r.rainfall.design_intensity_basis}). That puts about ${fmt(ds.runoff_volume_m3, 2)} m³ of water into the structure, which needs about ${fmt(ds.required_filled_volume_m3, 2)} m³ of stone-filled space at ${Math.round(ds.void_ratio * 100)}% gaps.` +
      (run.peak_day_runoff_m3 != null ? ` The wettest day on record would give about ${fmt(run.peak_day_runoff_m3)} m³ of runoff.` : "") }),
    el("details", {}, el("summary", { text: "Other options we checked" }),
      ...r.recharge.structures.map((s) => el("div", { class: "opt" },
        el("strong", { text: s.name }),
        el("span", { class: "pill " + (s.feasible ? "ok" : "no"), text: s.feasible ? "possible" : "not suitable" }),
        s.feasible ? el("div", { class: "why", text: s.spec[0] }) : el("div", { class: "why", text: s.reasons.join("; ") }))))));

  if (r.storage.applicable) {
    const st = r.storage;
    add(el("div", { class: "card" }, el("h2", { text: "About the storage tank" }),
      el("p", { class: "hint", text: `A ${st.recommended_m3} m³ tank (${st.recommended_days_of_demand} days of use) would supply about ${fmt(st.served_m3_per_year)} m³ a year (${fmt(st.served_pct_of_demand, 0)}% of the household need). ` +
        `Storing enough to last the whole dry season would take ${st.full_reliability_tank_m3} m³ (${st.full_reliability_days_of_demand} days), which is usually impractical. ${st.basis}` })));
  }

  const notes = el("div", {});
  for (const g of r.regulation) notes.append(el("div", { class: g.level === "required" ? "req" : "warn", text: g.text }));
  for (const w of r.warnings) notes.append(el("div", { class: "warn", text: w }));
  add(notes);

  add(el("div", { class: "actions" },
    el("a", { class: "btn", href: `/report/${data.id}`, target: "_blank", rel: "noopener", text: "📄 Open printable report" })));
  box.hidden = false;
  box.scrollIntoView({ behavior: "smooth", block: "start" });
}

/* ------------------------------------------------------------------ form */
function payload() {
  return {
    site_name: $("site_name").value.trim(),
    lat: num("lat"), lon: num("lon"),
    roof_area_m2: num("roof_area"), roof_type: $("roof_type").value,
    open_space_m2: num("open_space") ?? 0,
    persons: Math.round(num("persons") ?? 0), lpcd: num("lpcd") ?? 120,
    soil: $("soil").value, depth_to_permeable_m: num("depth_perm"), water_level_m: num("water_level"),
    existing_well: $("existing_well").value, purpose: $("purpose").value,
    plot_area_m2: num("plot_area"), rainfall_annual_mm: num("rain_override"),
  };
}
function showError(msg) { const e = $("error"); e.textContent = msg; e.hidden = !msg; }

async function submit(ev) {
  ev.preventDefault();
  showError("");
  const p = payload();
  if (!p.roof_area_m2 || p.roof_area_m2 <= 0) return showError("Enter the roof area in square metres (or draw the roof on the map).");
  if ((p.lat == null || p.lon == null) && p.rainfall_annual_mm == null) return showError("Set the location (GPS, map or coordinates) or type the annual rainfall.");
  $("go").disabled = true; $("go").textContent = "Calculating...";
  try {
    const r = await fetch("/api/assess", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(p) });
    const d = await r.json();
    if (!r.ok) throw new Error(Array.isArray(d.detail) ? d.detail.map((x) => `${(x.loc || []).slice(-1)[0]}: ${x.msg}`).join("; ") : d.detail || "Request failed");
    render(d);
    loadHistory();
  } catch (err) {
    showError(err.message);
  } finally {
    $("go").disabled = false; $("go").textContent = "Assess this site";
  }
}

async function loadHistory() {
  try {
    const items = await (await fetch("/api/assessments?limit=10")).json();
    const h = $("history");
    if (!items.length) { h.textContent = "Nothing yet."; return; }
    h.replaceChildren(...items.map((it) => el("div", { class: "hist-item", onclick: () => openOld(it.id) },
      el("div", {}, el("strong", { text: it.site_name || `Assessment ${it.id}` }), el("br"), el("small", { text: `${it.roof_area_m2} m² · ${it.recommendation}` })),
      el("div", {}, el("small", { text: `${fmt(it.gross_m3_per_year)} m³/yr` })))));
  } catch (_) { /* history is optional */ }
}
async function openOld(id) {
  const d = await (await fetch(`/api/assessments/${id}`)).json();
  render({ id: d.id, result: d.result });
}

async function init() {
  initMap();
  try {
    const rules = await (await fetch("/api/rules")).json();
    $("roof_type").replaceChildren(...Object.entries(rules.roof_types).map(([k, v]) => el("option", { value: k, text: v })));
  } catch (_) {
    $("roof_type").replaceChildren(el("option", { value: "rcc", text: "RCC / concrete slab" }));
  }
  $("gps").addEventListener("click", useGps);
  $("draw").addEventListener("click", toggleDraw);
  $("clearpoly").addEventListener("click", clearPoly);
  $("lat").addEventListener("input", lookupRain);
  $("lon").addEventListener("input", lookupRain);
  $("soil").addEventListener("change", () => { $("permwrap").hidden = $("soil").value !== "impervious_top"; });
  $("form").addEventListener("submit", submit);
  loadHistory();
}
init();

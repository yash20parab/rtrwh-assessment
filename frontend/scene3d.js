"use strict";
/* Interactive 3D cutaway of a rainwater harvesting / recharge system.
   Dependency-free: a tiny orthographic 3D engine that paints sorted, shaded faces into an SVG.
   The ground is drawn as translucent glass so the buried parts are visible.
   Illustration only: proportions follow the real sizes loosely, not to scale.

   RTScene.mount(host, cfg) -> { legend, setAuto(bool), reset(), toggleGround(), destroy() }
   cfg = { structure:{key,dimensions}|null, tank:{capacity_m3,side_m,depth_m}|null,
           soil, waterLevel, depthPerm, roofType, grossM3 }                                  */
(function () {
  const NS = "http://www.w3.org/2000/svg";
  const GH = 150, HX = 200, HZ = 150, VS = 10;            // ground depth, half-extents, px per metre (depth)
  const VW = 640, VH = 556, SC = 1.1;
  const clamp = (v, a, b) => Math.min(b, Math.max(a, v));
  const norm = (v) => { const l = Math.hypot(v[0], v[1], v[2]); return [v[0] / l, v[1] / l, v[2] / l]; };
  const dot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
  const LIGHT = norm([-0.35, 0.85, 0.45]);
  const CENTER = [0, -18, 0];

  const C = {
    grass: [126, 178, 112], top: [150, 108, 70], sand: [219, 190, 140], clay: [158, 112, 96], rock: [142, 148, 160],
    water: [56, 160, 232], gravel: [186, 196, 210], sandF: [236, 213, 152], coal: [62, 66, 76], pipe: [228, 234, 242],
    glass: [196, 228, 248], wall: [250, 246, 238], door: [120, 84, 60], win: [150, 205, 240], silt: [128, 98, 72],
    metal: [150, 158, 170], brick: [190, 110, 84], dark: [30, 36, 48],
  };
  const ROOF = { rcc: [168, 172, 180], tiled: [200, 100, 66], metal_sheet: [118, 150, 188], asbestos_sheet: [196, 198, 194] };

  /* ------------------------------------------------------------ geometry */
  function box(x0, x1, y0, y1, z0, z1, color, o) {
    return Object.assign({ x0: Math.min(x0, x1), x1: Math.max(x0, x1), y0: Math.min(y0, y1), y1: Math.max(y0, y1),
      z0: Math.min(z0, z1), z1: Math.max(z0, z1), color, alpha: 1, stroke: "rgba(15,30,50,.28)", cull: true }, o || {});
  }
  function faces(b) {
    const { x0, x1, y0, y1, z0, z1 } = b;
    return [
      { k: "top", n: [0, 1, 0], v: [[x0, y1, z0], [x1, y1, z0], [x1, y1, z1], [x0, y1, z1]] },
      { k: "bot", n: [0, -1, 0], v: [[x0, y0, z0], [x0, y0, z1], [x1, y0, z1], [x1, y0, z0]] },
      { k: "front", n: [0, 0, 1], v: [[x0, y0, z1], [x0, y1, z1], [x1, y1, z1], [x1, y0, z1]] },
      { k: "back", n: [0, 0, -1], v: [[x0, y0, z0], [x1, y0, z0], [x1, y1, z0], [x0, y1, z0]] },
      { k: "right", n: [1, 0, 0], v: [[x1, y0, z0], [x1, y0, z1], [x1, y1, z1], [x1, y1, z0]] },
      { k: "left", n: [-1, 0, 0], v: [[x0, y0, z0], [x0, y1, z0], [x0, y1, z1], [x0, y0, z1]] },
    ];
  }
  function rotator(yaw, pitch) {
    const cy = Math.cos(yaw), sy = Math.sin(yaw), cp = Math.cos(pitch), sp = Math.sin(pitch);
    return (p) => {
      const x = p[0] * cy + p[2] * sy, z = -p[0] * sy + p[2] * cy, y = p[1];
      return [x, y * cp - z * sp, y * sp + z * cp];
    };
  }
  function shade(c, n) {
    const f = 0.56 + 0.44 * Math.max(0, dot(n, LIGHT));
    return `rgb(${Math.round(Math.min(255, c[0] * f))},${Math.round(Math.min(255, c[1] * f))},${Math.round(Math.min(255, c[2] * f))})`;
  }
  const f1 = (x) => x.toFixed(1);

  /* ------------------------------------------------------------ pipe helpers */
  function pipeBoxes(points, t) {
    const out = [];
    for (let i = 0; i < points.length - 1; i++) {
      let a = points[i], b = points[i + 1];
      // split where the pipe crosses ground level so the part above is drawn on top of the glass ground
      const cuts = (a[1] > 0 && b[1] < 0) || (a[1] < 0 && b[1] > 0) ? [a, [a[0], 0, a[2]], b] : [a, b];
      for (let j = 0; j < cuts.length - 1; j++) {
        const p = cuts[j], q = cuts[j + 1];
        const above = Math.max(p[1], q[1]) > 0.01;
        const bx = box(Math.min(p[0], q[0]) - t, Math.max(p[0], q[0]) + t, Math.min(p[1], q[1]) - t, Math.max(p[1], q[1]) + t,
          Math.min(p[2], q[2]) - t, Math.max(p[2], q[2]) + t, C.pipe, { alpha: 0.96 });
        out.push({ above, obj: { c: [(p[0] + q[0]) / 2, (p[1] + q[1]) / 2, (p[2] + q[2]) / 2], parts: [bx] } });
      }
    }
    return out;
  }
  function pathAt(points, lens, total, s) {
    let d = s % total;
    for (let i = 0; i < lens.length; i++) {
      if (d <= lens[i]) {
        const a = points[i], b = points[i + 1], u = lens[i] ? d / lens[i] : 0;
        return [a[0] + (b[0] - a[0]) * u, a[1] + (b[1] - a[1]) * u, a[2] + (b[2] - a[2]) * u];
      }
      d -= lens[i];
    }
    return points[points.length - 1];
  }

  /* ------------------------------------------------------------ world */
  function build(cfg) {
    const soil = cfg.soil || "permeable";
    const wlY = cfg.waterLevel != null ? clamp(cfg.waterLevel * VS, 48, GH - 28) : GH - 48;
    let dpY = null;
    if (soil === "impervious_top") dpY = cfg.depthPerm != null ? clamp(cfg.depthPerm * VS, 50, wlY - 12) : Math.min(wlY - 12, 95);

    const slabs = [];
    const add = (a, b, color, alpha) => slabs.push(box(-HX, HX, -b, -a, -HZ, HZ, color, { alpha, stroke: "rgba(255,255,255,.55)" }));
    if (soil === "impervious_top") { add(0, 16, C.top, 0.5); add(16, dpY, C.clay, 0.45); add(dpY, wlY, C.sand, 0.36); add(wlY, GH, C.water, 0.4); }
    else if (soil === "hard_rock") { add(0, 14, C.top, 0.5); add(14, wlY, C.rock, 0.45); add(wlY, GH, C.water, 0.4); }
    else { add(0, 18, C.top, 0.5); add(18, wlY, C.sand, 0.36); add(wlY, GH, C.water, 0.4); }

    const interior = [], above = [], particles = [], labels = [], legend = [];
    const roofColor = ROOF[cfg.roofType] || ROOF.rcc;
    let n = 0;
    const L = (title, text, anchor) => { n += 1; legend.push({ n, title, text }); labels.push({ p: anchor, n }); return n; };

    /* house, gutter and downpipe */
    above.push({ c: [-145, 30, -45], parts: [
      box(-185, -105, 0, 62, -85, -5, C.wall),
      box(-135, -120, 0, 34, -5.5, -4.5, C.door, { stroke: "rgba(0,0,0,.2)" }),
      box(-172, -152, 26, 46, -5.5, -4.5, C.win), box(-100.5, -99.5, 24, 44, -60, -40, C.win),
    ] });
    above.push({ c: [-145, 66, -45], parts: [box(-192, -98, 62, 70, -92, 2, roofColor)] });
    L("Your roof", `Every rain shower that lands on the roof is collected here. Over a year this adds up to about ${Math.round(cfg.grossM3 || 0).toLocaleString("en-IN")} m³ (${Math.round((cfg.grossM3 || 0) * 1000).toLocaleString("en-IN")} litres).`, [-150, 72, -45]);

    /* water path: roof -> downpipe -> settling tank -> filter -> (tank) -> structure */
    const structure = cfg.structure, tank = cfg.tank;
    const key = structure ? structure.key : null;
    const dim = structure ? structure.dimensions || {} : {};
    const both = !!(structure && tank);
    const px = tank ? clamp((tank.side_m || 1.5) * 30, 44, 100) : 0;
    const tankDepth = tank ? clamp((tank.depth_m || 2) * 26, 46, 84) : 0;

    let inletX = 62, inletZ = 55;                         // where the cleaned water enters the structure
    const pts = [[-102, 66, -2], [-102, -20, -2], [-102, -20, 55], [-70, -20, 55], [-30, -20, 55], [-20, -20, 55], [20, -20, 55]];
    let tankBox = null;
    if (tank) {
      const tz = both ? 108 : 55, tx0 = both ? 38 : 60;
      tankBox = { x0: tx0, x1: tx0 + px, z0: tz - px / 2, z1: tz + px / 2, y0: -(tankDepth + 10), y1: -10 };
      if (both) { pts.push([30, -20, 55], [30, -20, tz], [tx0, -20, tz]); inletX = tx0 + px + 40; inletZ = 28; }
      else pts.push([tx0, -20, 55]);
    }
    if (structure && !tank) pts.push([inletX, -20, inletZ]);
    if (both) { const tz = 108; pts.push([tankBox.x1, -20, tz], [inletX - 14, -20, tz], [inletX - 14, -20, inletZ], [inletX, -20, inletZ]); }

    for (const seg of pipeBoxes(pts, 2.6)) (seg.above ? above : interior).push(seg.obj);
    L("Downpipe & pipes", "The downpipe carries roof water down and into a buried pipe. The very first rain of each shower washes dust and bird droppings off the roof, so a small diverter throws that first bit away.", [-102, 34, -2]);

    /* settling tank */
    interior.push({ c: [-50, -30, 55], parts: [
      box(-69, -31, -55, -44, 36, 74, C.silt), box(-69, -31, -44, -16, 36, 74, C.water, { alpha: 0.7 }),
      box(-70, -30, -56, -6, 35, 75, C.glass, { alpha: 0.28, stroke: "rgba(255,255,255,.8)" }),
    ] });
    L("Settling tank", "Muddy water rests here. Silt and sand sink to the bottom so they cannot clog the filter or the ground.", [-50, -6, 55]);

    /* filter */
    interior.push({ c: [0, -30, 55], parts: [
      box(-19, 19, -55, -42, 41, 69, C.gravel, { pattern: "gravel" }), box(-19, 19, -42, -28, 41, 69, C.sandF, { pattern: "sand" }),
      box(-19, 19, -28, -14, 41, 69, C.coal, { pattern: "sand" }),
      box(-20, 20, -56, -6, 40, 70, C.glass, { alpha: 0.26, stroke: "rgba(255,255,255,.8)" }),
    ] });
    L("Filter", "Layers of gravel, sand and charcoal clean the water as it trickles through, like a giant coffee filter.", [0, -6, 55]);

    /* the recharge structure */
    const seep = [];
    let structCenter = [inletX + 40, -20, inletZ];
    if (structure) {
      const wpx = clamp((dim.unit_width_m || 1) * 26, 24, 52);
      const dpx = clamp((dim.unit_depth_m || 2) * 22, 30, 62);
      const lpx = clamp((dim.unit_length_m || 3) * (key === "pit" ? 22 : 9), 40, 124);
      const unitsN = Math.max(1, dim.units || 1), shown = Math.min(unitsN, 3);
      const gap = 14;
      if (key === "pit" || key === "trench" || key === "trench_with_well") {
        const total = shown * wpx + (shown - 1) * gap;
        let z = inletZ - total / 2;
        for (let i = 0; i < shown; i++) {
          const x0 = inletX, x1 = Math.min(HX - 10, inletX + lpx), z0 = z, z1 = z + wpx;
          interior.push({ c: [(x0 + x1) / 2, -dpx / 2, (z0 + z1) / 2], parts: [
            box(x0, x1, -dpx, -3, z0, z1, C.gravel, { pattern: "gravel", stroke: "rgba(15,30,50,.35)" }),
          ] });
          if (key === "trench_with_well") {
            const wy = dpY != null ? dpY - 4 : clamp((dim.well_depth_m || 10) * VS, 60, GH - 20);
            const wx = (x0 + x1) / 2, wz = (z0 + z1) / 2;
            interior.push({ c: [wx, -wy / 2, wz], parts: [
              box(wx - 6, wx + 6, -wy, -dpx, wz - 6, wz + 6, C.metal, { alpha: 0.85 }),
              box(wx - 9, wx + 9, -wy, -wy + 26, wz - 9, wz + 9, C.sandF, { pattern: "sand", alpha: 0.8 }),
            ] });
            seep.push({ x: wx, z: wz, from: dpx, to: wy, spread: 0 });
          } else {
            seep.push({ x: (x0 + x1) / 2, z: (z0 + z1) / 2, from: dpx, to: wlY - 6, spread: Math.min(wpx, 30) / 2 });
          }
          z += wpx + gap;
        }
        structCenter = [inletX + Math.min(lpx, HX - 10 - inletX) / 2, -3, inletZ];
        const m = (v) => (Math.round(v * 100) / 100).toString();
        const dimText = `${m(dim.unit_width_m)} × ${m(dim.unit_depth_m)} × ${m(dim.unit_length_m)} m` + (unitsN > 1 ? `  ×${unitsN}` : "");
        labels.push({ p: [structCenter[0], 46, structCenter[2]], text: dimText });
        const what = key === "pit" ? "A pit dug into the ground and packed with gravel and stones. Clean roof water trickles in and slowly soaks down to refill the groundwater."
          : key === "trench" ? "A long, narrow ditch packed with gravel. It spreads the clean water along a wider strip of ground so it soaks in faster."
          : "A gravel trench with a narrow well in its middle. The top layer of ground is clay that blocks water, so the well carries it straight down to the sandy layer underneath.";
        L(key === "pit" ? "Recharge pit" : key === "trench" ? "Recharge trench" : "Trench with recharge well", what, [structCenter[0], -3, structCenter[2]]);
      } else if (key === "dugwell") {
        const wd = clamp(wlY + 26, 70, GH - 8);
        const x0 = inletX, x1 = inletX + 44, z0 = inletZ - 22, z1 = inletZ + 22;
        interior.push({ c: [(x0 + x1) / 2, -wd / 2, inletZ], parts: [
          box(x0 + 5, x1 - 5, -wd, -wlY, z0 + 5, z1 - 5, C.water, { alpha: 0.8 }),
          box(x0, x1, -wd, -2, z0, z1, C.brick, { alpha: 0.42, stroke: "rgba(255,255,255,.6)" }),
        ] });
        const rim = (a, b, c2, d2) => box(a, b, 0, 10, c2, d2, C.brick);
        above.push({ c: [(x0 + x1) / 2, 5, inletZ], parts: [rim(x0, x1, z0, z0 + 6), rim(x0, x1, z1 - 6, z1), rim(x0, x0 + 6, z0, z1), rim(x1 - 6, x1, z0, z1)] });
        seep.push({ x: (x0 + x1) / 2, z: inletZ, from: 20, to: wlY, spread: 8 });
        structCenter = [(x0 + x1) / 2, 10, inletZ];
        L("Your existing open well", "Cleaned roof water is piped into your own dugwell, which acts as the doorway to refill the groundwater around it.", [structCenter[0], 12, structCenter[2]]);
      } else if (key === "tubewell") {
        const wd = GH - 10, wx = inletX + 8;
        interior.push({ c: [wx, -wd / 2, inletZ], parts: [
          box(wx - 13, wx + 13, -wd, -2, inletZ - 13, inletZ + 13, C.glass, { alpha: 0.2, stroke: "rgba(255,255,255,.5)" }),
          box(wx - 5, wx + 5, -wd, -2, inletZ - 5, inletZ + 5, C.metal),
          box(wx - 6, wx + 6, -wd, -wd + 34, inletZ - 6, inletZ + 6, C.sandF, { pattern: "sand" }),
        ] });
        above.push({ c: [wx, 8, inletZ], parts: [box(wx - 8, wx + 8, 0, 16, inletZ - 8, inletZ + 8, C.metal)] });
        seep.push({ x: wx, z: inletZ, from: 20, to: wd - 20, spread: 0 });
        structCenter = [wx, 16, inletZ];
        L("Your existing tubewell", "Filtered roof water is sent down the borewell to the deep water-bearing layers, topping them up.", [wx, 18, inletZ]);
      }
    }

    /* storage tank */
    if (tank) {
      const tz = both ? 108 : 55, cap = Math.round((tank.capacity_m3 || 0) * 10) / 10;
      const fill = 0.66, ty0 = tankBox.y0, ty1 = tankBox.y1, wy = ty0 + (ty1 - ty0) * fill;
      interior.push({ c: [(tankBox.x0 + tankBox.x1) / 2, (ty0 + ty1) / 2, tz], parts: [
        box(tankBox.x0 + 2, tankBox.x1 - 2, ty0 + 2, wy, tankBox.z0 + 2, tankBox.z1 - 2, C.water, { alpha: 0.78 }),
        box(tankBox.x0, tankBox.x1, ty0, ty1, tankBox.z0, tankBox.z1, C.glass, { alpha: 0.3, stroke: "rgba(255,255,255,.85)" }),
      ] });
      above.push({ c: [(tankBox.x0 + tankBox.x1) / 2, 2, tz], parts: [box(tankBox.x0 + px / 2 - 9, tankBox.x0 + px / 2 + 9, 0, 4, tz - 9, tz + 9, C.metal)] });
      L("Storage tank", `A buried tank keeps about ${cap} m³ of clean rainwater for use at home (flushing, washing, gardening)${both ? ". When it is full, the overflow goes on to the soak-away structure so nothing is wasted" : ""}.`, [(tankBox.x0 + tankBox.x1) / 2, 4, tz]);
    }

    /* water table plane + label */
    const planeY = -wlY;
    L("Water table", cfg.waterLevel != null ? `The underground water level, about ${cfg.waterLevel} m below the ground here. Recharge tops this up so wells and borewells stay full for longer.` : "The underground water level. Recharge tops this up so wells and borewells stay full for longer. Its depth was not entered, so it is drawn at a typical depth.", [HX - 40, planeY, HZ - 30]);

    /* soil layer note (not a numbered item) */
    const soilText = soil === "impervious_top" ? "Clay layer (water cannot pass), sandy layer below" : soil === "hard_rock" ? "Solid rock (little room for water)" : "Soil that water soaks into easily";
    labels.push({ p: [-HX + 8, -30, HZ], text: soilText, left: true });

    /* flowing-water path (particles) */
    const route = [[-150, 71, -45], [-102, 71, -2]].concat(pts);
    const lens = [];
    let total = 0;
    for (let i = 0; i < route.length - 1; i++) { const d = Math.hypot(route[i + 1][0] - route[i][0], route[i + 1][1] - route[i][1], route[i + 1][2] - route[i][2]); lens.push(d); total += d; }

    return { slabs, interior, above, particles, labels, legend, route, lens, total, seep, wlY, planeY, roofBounds: [-185, -110, -85, -10] };
  }

  /* ------------------------------------------------------------ mount */
  function mount(host, cfg) {
    const world = build(cfg);
    const reduce = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    const svg = document.createElementNS(NS, "svg");
    svg.setAttribute("viewBox", `0 0 ${VW} ${VH}`);
    svg.setAttribute("class", "scene3d");
    svg.setAttribute("role", "img");
    svg.setAttribute("aria-label", "Interactive 3D cutaway of the recommended rainwater harvesting system. Drag to rotate.");
    svg.innerHTML = `<defs>
      <pattern id="p-gravel" width="14" height="14" patternUnits="userSpaceOnUse"><circle cx="3" cy="4" r="2.6" fill="rgba(255,255,255,.55)"/><circle cx="10" cy="9" r="3.2" fill="rgba(40,50,70,.35)"/><circle cx="4" cy="11" r="1.8" fill="rgba(40,50,70,.3)"/></pattern>
      <pattern id="p-sand" width="8" height="8" patternUnits="userSpaceOnUse"><circle cx="2" cy="2" r="0.9" fill="rgba(0,0,0,.25)"/><circle cx="6" cy="6" r="0.9" fill="rgba(255,255,255,.4)"/></pattern>
      <radialGradient id="p-glow"><stop offset="0" stop-color="#bfe6ff"/><stop offset="1" stop-color="#bfe6ff" stop-opacity="0"/></radialGradient>
    </defs><g id="gA"></g><g id="gB"></g><g id="gP"></g><g id="gC"></g><g id="gD"></g><g id="gE"></g><g id="gL"></g>`;
    host.replaceChildren(svg);
    const gA = svg.querySelector("#gA"), gB = svg.querySelector("#gB"), gP = svg.querySelector("#gP"), gC = svg.querySelector("#gC"),
      gD = svg.querySelector("#gD"), gE = svg.querySelector("#gE"), gL = svg.querySelector("#gL");

    const home = { yaw: -0.62, pitch: 0.52 };
    let yaw = home.yaw, pitch = home.pitch, auto = !reduce, groundMul = 1, running = false, visible = true, destroyed = false, last = 0, idleUntil = 0;
    const clock = { t: 0 };
    const rnd = (() => { let s = 7; return () => { s = (s * 16807) % 2147483647; return s / 2147483647; }; })();
    const drops = Array.from({ length: 34 }, () => ({ x: -190 + rnd() * 95, z: -92 + rnd() * 90, ph: rnd() }));
    const flow = Array.from({ length: 16 }, (_, i) => i / 16);
    const seeps = [];
    for (const s of world.seep) for (let i = 0; i < 6; i++) seeps.push({ s, ph: rnd(), dx: (rnd() - 0.5) * 2, dz: (rnd() - 0.5) * 2 });

    function render() {
      const rot = rotator(yaw, pitch);
      const proj = (p) => { const q = rot([p[0] - CENTER[0], p[1] - CENTER[1], p[2] - CENTER[2]]); return [VW / 2 + q[0] * SC, VH / 2 - q[1] * SC, q[2]]; };
      const pathOf = (v) => "M" + v.map((p) => f1(p[0]) + "," + f1(p[1])).join("L") + "Z";

      function boxFaces(b, only, mulAlpha, wantFront) {
        const out = [];
        for (const f of faces(b)) {
          if (only && only.indexOf(f.k) < 0) continue;
          const n = rot(f.n), front = n[2] > 0.0001;
          if (wantFront != null && front !== wantFront) continue;
          if (wantFront == null && b.cull && !front) continue;
          const v = f.v.map(proj);
          const d = (v[0][2] + v[1][2] + v[2][2] + v[3][2]) / 4;
          const col = f.k === "top" && b.topColor ? b.topColor : b.color;
          let s = `<path d="${pathOf(v)}" fill="${shade(col, f.n)}" fill-opacity="${(((f.k === 'top' && b.topAlpha != null) ? b.topAlpha : b.alpha) * (mulAlpha || 1)).toFixed(2)}" stroke="${b.stroke}" stroke-width=".8" stroke-linejoin="round"/>`;
          if (b.pattern) s += `<path d="${pathOf(v)}" fill="url(#p-${b.pattern})" fill-opacity="${front ? 0.9 : 0.5}"/>`;
          out.push({ d, s });
        }
        return out;
      }
      const sortStr = (arr) => arr.sort((a, b) => a.d - b.d).map((x) => x.s).join("");
      function objects(list) {
        const withD = list.map((o) => ({ o, d: rot([o.c[0] - CENTER[0], o.c[1] - CENTER[1], o.c[2] - CENTER[2]])[2] })).sort((a, b) => a.d - b.d);
        let html = "";
        for (const { o } of withD) for (const part of o.parts) html += sortStr(boxFaces(part));
        return html;
      }

      /* ground: back faces first, glass front faces after the buried parts */
      const gTop = world.slabs[0];
      gTop.topColor = C.grass; gTop.topAlpha = 0.2;
      const back = [], front = [];
      world.slabs.forEach((b, i) => {
        const only = ["left", "right", "front", "back"].concat(i === 0 ? ["top"] : []).concat(i === world.slabs.length - 1 ? ["bot"] : []);
        back.push(...boxFaces(Object.assign({}, b, { cull: false }), only, groundMul, false));
        front.push(...boxFaces(Object.assign({}, b, { cull: false }), only, groundMul, true));
      });
      gA.innerHTML = sortStr(back);
      gB.innerHTML = objects(world.interior);

      /* water table plane */
      const y = world.planeY, pl = [[-HX, y, -HZ], [HX, y, -HZ], [HX, y, HZ], [-HX, y, HZ]].map(proj);
      gC.innerHTML = `<path d="${pathOf(pl)}" fill="rgb(70,170,240)" fill-opacity="${(0.28 * groundMul).toFixed(2)}" stroke="rgba(160,220,255,.9)" stroke-width="1.2" stroke-dasharray="6 5"/>` + sortStr(front);

      /* particles: seeping water and flowing water */
      let pHtml = "";
      const t = clock.t;
      for (const sp of seeps) {
        const u = (t * 0.22 + sp.ph) % 1, yy = -(sp.s.from + (sp.s.to - sp.s.from) * u);
        const p = proj([sp.s.x + sp.dx * sp.s.spread, yy, sp.s.z + sp.dz * sp.s.spread]);
        pHtml += `<circle cx="${f1(p[0])}" cy="${f1(p[1])}" r="2.2" fill="#9be3ff" fill-opacity="${(0.9 * (1 - u * 0.5)).toFixed(2)}"/>`;
      }
      gP.innerHTML = pHtml;

      gD.innerHTML = objects(world.above);

      let eHtml = "";
      const r = world.roofBounds;
      for (const d of drops) {
        const u = (t * 0.55 + d.ph) % 1, yy = 150 - u * 78;
        const a = proj([d.x + 0, yy, d.z]), b = proj([d.x, yy + 11, d.z]);
        eHtml += `<line x1="${f1(a[0])}" y1="${f1(a[1])}" x2="${f1(b[0])}" y2="${f1(b[1])}" stroke="#bfe4ff" stroke-width="1.6" stroke-linecap="round" stroke-opacity="${(0.35 + 0.5 * (1 - u)).toFixed(2)}"/>`;
      }
      for (const u0 of flow) {
        const s = (t * 46 + u0 * world.total) % world.total, q = pathAt(world.route, world.lens, world.total, s), p = proj(q);
        eHtml += `<circle cx="${f1(p[0])}" cy="${f1(p[1])}" r="6" fill="url(#p-glow)"/><circle cx="${f1(p[0])}" cy="${f1(p[1])}" r="2.6" fill="#e8f6ff"/>`;
      }
      // cloud
      const cl = proj([-150, 168, -45]);
      eHtml += `<g fill="#fff" fill-opacity=".92"><ellipse cx="${f1(cl[0])}" cy="${f1(cl[1])}" rx="46" ry="15"/><circle cx="${f1(cl[0] - 16)}" cy="${f1(cl[1] - 12)}" r="17"/><circle cx="${f1(cl[0] + 12)}" cy="${f1(cl[1] - 16)}" r="21"/></g>`;
      gE.innerHTML = eHtml;

      /* labels */
      let lHtml = "";
      for (const lb of world.labels) {
        const p = proj(lb.p);
        if (lb.n) {
          lHtml += `<g transform="translate(${f1(p[0])},${f1(p[1])})"><circle r="12" fill="#0a84ff" stroke="#fff" stroke-width="2"/><text y="4.5" text-anchor="middle" font-size="13" font-weight="700" fill="#fff">${lb.n}</text></g>`;
        } else {
          const w = lb.text.length * 6.6 + 18, x = lb.left ? p[0] : p[0] - w / 2;
          lHtml += `<g transform="translate(${f1(x)},${f1(p[1])})"><rect width="${f1(w)}" height="22" rx="11" fill="rgba(10,24,48,.72)" stroke="rgba(255,255,255,.35)"/><text x="${f1(w / 2)}" y="15" text-anchor="middle" font-size="11.5" font-weight="600" fill="#fff">${lb.text}</text></g>`;
        }
      }
      gL.innerHTML = lHtml;
    }

    function tick(ts) {
      if (destroyed) return;
      if (!last) last = ts;
      const dt = Math.min(0.05, (ts - last) / 1000);
      last = ts;
      clock.t += dt;
      if (auto && ts > idleUntil) yaw += dt * 0.16;
      render();
      if (visible && !reduce) requestAnimationFrame(tick); else running = false;
    }
    function start() { if (!running && !destroyed && !reduce) { running = true; last = 0; requestAnimationFrame(tick); } }
    render();

    /* drag to rotate (touch: horizontal only so the page can still scroll) */
    let drag = null;
    svg.style.touchAction = "pan-y";
    svg.addEventListener("pointerdown", (e) => { drag = { x: e.clientX, y: e.clientY, touch: e.pointerType === "touch" }; svg.setPointerCapture(e.pointerId); idleUntil = performance.now() + 5000; });
    svg.addEventListener("pointermove", (e) => {
      if (!drag) return;
      yaw += (e.clientX - drag.x) * 0.012;
      if (!drag.touch) pitch = clamp(pitch + (e.clientY - drag.y) * 0.006, 0.12, 1.2);
      drag.x = e.clientX; drag.y = e.clientY; idleUntil = performance.now() + 5000;
      if (reduce) render();
    });
    const end = () => { drag = null; };
    svg.addEventListener("pointerup", end); svg.addEventListener("pointercancel", end);

    const io = "IntersectionObserver" in window ? new IntersectionObserver((es) => { visible = es[0].isIntersecting; if (visible) start(); }, { threshold: 0.05 }) : null;
    if (io) io.observe(host); else start();
    start();

    return {
      legend: world.legend,
      setAuto(v) { auto = !!v && !reduce; return auto; },
      isAuto: () => auto,
      reset() { yaw = home.yaw; pitch = home.pitch; if (reduce) render(); },
      toggleGround() { groundMul = groundMul === 1 ? 0.35 : 1; if (reduce) render(); return groundMul === 1; },
      destroy() { destroyed = true; if (io) io.disconnect(); host.replaceChildren(); },
    };
  }

  window.RTScene = { mount };
})();

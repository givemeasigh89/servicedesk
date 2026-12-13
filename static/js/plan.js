// План помещения: зоны отделов, устройства, кабели до роутера. Чистый SVG, без библиотек.
// Координаты — в «клетках» (≈ 1 м). Всё, что не расставлено вручную, раскладывается само.
(function () {
  const host = document.getElementById("plan");
  if (!host) return;
  const D = JSON.parse(document.getElementById("plan-data").textContent);
  const NS = "http://www.w3.org/2000/svg";
  const svg = host.querySelector("svg");
  const card = host.querySelector(".plan-card");
  const bar = document.querySelector("[data-plan-bar]");

  // Размеры раскладки
  const R = 0.8, NR = 0.95;          // радиус значка устройства / сетевого
  const CW = 3.3, CH = 3.2;          // шаг сетки устройств в зоне
  const HEAD = 1.5, PAD = 0.6, GAP = 0.8;
  const TINTS = [
    ["#e4f1ec", "#a8cdbf", "#2f6656"], ["#f7efdc", "#dcc79a", "#7a5a17"],
    ["#e5eef8", "#adc6df", "#2d5478"], ["#f7e7e5", "#deb6b0", "#874038"],
    ["#ece8f6", "#c2b9dd", "#54468a"], ["#ebf1df", "#bccd9c", "#4b6224"],
  ];
  const STATUS = { repair: "#e0782a", reserve: "#97a6aa" };

  let deps = D.deps.map(z => ({ ...z }));
  let devs = D.devices.map(d => ({ ...d }));
  let W = D.w, H = D.h;
  let editing = false, dirty = false, showLinks = true, newSeq = 0;
  const byId = new Map(devs.map(d => [d.id, d]));
  const depById = () => new Map(deps.map(z => [z.id, z]));

  const el = (tag, attrs = {}, parent) => {
    const n = document.createElementNS(NS, tag);
    for (const k in attrs) n.setAttribute(k, attrs[k]);
    if (parent) parent.appendChild(n);
    return n;
  };
  const esc = s => String(s ?? "").replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
  const snap = (v, step) => Math.round(v / step) * step;
  const placed = o => o.x != null && o.y != null;
  const inside = (z, x, y) => x >= z.x && x <= z.x + z.w && y >= z.y && y <= z.y + z.h;

  // ---------- Автораскладка ----------
  function zoneSize(n) {
    const cols = Math.max(2, Math.min(5, Math.ceil(Math.sqrt(n * 1.6))));
    const rows = Math.max(1, Math.ceil(n / cols));
    return [PAD * 2 + cols * CW, HEAD + rows * CH + 0.2];
  }

  function layout() {
    const counts = new Map();
    devs.forEach(d => counts.set(d.dep, (counts.get(d.dep) || 0) + 1));
    const todo = deps.filter(z => !(placed(z) && z.w && z.h));
    todo.forEach(z => { [z.w, z.h] = zoneSize(counts.get(z.id) || 0); });

    const autoW = !W;
    if (autoW) {
      // Примерно квадратная сетка зон: 5 отделов → 3 в ряд.
      const perRow = Math.max(1, Math.ceil(Math.sqrt(deps.length * 1.3)));
      const widths = deps.map(z => z.w).sort((a, b) => b - a).slice(0, perRow);
      W = Math.max(16, Math.ceil(widths.reduce((s, w) => s + w + GAP, 0) - GAP + 2));
    }
    W = Math.max(W, ...deps.map(z => z.w + 2));
    // Новые зоны — полками под уже расставленными.
    let y = Math.max(1, ...deps.filter(placed).map(z => z.y + z.h + GAP));
    let x = 1, rowH = 0;
    todo.forEach(z => {
      if (x > 1 && x + z.w > W - 1) { x = 1; y += rowH + GAP; rowH = 0; }
      z.x = x; z.y = y; x += z.w + GAP; rowH = Math.max(rowH, z.h);
    });

    // Устройства без координат — в свободные клетки своей зоны.
    const zones = depById();
    devs.filter(d => !placed(d)).forEach(d => {
      const z = zones.get(d.dep);
      if (!z) return;
      for (let tries = 0; tries < 3; tries++) {
        const cols = Math.max(1, Math.floor((z.w - PAD * 2) / CW));
        const rows = Math.max(1, Math.floor((z.h - HEAD) / CH));
        for (let r = 0; r < rows && !placed(d); r++) {
          for (let c = 0; c < cols && !placed(d); c++) {
            const px = z.x + PAD + CW / 2 + c * CW, py = z.y + HEAD + R + 0.15 + r * CH;
            if (!devs.some(o => o !== d && placed(o) && Math.hypot(o.x - px, o.y - py) < 1.6)) { d.x = px; d.y = py; }
          }
        }
        if (placed(d)) break;
        z.h += CH;  // зона мала — подрастим
      }
    });

    const bottom = Math.max(...deps.map(z => z.y + z.h), ...devs.filter(placed).map(d => d.y + 2.2), 8);
    const right = Math.max(...deps.map(z => z.x + z.w), ...devs.filter(placed).map(d => d.x + 1.6), 0);
    H = Math.max(H || 0, Math.ceil(bottom + 1));
    W = autoW ? Math.max(16, Math.ceil(right + 1)) : Math.max(W, Math.ceil(right + 1));
  }

  // Устройства без отдела и без места — в «лоток» под планом.
  function trayItems() {
    return devs.filter(d => !placed(d));
  }

  // ---------- Связи ----------
  function chainOf(id) {
    const set = new Set();
    let cur = byId.get(id);
    while (cur && !set.has(cur.id)) { set.add(cur.id); cur = byId.get(cur.uplink); }
    return set;
  }
  function subtreeOf(id) {
    const set = new Set([id]);
    let grew = true;
    while (grew) {
      grew = false;
      devs.forEach(d => { if (set.has(d.uplink) && !set.has(d.id)) { set.add(d.id); grew = true; } });
    }
    return set;
  }
  const roots = () => devs.filter(d => d.net && !byId.has(d.uplink) && placed(d));

  // ---------- Подсети ----------
  // Сеть, которую устройство раздаёт вниз (своя подсеть или сквозная у свитча), и сеть, в которой оно стоит.
  const lanOf = (d, seen = new Set()) => d.subnet || netOf(d, seen);
  const netOf = (d, seen = new Set()) => {
    const up = byId.get(d.uplink);
    if (!up || seen.has(d.id)) return "";
    seen.add(d.id);
    return lanOf(up, seen);
  };
  const NET_COLORS = ["#0e8a8a", "#7b4fc9", "#d9771e", "#2f6fd6", "#c2417a", "#5b8a1f"];
  const netColor = new Map();
  devs.filter(d => d.subnet).sort((a, b) => netOf(a).length - netOf(b).length)
    .forEach(d => { if (!netColor.has(d.subnet)) netColor.set(d.subnet, NET_COLORS[netColor.size % NET_COLORS.length]); });
  const ipNum = s => { const p = /^(\d+)\.(\d+)\.(\d+)\.(\d+)$/.exec(s || ""); return p ? ((+p[1] << 24) | (+p[2] << 16) | (+p[3] << 8) | +p[4]) >>> 0 : null; };
  const inNet = (ip, cidr) => {
    const [base, bits] = (cidr || "").split("/"), a = ipNum(ip), b = ipNum(base);
    if (a == null || b == null) return null;
    const mask = +bits ? (~0 << (32 - +bits)) >>> 0 : 0;
    return ((a & mask) >>> 0) === ((b & mask) >>> 0);
  };
  // false — IP не из своей сети; null — проверить нечем
  const ipOk = d => { const n = netOf(d); return n && d.ip ? (inNet(d.ip, n) || (d.subnet ? inNet(d.ip, d.subnet) : false)) : null; };

  // ---------- Отрисовка ----------
  let trayPos = new Map();

  function render() {
    svg.textContent = "";
    trayPos = new Map();
    const rs = roots();
    const inetBottom = rs.length && rs.reduce((s, d) => s + d.y, 0) / rs.length > H / 2;
    const top = rs.length && !inetBottom ? -3.2 : -0.6;
    const below = inetBottom ? 3.2 : 0;

    const tray = trayItems();
    const perRow = Math.max(1, Math.floor((W - 2) / CW));
    const trayY = H + below + 1.6;
    tray.forEach((d, i) => trayPos.set(d.id, [1 + CW / 2 + (i % perRow) * CW, trayY + 1.3 + R + Math.floor(i / perRow) * CH]));
    const trayRows = Math.ceil(tray.length / perRow);
    const vbH = H - top + below + (trayRows ? 1.6 + 1.3 + trayRows * CH : 0.6);
    svg.setAttribute("viewBox", `-0.6 ${top} ${W + 1.2} ${vbH}`);
    svg.style.setProperty("--vbw", W + 1.2);
    svg.classList.toggle("no-links", !showLinks);

    const defs = el("defs", {}, svg);
    const pat = el("pattern", { id: "pl-dots", width: 1, height: 1, patternUnits: "userSpaceOnUse" }, defs);
    el("circle", { cx: 0.5, cy: 0.5, r: 0.045, fill: "#cfdbd9" }, pat);

    // Пол и стены
    el("rect", { x: 0, y: 0, width: W, height: H, rx: 0.5, class: "pl-floor" }, svg);
    el("rect", { x: 0, y: 0, width: W, height: H, rx: 0.5, fill: "url(#pl-dots)" }, svg);
    el("rect", { x: 0, y: 0, width: W, height: H, rx: 0.5, class: "pl-wall" }, svg);

    // Зоны отделов: сначала заливка, кабели, потом подписи — чтобы линии не резали названия.
    const zoneLayer = el("g", {}, svg);
    const linkLayer = el("g", { class: "pl-links" }, svg);
    const labelLayer = el("g", { class: "pz-labels" }, svg);
    deps.forEach((z, i) => {
      const [fill, stroke, ink] = TINTS[i % TINTS.length];
      const g = el("g", { class: "pz", "data-zone": z.id }, zoneLayer);
      el("rect", { x: z.x, y: z.y, width: z.w, height: z.h, rx: 0.35, fill, stroke, "stroke-width": 0.07, class: "pz-box" }, g);
      const n = devs.filter(d => d.dep === z.id).length;
      const room = Math.floor((z.w - 1.1 - (n ? String(n).length * 0.3 + 0.4 : 0)) / 0.38);
      const name = z.name.toUpperCase();
      const lg = el("g", { "data-zone": z.id, style: `--zf:${fill}` }, labelLayer);
      const t = el("text", { x: z.x + 0.55, y: z.y + 0.95, fill: ink, class: "pz-name" }, lg);
      t.textContent = name.length > room ? name.slice(0, Math.max(1, room - 1)) + "…" : name;
      if (name.length > room) el("title", {}, t).textContent = z.name;
      const c = el("text", { x: z.x + z.w - 0.5, y: z.y + 0.95, fill: ink, class: "pz-count", "text-anchor": "end" }, lg);
      c.textContent = n || "";
      if (editing) el("path", { d: `M${z.x + z.w - 0.9} ${z.y + z.h - 0.2} L${z.x + z.w - 0.2} ${z.y + z.h - 0.9} M${z.x + z.w - 0.55} ${z.y + z.h - 0.2} L${z.x + z.w - 0.2} ${z.y + z.h - 0.55}`, class: "pz-grip", "data-resize": z.id }, g);
      if (editing) el("rect", { x: z.x + z.w - 1.1, y: z.y + z.h - 1.1, width: 1.1, height: 1.1, class: "pz-hit", "data-resize": z.id }, g);
    });

    // Лоток «без места»
    if (tray.length) {
      el("rect", { x: 0, y: trayY, width: W, height: 1.3 + trayRows * CH, rx: 0.4, class: "pl-tray" }, svg);
      const t = el("text", { x: 0.55, y: trayY + 0.9, class: "pz-name pl-tray-t" }, svg);
      t.textContent = editing ? "НЕ РАССТАВЛЕНЫ — ПЕРЕТАЩИТЕ НА ПЛАН" : "НЕ РАССТАВЛЕНЫ НА ПЛАНЕ";
    }
    const pos = d => placed(d) ? [d.x, d.y] : trayPos.get(d.id);

    // Кабели
    const links = linkLayer;
    devs.forEach(d => {
      const up = byId.get(d.uplink);
      if (!up) return;
      const [x1, y1] = pos(up), [x2, y2] = pos(d);
      const my = (y1 + y2) / 2;
      const color = netColor.get(lanOf(up));  // цвет «жилы» — сеть, которая идёт по этому кабелю
      el("path", {
        d: `M${x1} ${y1} C${x1} ${my} ${x2} ${my} ${x2} ${y2}`,
        class: "pl-link" + (d.net ? " bb" : "") + (color ? " sn" : ""), "data-child": d.id,
        ...(color ? { style: `stroke:${color}` } : {}),
      }, links);
    });
    // Интернет — снаружи у ближней к роутеру стены (верх или низ)
    if (rs.length) {
      const label = "Интернет" + (D.provider ? " · " + D.provider.slice(0, 26) : "");
      const w = 2.2 + label.length * 0.29;
      const ix = Math.min(Math.max(rs.reduce((s, d) => s + d.x, 0) / rs.length, w / 2), W - w / 2);
      const iy = inetBottom ? H + 2.3 : -2.3, edge = inetBottom ? H + 1.6 : -1.6;
      rs.forEach(d => {
        const my = (edge + d.y) / 2;
        el("path", { d: `M${ix} ${edge} C${ix} ${my} ${d.x} ${my} ${d.x} ${d.y}`, class: "pl-link bb inet", "data-child": d.id }, links);
      });
      const g = el("g", { class: "pl-inet", transform: `translate(${ix} ${iy})` }, svg);
      el("rect", { x: -w / 2, y: -0.7, width: w, height: 1.4, rx: 0.7 }, g);
      el("use", { href: "#i-globe", x: -w / 2 + 0.35, y: -0.42, width: 0.84, height: 0.84 }, g);
      const t = el("text", { x: -w / 2 + 1.4, y: 0.19 }, g);
      t.textContent = label;
    }

    // Устройства
    devs.forEach(d => {
      const [x, y] = pos(d);
      const r = d.net ? NR : R;
      const g = el("g", { class: "pd" + (d.net ? " net" : "") + (d.foreign ? " foreign" : "") + " st-" + d.status, "data-dev": d.id, transform: `translate(${x} ${y})`, tabindex: 0, role: "button", "aria-label": d.name }, svg);
      el("circle", { r: r + 0.42, class: "pd-halo" }, g);
      el("circle", { r, class: "pd-dot" }, g);
      el("use", { href: "#i-" + d.icon, x: -r * 0.56, y: -r * 0.56, width: r * 1.12, height: r * 1.12, class: "pd-i" }, g);
      if (STATUS[d.status]) el("circle", { cx: r * 0.72, cy: -r * 0.72, r: 0.26, fill: STATUS[d.status], class: "pd-st" }, g);
      if (d.subnet && netColor.has(d.subnet)) el("circle", { r: r + 0.16, class: "pd-lan", style: `stroke:${netColor.get(d.subnet)}` }, g);
      if (ipOk(d) === false || (d.warn && d.warn.length)) {
        const wg = el("g", { class: "pd-bad", transform: `translate(${-r * 0.72} ${-r * 0.72})` }, g);
        el("circle", { r: 0.3 }, wg);
        el("text", { y: 0.16, "text-anchor": "middle" }, wg).textContent = "!";
      }
      const label = d.number || (d.name.length > 11 ? d.name.slice(0, 10) + "…" : d.name);
      const lw = label.length * (d.number ? 0.31 : 0.29) + 0.55;
      const lg = el("g", { class: d.number ? "pd-tag" : "pd-name", transform: `translate(0 ${r + 0.62})` }, g);
      el("rect", { x: -lw / 2, y: -0.42, width: lw, height: 0.84, rx: 0.12 }, lg);
      const t = el("text", { y: 0.2, "text-anchor": "middle" }, lg);
      t.textContent = label;
      el("title", {}, g).textContent = d.name + (d.number && !d.name.includes(d.number) ? " · " + d.number : "");
    });

    // Угол пола — поменять размер помещения
    if (editing) {
      el("path", { d: `M${W - 1.2} ${H + 0.35} L${W + 0.35} ${H + 0.35} L${W + 0.35} ${H - 1.2}`, class: "pl-grip" }, svg);
      el("rect", { x: W - 1.2, y: H - 1.2, width: 1.8, height: 1.8, class: "pz-hit", "data-floor": 1 }, svg);
    }
  }

  // ---------- Подсветка пути ----------
  function focus(id) {
    if (id == null) { svg.classList.remove("focus"); svg.querySelectorAll(".hot").forEach(n => n.classList.remove("hot")); return; }
    const d = byId.get(id);
    const set = new Set([...chainOf(id), ...(d.net ? subtreeOf(id) : [])]);
    svg.classList.add("focus");
    svg.querySelectorAll("[data-dev]").forEach(n => n.classList.toggle("hot", set.has(+n.dataset.dev)));
    svg.querySelectorAll(".pl-link").forEach(n => {
      const c = +n.dataset.child;
      n.classList.toggle("hot", set.has(c) && (set.has(byId.get(c).uplink) || n.classList.contains("inet")));
    });
  }

  // ---------- Карточка ----------
  function screenPos(x, y) {
    const m = svg.getScreenCTM(), hb = host.getBoundingClientRect();
    return [m.a * x + m.e - hb.left + host.scrollLeft, m.d * y + m.f - hb.top + host.scrollTop, m.a];
  }
  function openCard(html, x, y) {
    card.innerHTML = html;
    card.hidden = false;
    const [sx, sy, k] = screenPos(x, y);
    const cw = card.offsetWidth, ch = card.offsetHeight;
    let left = sx + k * 1.4, topY = sy - ch / 2;
    if (left + cw > host.scrollLeft + host.clientWidth - 8) left = sx - k * 1.4 - cw;
    topY = Math.min(Math.max(topY, host.scrollTop + 8), host.scrollTop + host.clientHeight - ch - 8);
    card.style.left = Math.max(8, left) + "px";
    card.style.top = topY + "px";
  }
  const closeCard = () => { card.hidden = true; focus(null); };
  const row = (k, v, copy) => v ? `<div class="pc-row"><span>${k}</span><b class="${copy ? "data copyable" : ""}"${copy ? ` data-copy="${esc(v)}" title="Скопировать"` : ""}>${esc(v)}</b></div>` : "";

  function chainHtml(d) {
    const items = [], seen = new Set([d.id]);
    let port = d.port, cur = byId.get(d.uplink);
    while (cur && !seen.has(cur.id)) {
      seen.add(cur.id);
      items.push(`<li>${esc(cur.name)}${port ? ` <small>порт ${esc(port)}</small>` : ""}${cur.foreign ? " <small>(чужое)</small>" : ""}</li>`);
      port = cur.port; cur = byId.get(cur.uplink);
    }
    if (!items.length) return d.net ? "" : `<div class="pc-chain"><span>Подключение не указано</span></div>`;
    return `<div class="pc-chain"><span>Путь по кабелю</span><ol>${items.join("")}<li class="inet">Интернет</li></ol></div>`;
  }

  function deviceCard(d) {
    const dep = depById().get(d.dep);
    openCard(`
      <div class="pc-head"><svg class="i"><use href="#i-${esc(d.icon)}"/></svg><b>${esc(d.name)}</b></div>
      <div class="pc-sub">${d.number ? `<span class="asset sm">${esc(d.number)}</span>` : ""}<span>${esc(d.type)}${dep ? " · " + esc(dep.name) : ""}</span></div>
      ${row("Клиент", d.client)}
      ${d.subnet ? row("Раздаёт сеть", d.subnet, true) : ""}
      ${d.ext ? `<div class="pc-row"><span>Внешний адрес</span><b><span class="data copyable" data-copy="${esc(d.ext)}" title="Скопировать">${esc(d.ext)}</span> <a href="${esc(d.ext_url)}" target="_blank" rel="noopener noreferrer">открыть</a></b></div>` : ""}
      ${netOf(d) ? `<div class="pc-row"><span>Сеть</span><b class="${ipOk(d) === false ? "warn-text" : ""}">${esc(netOf(d))}${ipOk(d) === false ? " — IP не из неё" : ""}</b></div>` : ""}
      ${row("Логин", d.login, true)}
      ${d.password ? `<div class="pc-row"><span>Пароль</span><b class="data copyable" data-copy="${esc(d.password)}" title="Скопировать">••••••••</b></div>` : ""}
      ${d.status !== "active" ? `<div class="pc-row"><span>Статус</span><b class="status s-${esc(d.status)}">${esc(d.status_label)}</b></div>` : ""}
      ${(d.warn || []).map(w => `<div class="pc-row"><span>Внимание</span><b class="warn-text">${esc(w)}</b></div>`).join("")}
      ${row("IP", d.ip, true)}${row("Тип IP", d.ipmode)}${row("Шлюз", d.gw, true)}${row("AnyDesk", d.anydesk, true)}${row("Frontol", d.frontol)}${row("Модель", d.model)}
      ${d.foreign ? row("Владелец", "Чужое — не трогаем") : ""}
      ${chainHtml(d)}
      <div class="pc-actions"><a class="btn btn-primary btn-sm" href="${esc(d.url)}">Открыть</a>${D.can_edit ? `<a class="btn btn-sm" href="${esc(d.edit)}">Изменить</a>` : ""}</div>`,
    ...(placed(d) ? [d.x, d.y] : trayPos.get(d.id)));
  }
  function zoneCard(z, x, y) {
    const n = devs.filter(d => d.dep === z.id).length;
    const add = typeof z.id === "number" && D.can_edit;
    openCard(`
      <div class="pc-head"><b>${esc(z.name)}</b></div>
      <div class="pc-sub"><span>${n ? n + " устр." : "Пока пусто"}</span></div>
      <div class="pc-actions">${add ? `<a class="btn btn-primary btn-sm" href="${esc(D.add_url)}&department=${z.id}">+ Устройство сюда</a>` : ""}
      ${typeof z.id === "number" ? `<a class="btn btn-sm" href="${esc(D.list_url)}&department=${z.id}">Списком</a>` : ""}</div>`, x, y);
  }

  // ---------- Указатель ----------
  const toUnits = e => {
    const p = svg.createSVGPoint();
    p.x = e.clientX; p.y = e.clientY;
    return p.matrixTransform(svg.getScreenCTM().inverse());
  };
  let drag = null;

  svg.addEventListener("pointerdown", e => {
    if (!editing || e.button !== 0) return;
    const p = toUnits(e);
    const devEl = e.target.closest("[data-dev]");
    const rz = e.target.closest("[data-resize]");
    const floor = e.target.closest("[data-floor]");
    const zoneEl = e.target.closest("[data-zone]");
    if (devEl) {
      const d = byId.get(+devEl.dataset.dev);
      const [x, y] = placed(d) ? [d.x, d.y] : trayPos.get(d.id);
      drag = { kind: "dev", d, dx: p.x - x, dy: p.y - y };
    } else if (rz) {
      const z = depById().get(isNaN(+rz.dataset.resize) ? rz.dataset.resize : +rz.dataset.resize);
      drag = { kind: "size", z, w: z.w - p.x, h: z.h - p.y };
    } else if (floor) {
      drag = { kind: "floor", w: W - p.x, h: H - p.y };
    } else if (zoneEl) {
      const id = zoneEl.dataset.zone;
      const z = depById().get(isNaN(+id) ? id : +id);
      const riders = devs.filter(d => placed(d) && inside(z, d.x, d.y)).map(d => [d, d.x - z.x, d.y - z.y]);
      drag = { kind: "zone", z, dx: p.x - z.x, dy: p.y - z.y, riders };
    } else return;
    e.preventDefault();
    svg.setPointerCapture(e.pointerId);
    svg.classList.add("dragging");
  });

  svg.addEventListener("pointermove", e => {
    if (!drag) return;
    const p = toUnits(e);
    if (drag.kind === "dev") {
      drag.d.x = snap(Math.min(Math.max(p.x - drag.dx, 0.6), W - 0.6), 0.25);
      drag.d.y = snap(Math.min(Math.max(p.y - drag.dy, 0.6), H + 30), 0.25);
    } else if (drag.kind === "zone") {
      const z = drag.z;
      z.x = snap(Math.min(Math.max(p.x - drag.dx, 0), W - z.w), 0.5);
      z.y = snap(Math.min(Math.max(p.y - drag.dy, 0), H - z.h), 0.5);
      drag.riders.forEach(([d, ox, oy]) => { d.x = z.x + ox; d.y = z.y + oy; });
    } else if (drag.kind === "size") {
      drag.z.w = snap(Math.min(Math.max(p.x + drag.w, 3), W - drag.z.x), 0.5);
      drag.z.h = snap(Math.min(Math.max(p.y + drag.h, 2.5), H - drag.z.y), 0.5);
    } else if (drag.kind === "floor") {
      const minW = Math.max(8, ...deps.map(z => z.x + z.w), ...devs.filter(placed).map(d => d.x + 1));
      const minH = Math.max(6, ...deps.map(z => z.y + z.h));
      W = Math.round(Math.min(Math.max(p.x + drag.w, minW), 200));
      H = Math.round(Math.min(Math.max(p.y + drag.h, minH), 200));
    }
    setDirty();
    render();
  });

  const endDrag = () => {
    if (!drag) return;
    if (drag.kind === "dev") {
      const d = drag.d;
      if (d.y > H - 0.4) { d.x = d.y = null; }  // утащили обратно в лоток
      else {
        // В зону другого отдела — сменится отдел (сервер запишет в историю).
        const z = deps.filter(z => inside(z, d.x, d.y)).sort((a, b) => a.w * a.h - b.w * b.h)[0];
        if (z && z.id !== d.dep) { d.dep = z.id; toast(`«${d.name}» → ${z.name}. Отдел сменится при сохранении.`); }
      }
    }
    drag = null;
    svg.classList.remove("dragging");
    render();
  };
  svg.addEventListener("pointerup", endDrag);
  svg.addEventListener("pointercancel", endDrag);

  // Просмотр: клики и наведение
  svg.addEventListener("click", e => {
    if (editing) return;
    const devEl = e.target.closest("[data-dev]");
    if (devEl) { const id = +devEl.dataset.dev; focus(id); deviceCard(byId.get(id)); return; }
    const zoneEl = e.target.closest("[data-zone]");
    if (zoneEl) {
      const z = depById().get(+zoneEl.dataset.zone);
      const p = toUnits(e);
      focus(null); zoneCard(z, p.x, p.y); return;
    }
    closeCard();
  });
  svg.addEventListener("keydown", e => {
    const devEl = e.target.closest("[data-dev]");
    if (devEl && (e.key === "Enter" || e.key === " ")) { e.preventDefault(); devEl.dispatchEvent(new MouseEvent("click", { bubbles: true })); }
  });
  svg.addEventListener("pointerover", e => {
    if (editing || !card.hidden) return;
    const devEl = e.target.closest("[data-dev]");
    focus(devEl ? +devEl.dataset.dev : null);
  });
  svg.addEventListener("pointerleave", () => { if (card.hidden) focus(null); });
  document.addEventListener("keydown", e => { if (e.key === "Escape") closeCard(); });
  document.addEventListener("click", e => { if (!host.contains(e.target)) closeCard(); });

  // ---------- Панель управления ----------
  const toast = msg => {
    const t = host.querySelector(".plan-toast");
    t.textContent = msg; t.hidden = false;
    clearTimeout(toast.t); toast.t = setTimeout(() => { t.hidden = true; }, 3200);
  };
  function setDirty() {
    dirty = true;
    bar.querySelector('[data-plan="save"]').disabled = false;
  }
  function setEditing(on) {
    editing = on;
    host.classList.toggle("editing", on);
    bar.classList.toggle("editing", on);
    closeCard();
    render();
  }
  window.addEventListener("beforeunload", e => { if (dirty) { e.preventDefault(); e.returnValue = ""; } });

  bar.addEventListener("click", e => {
    const b = e.target.closest("[data-plan]");
    if (!b) return;
    const act = b.dataset.plan;
    if (act === "edit") setEditing(true);
    if (act === "cancel") {
      if (dirty && !confirm("Отменить изменения на плане?")) return;
      dirty = false; location.reload();
    }
    if (act === "auto") {
      if (!confirm("Расставить все отделы и устройства заново? Ручная раскладка сбросится.")) return;
      deps.forEach(z => { z.x = z.y = z.w = z.h = null; });
      devs.forEach(d => { d.x = d.y = null; });
      W = H = null; layout(); setDirty(); render();
    }
    if (act === "add-dep") {
      const input = bar.querySelector("[data-dep-name]");
      const name = input.value.trim();
      if (!name) { input.focus(); return; }
      if (deps.some(z => z.name.toLowerCase() === name.toLowerCase())) { toast("Такой отдел уже есть."); return; }
      const [w, h] = zoneSize(0);
      const y = Math.max(1, ...deps.map(z => z.y + z.h + GAP));
      deps.push({ id: "new" + ++newSeq, name, n: 0, x: 1, y, w, h });
      H = Math.max(H, Math.ceil(y + h + 1));
      input.value = "";
      setDirty(); render();
      toast(`Отдел «${name}» добавлен внизу плана. Перетащите его на место.`);
    }
    if (act === "save") save(b);
  });
  bar.querySelector("[data-dep-name]")?.addEventListener("keydown", e => {
    if (e.key === "Enter") { e.preventDefault(); bar.querySelector('[data-plan="add-dep"]').click(); }
  });
  bar.querySelector("[data-plan-links]").addEventListener("change", e => {
    showLinks = e.target.checked; render();
  });

  function save(btn) {
    btn.disabled = true;
    const body = {
      w: W, h: H,
      deps: deps.map(z => ({ id: z.id, name: z.name, x: z.x, y: z.y, w: z.w, h: z.h })),
      devices: devs.filter(placed).map(d => ({ id: d.id, x: d.x, y: d.y })),
    };
    fetch(D.save_url, {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-CSRFToken": bar.querySelector("[name=csrfmiddlewaretoken]").value },
      body: JSON.stringify(body),
    }).then(r => { if (!r.ok) throw new Error(r.status); return r.json(); })
      .then(() => { dirty = false; location.hash = "plan"; location.reload(); })
      .catch(() => { btn.disabled = false; toast("Не сохранилось. Проверьте связь и попробуйте ещё раз."); });
  }

  // Легенда подсетей
  const netsBox = document.querySelector("[data-plan-nets]");
  if (netsBox) {
    netsBox.innerHTML = [...netColor].map(([net, c]) => {
      const owner = devs.find(d => d.subnet === net);
      return `<span><i class="lg-line" style="background:${c}"></i><b class="data">${esc(net)}</b>${owner ? " · " + esc(owner.name) : ""}</span>`;
    }).join("");
    netsBox.hidden = !netColor.size;
  }

  layout();
  render();
})();

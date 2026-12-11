(function () {
  const $ = (s, r = document) => r.querySelector(s);
  const $$ = (s, r = document) => [...r.querySelectorAll(s)];

  // ---------- Живой поиск ----------
  const form = $("#search-form");
  if (form) {
    const input = $('input[name="q"]', form);
    const go = $('input[name="go"]', form);
    const results = $("#results");
    let timer, ctrl;
    const run = () => {
      const params = new URLSearchParams(new FormData(form));
      params.delete("go");
      for (const [k, v] of [...params]) if (!v) params.delete(k);
      const url = form.action + (params.toString() ? "?" + params : "");
      history.replaceState(null, "", url);
      if (ctrl) ctrl.abort();
      ctrl = new AbortController();
      results.setAttribute("aria-busy", "true");
      fetch(url, { headers: { "X-Partial": "1" }, signal: ctrl.signal })
        .then(r => r.text())
        .then(html => { results.innerHTML = html; results.removeAttribute("aria-busy"); })
        .catch(() => {});
    };
    input.addEventListener("input", () => { clearTimeout(timer); timer = setTimeout(run, 220); });
    $$("select[data-autosubmit]", form).forEach(sel => sel.addEventListener("change", () => {
      (sel.dataset.reset || "").split(",").filter(Boolean).forEach(n => {
        const dep = $(`[name="${n}"]`, form);
        if (dep) dep.value = "";
      });
      go.disabled = true;
      form.submit();
    }));
    document.addEventListener("keydown", e => {
      if (e.key === "/" && !/INPUT|TEXTAREA|SELECT/.test(document.activeElement.tagName)) {
        e.preventDefault(); input.focus(); input.select();
      }
    });
  }

  // ---------- Копирование по клику ----------
  document.addEventListener("click", e => {
    const el = e.target.closest("[data-copy]");
    if (!el || !navigator.clipboard) return;
    navigator.clipboard.writeText(el.dataset.copy).then(() => {
      el.classList.add("copied");
      setTimeout(() => el.classList.remove("copied"), 1000);
    });
  });

  // ---------- Вкладки ----------
  $$("[data-tabs]").forEach(tabs => {
    const show = name => {
      $$(".tab", tabs).forEach(t => t.classList.toggle("on", t.dataset.tab === name));
      $$("[data-panel]").forEach(p => { p.hidden = p.dataset.panel !== name; });
    };
    tabs.addEventListener("click", e => {
      const t = e.target.closest(".tab");
      if (!t) return;
      show(t.dataset.tab);
      history.replaceState(null, "", "#" + t.dataset.tab);
    });
    if (location.hash === "#network") show("network");
  });

  // ---------- Клиент → магазин → отдел (+ подключение) ----------
  const fill = (sel, items, empty) => {
    if (!sel) return;
    const cur = sel.value;
    sel.innerHTML = "";
    sel.add(new Option(empty, ""));
    items.forEach(([id, name]) => sel.add(new Option(name, id)));
    if ([...sel.options].some(o => o.value === cur)) sel.value = cur;
  };
  $$("form[data-place]").forEach(f => {
    const map = JSON.parse($("#loc-map").textContent);
    const client = $('[name="client"]', f), loc = $('[name="location"]', f);
    const dep = $('[name="department"]', f), up = $('[name="uplink"]', f);
    client.addEventListener("change", () => {
      fill(loc, map[client.value] || [], client.value ? "— выберите магазин —" : "— сначала клиент —");
      if ((map[client.value] || []).length === 1) loc.value = map[client.value][0][0];
      loc.dispatchEvent(new Event("change"));
    });
    loc.addEventListener("change", () => {
      if (!loc.value) { fill(dep, [], "— без отдела —"); fill(up, [], "— не указано —"); return; }
      let url = f.dataset.api.replace("/0/", `/${loc.value}/`);
      if (f.dataset.exclude) url += "?exclude=" + f.dataset.exclude;
      fetch(url).then(r => r.json()).then(d => {
        fill(dep, d.departments.map(x => [x.id, x.name]), "— без отдела —");
        fill(up, d.uplinks.map(x => [x.id, x.name]), "— не указано —");
      });
    });
  });

  // ---------- Форма устройства ----------
  const dform = $("#device-form");
  if (dform) {
    const flags = JSON.parse($("#type-flags").textContent);
    const type = $('[name="device_type"]', dform);
    const cash = $("#cash-section");
    const acq = $('[name="has_acquiring"]', dform);
    const num = $('[name="number"]', dform);
    const hint = $("#number-hint");

    const toggleCash = () => {
      const f = flags[type.value] || {};
      const filled = $$("input:not([type=checkbox]), select", cash).some(i => i.value);
      cash.hidden = !(f.cash || filled || acq.checked);
    };
    const toggleAcq = () => ["acquiring_bank", "terminal_id"].forEach(n => {
      $(`[data-field="${n}"]`, dform).hidden = !acq.checked;
    });
    const suggest = () => {
      const f = flags[type.value] || {};
      num.placeholder = f.prefix ? f.prefix + "…" : "";
      hint.hidden = true;
      if (!f.prefix || num.value) return;
      fetch(dform.dataset.next.replace("/0/", `/${type.value}/`)).then(r => r.json()).then(d => {
        if (!d.next || num.value) return;
        hint.innerHTML = "";
        const b = document.createElement("button");
        b.type = "button"; b.className = "linkish";
        b.textContent = `Взять свободный ${d.next}`;
        b.onclick = () => { num.value = d.next; hint.hidden = true; };
        hint.append(b); hint.hidden = false;
      });
    };
    type.addEventListener("change", () => { toggleCash(); suggest(); });
    num.addEventListener("input", () => { if (num.value) hint.hidden = true; });
    acq.addEventListener("change", () => { toggleAcq(); toggleCash(); });
    toggleCash(); toggleAcq(); suggest();
  }

  // ---------- Загрузка фото: показать имя файла ----------
  $$(".upload-pick input[type=file]").forEach(inp => inp.addEventListener("change", () => {
    const lbl = $("[data-upload-label]", inp.closest(".upload-pick"));
    lbl.textContent = inp.files.length ? inp.files[0].name : "Выбрать фото";
  }));

  // ---------- Просмотр фото ----------
  const lb = $("#lightbox");
  if (lb) {
    const items = $$(".ph-open");
    let i = 0;
    const show = n => {
      i = (n + items.length) % items.length;
      $("img", lb).src = items[i].dataset.full;
      $(".lb-cap", lb).textContent = items[i].dataset.caption || "";
      lb.classList.toggle("single", items.length < 2);
    };
    items.forEach((b, n) => b.addEventListener("click", () => { show(n); lb.showModal(); }));
    lb.addEventListener("click", e => {
      const a = e.target.closest("[data-lb]");
      if (a) { a.dataset.lb === "close" ? lb.close() : show(i + (a.dataset.lb === "next" ? 1 : -1)); }
      else if (e.target === lb) lb.close();
    });
    lb.addEventListener("keydown", e => {
      if (e.key === "ArrowRight") show(i + 1);
      if (e.key === "ArrowLeft") show(i - 1);
    });
  }
})();

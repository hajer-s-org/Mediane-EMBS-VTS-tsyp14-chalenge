// "Why this alert?" panel.
//   Summary tier  : in the banner row (one sentence, top 3 reasons, agreement badge, main caveat)
//   Evidence tier : drawer tab (SHAP waterfall, families, rules, counterfactual, PDP, seizure type, caveats)
//   About tier    : drawer tab (global importance, known weaknesses, methods not run live, data limits)
// Colour convention everywhere: orange + up arrow + "+" = towards emergency, blue + down arrow + "-" = towards
// normal. The seizure-type sub-panel uses neutral greys with "towards Aura / towards convulsive" words.
// Uses esc / fmtTime / MODEL_COLOR / fitCanvas / prob from charts.js and app.js (loaded around this file).
"use strict";

const XAI = (() => {
  const S = { info: { enabled: false }, alerts: {}, current: null, tab: "evidence", timings: [] };
  const KEY = { Seizure: "seizure", Cardiac: "cardiac", Stroke: "stroke" };
  const UP = "&#9650;", DOWN = "&#9660;";
  const el = (id) => document.getElementById(id);
  const E = (s) => esc(s);
  const pct = (v, d = 0) => (v === null || v === undefined ? "&ndash;" : `${(100 * v).toFixed(d)}%`);
  const num = (v, d = 2) => (v === null || v === undefined || !isFinite(v) ? "&ndash;" : Number(v).toFixed(d));
  const signed = (v, d = 2) => (v > 0 ? "+" : v < 0 ? "&minus;" : "") + Math.abs(v).toFixed(d);
  const fmtV = (v, unit) => {
    if (v === null || v === undefined || !isFinite(v)) return "missing";
    const a = Math.abs(v), d = unit === "bpm" || unit === "%" || a >= 100 ? 0 : a >= 10 ? 1 : a >= 0.1 || a === 0 ? 2 : 3;
    return `${v.toFixed(d)}${unit ? " " + unit : ""}`;
  };
  const dir = (c) => (c > 0 ? "up" : "down");
  const arrow = (c) => (c > 0 ? UP : DOWN);
  const BADGE = { pending: "pending", limited: "limited", agree: "agree", partial: "partial", disagree: "disagree", caution: "caution" };

  // ---------------------------------------------------------------- incoming events
  function onHello(info) {
    S.info = info || { enabled: false };
    if (!S.current) renderQuiet();
  }

  function onScenario() {
    S.current = null;
    renderQuiet();
    closeDrawer();
  }

  // a decision change that opens a new alert (sent before the explanation is ready)
  function onAlert(d) {
    const id = d.change.alert_id;
    if (!id || S.alerts[id]) return;
    S.alerts[id] = { id, t: d.t, model: d.by, state: d.state, e: null, seenAt: performance.now(), ended: null,
                     face: d.trigger_face || null };        // stroke: last image of the clip behind the alert
    prob.marker(d.t, id, d.by);
    show(id, true);
  }

  function onNormal(t) {
    const a = S.alerts[S.current];
    if (a && a.ended === null) { a.ended = t; renderSummary(); }
  }

  function onMessage(m) {
    let a = S.alerts[m.alert_id];
    if (!a) {                                 // opened after the alert (late browser): catch up
      a = S.alerts[m.alert_id] = { id: m.alert_id, t: m.t, model: m.model, e: null, seenAt: null, ended: null };
      prob.marker(m.t, m.alert_id, m.model);
    }
    if (m.stage === "fast" && a.seenAt !== null && a.fastAfter === undefined) {
      a.fastAfter = (performance.now() - a.seenAt) / 1000;
      S.timings.push({ alert: a.id, model: a.model, fast_s: a.fastAfter });
    }
    if (m.stage === "full" && a.seenAt !== null && a.fullAfter === undefined) a.fullAfter = (performance.now() - a.seenAt) / 1000;
    if (!a.e || m.stage === "full" || a.e.stage !== "full") a.e = m;
    if (!S.current) show(m.alert_id, true);
    else if (S.current === m.alert_id) { renderSummary(); if (!el("xaiDrawer").hidden) renderDrawer(); }
  }

  // ---------------------------------------------------------------- show / reopen
  function show(id, glow) {
    S.current = id;
    renderSummary();
    if (glow) flash();
    if (!el("xaiDrawer").hidden) renderDrawer();
  }

  // a click on an alert (timeline marker or "why?" in the event log); app.js shows its face, if any
  function reopen(id) {
    if (!S.alerts[id]) return;
    show(id, true);
    if (api.onReopen) api.onReopen(S.alerts[id]);
  }

  function flash() {
    const p = el("xaiPanel"), a = S.alerts[S.current];
    p.style.setProperty("--glow", MODEL_COLOR[a.model] || "#fab219");
    p.classList.remove("glow"); void p.offsetWidth; p.classList.add("glow");
    clearTimeout(flash.timer);
    flash.timer = setTimeout(() => p.classList.remove("glow"), 4200);     // the glow lasts a few seconds only
  }

  // ---------------------------------------------------------------- summary tier
  function renderQuiet() {
    const p = el("xaiPanel");
    p.className = "xai-panel panel quiet";
    const off = S.info && S.info.enabled === false;
    p.innerHTML = `<div class="panel-title">Why this alert?</div>
      <div class="xai-quiet muted">${off ? `Explanation layer off (${E(S.info.reason || "")}).` : "No alert."}</div>`;
  }

  function badgeHtml(e) {
    const g = e && e.agreement ? e.agreement : { status: "pending", label: "pending", detail: "" };
    return `<span class="xbadge b-${BADGE[g.status] || "pending"}" title="${E(g.detail || "")}">${E(g.label)}</span>`;
  }

  function chipHtml(c, numbers) {
    const tip = `${c.feature} = ${c.value}; ${c.direction === "up" ? "towards emergency" : "towards normal"}`;
    return `<span class="chip ${c.direction}" title="${E(tip)}"><span class="ar">${c.direction === "up" ? UP : DOWN}</span>` +
      `${E(c.label)} <span class="cv">${E(c.value)}</span> <b>${numbers ? E(c.text).replace("-", "&minus;") : E(c.strength)}</b></span>`;
  }

  function renderSummary() {
    const a = S.alerts[S.current];
    if (!a) return renderQuiet();
    const e = a.e, p = el("xaiPanel");
    p.classList.remove("quiet");
    const head = `<div class="xai-head"><span class="panel-title">Why this alert?</span>
      <span class="xmodel" style="background:${MODEL_COLOR[a.model]}">${E(a.model)}</span>
      <span class="xtime">${fmtTime(a.t)}${a.ended !== null ? ` &ndash; ended ${fmtTime(a.ended)}` : ""}</span>
      ${e ? `<span class="xdata k-${E(e.data_note.kind)}" title="${E(e.data_note.detail)}">${E(e.data_note.text)}</span>` : ""}
      ${badgeHtml(e)}</div>`;
    if (!e) {
      p.innerHTML = head + `<div class="xai-sentence muted">Computing the explanation&hellip;</div>`;
      return;
    }
    const sub = e.sub ? `<div class="xai-sub">Seizure type: <b>${E(e.sub.type)}</b> (P(Aura) ${pct(e.sub.p_aura, 1)})
      <span class="warnmark">&#9888; inputs not verified, known issue</span></div>` : "";
    const mc = e.summary.main_caveat;
    p.innerHTML = head +
      `<div class="xai-sentence">${E(e.narrative.headline)}</div>
       <div class="xai-chips">${e.summary.chips.map((c) => chipHtml(c, e.summary.numbers)).join("")}</div>
       ${sub}
       ${mc ? `<div class="xai-caveat" title="${E(mc.text)}">&#9888; Caution: ${E(mc.short)}</div>` : ""}
       <div class="xai-foot">
         <button class="link" data-xtab="evidence">Evidence &#9656;</button>
         <button class="link" data-xtab="about">About this model &#9656;</button>
         <span class="muted">Explanations describe the model, not the patient.</span>
       </div>`;
  }

  // ---------------------------------------------------------------- drawer
  function openDrawer(tab) {
    S.tab = tab || S.tab;
    const d = el("drawer");
    if (d && !d.hidden) d.hidden = true;           // only one drawer at a time
    el("xaiDrawer").hidden = false;
    renderDrawer();
  }

  function closeDrawer() { el("xaiDrawer").hidden = true; }

  function renderDrawer() {
    for (const b of el("xaiTabs").querySelectorAll("button")) b.classList.toggle("on", b.dataset.tab === S.tab);
    const a = S.alerts[S.current];
    const body = el("xaiBody");
    if (!a || !a.e) { body.innerHTML = `<p class="muted">No explanation yet.</p>`; return; }
    body.innerHTML = S.tab === "about" ? aboutHtml(a) : evidenceHtml(a);
    if (S.tab === "evidence") drawPdps(a.e);
  }

  // ---- Evidence tier
  function evidenceHtml(a) {
    const e = a.e;
    const delivered = a.fastAfter !== undefined ? ` First explanation ${a.fastAfter.toFixed(2)} s after the alert` +
      (a.fullAfter !== undefined ? `, counterfactual ${a.fullAfter.toFixed(2)} s.` : ".") : "";
    return `
      <div class="xsec"><h3>${E(a.model)} alert at ${fmtTime(a.t)} ${badgeHtml(e)}</h3>
        <p>${E(e.narrative.text)}</p>
        <p class="muted small2">${E(e.data_note.detail)} ${E(e.notes.join(" "))}</p></div>
      ${triggerHtml(e)}
      ${arbitrationHtml(e)}
      ${shapHtml(e)}
      ${familiesHtml(e.family_shares, e.shap.units)}
      ${rulesHtml(e.rules, "Matching rules (Anchors, from the study)")}
      ${cfHtml(e)}
      ${pdpHtml(e)}
      ${rangeHtml(e)}
      ${e.sub ? typeHtml(e.sub) : ""}
      ${caveatsHtml(e.caveats)}
      <div class="xsec"><h4>Method agreement</h4><p>${badgeHtml(e)} ${E(e.agreement.detail || "")}</p>
        <p class="muted small2">SHAP top 3 vs the features of the rules that hold and of the counterfactual. Only methods
        that produced a result count; missing evidence is not disagreement.</p></div>
      <div class="xsec muted small2">Compute time: ${Object.entries(e.timing_ms).map(([k, v]) => `${E(k)} ${num(v, 1)} ms`).join(", ")}.${delivered}</div>`;
  }

  function triggerHtml(e) {
    if (!e.trigger) return "";
    return `<div class="xsec"><h4>Alarm rule</h4><p>${E(e.trigger.text)}</p></div>`;
  }

  function arbitrationHtml(e) {
    const r = e.arbitration;
    if (!r) return "";
    const rows = r.alarming.map((m) => `<tr><td>${E(m.model)}</td><td>${num(m.score)}</td><td>${num(m.threshold)}</td>
      <td>${signed(m.margin)}</td></tr>`).join("");
    return `<div class="xsec"><h4>Which model decided</h4>
      <table><tr><th>model in alarm</th><th>score</th><th>threshold</th><th>margin</th></tr>${rows}</table>
      <p>${E(r.reason)}.</p><p class="muted small2">${E(r.note)}</p></div>`;
  }

  // waterfall: base -> each contribution -> other features -> output, on the model's own scale
  function waterfall(base, rows, other, otherN, output, units, opts = {}) {
    const steps = [];
    let cur = base;
    for (const r of rows) { steps.push({ label: r.label, tip: `${r.feature} = ${fmtV(r.value, r.unit)}`, a: cur, b: cur + r.contribution, c: r.contribution }); cur += r.contribution; }
    if (otherN) { steps.push({ label: `other ${otherN} features`, tip: "", a: cur, b: cur + other, c: other }); cur += other; }
    const vals = [base, output, ...steps.flatMap((s) => [s.a, s.b])];
    if (opts.thr !== undefined) vals.push(opts.thr);
    let lo = Math.min(...vals), hi = Math.max(...vals);
    if (units === "probability") { lo = Math.min(lo, 0); hi = Math.max(hi, 1); }
    const pad = (hi - lo) * 0.04 || 0.1; lo -= pad; hi += pad;
    const X = (v) => (100 * (v - lo) / (hi - lo));
    const thr = opts.thr !== undefined ? `<span class="wthr" style="left:${X(opts.thr)}%" title="threshold ${num(opts.thr)}"></span>` : "";
    const cls = opts.neutral ? (c) => (c > 0 ? "na" : "nb") : (c) => dir(c);
    const line = (label, tip, a, b, c, kind) => {
      const l = Math.min(X(a), X(b)), w = Math.max(Math.abs(X(b) - X(a)), 0.6);
      const val = kind ? num(b, 2) : `<span class="${cls(c)}">${opts.neutral ? "" : arrow(c)} ${signed(c, 2)}</span>`;
      return `<div class="wrow ${kind || ""}" title="${E(tip)}"><span class="wl">${E(label)}</span><span class="wt">${thr}
        <span class="wb ${kind ? "edge" : cls(c)}" style="left:${l}%;width:${w}%"></span></span><span class="wv">${val}</span></div>`;
    };
    return `<div class="wf">${line(opts.baseLabel || "base (average)", "", base, base, 0, "base")}
      ${steps.map((s) => line(s.label, s.tip, s.a, s.b, s.c, "")).join("")}
      ${line(opts.outLabel || "this window", "", output, output, 0, "out")}</div>`;
  }

  function shapHtml(e) {
    const s = e.shap;
    if (!s || s.base === null) return "";
    const unitTxt = s.units === "probability" ? "probability points of 'seizure'" : s.units;
    const cons = s.consistency_error !== undefined ? ` Output ${num(s.output, 3)} matches the production score ${num(s.production_score, 3)}.` : "";
    return `<div class="xsec"><h4>SHAP: how the score was built <span class="muted">(${E(unitTxt)})</span></h4>
      ${waterfall(s.base, s.contributions, s.other_sum, s.other_n, s.output, s.units, { thr: e.decision.threshold })}
      <p class="muted small2"><span class="up">${UP} + towards emergency</span> &middot; <span class="down">${DOWN} &minus; towards normal</span> &middot;
      dashed line: threshold ${num(e.decision.threshold)}. Base + contributions = output (additivity error
      ${s.additivity_error < 1e-4 ? "&lt; 0.0001" : num(s.additivity_error, 4)}).${cons} ${E(s.background || "")}</p></div>`;
  }

  function familiesHtml(fams, units) {
    if (!fams || !fams.length) return "";
    return `<div class="xsec"><h4>Feature families <span class="muted">(share of the total |SHAP|)</span></h4>
      ${fams.map((f) => `<div class="frow2"><span>${E(f.family)}</span><span class="fbar"><span style="width:${100 * f.share}%"></span></span>
        <span>${pct(f.share)}</span><span class="${dir(f.sum)}">${arrow(f.sum)} ${signed(f.sum)}</span></div>`).join("")}</div>`;
  }

  function rulesHtml(rules, title) {
    if (!rules || !rules.items || !rules.items.length) {
      return `<div class="xsec"><h4>${E(title)}</h4><p class="muted">No rule from the study for this model${rules && !rules.available ? " (not built yet)" : ""}.</p></div>`;
    }
    const item = (r) => {
      const st = r.study || {}, rc = r.recomputed;
      const conds = r.conditions.map((c, i) => `<span class="${c.ok ? "ok" : "no"}">${c.ok ? "&#10003;" : "&#10007;"} ${E(r.labels[i])} ${E(c.op)} ${c.value}
        <span class="muted">(now ${c.actual === null ? "missing" : num(c.actual, 2)})</span></span>`).join("<br>");
      const study = [st.anchors_precision !== undefined ? `Anchors estimate: precision ${pct(st.anchors_precision)}, coverage ${pct(st.anchors_coverage, 1)}` : "",
                     st.agreement !== undefined ? `study's check: agreement ${pct(st.agreement, 1)}, coverage ${pct(st.coverage, 1)}` : ""].filter(Boolean).join("; ");
      const ours = rc ? `our re-check (production model): agreement ${rc.agreement === null ? "&ndash;" : pct(rc.agreement, 1)}, coverage ${pct(rc.coverage, 1)}${rc.note ? ` (${E(rc.note)})` : ""}`
                      : `our re-check: ${E(r.recomputed_note || "")}`;
      return `<div class="rule ${r.holds ? "holds" : ""}"><div><b>${E(r.id)}</b> ${r.holds ? `<span class="tag">holds</span>` : `<span class="tag no">does not hold</span>`}
        &rarr; ${E(r.outcome)}</div><div class="conds">${conds}</div>
        <div class="muted small2">${study}<br>${ours}${r.mapping_note ? `<br>${E(r.mapping_note)}` : ""}</div></div>`;
    };
    const held = rules.items.filter((r) => r.holds), rest = rules.items.filter((r) => !r.holds);
    return `<div class="xsec"><h4>${E(title)}</h4>${held.map(item).join("")}
      ${rest.length ? `<details><summary>${rest.length} other rule(s) that do not hold</summary>${rest.map(item).join("")}</details>` : ""}
      <p class="muted small2">${E(rules.note || "")}</p></div>`;
  }

  function cfHtml(e) {
    const c = e.counterfactual;
    let inner;
    if (c.status === "pending") inner = `<p class="muted">Computing&hellip;</p>`;
    else if (c.status === "found") {
      inner = `<p>Smallest change found that makes ${E(c.target || "the decision flip")}: score ${num(c.p_before)} &rarr; ${num(c.p_after)}
        (${c.n_changes} change${c.n_changes === 1 ? "" : "s"}).</p>
        <table><tr><th>feature</th><th>now</th><th>what-if</th><th>change (SD)</th></tr>
        ${c.changes.map((x) => `<tr><td>${E(x.label)}</td><td>${fmtV(x.from, x.unit)}</td><td>${fmtV(x.to, x.unit)}</td><td>${signed(x.delta_sd)}</td></tr>`).join("")}</table>`;
    } else inner = `<p>${E(c.text || c.status)}</p>`;
    return `<div class="xsec"><h4>Counterfactual <span class="muted">(a what-if on the model, not medical advice)</span></h4>${inner}
      ${c.method ? `<p class="muted small2">${E(c.method)}. Features are correlated: a what-if combination may not occur in reality.</p>` : ""}</div>`;
  }

  function pdpHtml(e) {
    if (!e.pdp || !e.pdp.length) return "";
    return `<div class="xsec"><h4>Partial dependence <span class="muted">(precomputed, this window marked)</span></h4>
      ${e.pdp.map((m, i) => m.available ? `<div class="pdp"><div class="small2">${E(m.label)}: this window ${fmtV(m.current_value, m.unit)}${m.inside_grid ? "" : " (outside the grid)"}</div>
        <canvas id="pdp-${i}" data-curve="${E(m.curve)}"></canvas>
        <div class="muted small2">${E((S.info.pdp[m.curve] || {}).grid || "")}</div></div>`
        : `<p class="muted">${E(m.label)}: ${E(m.note)}</p>`).join("")}</div>`;
  }

  function drawPdps(e) {
    (e.pdp || []).forEach((m, i) => {
      const cv = document.getElementById(`pdp-${i}`), c = S.info.pdp ? S.info.pdp[m.curve] : null;
      if (!cv || !c) return;
      const { ctx, w, h } = fitCanvas(cv);
      const L = 40, R = 10, T = 8, B = 22, pw = w - L - R, ph = h - T - B;
      const x0 = c.x[0], x1 = c.x[c.x.length - 1];
      const X = (v) => L + (Math.min(Math.max(v, x0), x1) - x0) / (x1 - x0) * pw, Y = (p) => T + (1 - p) * ph;
      ctx.clearRect(0, 0, w, h); ctx.font = "11px system-ui, sans-serif";
      ctx.strokeStyle = INK.grid; ctx.fillStyle = INK.muted; ctx.textAlign = "right";
      for (const p of [0, 0.5, 1]) { ctx.beginPath(); ctx.moveTo(L, Y(p) + .5); ctx.lineTo(L + pw, Y(p) + .5); ctx.stroke(); ctx.fillText(p.toFixed(1), L - 4, Y(p) + 4); }
      ctx.textAlign = "center"; ctx.fillText(fmtV(x0, c.unit), L + 10, h - 6); ctx.fillText(fmtV(x1, c.unit), L + pw - 14, h - 6);
      ctx.setLineDash([4, 4]); ctx.strokeStyle = INK.secondary; ctx.beginPath(); ctx.moveTo(L, Y(c.threshold) + .5); ctx.lineTo(L + pw, Y(c.threshold) + .5); ctx.stroke(); ctx.setLineDash([]);
      ctx.strokeStyle = INK.primary; ctx.lineWidth = 2; ctx.beginPath();
      c.x.forEach((v, k) => (k ? ctx.lineTo(X(v), Y(c.y[k])) : ctx.moveTo(X(v), Y(c.y[k])))); ctx.stroke(); ctx.lineWidth = 1;
      if (m.current_value !== null) {
        const xm = X(m.current_value), ym = Y(m.y_at_current);
        ctx.strokeStyle = MODEL_COLOR[S.alerts[S.current].model]; ctx.beginPath(); ctx.moveTo(xm + .5, T); ctx.lineTo(xm + .5, T + ph); ctx.stroke();
        ctx.fillStyle = MODEL_COLOR[S.alerts[S.current].model]; ctx.beginPath(); ctx.arc(xm, ym, 4.5, 0, 2 * Math.PI); ctx.fill();
        ctx.fillStyle = INK.primary; ctx.textAlign = xm > L + pw * 0.7 ? "right" : "left";
        ctx.fillText(m.inside_grid ? "this window" : "this window (beyond grid)", xm + (ctx.textAlign === "left" ? 6 : -6), T + 12);
      }
    });
  }

  function rangeHtml(e) {
    const f = e.range_flags || [];
    return `<div class="xsec"><h4>Input range check</h4>${f.length
      ? `<ul class="warnlist">${f.map((x) => `<li>${E(x.text)}</li>`).join("")}</ul>`
      : `<p class="muted">All inputs are inside the training range.</p>`}</div>`;
  }

  function typeHtml(t) {
    return `<div class="xsec typebox"><h4>Seizure type: ${E(t.type)} <span class="muted">(P(Aura) ${pct(t.p_aura, 1)}; ${t.n_used} of ${t.n_inputs} inputs reach the classifier)</span></h4>
      <div class="warnlist">${t.caveats.filter((c) => c.level === "main").map((c) => `<div>&#9888; ${E(c.text)}</div>`).join("")}</div>
      <p class="small2">${E(t.narrative)}</p>
      <h4>Exact linear SHAP <span class="muted">(${E(t.units)}; &#9650; towards Aura, &#9660; towards convulsive)</span></h4>
      ${waterfall(t.base, t.contributions, t.other_sum, t.other_n, t.output, "log-odds", { thr: 0, neutral: true, baseLabel: "base (training mean)", outLabel: "this seizure" })}
      <p class="muted small2">Dashed line: logit 0 = P(Aura) 50%. Imputed (missing) inputs: ${t.imputed.length ? E(t.imputed.join(", ")) : "none"}.</p>
      <h4>Families</h4>
      ${t.families.map((f) => `<div class="frow2"><span>${E(f.family)}</span><span class="fbar neutral"><span style="width:${100 * f.share}%"></span></span>
        <span>${pct(f.share)}</span><span>${f.sum > 0 ? "&#9650; Aura" : "&#9660; convulsive"} ${signed(f.sum)}</span></div>`).join("")}
      ${rulesHtml({ items: t.rules, note: "Rule precision = agreement with the model, not clinical accuracy." }, "Matching rule (study)")}
      ${t.range_flags.length ? `<h4>Inputs far outside the training range (|z| &gt; 3)</h4><ul class="warnlist">${t.range_flags.map((x) => `<li>${E(x.text)}</li>`).join("")}</ul>` : ""}
      <details><summary>Other caveats</summary>${t.caveats.filter((c) => c.level !== "main").map((c) => `<p>${E(c.text)}</p>`).join("")}</details></div>`;
  }

  function caveatsHtml(cs) {
    if (!cs || !cs.length) return "";
    return `<div class="xsec"><h4>Caveats</h4><ul class="warnlist">${cs.map((c) => `<li class="lvl-${c.level}">${E(c.text)}</li>`).join("")}</ul></div>`;
  }

  // ---- About tier
  function cardHtml(c, units) {
    if (!c) return "";
    const g = c.global || {};
    const imp = g.mean_abs ? Object.entries(g.mean_abs).sort((a, b) => b[1] - a[1]).slice(0, 10) : [];
    const mx = imp.length ? imp[0][1] : 1;
    return `<div class="xsec"><h3>${E(c.title)}</h3><p>${E(c.algorithm || "")}</p><p class="muted small2">Explained with ${E(c.explained_as || "")}.</p>
      <h4>Global importance <span class="muted">(${g.mean_abs ? `mean |SHAP|, ${E(g.units)}, ${g.n} cases` : E(g.note || "")})</span></h4>
      ${g.method ? `<p class="muted small2">${E(g.method)}.</p>` : ""}
      ${imp.map(([f, v]) => `<div class="frow2"><span title="${E(f)}">${E(f)}</span><span class="fbar"><span style="width:${100 * v / mx}%"></span></span><span>${num(v, 3)}</span><span></span></div>`).join("")}
      ${g.family_share ? `<p class="small2">Family shares: ${Object.entries(g.family_share).map(([k, v]) => `${E(k)} ${pct(v)}`).join(", ")}.</p>` : ""}
      ${g.coef ? `<details><summary>Coefficients (scaled inputs)</summary>${Object.entries(g.coef).sort((a, b) => Math.abs(b[1]) - Math.abs(a[1])).map(([f, v]) => `<div class="small2">${E(f)} ${signed(v)}</div>`).join("")}</details>` : ""}
      <h4>Known weaknesses (from the study)</h4><ul>${(c.weaknesses || []).map((w) => `<li>${E(w)}</li>`).join("")}</ul>
      <h4>Not run live, and why</h4><ul>${(c.not_live || []).map((m) => `<li><b>${E(m.method)}</b>: ${E(m.why)}</li>`).join("")}</ul>
      ${c.precomputed && c.precomputed.length ? `<h4>Precomputed offline (build_global.py)</h4><ul>${c.precomputed.map((p) => `<li>${E(p)}</li>`).join("")}</ul>` : ""}
      <h4>Data limits</h4><p>${E(c.data || "")} ${E(c.data_limits || "")}</p></div>`;
  }

  function aboutHtml(a) {
    const cards = (S.info && S.info.models) || {};
    return `${cardHtml(cards[a.model])}${a.model === "Seizure" ? cardHtml(cards.seizure_type) : ""}
      <div class="xsec muted small2">Explanations describe the model, not the patient. Counterfactuals are what-ifs on the model, not
      medical advice. Rule precision = agreement with the model, not clinical accuracy.</div>`;
  }

  // ---------------------------------------------------------------- wiring
  document.addEventListener("click", (ev) => {
    const t = ev.target.closest("[data-xtab]");
    if (t) { openDrawer(t.dataset.xtab); return; }
    const r = ev.target.closest("[data-alert]");
    if (r) reopen(r.dataset.alert);
  });
  el("xaiTabs").addEventListener("click", (ev) => { const b = ev.target.closest("button"); if (b) { S.tab = b.dataset.tab; renderDrawer(); } });
  el("closeXai").onclick = closeDrawer;

  const api = { onHello, onScenario, onAlert, onNormal, onMessage, reopen, openDrawer, closeDrawer, state: S, onReopen: null };
  return api;
})();

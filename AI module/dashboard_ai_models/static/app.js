// CabinGuard live screen: receives the car loop's messages over the WebSocket and draws them.
// The only things the user chooses are the scenario, where it starts (at the event / 25 s before), Play / Play all and Stop.
"use strict";

const $ = (id) => document.getElementById(id);
const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
const MODELS = ["Cardiac", "Seizure", "Stroke"];
const PACE = { Cardiac: "every 10 s, last 60 s of ECG + PPG", Seizure: "every 5 s, last 5 s of movement + heart rate",
               Stroke: "once per face + voice clip" };
const STEPS = {
  Cardiac: ["Sensors", "Filters + beat detection", "85 features", "5 LightGBM averaged", "Decision"],
  Seizure: ["Sensors", "Gravity removal + FFT", "8 features + 15 s history", "HistGradientBoosting (+ type)", "Decision"],
  Stroke: ["Sensors", "Face alignment", "37 face + 26 voice", "2 logistic regressions", "Decision"],
};
const DISPLAY_DELAY = 0.3;            // s: the screen plays 0.3 s behind the data so scrolling stays smooth

// ------------------------------------------------------------------ state
let ws = null, info = { scenarios: [], models: [] }, sc = null;
let fhist = {}, last = {}, prevFeatures = {}, drawerTab = "Cardiac";
let faceClip = "";                   // label of the camera clip playing in the replay
let warm = {};                       // live data: model -> "warming up, ..." until its first full input
const clock = { last: 0, wall: 0, shown: 0, active: false };
const ecg = new StripChart($("ecg"), { fs: 250, span: 10, color: "#3987e5" });
const ppg = new StripChart($("ppg"), { fs: 250, span: 10, color: "#199e70" });
const acc = new StripChart($("acc"), { fs: 25, span: 30, color: "#d55181" });
const face = new FaceView($("face"));
const prob = new ProbChart($("prob"), $("tip"));

function nowT() {
  if (clock.active) {
    const t = Math.min(clock.last, clock.last - DISPLAY_DELAY + (performance.now() - clock.wall) / 1000);
    clock.shown = Math.max(clock.shown, t);
  }
  return clock.shown;
}

function fmtVal(v, unit) {
  if (v === null || v === undefined || !isFinite(v)) return "&mdash;";
  const a = Math.abs(v);
  const d = unit === "%" || unit === "bpm" || a >= 100 ? 0 : a >= 10 ? 1 : a >= 0.1 || a === 0 ? 2 : 3;
  return `${v.toFixed(d)}<span class="u">${esc(unit)}</span>`;
}

function toast(text, kind = "", ms = 4000) {
  const t = $("toast");
  t.textContent = text; t.className = `toast ${kind}`; t.hidden = false;
  clearTimeout(toast.timer); toast.timer = setTimeout(() => { t.hidden = true; }, ms);
}

// ------------------------------------------------------------------ connection
function connect() {
  ws = new WebSocket(`${location.protocol === "https:" ? "wss" : "ws"}://${location.host}/ws`);
  ws.onopen = () => { $("conn").textContent = "connected to the car loop"; $("conn").className = "conn ok"; };
  ws.onclose = () => {
    $("conn").textContent = "disconnected, retrying..."; $("conn").className = "conn bad";
    setButtons(false, false); setTimeout(connect, 2000);
    $("gatewayStatus").textContent = "Dashboard déconnecté ; état d’envoi inconnu.";
  };
  ws.onmessage = (e) => handle(JSON.parse(e.data));
}
const send = (cmd) => ws && ws.readyState === 1 && ws.send(JSON.stringify(cmd));
$("play").onclick = () => send({ cmd: "play", scenario: $("scenario").value, start: $("start").value });
$("playall").onclick = () => send({ cmd: "play_all", start: $("start").value });
$("stop").onclick = () => send({ cmd: "stop" });
$("scenario").onchange = () => showStartPick();

// Live data has no annotated event start and no monitoring history: no Start choice for it
function showStartPick() {
  const s = info.scenarios.find((x) => x.name === $("scenario").value);
  $("startPick").hidden = !!(s && s.live);
}

function setButtons(ready, isPlaying) {
  for (const id of ["scenario", "start", "play", "playall"]) $(id).disabled = !ready;
  $("stop").disabled = !isPlaying;
  playing = isPlaying;
  // No driver change in the middle of a scenario.
  const unit = $("unit");
  unit.disabled = isPlaying || !!unit.dataset.locked
    || (units.units.length < 2 && units.units.every((u) => u.configured));
}

// ------------------------------------------------------------------ messages
function handle(m) {
  switch (m.type) {
    case "gateway": return onGateway(m);
    case "units": return onUnits(m);
    case "hello": return onHello(m);
    case "scenario": return onScenario(m);
    case "signal": return onSignal(m);
    case "job": return pipelineRunning(m.model);
    case "waiting": return onWaiting(m);
    case "warmup": warm = m.models || {}; return renderConfirm();
    case "model": return onModel(m);
    case "decision": return onDecision(m);
    case "history": return onHistory(m);
    case "detection": return onDetection(m);
    case "end": return onEnd(m.summary);
    case "status": return toast(m.text, "", (m.seconds || 4) * 1000);
    case "idle": return onIdle(m);
    case "error": return toast(m.text, "error", 8000);
    case "xai": return XAI.onMessage(m);
    case "vehicle": return onVehicle(m);
    case "vehicle_log": return onVehicleLog(m);
  }
}

function onGateway(m) {
  $("gatewayStatus").textContent = !m.enabled
    ? "Mode local : l’envoi vers le conducteur n’est pas configuré."
    : m.connected ? "Connecté à l’API — boîtier associé à un conducteur" : "Envoi indisponible";
  $("gatewayTarget").textContent = m.enabled
    ? `${m.api} · Boîtier ${m.serial || "non configuré"}${m.driver ? ` · Conducteur configuré : ${m.driver}` : ""}`
    : "Pour connecter la démo, configurez le boîtier avec python -m gateway.configure, puis redémarrez.";
  $("gatewayDelivery").textContent = m.enabled
    ? `${m.sent} détection(s) envoyée(s) · ${m.pending} en attente · ${m.quarantined} refusée(s)` : "";
  $("gatewayError").hidden = !m.error;
  $("gatewayError").textContent = m.error || "";
}

// "Envoyer à": the drivers listed by the API (administrator session) and the units
// configured on this computer. A listed driver without a stored secret asks for it once.
let playing = false, units = { units: [], active: null, locked: false };
function onUnits(m) {
  units = m;
  const sel = $("unit");
  $("unitPick").hidden = m.units.length === 0;
  const groups = new Map();
  for (const u of m.units) {
    const host = u.api.replace(/^https?:\/\//, "").split("/")[0];
    const title = u.email !== undefined ? `Conducteurs de ${host}` : `Boîtiers configurés ici (${host})`;
    if (!groups.has(title)) groups.set(title, document.createElement("optgroup"));
    const group = groups.get(title);
    group.label = title;
    const opt = new Option(`${u.driver || "Conducteur sans nom"} · ${u.serial}${u.configured ? "" : " · secret à coller"}`, u.key);
    opt.selected = u.key === m.active;
    group.append(opt);
  }
  sel.replaceChildren(...groups.values());
  if (!m.active || !m.units.some((u) => u.key === m.active)) sel.selectedIndex = -1;
  sel.dataset.locked = m.locked ? "1" : "";
  sel.disabled = m.locked || playing || m.units.length < 2 && m.units.every((u) => u.configured);
  $("unitHint").textContent = m.locked ? "Fixé par les variables CABINGUARD_*"
    : m.units.length === 0 ? "" : m.console.signedIn ? "" : "Connectez-vous pour voir tous les conducteurs";
  $("unitSecret").hidden = true;
  onConsole(m.console);
}
$("unit").onchange = (e) => {
  const unit = units.units.find((u) => u.key === e.target.value);
  if (!unit) return;
  if (unit.configured) {
    $("unitSecret").hidden = true;
    send({ cmd: "select_unit", unit: unit.key });
    e.target.blur();
    return;
  }
  // First use of this driver's unit on this computer: its secret is needed once.
  $("unitSecretLabel").textContent = `Secret du boîtier ${unit.serial}`;
  $("unitSecretInput").value = "";
  $("unitSecret").hidden = false;
  $("unitSecretInput").focus();
};
$("unitSecret").onsubmit = (e) => {
  e.preventDefault();
  send({ cmd: "add_unit", unit: $("unit").value, secret: $("unitSecretInput").value.trim() });
  $("unitSecretInput").value = "";
};
$("unitSecretCancel").onclick = () => onUnits(units);

function onConsole(c) {
  if (!c) return;
  if (c.api && !$("consoleApi").value) $("consoleApi").value = c.api;
  $("consoleLogin").hidden = c.signedIn || c.mfa;
  $("consoleMfa").hidden = !c.mfa;
  $("consoleSigned").hidden = !c.signedIn;
  $("consoleWho").textContent = c.signedIn ? `${c.email} · ${c.api}` : "";
  $("consoleSummary").textContent = c.signedIn
    ? `Liste des conducteurs : connecté (${c.email})`
    : "Liste des conducteurs : se connecter en administrateur";
  $("consoleError").hidden = !c.error;
  $("consoleError").textContent = c.error || "";
  if (!c.signedIn) $("console").open = true;
}
$("consoleLogin").onsubmit = (e) => {
  e.preventDefault();
  send({ cmd: "console_login", api: $("consoleApi").value.trim(), email: $("consoleEmail").value.trim(),
         password: $("consolePassword").value });
  $("consolePassword").value = "";
};
$("consoleMfa").onsubmit = (e) => {
  e.preventDefault();
  send({ cmd: "console_mfa", code: $("consoleCode").value.trim() });
  $("consoleCode").value = "";
};
$("consoleRefresh").onclick = () => send({ cmd: "console_refresh" });
$("consoleLogout").onclick = () => send({ cmd: "console_logout" });

// ------------------------------------------------------------------ vehicle (robot car)
const ROBOT_STATE = {
  IDLE: ["Stopped, ready", ""], NORMAL: ["Driving", "normal"], WARN: ["Hazards on, slowing down", "warning"],
  CHECK: ["Checking the roadside", "warning"], MOVE: ["Moving to the curb", "warning"],
  STRAIGHTEN: ["Straightening", "warning"], STOP_IN_LANE: ["Stopping in lane", "critical"],
  PARKED: ["Parked, braked", "critical"],
};
let vehicle = null;

let portsKey = "";
function renderPorts(v) {
  const sel = $("vPort");
  const key = JSON.stringify([v.selected, v.ports]);
  if (key === portsKey || document.activeElement === sel) return;   // don't rebuild while the list is open
  portsKey = key;
  const opts = [["auto", "Auto-detect ESP32"]]
    .concat(v.ports.map((p) => [p.device, `${p.device}${p.esp32 ? " · ESP32" : ""} · ${p.desc.replace(` (${p.device})`, "")}`]))
    .concat(v.cloud_available ? [["cloud", "Through the backend (WiFi)"]] : [])
    .concat([["fake", "Simulated robot"], ["off", "Off"]]);
  if (!opts.some(([val]) => val === v.selected)) opts.splice(1, 0, [v.selected, `${v.selected} (not found)`]);
  sel.innerHTML = opts.map(([val, txt]) => `<option value="${esc(val)}">${esc(txt)}</option>`).join("");
  sel.value = v.selected;
}
$("vPort").onchange = (e) => { send({ cmd: "robot_port", port: e.target.value }); e.target.blur(); };

function onVehicle(v) {
  vehicle = v;
  renderPorts(v);
  const link = $("vLink");
  const cloud = v.selected === "cloud";
  const linkText = { off: "robot link off",
                     silent: cloud ? "backend reached, the car is not reporting (WiFi off?)" : `${v.port}: no answer`,
                     searching: cloud ? "cannot reach the backend" :
                       v.selected === "auto" ? "no ESP32 found, plug in the robot" : `cannot open ${v.selected}`,
                     connected: cloud ? "car reporting through the backend (WiFi)" : `connected on ${v.port}` }[v.link];
  link.textContent = linkText;
  link.className = `v-link ${v.link === "connected" ? "ok" : v.link === "off" ? "" : "bad"}`;

  const cmd = $("vCmd");
  if (v.mode === "warning") {
    cmd.textContent = `Alarm: 1 in ${Math.ceil(v.countdown)} s`; cmd.className = "v-big warning";
    if (cloud) cmd.textContent = `Alarm: emergency in ${Math.ceil(v.countdown)} s`;
    $("vCmdWhy").textContent = `${v.cause}, driver can cancel`;
  } else if (v.mode === "emergency") {
    cmd.textContent = "1 EMERGENCY"; cmd.className = "v-big critical";
    $("vCmdWhy").textContent = cloud ? `${v.cause || "emergency"}: sent through the backend, the car pulls over`
                                     : `${v.cause || "emergency"}: pull over`;
  } else if (v.mode === "driving") {
    cmd.textContent = "0 normal"; cmd.className = "v-big normal";
    $("vCmdWhy").textContent = "repeated every 100 ms (keep-alive)";
  } else {
    cmd.textContent = "none"; cmd.className = "v-big";
    $("vCmdWhy").textContent = cloud || (v.robot && v.robot.state === "IDLE")
      ? "robot waits stopped: an emergency makes it pull over" : "press Start driving";
  }

  const r = v.robot;
  const st = $("vState");
  if (r) {
    const [text, cls] = ROBOT_STATE[r.state] || [r.state, ""];
    st.textContent = text; st.className = `v-big ${cls}`;
    $("vStateWhy").textContent = `${r.state} · sensor link ${r.link}${r.faults !== "0" && r.faults !== "0x00" ? ` · faults ${r.faults}` : ""}`;
    $("vMotion").textContent = `${r.spd} % · ${r.steer}°`;
    const cm = (mm) => `${Math.round(Number(mm) / 10)}`;
    $("vDist").textContent = `${cm(r.f)} / ${cm(r.r)} / ${cm(r.b)} cm`;
  } else {
    st.textContent = "–"; st.className = "v-big";
    $("vStateWhy").textContent = v.link === "off" ? "choose a port on the left" : "";
    $("vMotion").textContent = "–"; $("vDist").textContent = "–";
  }

  const state = r ? r.state : null;
  $("vStart").disabled = cloud || !(v.mode === "idle" && state === "IDLE");
  $("vCancel").disabled = v.mode !== "warning";
  const pullingOver = ["WARN", "CHECK", "MOVE", "STRAIGHTEN", "STOP_IN_LANE"].includes(state);
  // parked: reset the car; alarm the car did not act on: clear it so the next one is handled
  $("vReset").disabled = !(state === "PARKED" || (v.mode === "emergency" && !pullingOver));
  if (v.mode !== "warning") $("vCancel").classList.remove("holding");
  $("vehicle").className = `vehicle panel ${v.mode === "warning" ? "v-warning" : v.mode === "emergency" ? "v-emergency" : ""}`;
}

function onVehicleLog(m) {
  if (m.level === "robot" && /^\[\d+\]/.test(m.text)) {
    m.text = m.text.replace(/^\[\d+\]\s*/, "robot ");            // "[1234] NORMAL -> WARN" -> "robot NORMAL -> WARN"
  }
  const cls = m.level === "alarm" || m.level === "error" ? "" : "muted";
  logLine(clock.shown, `<b>Vehicle:</b> <span class="${cls}">${esc(m.text)}</span>`);
  if (m.level === "error") toast(m.text, "error");
}

$("vStart").onclick = () => send({ cmd: "robot_start" });
$("vReset").onclick = () => send({ cmd: "robot_reset" });
{
  // the driver must hold the button 2 s: a deliberate action that also shows they are responsive
  const b = $("vCancel");
  let timer = null;
  const down = (e) => {
    if (b.disabled) return;
    e.preventDefault();
    b.classList.add("holding");
    timer = setTimeout(() => { b.classList.remove("holding"); send({ cmd: "robot_cancel" }); }, 2000);
  };
  const up = () => { clearTimeout(timer); b.classList.remove("holding"); };
  b.addEventListener("pointerdown", down);
  for (const ev of ["pointerup", "pointerleave", "pointercancel"]) b.addEventListener(ev, up);
}

function onHello(m) {
  info = m;
  XAI.onHello(m.xai);
  const sel = $("scenario");
  sel.innerHTML = m.scenarios.map((s) => `<option>${esc(s.name)}</option>`).join("");
  sel.value = m.scenarios[0] ? m.scenarios[0].name : "";
  $("start").innerHTML = (m.starts || []).map((s) => `<option value="${esc(s.key)}">${esc(s.label)}</option>`).join("");
  $("start").value = m.default_start || "event";
  showStartPick();
  $("models").innerHTML = m.models.map((x) =>
    `<div><b>${esc(x.model)}</b> ${esc(x.files.join(" + "))}</div>`).join("");
  setButtons(true, m.playing);
  buildPipeline();
  if (!m.playing) resetCards();
}

function onScenario(m) {
  sc = m;
  $("scenario").value = m.name;
  if (m.start) $("start").value = m.start;
  setButtons(true, true);
  fhist = {}; last = {}; prevFeatures = {}; warm = {};
  $("startPick").hidden = !!m.live;
  for (const c of [ecg, ppg, acc]) c.reset();
  face.reset(); faceClip = ""; $("faceLive").hidden = true;
  const thr = {};
  for (const x of info.models) thr[x.model] = x.threshold;
  prob.reset(m.duration, m.event, thr, m.marks || [], m.shown_history || 0, m.reference);
  $("confirmLine").innerHTML = ""; $("detectLine").innerHTML = ""; $("historyLine").textContent = "";
  Object.assign(clock, { last: 0, wall: performance.now(), shown: 0, active: true });
  $("clockTotal").textContent = ` / ${fmtTime(m.duration)}`;
  $("playlist").textContent = m.total > 1 ? `scenario ${m.index + 1} of ${m.total}` : "";
  $("sources").innerHTML = (m.simulated ? `<span class="badge-sim">SIMULATED</span>` : "") +
    Object.entries(m.sources).map(([k, v]) => `<div><b>${esc(k)}:</b> ${esc(v)}</div>`).join("");
  const target = m.reference
    ? [`Result given relative to ${m.reference[1]} (at ${fmtTime(m.reference[0])}), not as a detection time.`]
    : m.target ? [`Target on the slide: confirmed ${m.target.text} after the event starts.`] : [];
  const annot = m.annotation ? [`Event start (simulation only): ${m.annotation}`] : [];
  const start = m.event ? [`Start: ${m.reference ? "30 s before the ICU monitor's alarm (this scenario, whatever the choice)" : m.start_text.toLowerCase()}` +
    (m.history ? `; 0:00 = Play, the ${fmtTime(m.shown_history).replace("0:", "")} s in grey before it are the end of the monitoring history.` : ".")] : [];
  $("notes").innerHTML = start.concat(m.notes, annot, target).map((n) => `<div>${esc(n)}</div>`).join("");
  $("ecgSrc").textContent = m.sources["ECG + PPG"] || "";
  $("faceLabel").textContent = "";
  $("log").innerHTML = "";
  logLine(0, `<span class="result">Scenario: ${esc(m.name)}</span> <span class="muted">(${esc(m.event_text)}${m.event ? `; start: ${esc(m.start_text.toLowerCase())}` : ""})</span>`);
  setBanner({ state: "Normal", group: "Normal", confidence: null, by: null, candidates: {} });
  $("truth").textContent = m.live ? "live data (no annotated event)" : "normal driving";
  XAI.onScenario(m);
  resetCards();
  buildPipeline();
  renderFeatures();
}

function onSignal(m) {
  ecg.push(m.t, m.ecg); ppg.push(m.t, m.ppg); acc.push(m.t, m.acc);
  if (m.face.length) {
    face.push(m.face.map((f) => [f[0], f[1]]));
    faceClip = `clip ${m.face[m.face.length - 1][2]}`;
    if (!face.pinned) $("faceLabel").textContent = faceClip;
  }
  Object.assign(clock, { last: m.t, wall: performance.now() });
  $("truth").textContent = sc && sc.live ? "live data (no annotated event)"
    : m.event ? `EVENT: ${sc ? sc.event_text : ""}` : (sc && sc.event && m.t > sc.event[1] ? "after the event" : "normal driving");
}

function onWaiting(m) {
  const el = document.querySelector(`#card-${m.model} .extra`);
  if (el) el.textContent = `waiting: ${m.text}`;
}

// ------------------------------------------------------------------ model results
function onModel(m) {
  prevFeatures[m.model] = last[m.model] ? last[m.model].features : null;
  last[m.model] = m;
  const h = fhist[m.model] = fhist[m.model] || {};
  for (const k of m.key) (h[k.id] = h[k.id] || []).push(k.value);
  prob.add(m.model, m.t, m.p);
  renderFeatures(m.model);
  renderCard(m);
  if (!m.history) pipelineDone(m);
  renderConfirm();
  if (!$("drawer").hidden) renderDrawer();
}

// "Seizure: block 1 of 2 above 0.70": the alarm rule's progress while a model is over its threshold
function renderConfirm() {
  const lines = MODELS.filter((mdl) => warm[mdl]).map((mdl) => `${mdl}: ${warm[mdl]}`);   // live data only
  for (const mdl of MODELS) {
    const m = last[mdl];
    if (!m || !m.confirm) continue;
    const c = m.confirm, cmp = c.cmp === ">" ? "above" : "at or above";
    if (m.alarm) {
      lines.push(mdl === "Cardiac" && c.have < c.need
        ? `Cardiac: confirmed (one window at or above ${c.high.toFixed(2)}: P ${m.p.toFixed(2)})`
        : `${mdl}: confirmed (${Math.min(c.have, c.need)} of ${c.need} ${c.unit}${c.need > 1 ? "s" : ""} ${cmp} ${c.threshold.toFixed(2)})`);
    } else if (c.have > 0) {
      lines.push(`${mdl}: ${c.unit} ${c.have} of ${c.need} ${cmp} ${c.threshold.toFixed(2)}` +
        (mdl === "Cardiac" ? ` (or one window at or above ${c.high.toFixed(2)})` : ""));
    }
  }
  $("confirmLine").innerHTML = lines.map((l) => `<div>${esc(l)}</div>`).join("");
}

// the monitoring history: real data fed to the models before 0:00 (never counted in a detection time).
// Its alarms are "unverified": the minutes before an ICU alarm are not annotated (Normal driving is the false-alarm test).
function onHistory(m) {
  if (m.stage === "start") {
    if (!m.cached) toast(`Computing the monitoring history: ${fmtTime(m.seconds)} of real data before 0:00 (saved for next time) ...`, "", 6000);
    return;
  }
  if (m.tail) {                       // its last 30 s of signals, drawn in grey left of 0:00
    ecg.push(m.tail.t_end, m.tail.ecg); ppg.push(m.tail.t_end, m.tail.ppg); acc.push(m.tail.t_end, m.tail.acc);
  }
  const runs = Object.entries(m.runs).filter(([, n]) => n).map(([k, n]) =>
    `${k.toLowerCase()} ${n} ${{ Cardiac: "windows", Seizure: "blocks", Stroke: "clips" }[k]}`).join(", ");
  const n = m.alarms.length;
  const count = n ? `${n} earlier alarm${n > 1 ? "s" : ""}, unverified` : "no earlier alarm";
  const list = n ? ` (${m.alarms.map((a) => `${a.state} at ${fmtTime(a.t)}`).join(", ")})` : "";
  const len = fmtTime(m.seconds).replace("−", "");
  $("historyLine").textContent = `Monitoring history: ${count}`;
  $("historyLine").title = n ? "Alarms raised before 0:00, in the part of the recording nobody annotated. ICU patients often have " +
    "arrhythmias before the alarm, so they are neither confirmed nor counted as false alarms. Normal driving is the false-alarm test." : "";
  prob.historyText = `Monitoring history: ${len} of real data before 0:00 (last ${fmtTime(sc ? sc.shown_history : 0).replace("0:", "")} s in grey), ${count}${list}. Never counted in a detection time.`;
  logLine(-m.seconds, `<span class="hist">Monitoring history: ${len} of real data fed to the models before 0:00 (${esc(runs)}); ${esc(count + list)}.</span>`);
}

// the expected alarm is confirmed: time from the annotated event start, and the rule's own wait.
// Ventricular fibrillation: relative to the ICU monitor's alarm instead (not a detection time).
function refText(dt, label) {
  return Math.abs(dt) < 0.05 ? `Alarm at the same time as ${label}` : `Alarm ${Math.abs(dt).toFixed(0)} s ${dt < 0 ? "before" : "after"} ${label}`;
}

function onDetection(d) {
  if (d.reference) {
    const txt = refText(d.from_reference, d.reference);
    prob.detection = { t: d.alarm_at, model: d.model, reference: txt.replace("Alarm ", "") };
    $("detectLine").innerHTML = `${esc(txt)} <span class="sub">(${d.play_to_alarm.toFixed(1)} s after Play; not a detection time: the model alarms before the earliest possible onset)</span>`;
    return;
  }
  prob.detection = { t: d.alarm_at, model: d.model, dt: d.from_event };
  const conf = d.confirm === null ? "" : ` &middot; confirmed in ${d.confirm.toFixed(1)} s after the first ${d.model === "Seizure" ? "block" : d.model === "Stroke" ? "clip" : "window"} over the threshold`;
  const tgt = d.target ? ` (target ${esc(d.target.text)}: <span class="${d.within_target ? "" : "miss"}">${d.within_target ? "met" : "NOT met"}</span>)` : "";
  $("detectLine").innerHTML = `Detected ${d.from_event.toFixed(1)} s after the event started${conf}${tgt}` +
    (Math.abs(d.play_to_alarm - d.from_event) > 0.05 ? ` <span class="sub">(${d.play_to_alarm.toFixed(1)} s after Play)</span>` : "");
}

// +1 / -1 when the newest value jumps much more than the usual step-to-step change, else 0.
// Needs 4 earlier values, so the first computations of a drive are never highlighted.
function bigChange(values) {
  const n = values.length;
  if (n < 5) return 0;
  const cur = values[n - 1], prev = values[n - 2];
  const fin = (x) => x !== null && isFinite(x);
  if (fin(prev) !== fin(cur)) return fin(cur) ? 1 : -1;       // a value appears or disappears (e.g. no beat found)
  if (!fin(cur)) return 0;
  const d = cur - prev, older = values.slice(0, -1).filter(fin);
  if (older.length < 4) return 0;
  const steps = older.slice(1).map((x, i) => Math.abs(x - older[i])).sort((a, b) => a - b);
  const typical = steps[Math.floor(steps.length / 2)];
  const spread = Math.max(...older) - Math.min(...older);
  const big = Math.abs(d) > 3 * typical && Math.abs(d) > 0.5 * spread && Math.abs(d) > 0.05 * Math.max(Math.abs(prev), Math.abs(cur));
  return big ? Math.sign(d) : 0;
}

function renderFeatures(only) {
  const box = $("features");
  if (!only) {
    box.innerHTML = MODELS.map((mdl) => `
      <div class="fgroup" id="fg-${mdl}">
        <div class="fhead"><span class="swatch" style="background:${MODEL_COLOR[mdl]}"></span><b>${mdl}</b>
          <span class="muted">${PACE[mdl]}</span><span class="when"></span></div>
        <div class="rows"><div class="fnote">waiting for the first computation...</div></div>
        <div class="fnotes"></div>
      </div>`).join("");
    return;
  }
  const m = last[only], g = $(`fg-${only}`);
  g.querySelector(".when").textContent = `computed at ${fmtTime(m.t)}`;
  const rows = g.querySelector(".rows");
  if (!rows.querySelector(".frow")) {
    rows.innerHTML = m.key.map((k) => `
      <div class="frow" data-id="${esc(k.id)}" title="${esc(k.id)}">
        <span class="fl">${esc(k.label)}</span><span class="fv"></span><canvas></canvas></div>`).join("");
  }
  for (const k of m.key) {
    const row = rows.querySelector(`[data-id="${CSS.escape(k.id)}"]`);
    const hist = fhist[only][k.id];
    const ch = bigChange(hist);
    row.querySelector(".fv").innerHTML = (ch ? `<span class="arrow">${ch > 0 ? "&#9650;" : "&#9660;"}</span>` : "") + fmtVal(k.value, k.unit);
    if (ch) { row.classList.remove("changed"); void row.offsetWidth; row.classList.add("changed"); }
    drawSparkline(row.querySelector("canvas"), hist.slice(-30), MODEL_COLOR[only]);
  }
  const notes = [];
  if (only === "Seizure") {
    notes.push(`<div class="fnote">Heart rate from: ${esc(m.extra.hr_source)}</div>`);
    if (m.extra.type) notes.push(`<div class="fnote warn">${esc(m.extra.type_warning)}</div>`);
  }
  if (only === "Stroke") notes.push(`<div class="fnote">Clip ${esc(m.extra.clip)}${m.extra.voice ? `, voice ${esc(m.extra.voice)}` : ", no voice"}. Distances in eye-distance units.</div>`);
  g.querySelector(".fnotes").innerHTML = notes.join("");
}

function resetCards() {
  $("cards").innerHTML = MODELS.map((mdl) => {
    const x = info.models.find((y) => y.model === mdl) || { rule: "", threshold: 0.5 };
    const first = sc && sc.history
      ? "buffers already full (monitoring history fed before 0:00)"
      : { Cardiac: "first answer at 1:00 (needs 60 s of signal)", Seizure: "first answer at 0:05",
          Stroke: "first answer at the end of the first clip" }[mdl];
    return `<div class="card" id="card-${mdl}" style="border-left-color:${MODEL_COLOR[mdl]}">
      <div class="card-top"><b>${mdl}</b><span class="status">waiting</span><span class="p">&ndash;</span></div>
      <div class="gauge"><div class="fill" style="width:0;background:${MODEL_COLOR[mdl]}"></div>
        <div class="thr" style="left:${x.threshold * 100}%" title="threshold ${x.threshold}"></div>
        ${mdl === "Cardiac" ? `<div class="thr hi" style="left:50%" title="one window above 0.5"></div>` : ""}</div>
      <div class="rule">Rule: ${esc(x.rule)}</div>
      <div class="extra">${first}</div></div>`;
  }).join("");
}

function renderCard(m) {
  const c = $(`card-${m.model}`);
  c.querySelector(".p").textContent = m.p.toFixed(2);
  const st = c.querySelector(".status");
  st.textContent = m.alarm ? "ALARM" : m.status;
  st.className = `status ${m.alarm ? "alarm" : "ok"}`;
  c.querySelector(".fill").style.width = `${Math.min(100, m.p * 100)}%`;
  let extra = `last run at ${fmtTime(m.t)}${m.history ? " (monitoring history)" : ""}, threshold ${m.threshold.toFixed(2)}`;
  if (m.model === "Seizure" && m.extra.type) extra = `Seizure type: <b>${esc(m.extra.type)}</b> (${m.extra.p_type.toFixed(2)}, ${m.extra.type_blocks} blocks) &middot; ` + extra;
  if (m.model === "Stroke") extra = `face ${m.extra.p_face.toFixed(2)}${m.extra.p_voice === null ? " (no voice)" : ` &middot; voice ${m.extra.p_voice.toFixed(2)}`} &middot; ` + extra;
  if (m.model === "Cardiac") extra += ` (one window &ge; ${m.extra.high_threshold.toFixed(2)} also fires)`;
  c.querySelector(".extra").innerHTML = extra;
}

// ------------------------------------------------------------------ decision
const STATE_TEXT = { Normal: "NORMAL", Cardiac: "CARDIAC EMERGENCY", Seizure: "SEIZURE", Stroke: "STROKE" };

function setBanner(d) {
  const g = d.group || "Normal";
  $("banner").className = `banner state-${g}`;
  const type = g === "Seizure" && d.state.includes("(") ? ` · ${d.state.split("(")[1].replace(")", "").toUpperCase()}` : "";
  $("state").textContent = STATE_TEXT[g] + type;
  $("confidence").textContent = d.confidence === null ? "-" : d.confidence.toFixed(2);
  const c = Object.entries(d.candidates || {}).map(([k, v]) => `${k} ${v.toFixed(2)}`).join(", ");
  $("stateWhy").textContent = d.by
    ? `Decided by the ${d.by.toLowerCase()} model. Models in alarm: ${c} (highest probability wins).`
    : "No model is in alarm. Confidence = 1 - the highest model probability.";
}

function onDecision(d) {
  setBanner(d);
  if (d.change) {
    prob.state(d.t, d.change.to);
    const how = `${d.change.by ? `${esc(d.change.by)} model, P ${d.change.confidence.toFixed(2)}` : "no model in alarm"}`;
    if (d.history) {                 // monitoring history: logged, never explained, an unverified alarm
      const fa = groupOf(d.change.to) !== "Normal" ? ", unverified alarm" : "";
      logLine(d.t, `<span class="hist">${esc(d.change.from)} &rarr; <b>${esc(d.change.to)}</b> (monitoring history${fa}; ${how})</span>`);
      return;
    }
    const aid = d.change.alert_id;
    const isNew = aid && groupOf(d.change.from) !== groupOf(d.change.to);
    const why = aid ? ` <button class="xai-link" data-alert="${esc(aid)}" title="Why this alert?">&#9432; why?</button>` : "";
    logLine(d.t, `${esc(d.change.from)} &rarr; <b>${esc(d.change.to)}</b> <span class="muted">${how}</span>${why}`);
    if (isNew) { XAI.onAlert(d); faceLive(); }      // a new alert: the panel follows the replay again
    if (groupOf(d.change.to) === "Normal") XAI.onNormal(d.t);
  }
}
prob.onMarker = (id) => XAI.reopen(id);

// Face panel when an alert is clicked. Stroke: the last image of the clip that triggered the alert.
// Seizure / cardiac: the face is not part of that decision, so the panel keeps the live replay.
XAI.onReopen = (a) => {
  if (a.model === "Stroke" && a.face) {
    face.pin(a.face.pts, "clip that triggered the alert");
    $("faceLabel").textContent = `clip ${a.face.clip} · clip that triggered the alert`;
    $("faceLabel").title = `Last image of clip ${a.face.clip} (${a.face.t_rel.toFixed(1)} s into the clip), the clip whose ` +
      `result raised the stroke alert at ${fmtTime(a.t)}. The replay goes on: "back to live" shows it again.`;
    $("faceLive").hidden = false;
  } else {
    faceLive();
  }
};
function faceLive() {
  face.unpin();
  $("faceLabel").textContent = faceClip;
  $("faceLabel").title = "";
  $("faceLive").hidden = true;
}
$("faceLive").onclick = faceLive;

function logLine(t, html) {
  const el = document.createElement("div");
  el.innerHTML = `<span class="t">${fmtTime(t)}</span>${html}`;
  $("log").prepend(el);
}

function resultText(s) {
  if (s.live) {                       // live data: nobody annotated an event, so no detection time or verdict
    const al = s.other_alarms.map(([t, x]) => `${x} at ${fmtTime(t)}`);
    return `live data: ${al.length ? `alarm(s): ${al.join(", ")}` : "no alarm"}`;
  }
  if (s.expected === "Normal") {
    return s.other_alarms.length ? `false alarm(s): ${s.other_alarms.map(([t, x]) => `${x} at ${fmtTime(t)}`).join(", ")}` : "stayed Normal the whole time";
  }
  const det = s.detected_at === null ? "MISSED"
    : s.reference ? `${refText(s.from_reference, s.reference[1])} (${s.play_to_alarm.toFixed(1)} s after Play; not a detection time)`
    : s.delay < 0 ? `in alarm since ${fmtTime(s.detected_at)}, BEFORE the event start (${s.delay.toFixed(0)} s): not a detection`
    : `detected ${s.delay.toFixed(1)} s after the event start` + (s.confirm !== null ? `, confirmed ${s.confirm.toFixed(1)} s after the first window over the threshold` : "")
      + (s.target ? ` (target ${s.target.text}: ${s.verdict === "PASS" ? "met" : "NOT met"})` : "");
  const fa = s.other_alarms.map(([t, x]) => `${x} at ${fmtTime(t)}`);
  const un = s.unverified_alarms.length ? `; monitoring history: ${s.unverified_alarms.length} earlier alarm${s.unverified_alarms.length > 1 ? "s" : ""}, unverified` : "";
  return `expected ${s.expected}: ${det}${fa.length ? `; other alarms: ${fa.join(", ")}` : ""}${un}`;
}

function onEnd(s) {
  logLine(s.duration, `<span class="result">End of scenario: ${esc(resultText(s))}</span>`);
  clock.last = s.duration;
}

function onIdle(m) {
  setButtons(true, false);
  clock.active = false;
  if (m.results && m.results.length > 1) {
    logLine(clock.shown, `<span class="result">All scenarios done:</span><br>` +
      m.results.map((s) => `&nbsp;&nbsp;${esc(s.scenario)}: ${esc(resultText(s))}`).join("<br>"));
  }
  if (m.stopped) toast("Stopped.");
}

// ------------------------------------------------------------------ pipeline strip
function buildPipeline() {
  $("pipeline").innerHTML = MODELS.map((mdl) =>
    `<div class="name"><span class="swatch" style="background:${MODEL_COLOR[mdl]}"></span>${mdl}</div>` +
    STEPS[mdl].map((s, i) => `<div class="step${i === 4 ? " last" : ""}" id="st-${mdl}-${i}"><span class="lbl">${s}</span><span class="ms">&ndash;</span></div>`).join("")
  ).join("");
}

function pipelineRunning(mdl) {
  for (let i = 0; i < 5; i++) {
    const el = $(`st-${mdl}-${i}`);
    el.classList.remove("done");
    if (i >= 1 && i <= 3) { el.classList.add("running"); el.querySelector(".ms").innerHTML = "&hellip;"; }
  }
}

function pipelineDone(m) {
  const ms = [m.ms.sensors, m.ms.preprocessing, m.ms.features, m.ms.model, m.ms.decision];
  ms.forEach((v, i) => {
    const el = $(`st-${m.model}-${i}`);
    el.classList.remove("running"); el.classList.add("done");
    el.querySelector(".ms").textContent = v === null || v === undefined ? "in features" : `${v < 10 ? v.toFixed(1) : v.toFixed(0)} ms`;
  });
}

// ------------------------------------------------------------------ "show all features" drawer
$("allFeatures").onclick = () => { XAI.closeDrawer(); $("drawer").hidden = false; renderDrawer(); };
$("closeDrawer").onclick = () => { $("drawer").hidden = true; };

function renderDrawer() {
  $("tabs").innerHTML = MODELS.map((mdl) => `<button class="${mdl === drawerTab ? "on" : ""}" data-m="${mdl}">${mdl}</button>`).join("");
  for (const b of $("tabs").querySelectorAll("button")) b.onclick = () => { drawerTab = b.dataset.m; renderDrawer(); };
  const m = last[drawerTab];
  if (!m) { $("drawerBody").innerHTML = `<p class="muted">No computation yet for this model.</p>`; return; }
  const prev = prevFeatures[drawerTab] || {}, keyIds = new Set(m.key.map((k) => k.id));
  const f = (v) => v === null || v === undefined ? "&mdash;" : Math.abs(v) >= 100 ? v.toFixed(1) : v.toFixed(4);
  $("drawerBody").innerHTML = `<p class="muted">All ${Object.keys(m.features).length} features of the last computation (at ${fmtTime(m.t)}),
    exactly as given to the model. Bold = shown in the main panel.</p>
    <table><tr><th>feature</th><th>now</th><th>previous</th></tr>` +
    Object.entries(m.features).map(([k, v]) => `<tr class="${keyIds.has(k) ? "input" : ""}"><td>${keyIds.has(k) ? `<b>${esc(k)}</b>` : esc(k)}</td><td>${f(v)}</td><td>${f(prev[k])}</td></tr>`).join("") +
    `</table>`;
}

// ------------------------------------------------------------------ animation
let shownSecond = -1;
function frame() {
  const t = nowT();
  ecg.draw(t); ppg.draw(t); acc.draw(t); face.draw(t); prob.draw(t);
  const s = Math.floor(t);
  if (s !== shownSecond) { shownSecond = s; $("clock").textContent = fmtTime(t); }
  requestAnimationFrame(frame);
}

renderFeatures();
buildPipeline();
connect();
requestAnimationFrame(frame);

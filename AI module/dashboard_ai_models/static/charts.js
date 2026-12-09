// Small canvas charts for the live screen (no library needed, works offline).
//   StripChart : a scrolling signal (ECG, PPG, accelerometer); before 0:00 (monitoring history) in grey
//   FaceView   : the 68 face points of the current camera image
//   Sparkline  : the history of one feature
//   ProbChart  : probability of each model over the drive + the decision timeline
"use strict";

const INK = { primary: "#f0efec", secondary: "#c3c2b7", muted: "#898781", grid: "#2c2c2a", axis: "#383835",
              surface: "#1a1a19" };
const MODEL_COLOR = { Cardiac: "#c93636", Seizure: "#c98500", Stroke: "#9085e9" };
const STATE_COLOR = { Normal: "#0ca30c", Cardiac: "#c93636", Seizure: "#c98500", Stroke: "#9085e9" };
const groupOf = (state) => (state || "Normal").split(" ")[0];

// Canvas sized for the screen's pixel density; returns the drawing context in CSS pixels.
function fitCanvas(cv) {
  const r = cv.getBoundingClientRect(), dpr = window.devicePixelRatio || 1;
  const w = Math.max(10, Math.round(r.width)), h = Math.max(10, Math.round(r.height));
  if (cv.width !== w * dpr || cv.height !== h * dpr) { cv.width = w * dpr; cv.height = h * dpr; }
  const ctx = cv.getContext("2d");
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  return { ctx, w, h };
}

// ------------------------------------------------------------------ scrolling signal
class StripChart {
  constructor(canvas, { fs, span, color, keep }) {
    Object.assign(this, { canvas, fs, span, color, keep: keep || span + 3 });
    this.reset();
  }
  reset() { this.data = []; this.tEnd = 0; this.lo = null; this.hi = null; }
  push(tEnd, values) {                      // values: the samples that end at time tEnd
    for (const v of values) this.data.push(v === null ? NaN : v);
    this.tEnd = tEnd;
    const max = Math.round(this.keep * this.fs);
    if (this.data.length > max) this.data.splice(0, this.data.length - max);
  }
  draw(now) {
    const { ctx, w, h } = fitCanvas(this.canvas);
    ctx.clearRect(0, 0, w, h);
    const t0 = now - this.span, n = this.data.length;
    // one hairline per second, like a monitor
    ctx.strokeStyle = INK.grid; ctx.lineWidth = 1; ctx.beginPath();
    for (let s = Math.ceil(t0); s <= now; s++) { const x = Math.round((s - t0) / this.span * w) + 0.5; ctx.moveTo(x, 0); ctx.lineTo(x, h); }
    ctx.stroke();
    if (!n) return;
    const i0 = Math.max(0, Math.floor(n - (this.tEnd - t0) * this.fs)), i1 = Math.min(n, Math.ceil(n - (this.tEnd - now) * this.fs));
    let lo = Infinity, hi = -Infinity;
    for (let i = i0; i < i1; i++) { const v = this.data[i]; if (v < lo) lo = v; if (v > hi) hi = v; }
    if (!isFinite(lo)) return;
    if (hi - lo < 1e-9) { lo -= 0.5; hi += 0.5; }
    const pad = 0.12 * (hi - lo);
    lo -= pad; hi += pad;
    // smooth the scale so the trace does not jump
    this.lo = this.lo === null ? lo : this.lo + 0.15 * (lo - this.lo);
    this.hi = this.hi === null ? hi : this.hi + 0.15 * (hi - this.hi);
    const y = (v) => h - (v - this.lo) / (this.hi - this.lo) * h;
    ctx.lineWidth = 2; ctx.lineJoin = "round"; ctx.lineCap = "round";
    // two passes: the monitoring history (before 0:00) in grey, then the drive in the signal colour
    for (const hist of [true, false]) {
      ctx.strokeStyle = hist ? INK.muted : this.color;
      ctx.beginPath();
      let pen = false;
      for (let i = i0; i < i1; i++) {
        const v = this.data[i], ts = this.tEnd - (n - 1 - i) / this.fs;
        if (!isFinite(v) || (hist ? ts > 1 / this.fs : ts < 0)) { pen = false; continue; }
        const x = (ts - t0) / this.span * w;
        if (pen) ctx.lineTo(x, y(v)); else { ctx.moveTo(x, y(v)); pen = true; }
      }
      ctx.stroke();
    }
  }
}

// ------------------------------------------------------------------ face points
const FACE_LINES = [[0, 16, false], [17, 21, false], [22, 26, false], [27, 30, false], [31, 35, false],
                    [36, 41, true], [42, 47, true], [48, 59, true], [60, 67, true]];

class FaceView {
  constructor(canvas) { this.canvas = canvas; this.reset(); }
  reset() { this.frames = []; this.box = null; this.pinned = null; }
  // a fixed image instead of the live one (the clip that triggered a stroke alert, opened by a click)
  pin(pts, caption) { this.pinned = { pts, caption }; this.box = null; }
  unpin() { if (this.pinned) { this.pinned = null; this.box = null; } }
  push(frames) { for (const f of frames) this.frames.push(f); if (this.frames.length > 120) this.frames.splice(0, this.frames.length - 120); }
  current(now) {                              // latest image not in the future, if recent
    let f = null;
    for (const x of this.frames) { if (x[0] <= now) f = x; else break; }
    return f && now - f[0] < 1.0 ? f : null;
  }
  draw(now) {
    const { ctx, w, h } = fitCanvas(this.canvas);
    ctx.clearRect(0, 0, w, h);
    const f = this.pinned ? [now, this.pinned.pts] : this.current(now);
    if (!f) {
      ctx.fillStyle = INK.muted; ctx.font = "15px system-ui, sans-serif"; ctx.textAlign = "center";
      ctx.fillText(this.frames.length ? "between two clips" : "no camera clip yet", w / 2, h / 2);
      return;
    }
    const p = f[1];
    let x0 = Infinity, x1 = -Infinity, y0 = Infinity, y1 = -Infinity;
    for (const [x, y] of p) { x0 = Math.min(x0, x); x1 = Math.max(x1, x); y0 = Math.min(y0, y); y1 = Math.max(y1, y); }
    const box = [x0, x1, y0, y1];                // smooth the zoom so the face does not jump
    this.box = this.box ? this.box.map((v, i) => v + 0.2 * (box[i] - v)) : box;
    const [bx0, bx1, by0, by1] = this.box;
    const s = 0.85 * Math.min(w / (bx1 - bx0), h / (by1 - by0));
    const cx = (bx0 + bx1) / 2, cy = (by0 + by1) / 2;
    const X = (x) => w / 2 + (x - cx) * s, Y = (y) => h / 2 + (y - cy) * s;
    // middle line used by the asymmetry features (between nose top 27 and chin 8)
    ctx.strokeStyle = INK.axis; ctx.lineWidth = 1; ctx.beginPath();
    const mx = (p[27][0] + p[8][0]) / 2;
    ctx.moveTo(X(mx), 4); ctx.lineTo(X(mx), h - 4); ctx.stroke();
    ctx.strokeStyle = INK.muted; ctx.lineWidth = 1.5; ctx.beginPath();
    for (const [a, b, closed] of FACE_LINES) {
      ctx.moveTo(X(p[a][0]), Y(p[a][1]));
      for (let i = a + 1; i <= b; i++) ctx.lineTo(X(p[i][0]), Y(p[i][1]));
      if (closed) ctx.lineTo(X(p[a][0]), Y(p[a][1]));
    }
    ctx.stroke();
    ctx.fillStyle = INK.primary;
    for (const [x, y] of p) { ctx.beginPath(); ctx.arc(X(x), Y(y), 2.2, 0, 2 * Math.PI); ctx.fill(); }
    if (this.pinned && this.pinned.caption) {
      ctx.fillStyle = INK.muted; ctx.font = "12px system-ui, sans-serif"; ctx.textAlign = "center";
      ctx.fillText(this.pinned.caption, w / 2, 14);
    }
  }
}

// ------------------------------------------------------------------ sparkline
function drawSparkline(canvas, values, color) {
  const { ctx, w, h } = fitCanvas(canvas);
  ctx.clearRect(0, 0, w, h);
  const v = values.filter((x) => x !== null && isFinite(x));
  if (v.length < 2) return;
  let lo = Math.min(...v), hi = Math.max(...v);
  if (hi - lo < 1e-9) { lo -= 1; hi += 1; }
  const n = values.length, X = (i) => 3 + i / (n - 1) * (w - 8), Y = (x) => h - 4 - (x - lo) / (hi - lo) * (h - 8);
  ctx.strokeStyle = INK.muted; ctx.lineWidth = 1.5; ctx.lineJoin = "round"; ctx.beginPath();
  let pen = false;
  values.forEach((x, i) => {
    if (x === null || !isFinite(x)) { pen = false; return; }
    if (pen) ctx.lineTo(X(i), Y(x)); else { ctx.moveTo(X(i), Y(x)); pen = true; }
  });
  ctx.stroke();
  const last = values[n - 1];
  if (last !== null && isFinite(last)) {                 // newest value = accent dot with a surface ring
    ctx.fillStyle = INK.surface; ctx.beginPath(); ctx.arc(X(n - 1), Y(last), 5, 0, 2 * Math.PI); ctx.fill();
    ctx.fillStyle = color; ctx.beginPath(); ctx.arc(X(n - 1), Y(last), 3.5, 0, 2 * Math.PI); ctx.fill();
  }
}

// ------------------------------------------------------------------ probability over time + decision timeline
class ProbChart {
  constructor(canvas, tooltip) {
    this.canvas = canvas; this.tip = tooltip; this.hoverX = null; this.hitboxes = []; this.onMarker = null;
    canvas.addEventListener("mousemove", (e) => {
      this.hoverX = e.offsetX;
      canvas.style.cursor = this.hit(e.offsetX, e.offsetY) ? "pointer" : "";
    });
    canvas.addEventListener("mouseleave", () => { this.hoverX = null; this.tip.hidden = true; });
    canvas.addEventListener("click", (e) => {      // "Why this alert?": click an alert marker to reopen it
      const m = this.hit(e.offsetX, e.offsetY);
      if (m && this.onMarker) this.onMarker(m.id);
    });
    this.reset(1, null, {});
  }
  // shown = s of the monitoring history drawn in grey left of 0:00 (the time axis starts at -shown)
  reset(duration, event, thresholds, marks = [], shown = 0, reference = null) {
    const t0 = -shown;
    Object.assign(this, { duration, event, thresholds, marks, t0, reference, series: { Cardiac: [], Seizure: [], Stroke: [] },
                          states: [[t0, "Normal"]], markers: [], detection: null, historyText: "" });
  }
  // a run of the monitoring history before the left edge is not drawn: its answer is carried to the edge (no dot)
  add(model, t, p) {
    if (t < this.t0) this.series[model] = [[this.t0, p, true]];
    else this.series[model].push([t, p]);
  }
  marker(t, id, model) { if (!this.markers.some((m) => m.id === id)) this.markers.push({ t, id, model }); }
  hit(x, y) { return this.hitboxes.find((b) => (x - b.x) ** 2 + (y - b.y) ** 2 <= 11 ** 2) || null; }
  state(t, s) {
    if (t < this.t0) this.states = [[this.t0, s]];     // decision before the left edge (monitoring history)
    else this.states.push([t, s]);
  }
  stateAt(t) { let s = "Normal"; for (const [a, x] of this.states) if (a <= t) s = x; return s; }
  pAt(model, t) { let p = null; for (const [a, x] of this.series[model]) if (a <= t) p = x; return p; }

  draw(now) {
    const { ctx, w, h } = fitCanvas(this.canvas);
    ctx.clearRect(0, 0, w, h);
    const L = 62, R = 92, T = 36, band = 24, B = 22 + band + 22;  // plot area margins (last line: history note)
    const pw = w - L - R, ph = h - T - B;
    const t0 = this.t0, X = (t) => L + (t - t0) / (this.duration - t0) * pw, Y = (p) => T + (1 - p) * ph;
    const x0 = X(0);
    // draws twice: clipped to the monitoring history (grey) and to the drive (colours)
    const twoTone = (fn) => {
      for (const hist of [true, false]) {
        if (hist && t0 >= 0) continue;
        ctx.save(); ctx.beginPath();
        if (hist) ctx.rect(0, 0, x0, h); else ctx.rect(x0, 0, w - x0, h);
        ctx.clip(); fn(hist); ctx.restore();
      }
    };
    ctx.font = "12px system-ui, sans-serif";
    // the monitoring history shown (last 30 s before 0:00): shaded, labelled, its lines in grey
    if (t0 < 0) {
      ctx.fillStyle = "rgba(240,239,236,0.035)"; ctx.fillRect(L, T, x0 - L, ph);
      this.vline(ctx, x0, T, T + ph, INK.axis, []);
      ctx.fillStyle = INK.muted; ctx.textAlign = "left"; ctx.font = "11px system-ui, sans-serif";
      ctx.fillText("monitoring history", L + 4, T + ph - 8);
      ctx.font = "12px system-ui, sans-serif";
    }
    // the whole monitoring history (one grey line of text)
    if (this.historyText) {
      ctx.fillStyle = INK.muted; ctx.textAlign = "left"; ctx.font = "11px system-ui, sans-serif";
      ctx.fillText(this.historyText, L, T + ph + 24 + band + 15);
      ctx.font = "12px system-ui, sans-serif";
    }
    // event period (ground truth of the recording) + "event starts" marker at the annotated start
    if (this.event) {
      const a = X(this.event[0]), b = Math.max(X(this.event[1]), a + 3);
      ctx.fillStyle = "rgba(240,239,236,0.07)"; ctx.fillRect(a, T, b - a, ph);
      this.vline(ctx, a, T - 4, T + ph, INK.primary, [5, 3]);
      const left = a + 290 < L + pw;                 // text to the right of the line if it fits
      ctx.textAlign = left ? "left" : "right";
      const tx = left ? a + 5 : a - 5;
      ctx.fillStyle = INK.primary; ctx.fillText("event starts", tx, T - 22);
      ctx.fillStyle = INK.muted; ctx.font = "11px system-ui, sans-serif";
      ctx.fillText("simulation only: start taken from the dataset annotation", tx, T - 8);
      ctx.font = "12px system-ui, sans-serif";
    }
    for (const [t, label] of this.marks) {            // other annotated times (e.g. the ICU monitor alarm)
      const x = X(t);
      this.vline(ctx, x, T + 14, T + ph, INK.muted, [2, 3]);
      ctx.fillStyle = INK.muted; ctx.textAlign = "left"; ctx.font = "11px system-ui, sans-serif";
      ctx.fillText(label, x + 4, T + 24);
      ctx.font = "12px system-ui, sans-serif";
    }
    if (this.detection) {                              // the confirmed alarm
      const x = X(this.detection.t), dd = this.detection;
      this.vline(ctx, x, T + 30, T + ph, STATE_COLOR[dd.model], []);
      ctx.fillStyle = STATE_COLOR[dd.model];
      const text = dd.reference ? `confirmed alarm (${dd.reference})` : `confirmed alarm (+${dd.dt.toFixed(1)} s)`;
      ctx.textAlign = x + 5 + ctx.measureText(text).width < L + pw ? "left" : "right";
      ctx.fillText(text, ctx.textAlign === "left" ? x + 5 : x - 5, T + 42);
    }
    // grid + y axis (one axis: probability 0-1)
    ctx.strokeStyle = INK.grid; ctx.lineWidth = 1; ctx.fillStyle = INK.muted; ctx.textAlign = "right";
    for (const p of [0, 0.5, 1]) {
      const y = Math.round(Y(p)) + 0.5;
      ctx.beginPath(); ctx.moveTo(L, y); ctx.lineTo(L + pw, y); ctx.stroke();
      ctx.fillText(p.toFixed(1), L - 6, y + 4);
    }
    ctx.textAlign = "center";
    const span = this.duration - t0, step = span > 200 ? 60 : span > 80 ? 30 : span > 30 ? 10 : 5;
    for (let t = Math.ceil(t0 / step) * step; t <= this.duration + 0.01; t += step) ctx.fillText(fmtTime(t), X(t), T + ph + 16);
    // thresholds: thin dashed reference lines in the model colour
    ctx.setLineDash([4, 4]); ctx.lineWidth = 1;
    for (const [m, thr] of Object.entries(this.thresholds)) {
      ctx.strokeStyle = MODEL_COLOR[m]; ctx.globalAlpha = 0.7; ctx.beginPath();
      ctx.moveTo(L, Y(thr) + 0.5); ctx.lineTo(L + pw, Y(thr) + 0.5); ctx.stroke(); ctx.globalAlpha = 1;
    }
    ctx.setLineDash([]);
    // each model: step line (its answer holds until its next run) + a dot at each run
    const ends = [];
    for (const [m, pts] of Object.entries(this.series)) {
      if (!pts.length) continue;
      const last = pts[pts.length - 1];
      twoTone((hist) => {
        ctx.strokeStyle = hist ? INK.muted : MODEL_COLOR[m]; ctx.lineWidth = 2; ctx.lineJoin = "round"; ctx.beginPath();
        pts.forEach(([t, p], i) => {
          if (i === 0) ctx.moveTo(X(t), Y(p)); else { ctx.lineTo(X(t), Y(pts[i - 1][1])); ctx.lineTo(X(t), Y(p)); }
        });
        ctx.lineTo(X(Math.max(last[0], Math.min(now, this.duration))), Y(last[1]));
        ctx.stroke();
        for (const [t, p, carried] of pts.slice(-60)) {
          if (carried) continue;                        // value carried to the left edge: no run there
          ctx.fillStyle = INK.surface; ctx.beginPath(); ctx.arc(X(t), Y(p), 5, 0, 2 * Math.PI); ctx.fill();
          ctx.fillStyle = hist ? INK.muted : MODEL_COLOR[m]; ctx.beginPath(); ctx.arc(X(t), Y(p), 3.5, 0, 2 * Math.PI); ctx.fill();
        }
      });
      ends.push([m, last[1]]);
    }
    // direct labels at the right edge, only where they do not collide (the legend always names the lines)
    ends.sort((a, b) => b[1] - a[1]);
    let prevY = -100;
    ctx.textAlign = "left"; ctx.fillStyle = INK.secondary;
    for (const [m, p] of ends) {
      const y = Y(p) + 4;
      if (y - prevY < 15) continue;
      ctx.fillText(`${m} ${p.toFixed(2)}`, L + pw + 6, y); prevY = y;
    }
    // "now" line
    const xn = X(Math.min(now, this.duration));
    ctx.strokeStyle = INK.axis; ctx.beginPath(); ctx.moveTo(Math.round(xn) + 0.5, T); ctx.lineTo(Math.round(xn) + 0.5, T + ph); ctx.stroke();
    // decision timeline band
    const by = T + ph + 24;
    ctx.fillStyle = INK.muted; ctx.textAlign = "right"; ctx.fillText("decision", L - 6, by + band / 2 + 4);
    for (let i = 0; i < this.states.length; i++) {
      const a = this.states[i][0], b = i + 1 < this.states.length ? this.states[i + 1][0] : Math.min(now, this.duration);
      if (b <= a && i + 1 < this.states.length) continue;
      const xa = X(a), x1 = Math.max(X(b), xa + 2);
      twoTone((hist) => {                               // the monitoring history part, faded
        ctx.globalAlpha = hist ? 0.35 : 1;
        ctx.fillStyle = STATE_COLOR[groupOf(this.states[i][1])];
        ctx.fillRect(xa, by, Math.max(1, x1 - xa - 2), band);     // 2px surface gap between periods
        ctx.globalAlpha = 1;
      });
      const label = this.states[i][1];
      ctx.font = "12px system-ui, sans-serif";
      const shift = this.markers.some((m) => Math.abs(m.t - a) < 0.05) ? 20 : 0;     // room for the info icon
      const lx = Math.max(xa, x0 > xa && x0 < x1 ? x0 : xa);    // label in the drive part when the period spans 0:00
      if (ctx.measureText(label).width + 12 + shift < x1 - lx) {
        const g = groupOf(label);
        ctx.fillStyle = g === "Seizure" || g === "Stroke" ? "#0b0b0b" : "#ffffff";
        ctx.textAlign = "left"; ctx.fillText(label, lx + 6 + shift, by + band / 2 + 4);
      }
    }
    // alert markers: an info icon at each alert onset ("Why this alert?"), clickable
    this.hitboxes = [];
    for (const m of this.markers) {
      const cx = X(m.t) + 10, cy = by + band / 2;
      ctx.fillStyle = "#0d0d0d"; ctx.beginPath(); ctx.arc(cx, cy, 8.5, 0, 2 * Math.PI); ctx.fill();
      ctx.strokeStyle = "#ffffff"; ctx.lineWidth = 1.5; ctx.beginPath(); ctx.arc(cx, cy, 8.5, 0, 2 * Math.PI); ctx.stroke();
      ctx.lineWidth = 1; ctx.fillStyle = "#ffffff"; ctx.font = "bold 12px Georgia, serif"; ctx.textAlign = "center";
      ctx.fillText("i", cx, cy + 4);
      this.hitboxes.push({ x: cx, y: cy, id: m.id });
    }
    ctx.font = "12px system-ui, sans-serif";
    // hover: crosshair + tooltip
    if (this.hoverX !== null && this.hoverX >= L && this.hoverX <= L + pw) {
      const t = t0 + (this.hoverX - L) / pw * (this.duration - t0);
      ctx.strokeStyle = INK.secondary; ctx.beginPath(); ctx.moveTo(this.hoverX + 0.5, T); ctx.lineTo(this.hoverX + 0.5, by + band); ctx.stroke();
      const rows = Object.keys(this.series).map((m) => {
        const p = this.pAt(m, t);
        return `<div><span class="key" style="background:${MODEL_COLOR[m]}"></span>${m}: ${p === null ? "-" : p.toFixed(2)}</div>`;
      }).join("");
      this.tip.innerHTML = `<b>${fmtTime(t)}</b>${t < 0 ? " (monitoring history)" : ""}${rows}<div>Decision: ${this.stateAt(t)}</div>`;
      this.tip.hidden = false;
      this.tip.style.left = `${Math.min(this.hoverX + 14, w - 170)}px`;
      this.tip.style.top = "10px";
    }
  }
  vline(ctx, x, y0, y1, color, dash) {
    ctx.strokeStyle = color; ctx.lineWidth = 1.5; ctx.setLineDash(dash); ctx.beginPath();
    ctx.moveTo(Math.round(x) + 0.5, y0); ctx.lineTo(Math.round(x) + 0.5, y1); ctx.stroke();
    ctx.setLineDash([]); ctx.lineWidth = 1;
  }
}

// m:ss; negative times (the monitoring history, before 0:00) get a minus sign
function fmtTime(t) {
  const neg = t < -0.5;
  t = Math.abs(Math.round(t));
  return `${neg ? "−" : ""}${Math.floor(t / 60)}:${String(t % 60).padStart(2, "0")}`;
}

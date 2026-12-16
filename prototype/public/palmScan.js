/* Palm scan engine for Pay With You.
 *
 * Hand tracking runs on this device (MediaPipe Hand Landmarker, WebAssembly). Camera frames are never
 * stored or sent. The only thing that can leave the page is a short list of numbers: hand-shape numbers
 * (see features()) and palm-line numbers (see palmTexture()).
 *
 * Two checks must BOTH pass: the hand's shape, and the pattern of the lines on the palm. The lines are read from
 * an ordinary colour camera, not an infrared palm-vein sensor, so this is still demo-grade. Thresholds below
 * have not been tuned on real people yet.
 */

const VERSION = "0.10.14";
const BUNDLE = `https://cdn.jsdelivr.net/npm/@mediapipe/tasks-vision@${VERSION}/vision_bundle.mjs`;
const WASM = `https://cdn.jsdelivr.net/npm/@mediapipe/tasks-vision@${VERSION}/wasm`;
const MODEL = "https://storage.googleapis.com/mediapipe-models/hand_landmarker/hand_landmarker/float16/1/hand_landmarker.task";

export const NEED_FRAMES = 24;      // good frames collected per scan
export const CONFIRM_FRAMES = 16;   // frames for the confirm and payment scans
export const MATCH_MAX = 0.035;     // mean relative difference allowed between two scans (uncalibrated, see note at the top)
export const LINES_MIN = 0.72;      // how alike two palm-line patterns must be, 1 is identical (uncalibrated)
export const QUALITY_MIN = 1.5;     // below this the palm is too dark, flat or blurry to read lines from
export const TEMPLATE_VERSION = 2;  // bump when features() or palmTexture() change, so old saved numbers are not compared
export const SHAPE_N = 25;          // the first 25 numbers of a template are hand shape, the rest are palm lines

/* Test hook, only honoured on localhost or a local file, so a live site cannot be spoofed from here. */
const local = () => typeof location !== "undefined" && (location.protocol === "file:" || ["localhost", "127.0.0.1"].includes(location.hostname));

export async function loadDetector() {
  if (local() && globalThis.__palmMock) return globalThis.__palmMock;
  const { FilesetResolver, HandLandmarker } = await import(BUNDLE);
  const files = await FilesetResolver.forVisionTasks(WASM);
  const make = delegate => HandLandmarker.createFromOptions(files, {
    baseOptions: { modelAssetPath: MODEL, delegate }, runningMode: "VIDEO", numHands: 1,
    minHandDetectionConfidence: 0.6, minHandPresenceConfidence: 0.6, minTrackingConfidence: 0.6 });
  let lm;
  try { lm = await make("GPU"); } catch { lm = await make("CPU"); }
  return { detect: (video, ts) => lm.detectForVideo(video, ts), close: () => lm.close() };
}

const d3 = (a, b) => Math.hypot(a.x - b.x, a.y - b.y, (a.z || 0) - (b.z || 0));

/* 25 numbers describing the hand's shape. Every length is divided by wrist-to-middle-knuckle, so they do not
   depend on how far the hand is from the camera. Bone lengths do not change when fingers bend. */
export function features(w) {
  const s = d3(w[0], w[9]) || 1, f = [];
  for (const c of [[1, 2, 3, 4], [5, 6, 7, 8], [9, 10, 11, 12], [13, 14, 15, 16], [17, 18, 19, 20]])
    for (let i = 0; i < 3; i++) f.push(d3(w[c[i]], w[c[i + 1]]) / s);              // 15 finger bones
  for (const m of [5, 13, 17]) f.push(d3(w[0], w[m]) / s);                          // 3 wrist to knuckle
  f.push(d3(w[5], w[9]) / s, d3(w[9], w[13]) / s, d3(w[13], w[17]) / s, d3(w[5], w[17]) / s); // 4 palm width
  f.push(d3(w[0], w[1]) / s, d3(w[1], w[5]) / s, d3(w[2], w[5]) / s);              // 3 thumb base
  return f;
}

/* ---- Palm lines. Cut out the square of palm below the knuckles, straighten it, and describe where dark lines run. ---- */
const T = 64, BORDER = 8, CELL = 8, ORIENT = 4, KR = 7, SOFT = 3;   // 64x64 cut-out, 6x6 cells x 4 directions = 144 numbers
const boxBlur = (src, n, r) => {   // separable box blur, edges clamped
  const tmp = new Float32Array(n * n), out = new Float32Array(n * n), k = 2 * r + 1;
  for (let y = 0; y < n; y++) { let a = 0; for (let x = -r; x <= r; x++) a += src[y * n + Math.min(n - 1, Math.max(0, x))];
    for (let x = 0; x < n; x++) { tmp[y * n + x] = a / k; a += src[y * n + Math.min(n - 1, x + r + 1)] - src[y * n + Math.max(0, x - r)]; } }
  for (let x = 0; x < n; x++) { let a = 0; for (let y = -r; y <= r; y++) a += tmp[Math.min(n - 1, Math.max(0, y)) * n + x];
    for (let y = 0; y < n; y++) { out[y * n + x] = a / k; a += tmp[Math.min(n - 1, y + r + 1) * n + x] - tmp[Math.max(0, y - r) * n + x]; } }
  return out;
};
const KERNELS = (() => {   // dark-line detectors: a narrow dip across the line, long and smooth along it
  const sa = 1.5, sl = 4.5, ks = [];
  for (let o = 0; o < ORIENT; o++) {
    const th = o * Math.PI / ORIENT, c = Math.cos(th), s = Math.sin(th), k = new Float32Array((2 * KR + 1) ** 2); let sum = 0;
    for (let y = -KR; y <= KR; y++) for (let x = -KR; x <= KR; x++) {
      const along = x * c + y * s, across = -x * s + y * c;
      const v = (1 - (across * across) / (sa * sa)) * Math.exp(-(across * across) / (2 * sa * sa) - (along * along) / (2 * sl * sl));
      k[(y + KR) * (2 * KR + 1) + x + KR] = v; sum += v; }
    const m = sum / k.length; let n2 = 0; for (let i = 0; i < k.length; i++) { k[i] -= m; n2 += k[i] * k[i]; }
    n2 = Math.sqrt(n2) || 1; for (let i = 0; i < k.length; i++) k[i] /= n2;
    ks.push(k);
  }
  return ks;
})();

/* g: 64x64 grey values 0..255. Returns { t: 144 numbers, q: contrast }. Pure maths, so it can be tested without a camera. */
export function textureFromGray(g) {
  const n = T, low = boxBlur(g, n, 5), hp = new Float32Array(n * n);
  let q = 0; for (let i = 0; i < hp.length; i++) { hp[i] = g[i] - low[i]; q += hp[i] * hp[i]; } q = Math.sqrt(q / hp.length);
  const sq = new Float32Array(n * n); for (let i = 0; i < sq.length; i++) sq[i] = hp[i] * hp[i];
  const sd = boxBlur(sq, n, 5), nm = new Float32Array(n * n);
  for (let i = 0; i < nm.length; i++) nm[i] = hp[i] / (Math.sqrt(sd[i]) + 3);          // even out lighting
  const cells = (n - 2 * BORDER) / CELL, t = [], W = 2 * KR + 1;
  for (let o = 0; o < ORIENT; o++) {
    const resp = new Float32Array(n * n);
    for (let y = BORDER; y < n - BORDER; y++) for (let x = BORDER; x < n - BORDER; x++) {
      let r = 0; for (let j = -KR; j <= KR; j++) for (let i = -KR; i <= KR; i++) {
        const yy = Math.min(n - 1, Math.max(0, y + j)), xx = Math.min(n - 1, Math.max(0, x + i)); r += nm[yy * n + xx] * KERNELS[o][(j + KR) * W + i + KR]; }
      resp[y * n + x] = r > 0 ? r : 0; }
    const soft = boxBlur(boxBlur(resp, n, SOFT), n, SOFT);   // a line that moves a pixel or two still lands in the same cell
    for (let cy = 0; cy < cells; cy++) for (let cx = 0; cx < cells; cx++) t[(cy * cells + cx) * ORIENT + o] = soft[(BORDER + cy * CELL + CELL / 2) * n + BORDER + cx * CELL + CELL / 2];
  }
  return { t: t.map(v => Math.round(v * 10000) / 10000), q };
}

let tcv = null, tctx = null;
/* Reads the palm from one video frame. The picture is used for this one calculation and then discarded. */
export function palmTexture(src, lm, W, H) {
  if (local() && globalThis.__palmTexMock) return globalThis.__palmTexMock(lm);
  try {
    const P = i => ({ x: lm[i].x * W, y: lm[i].y * H });
    const a = P(5), b = P(17), w = P(0), mid = { x: (a.x + b.x) / 2, y: (a.y + b.y) / 2 };
    const pw = Math.hypot(a.x - b.x, a.y - b.y); if (pw < 20) return null;
    const ex = { x: (a.x - b.x) / pw, y: (a.y - b.y) / pw };
    let dx = w.x - mid.x, dy = w.y - mid.y; const dl = Math.hypot(dx, dy) || 1; dx /= dl; dy /= dl;
    const dot = dx * ex.x + dy * ex.y; let ey = { x: dx - dot * ex.x, y: dy - dot * ex.y }; const el = Math.hypot(ey.x, ey.y) || 1; ey = { x: ey.x / el, y: ey.y / el };
    const side = 0.9 * pw, k = side / T, c = { x: mid.x + ey.x * 0.5 * pw, y: mid.y + ey.y * 0.5 * pw };
    const o = { x: c.x - (ex.x + ey.x) * side / 2, y: c.y - (ex.y + ey.y) * side / 2 };
    if (!tcv) { tcv = document.createElement("canvas"); tcv.width = tcv.height = T; tctx = tcv.getContext("2d", { willReadFrequently: true }); }
    tctx.setTransform(1, 0, 0, 1, 0, 0); tctx.clearRect(0, 0, T, T);
    tctx.setTransform(ex.x / k, ey.x / k, ex.y / k, ey.y / k, -(o.x * ex.x + o.y * ex.y) / k, -(o.x * ey.x + o.y * ey.y) / k);
    tctx.drawImage(src, 0, 0, W, H);
    const d = tctx.getImageData(0, 0, T, T).data, g = new Float32Array(T * T);
    for (let i = 0; i < g.length; i++) g[i] = 0.299 * d[i * 4] + 0.587 * d[i * 4 + 1] + 0.114 * d[i * 4 + 2];
    return textureFromGray(g);
  } catch { return null; }
}

export const HINTS = {
  none: "Show your palm to the camera", edge: "Keep your whole hand in view", far: "Move your hand closer",
  near: "Move your hand back a little", open: "Open your hand and spread your fingers", up: "Point your fingers up",
  moving: "Hold still", dim: "Find better light, palm facing the camera", good: "Hold still, scanning" };

export const TEXT = { name: "palm", lift: "Got it. Lift your hand away", again: "Show your palm again to confirm", saved: "Palm saved ✅" };

/* Looks at one camera frame and says what the person should change, or that the frame is good. */
export function assess(res, W, H, trail, src) {
  const lm = res?.landmarks?.[0], w = res?.worldLandmarks?.[0];
  if (!lm || !w || lm.length < 21) { trail.length = 0; return { ok: false, why: "none" }; }
  if (lm.some(p => p.x < 0.03 || p.x > 0.97 || p.y < 0.03 || p.y > 0.97)) return { ok: false, why: "edge", lm };
  const px = p => ({ x: p.x * W, y: p.y * H }), a = px(lm[0]), b = px(lm[12]);
  const span = Math.hypot(a.x - b.x, a.y - b.y) / Math.min(W, H);
  if (span < 0.34) return { ok: false, why: "far", lm };
  if (span > 0.85) return { ok: false, why: "near", lm };
  const spread = [[8, 6], [12, 10], [16, 14], [20, 18]].every(([t, p]) => d3(w[t], w[0]) > d3(w[p], w[0]) * 1.12);
  if (!spread) return { ok: false, why: "open", lm };
  const ang = Math.abs(Math.atan2(lm[9].x * W - a.x, a.y - lm[9].y * H) * 180 / Math.PI);
  if (ang > 35) return { ok: false, why: "up", lm };
  trail.push({ x: lm[0].x, y: lm[0].y }); if (trail.length > 6) trail.shift();
  const still = trail.length >= 4 && Math.max(...trail.map(p => Math.hypot(p.x - trail[0].x, p.y - trail[0].y))) < 0.02;
  if (!still) return { ok: false, why: "moving", lm };
  const tex = palmTexture(src, lm, W, H);
  if (!tex || tex.q < QUALITY_MIN) return { ok: false, why: "dim", lm };
  return { ok: true, why: "good", lm, feat: [...features(w), ...tex.t], side: res.handednesses?.[0]?.[0]?.categoryName };
}

const median = a => { const s = [...a].sort((x, y) => x - y), m = s.length >> 1; return s.length % 2 ? s[m] : (s[m - 1] + s[m]) / 2; };

/* Collects good frames, then returns one template (the median of each number, which ignores a bad frame). */
export function createCollector(need = NEED_FRAMES) {
  const rows = [];
  return {
    add(feat) { if (rows.length < need) rows.push(feat); return rows.length / need; },
    reset() { rows.length = 0; },
    get done() { return rows.length >= need; },
    get progress() { return Math.min(rows.length / need, 1); },
    template() { return rows[0].map((_, i) => median(rows.map(r => r[i]))).map(v => Math.round(v * 10000) / 10000); } };
}

/* Mean relative difference between two templates: 0 is identical. */
export function distance(a, b) {
  if (!a || !b || a.length !== b.length) return 1;
  return a.reduce((t, v, i) => t + Math.abs(v - b[i]) / ((Math.abs(v) + Math.abs(b[i])) / 2 || 1), 0) / a.length;
}
export const scoreOf = dist => Math.max(0, Math.round((1 - dist) * 100));
export const matches = dist => dist <= MATCH_MAX;

/* How alike two palm-line patterns are, from -1 to 1 (correlation). */
export function linesSimilarity(a, b) {
  if (!a || !b || a.length !== b.length || !a.length) return -1;
  const ma = a.reduce((x, y) => x + y, 0) / a.length, mb = b.reduce((x, y) => x + y, 0) / b.length;
  let n = 0, da = 0, db = 0; for (let i = 0; i < a.length; i++) { const x = a[i] - ma, y = b[i] - mb; n += x * y; da += x * x; db += y * y; }
  return da && db ? n / Math.sqrt(da * db) : -1;
}
/* Compares two saved templates. Both the hand shape and the palm lines must match. */
export function compare(a, b) {
  if (!a || !b || a.length !== b.length || a.length <= SHAPE_N) return { ok: false, score: 0, text: "" };
  const shape = distance(a.slice(0, SHAPE_N), b.slice(0, SHAPE_N)), lines = linesSimilarity(a.slice(SHAPE_N), b.slice(SHAPE_N));
  const sScore = scoreOf(shape), lScore = Math.max(0, Math.round(lines * 100));
  return { ok: matches(shape) && lines >= LINES_MIN, score: Math.min(sScore, lScore), text: `Shape ${sScore}% · Lines ${lScore}%` };
}

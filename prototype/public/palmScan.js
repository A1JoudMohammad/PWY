/* Palm scan engine for Pay With You.
 *
 * Hand tracking runs on this device (MediaPipe Hand Landmarker, WebAssembly). Camera frames are never
 * stored or sent. The only thing that can leave the page is a short list of hand-shape numbers (see features()).
 *
 * This is hand SHAPE from an ordinary camera. It is not palm-vein or palm-print recognition (that needs an
 * infrared sensor), so treat it as a demo-grade check. Thresholds below have not been tuned on real people yet.
 */

const VERSION = "0.10.14";
const BUNDLE = `https://cdn.jsdelivr.net/npm/@mediapipe/tasks-vision@${VERSION}/vision_bundle.mjs`;
const WASM = `https://cdn.jsdelivr.net/npm/@mediapipe/tasks-vision@${VERSION}/wasm`;
const MODEL = "https://storage.googleapis.com/mediapipe-models/hand_landmarker/hand_landmarker/float16/1/hand_landmarker.task";

export const NEED_FRAMES = 24;      // good frames collected per scan
export const MATCH_MAX = 0.035;     // mean relative difference allowed between two scans (uncalibrated, see note at the top)
export const TEMPLATE_VERSION = 1;  // bump when features() changes, so old saved numbers are not compared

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

export const HINTS = {
  none: "Show your palm to the camera", edge: "Keep your whole hand in view", far: "Move your hand closer",
  near: "Move your hand back a little", open: "Open your hand and spread your fingers", up: "Point your fingers up",
  moving: "Hold still", good: "Hold still, scanning" };

export const TEXT = { name: "palm", lift: "Got it. Lift your hand away", again: "Show your palm again to confirm", saved: "Palm saved ✅" };

/* Looks at one camera frame and says what the person should change, or that the frame is good. */
export function assess(res, W, H, trail) {
  const lm = res?.landmarks?.[0], w = res?.worldLandmarks?.[0];
  if (!lm || !w || lm.length < 21) { trail.length = 0; return { ok: false, why: "none" }; }
  if (lm.some(p => p.x < 0.03 || p.x > 0.97 || p.y < 0.03 || p.y > 0.97)) return { ok: false, why: "edge", lm };
  const px = p => ({ x: p.x * W, y: p.y * H }), a = px(lm[0]), b = px(lm[12]);
  const span = Math.hypot(a.x - b.x, a.y - b.y) / Math.min(W, H);
  if (span < 0.3) return { ok: false, why: "far", lm };
  if (span > 0.85) return { ok: false, why: "near", lm };
  const spread = [[8, 6], [12, 10], [16, 14], [20, 18]].every(([t, p]) => d3(w[t], w[0]) > d3(w[p], w[0]) * 1.12);
  if (!spread) return { ok: false, why: "open", lm };
  const ang = Math.abs(Math.atan2(lm[9].x * W - a.x, a.y - lm[9].y * H) * 180 / Math.PI);
  if (ang > 35) return { ok: false, why: "up", lm };
  trail.push({ x: lm[0].x, y: lm[0].y }); if (trail.length > 6) trail.shift();
  const still = trail.length >= 4 && Math.max(...trail.map(p => Math.hypot(p.x - trail[0].x, p.y - trail[0].y))) < 0.02;
  if (!still) return { ok: false, why: "moving", lm };
  return { ok: true, why: "good", lm, feat: features(w), side: res.handednesses?.[0]?.[0]?.categoryName };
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

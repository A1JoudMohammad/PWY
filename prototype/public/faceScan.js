/* Face scan engine for Pay With You. Same idea as palmScan.js, with the MediaPipe Face Landmarker.
 *
 * It runs on this device. Camera frames are never stored or sent. Only a short list of face-shape numbers
 * (see features()) can leave the page. This measures face SHAPE from an ordinary camera. It is not the
 * depth-camera face recognition a phone uses, so treat it as a demo-grade check. Thresholds are not tuned yet.
 */
import { createCollector, distance, scoreOf } from "./palmScan.js";
export { createCollector, distance, scoreOf };
export const NEED_FRAMES = 12;      // good frames per scan (a face is steadier than a hand, so fewer are needed)
export const CONFIRM_FRAMES = 8;

const VERSION = "0.10.14";
const BUNDLE = `https://cdn.jsdelivr.net/npm/@mediapipe/tasks-vision@${VERSION}/vision_bundle.mjs`;
const WASM = `https://cdn.jsdelivr.net/npm/@mediapipe/tasks-vision@${VERSION}/wasm`;
const MODEL = "https://storage.googleapis.com/mediapipe-models/face_landmarker/face_landmarker/float16/1/face_landmarker.task";

export const MATCH_MAX = 0.03;      // mean relative difference allowed between two scans (uncalibrated)
export const TEMPLATE_VERSION = 1;
export const matches = dist => dist <= MATCH_MAX;
export const compare = (a, b) => { const d = distance(a, b); return { ok: matches(d), score: scoreOf(d), text: `Match ${scoreOf(d)}%` }; };
export const TEXT = { name: "face", lift: "Got it. Look away for a moment", again: "Look at the camera again to confirm", saved: "Face saved ✅" };

const local = () => typeof location !== "undefined" && (location.protocol === "file:" || ["localhost", "127.0.0.1"].includes(location.hostname));

export async function loadDetector() {
  if (local() && globalThis.__faceMock) return globalThis.__faceMock;
  const { FilesetResolver, FaceLandmarker } = await import(BUNDLE);
  const files = await FilesetResolver.forVisionTasks(WASM);
  const make = delegate => FaceLandmarker.createFromOptions(files, {
    baseOptions: { modelAssetPath: MODEL, delegate }, runningMode: "VIDEO", numFaces: 1,
    minFaceDetectionConfidence: 0.6, minFacePresenceConfidence: 0.6, minTrackingConfidence: 0.6 });
  let lm;
  try { lm = await make("GPU"); } catch { lm = await make("CPU"); }
  /* Same shape as the hand detector: { landmarks: [[...]] } */
  return { detect: (video, ts) => { const r = lm.detectForVideo(video, ts); return { landmarks: r.faceLandmarks || [] }; }, close: () => lm.close() };
}

/* Landmark numbers from the MediaPipe face mesh. */
const PAIRS = [[33,133],[362,263],[133,362],[33,263],[6,1],[1,2],[129,358],[61,291],[0,17],[1,0],[152,17],[10,168],[10,152],
  [234,454],[172,397],[70,300],[105,159],[334,386],[1,33],[1,263],[1,61],[1,291],[152,61],[152,291],[234,33],[454,263],[6,152],[168,6]];

/* 28 numbers describing the face's shape. Each distance is divided by the distance between the outer eye corners,
   so they do not depend on how far you are from the camera. x and z use the picture width, y the picture height. */
export function features(lm, W, H) {
  const P = i => ({ x: lm[i].x * W, y: lm[i].y * H, z: (lm[i].z || 0) * W });
  const d = (a, b) => { const p = P(a), q = P(b); return Math.hypot(p.x - q.x, p.y - q.y, p.z - q.z); };
  const s = d(33, 263) || 1;
  return PAIRS.map(([a, b]) => d(a, b) / s);
}

export const HINTS = {
  none: "Show your face to the camera", edge: "Keep your whole face in view", far: "Move closer", near: "Move back a little",
  centre: "Centre your face", turn: "Look straight at the lens", tilt: "Keep your head level", mouth: "Relax your mouth, no smiling",
  moving: "Hold still", good: "Hold still, scanning" };

/* Looks at one camera frame and says what the person should change, or that the frame is good. */
export function assess(res, W, H, trail) {
  const lm = res?.landmarks?.[0];
  if (!lm || lm.length < 400) { trail.length = 0; return { ok: false, why: "none" }; }
  if (lm.some(p => p.x < 0.01 || p.x > 0.99 || p.y < 0.01 || p.y > 0.99)) return { ok: false, why: "edge", lm };
  const px = i => ({ x: lm[i].x * W, y: lm[i].y * H }), dd = (a, b) => Math.hypot(px(a).x - px(b).x, px(a).y - px(b).y);
  const faceW = dd(234, 454) / Math.min(W, H);
  if (faceW < 0.25) return { ok: false, why: "far", lm };
  if (faceW > 0.95) return { ok: false, why: "near", lm };
  if (Math.abs(lm[1].x - 0.5) > 0.3 || Math.abs(lm[1].y - 0.5) > 0.32) return { ok: false, why: "centre", lm };
  const l = dd(1, 234), r = dd(1, 454), yaw = (l - r) / (l + r);
  const eyeY = (px(33).y + px(263).y) / 2, pitch = (px(1).y - eyeY) / ((px(152).y - eyeY) || 1);
  if (Math.abs(yaw) > 0.17 || pitch < 0.32 || pitch > 0.76) return { ok: false, why: "turn", lm };
  const roll = Math.abs(Math.atan2(px(263).y - px(33).y, px(263).x - px(33).x) * 180 / Math.PI);
  if (roll > 14) return { ok: false, why: "tilt", lm };
  if (dd(13, 14) / (dd(61, 291) || 1) > 0.26) return { ok: false, why: "mouth", lm };
  trail.push({ x: lm[1].x, y: lm[1].y }); if (trail.length > 6) trail.shift();
  const still = trail.length >= 4 && Math.max(...trail.map(p => Math.hypot(p.x - trail[0].x, p.y - trail[0].y))) < 0.02;
  if (!still) return { ok: false, why: "moving", lm };
  return { ok: true, why: "good", lm, feat: features(lm, W, H) };
}

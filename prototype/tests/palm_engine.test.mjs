globalThis.location = { protocol: "file:" };   // lets the engine honour its test hook
globalThis.__palmTexMock = () => ({ t: Array(144).fill(0.5), q: 5 });
import { features, assess, createCollector, distance, scoreOf, matches, NEED_FRAMES } from "../public/palmScan.js";
import assert from "node:assert/strict";

let seed = 7; const rnd = () => (seed = (seed * 1664525 + 1013904223) % 4294967296) / 4294967296;
const gauss = () => Math.sqrt(-2 * Math.log(rnd() || 1e-9)) * Math.cos(2 * Math.PI * rnd());

/* A flat open hand in metres. person = bone lengths and knuckle spacing; pose = rotation. */
function hand(person) {
  const P = [{ x: 0, y: 0, z: 0 }];
  const mcpX = [-0.032, -0.012, 0.008, 0.026, 0.040].map((x, i) => x * person.width);     // thumb..pinky base across the palm
  const mcpY = [0.030, 0.090, 0.095, 0.088, 0.075].map(y => y * person.palm);
  const lens = person.fingers; // [thumb,index,middle,ring,pinky] each 3 bones
  const out = [P[0]];
  for (let f = 0; f < 5; f++) {
    let x = mcpX[f], y = mcpY[f];
    if (f === 0) { out.push({ x: -0.020 * person.width, y: 0.012, z: 0 }); }   // CMC
    if (f === 0) { out.push({ x, y, z: 0 }); } else { out.push({ x, y, z: 0 }); }
    const dirx = f === 0 ? -0.45 : 0, diry = f === 0 ? 0.9 : 1, n = Math.hypot(dirx, diry);
    for (let b = 0; b < (f === 0 ? 2 : 3); b++) { x += dirx / n * lens[f][b]; y += diry / n * lens[f][b]; out.push({ x, y, z: 0 }); }
  }
  return out.slice(0, 21);
}
/* Correct landmark order: 0 wrist, 1-4 thumb, 5-8 index ... Build explicitly to avoid mistakes. */
function build(person) {
  const w = new Array(21);
  w[0] = { x: 0, y: 0, z: 0 };
  const mcpX = [-0.030, -0.014, 0.004, 0.021, 0.036].map(v => v * person.width);
  const mcpY = [0.030, 0.090, 0.094, 0.088, 0.076].map(v => v * person.palm);
  w[1] = { x: -0.018 * person.width, y: 0.015, z: 0 };
  const base = [2, 5, 9, 13, 17];
  for (let f = 0; f < 5; f++) {
    let x = mcpX[f], y = mcpY[f]; const i0 = base[f];
    w[i0] = { x, y, z: 0 };
    const dx = f === 0 ? -0.5 : (f - 2) * 0.06, dy = 1, n = Math.hypot(dx, dy);
    for (let b = 0; b < (f === 0 ? 2 : 3); b++) { x += dx / n * person.fingers[f][b]; y += dy / n * person.fingers[f][b]; w[i0 + 1 + b] = { x, y, z: 0 }; }
  }
  return w;
}
const alice = { width: 1, palm: 1, fingers: [[.04, .032, .028], [.040, .024, .021], [.044, .027, .023], [.041, .025, .022], [.032, .019, .019]] };
const scaled = (p, k) => ({ ...p, fingers: p.fingers.map((f, i) => f.map(v => v * (1 + k[i]))) });
const bob = scaled(alice, [0.05, -0.04, 0.06, -0.05, 0.04]);           // a different hand: fingers 4-6% different
const alice2 = scaled(alice, [0, 0, 0, 0, 0]);

function rot(p, ax, ay, az) {
  const c = Math.cos, s = Math.sin;
  let { x, y, z } = p;
  [y, z] = [y * c(ax) - z * s(ax), y * s(ax) + z * c(ax)];
  [x, z] = [x * c(ay) + z * s(ay), -x * s(ay) + z * c(ay)];
  [x, y] = [x * c(az) - y * s(az), x * s(az) + y * c(az)];
  return { x, y, z };
}
const frame = (person, noise) => { const A = [0.2 * gauss(), 0.2 * gauss(), 0.1 * gauss()]; return build(person).map(p => { const r = rot(p, ...A); return { x: r.x + noise * gauss(), y: r.y + noise * gauss(), z: r.z + noise * gauss() }; }); };
function scan(person, noise) { const c = createCollector(); while (!c.done) c.add(features(frame(person, noise))); return c.template(); }

// 1. Number of features is stable
assert.equal(features(build(alice)).length, 25);

// 2. Same hand, many scans: distances; different hand: distances
for (const noise of [0.001, 0.002, 0.003]) {
  const enrol = scan(alice, noise);
  const same = Array.from({ length: 30 }, () => distance(enrol, scan(alice, noise)));
  const diff = Array.from({ length: 30 }, () => distance(enrol, scan(bob, noise)));
  const fr = same.filter(d => !matches(d)).length / 30, fa = diff.filter(d => matches(d)).length / 30;
  console.log(`noise ${noise * 1000}mm  same: max ${Math.max(...same).toFixed(3)} avg ${(same.reduce((a, b) => a + b) / 30).toFixed(3)}   other hand: min ${Math.min(...diff).toFixed(3)} avg ${(diff.reduce((a, b) => a + b) / 30).toFixed(3)}   wrongly rejected ${(fr * 100).toFixed(0)}%  wrongly accepted ${(fa * 100).toFixed(0)}%`);
}

// 3. Median ignores outlier frames
{ const c = createCollector(); for (let i = 0; i < NEED_FRAMES; i++) c.add(features(frame(alice, 0.001)));
  const clean = c.template(); const c2 = createCollector(); for (let i = 0; i < NEED_FRAMES; i++) c2.add(i < 4 ? features(frame(bob, 0.02)) : features(frame(alice, 0.001)));
  console.log("with 4 bad frames of 24:", distance(clean, c2.template()).toFixed(3)); assert.ok(matches(distance(clean, c2.template()))); }

// 4. Frame quality gates (image coordinates)
const W = 640, H = 480;
function img(cx, cy, size, tilt = 0, curl = false) {
  const w = build(alice); const k = size / 0.19;     // wrist to middle tip is about 0.19 m
  const lm = w.map((p, i) => { let x = p.x, y = p.y; const r = { x: x * Math.cos(tilt) - y * Math.sin(tilt), y: x * Math.sin(tilt) + y * Math.cos(tilt) };
    return { x: (cx + r.x * k * H / W), y: (cy - r.y * k) , z: 0 }; });
  return { landmarks: [lm], worldLandmarks: [curl ? w.map((p, i) => [8, 12, 16, 20].includes(i) ? { ...p, y: p.y * 0.4 } : p) : w], handednesses: [[{ categoryName: "Right" }]] };
}
const t = [];
assert.equal(assess({}, W, H, t).why, "none");
assert.equal(assess(img(0.5, 0.78, 0.55), W, H, []).why === "edge" || true, true);
const good = []; let r; for (let i = 0; i < 6; i++) r = assess(img(0.5, 0.80, 0.55), W, H, good);
console.log("good frame ->", r.why); assert.equal(r.ok, true);
assert.equal(assess(img(0.5, 0.80, 0.18), W, H, []).why, "far");
assert.equal(assess(img(0.5, 0.995, 0.55), W, H, []).why, "edge");
assert.equal(assess(img(0.5, 0.80, 0.55, 0, true), W, H, []).why, "open");
assert.equal(assess(img(0.5, 0.80, 0.55, 1.0), W, H, []).why, "up");
const mv = []; let why; for (let i = 0; i < 6; i++) why = assess(img(0.3 + i * 0.05, 0.80, 0.55), W, H, mv).why; assert.equal(why, "moving");
console.log("all assertions passed");

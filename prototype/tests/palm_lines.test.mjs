// Palm-line descriptor test on simulated palms (no camera needed). Run: node palm_lines.test.mjs
import { textureFromGray, linesSimilarity, compare, LINES_MIN, QUALITY_MIN, SHAPE_N, features } from "../public/palmScan.js";
let seed = 7; const rnd = () => (seed = (seed * 1664525 + 1013904223) % 4294967296) / 4294967296;
const gauss = () => Math.sqrt(-2 * Math.log(rnd() || 1e-9)) * Math.cos(2 * Math.PI * rnd());
const N = 64;
// three principal lines every palm has (heart, head, life), each as a curve of points
const BASE = [[[6,20],[22,17],[40,19],[58,26]], [[6,32],[24,31],[42,36],[58,46]], [[14,10],[10,30],[16,46],[30,58]]];
function person(shared) {   // shared: how far this person's principal lines may differ (px)
  const lines = BASE.map(c => c.map(([x, y]) => [x + shared * gauss(), y + shared * gauss()]));
  const nm = 5 + Math.floor(rnd() * 4);
  for (let i = 0; i < nm; i++) { const x = 6 + rnd() * 52, y = 6 + rnd() * 52, a = rnd() * 6.28, l = 8 + rnd() * 18, b = a + 0.5 * gauss();
    lines.push([[x, y], [x + Math.cos(a) * l * .5, y + Math.sin(a) * l * .5], [x + Math.cos(a) * l * .5 + Math.cos(b) * l * .5, y + Math.sin(a) * l * .5 + Math.sin(b) * l * .5]]); }
  return { lines, depth: lines.map(() => 14 + rnd() * 14) };
}
function capture(p, opt = {}) {
  const sh = opt.shift ?? 2, rot = (opt.rot ?? 3) * Math.PI / 180, sc = 1 + (opt.scale ?? .03) * gauss();
  const dx = sh * gauss(), dy = sh * gauss(), r = rot * gauss(), cr = Math.cos(r), sr = Math.sin(r);
  const tr = ([x, y]) => { x = (x - 32) * sc; y = (y - 32) * sc; return [32 + x * cr - y * sr + dx, 32 + x * sr + y * cr + dy]; };
  const g = new Float32Array(N * N), gain = 1 + (opt.light ?? .15) * gauss(), gx = (opt.grad ?? 30) * gauss(), gy = (opt.grad ?? 30) * gauss();
  for (let y = 0; y < N; y++) for (let x = 0; x < N; x++) g[y * N + x] = (165 + gx * (x - 32) / 32 + gy * (y - 32) / 32) * gain;
  p.lines.forEach((line, li) => {
    const pts = []; for (let t = 0; t <= 1; t += 0.04) { // quadratic/cubic through given points (piecewise linear is enough at this scale)
      const f = t * (line.length - 1), i = Math.min(line.length - 2, Math.floor(f)), u = f - i;
      pts.push(tr([line[i][0] * (1 - u) + line[i + 1][0] * u, line[i][1] * (1 - u) + line[i + 1][1] * u])); }
    for (let y = 0; y < N; y++) for (let x = 0; x < N; x++) { let d2 = 1e9;
      for (const [px, py] of pts) d2 = Math.min(d2, (px - x) ** 2 + (py - y) ** 2);
      g[y * N + x] -= p.depth[li] * Math.exp(-d2 / (2 * 1.3 * 1.3)); } });
  const out = new Float32Array(N * N);   // webcam softness + sensor noise
  for (let y = 0; y < N; y++) for (let x = 0; x < N; x++) { let a = 0, c = 0; for (let j = -1; j <= 1; j++) for (let i = -1; i <= 1; i++) { const xx = x + i, yy = y + j; if (xx >= 0 && yy >= 0 && xx < N && yy < N) { a += g[yy * N + xx]; c++; } } out[y * N + x] = a / c + (opt.noise ?? 4) * gauss(); }
  return out;
}
const sim = (a, b) => linesSimilarity(a, b);
function run(label, shared, opt) {
  const P = Array.from({ length: 12 }, () => person(shared)), tpl = P.map(p => textureFromGray(capture(p, opt)).t);
  const same = [], diff = [];
  P.forEach((p, i) => { for (let k = 0; k < 6; k++) same.push(sim(tpl[i], textureFromGray(capture(p, opt)).t)); P.forEach((_, j) => { if (j > i) diff.push(sim(tpl[i], tpl[j])); }); });
  const mn = a => Math.min(...a), mx = a => Math.max(...a), avg = a => a.reduce((x, y) => x + y, 0) / a.length;
  console.log(`${label}: same-palm min ${mn(same).toFixed(2)} avg ${avg(same).toFixed(2)} | different-palm max ${mx(diff).toFixed(2)} avg ${avg(diff).toFixed(2)}`);
  return { same, diff };
}
let fails = 0; const ok = (n, c, x = "") => { console.log((c ? "PASS " : "FAIL ") + n + (x ? " " + x : "")); if (!c) fails++; };
const a = run("typical ", 4, { shift: 1.2, rot: 2 }), b = run("shared lines (people alike)", 1.5, { shift: 1.2, rot: 2 }), c = run("harsh capture", 4, { shift: 3, rot: 5, light: .25, noise: 8 });
const mn = a => Math.min(...a), mx = a => Math.max(...a);
const rate = x => x.same.filter(v => v >= LINES_MIN).length / x.same.length;
ok("the right palm passes on most single tries (typical, 3 tries are allowed)", rate(a) >= 0.85, `${Math.round(rate(a) * 100)}% per try`);
console.log(`  (info) right palm per-try pass rate: alike-lines ${Math.round(rate(b) * 100)}%, harsh capture ${Math.round(rate(c) * 100)}%`);
ok("different palms always below threshold (typical)", mx(a.diff) < LINES_MIN, `max ${mx(a.diff).toFixed(2)}`);
ok("different palms below threshold even when principal lines are nearly alike", mx(b.diff) < LINES_MIN, `max ${mx(b.diff).toFixed(2)}`);
ok("harsh capture: different palms still rejected", mx(c.diff) < LINES_MIN, `max ${mx(c.diff).toFixed(2)}`);
console.log(`  (info) harsh capture: same-palm min ${mn(c.same).toFixed(2)}`);
// quality gate: a flat grey image has no lines to read
const flat = new Float32Array(N * N).fill(150); ok("flat image fails the quality gate", textureFromGray(flat).q < QUALITY_MIN);
const dark = capture(person(4), { noise: 0.3 }).map(v => v * 0.02); ok("nearly black image fails the quality gate", textureFromGray(dark).q < QUALITY_MIN, textureFromGray(dark).q.toFixed(2));
ok("a normal capture passes the quality gate", textureFromGray(capture(person(4), {})).q >= QUALITY_MIN, textureFromGray(capture(person(4), {})).q.toFixed(2));
// compare(): needs BOTH shape and lines
const shape = Array.from({ length: SHAPE_N }, (_, i) => 0.3 + i * 0.01), t1 = textureFromGray(capture(person(4), {})).t, t2 = textureFromGray(capture(person(4), {})).t;
ok("same shape + same lines: match", compare([...shape, ...t1], [...shape, ...t1]).ok);
ok("same shape + different lines: rejected", !compare([...shape, ...t1], [...shape, ...t2]).ok, compare([...shape, ...t1], [...shape, ...t2]).text);
ok("different shape + same lines: rejected", !compare([...shape, ...t1], [...shape.map(v => v * 1.08), ...t1]).ok);
ok("old-format template (shape only) never matches", !compare(shape, [...shape, ...t1]).ok);
console.log(fails ? `\n${fails} FAILED` : "\nall passed"); process.exit(fails ? 1 : 0);

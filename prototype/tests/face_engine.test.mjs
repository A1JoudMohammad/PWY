import "./mockface.js";
import { features, assess, createCollector, distance, scoreOf, matches, NEED_FRAMES } from "../public/faceScan.js";
import assert from "node:assert/strict";
const W = 640, H = 480, B = globalThis.__faceBuild;
const scan = (person, o = {}) => { const c = createCollector(); while (!c.done) c.add(features(B(person, o), W, H)); return c.template(); };

assert.equal(features(B("ana"), W, H).length, 28);
const enrol = scan("ana");
const same = Array.from({ length: 30 }, () => distance(enrol, scan("ana")));
const diff = Array.from({ length: 30 }, () => distance(enrol, scan("sara")));
console.log(`same face: max ${Math.max(...same).toFixed(4)}  other face (4-5% different): min ${Math.min(...diff).toFixed(4)} avg ${(diff.reduce((a,b)=>a+b)/30).toFixed(4)}`);
console.log("wrongly rejected", same.filter(d => !matches(d)).length, "/30   wrongly accepted", diff.filter(matches).length, "/30");
assert.ok(same.every(matches)); assert.ok(diff.every(d => !matches(d)));
console.log("score for same face", scoreOf(Math.max(...same)), "  other face", scoreOf(Math.min(...diff)));

const t = [], a = (o, n = 6, person = "ana") => { let r; const tr = []; for (let i = 0; i < n; i++) r = assess({ landmarks: [B(person, o)] }, W, H, tr); return r; };
assert.equal(assess({}, W, H, t).why, "none");
assert.equal(a({}).ok, true);
assert.equal(a({ size: 0.5 }).why, "far");
assert.equal(a({ size: 2.6 }).why, "edge");
assert.equal(a({ dx: 0.4 }).why === "edge" || a({ dx: 0.4 }).why === "centre", true);
assert.equal(a({ yaw: 0.12 }).why, "turn");
assert.equal(a({ roll: 0.4 }).why, "tilt");
assert.equal(a({ open: true }).why, "mouth");
const tr = []; let why; for (let i = 0; i < 6; i++) why = assess({ landmarks: [B("ana", { dx: i * 0.03 })] }, W, H, tr).why; assert.equal(why, "moving");
console.log("all assertions passed");

"""Checks that the palm cut-out follows the hand: same lines, different position/rotation/size -> same numbers.
Run with:  python3 -m http.server 8123 --directory ../public   then  python3 palm_roi.py"""
from playwright.sync_api import sync_playwright
JS = r"""
async () => {
  const m = await import("/palmScan.js");
  const W = 640, H = 480;
  let z = 3; const r = () => (z = (z * 1664525 + 1013904223) % 4294967296) / 4294967296;
  const mk = () => Array.from({ length: 9 }, () => { const x = 6 + r() * 52, y = 6 + r() * 52, a = r() * 6.28, l = 12 + r() * 22; return [[x, y], [x + Math.cos(a) * l, y + Math.sin(a) * l]]; });
  const A = mk(), B = mk();
  function frame(lines, cx, cy, ang, side, grain) {
    const cv = document.createElement("canvas"); cv.width = W; cv.height = H; const c = cv.getContext("2d");
    c.fillStyle = "rgb(190,150,125)"; c.fillRect(0, 0, W, H);
    const ex = [Math.cos(ang), Math.sin(ang)], ey = [-Math.sin(ang), Math.cos(ang)], k = side / 64;
    const P = ([x, y]) => [cx + ex[0] * (x - 32) * k + ey[0] * (y - 32) * k, cy + ex[1] * (x - 32) * k + ey[1] * (y - 32) * k];
    c.strokeStyle = "rgba(95,60,50,0.55)"; c.lineWidth = Math.max(1.2, 1.4 * k); c.lineCap = "round";
    for (const [a, b] of lines) { const p = P(a), q = P(b); c.beginPath(); c.moveTo(...p); c.lineTo(...q); c.stroke(); }
    if (grain) { const d = c.getImageData(0, 0, W, H); for (let i = 0; i < d.data.length; i += 4) { const n = (r() - .5) * grain; d.data[i] += n; d.data[i+1] += n; d.data[i+2] += n; } c.putImageData(d, 0, 0); }
    const pw = side / 0.9, mid = [cx - ey[0] * 0.5 * pw, cy - ey[1] * 0.5 * pw], lm = Array.from({ length: 21 }, () => ({ x: .5, y: .5 }));
    const put = (i, p) => lm[i] = { x: p[0] / W, y: p[1] / H };
    put(5, [mid[0] + ex[0] * pw / 2, mid[1] + ex[1] * pw / 2]); put(17, [mid[0] - ex[0] * pw / 2, mid[1] - ex[1] * pw / 2]); put(0, [mid[0] + ey[0] * pw, mid[1] + ey[1] * pw]);
    return m.palmTexture(cv, lm, W, H);
  }
  const t1 = frame(A, 320, 250, 0, 150, 10), t2 = frame(A, 300, 270, 0.35, 170, 10), t3 = frame(A, 340, 230, -0.3, 130, 10), tb = frame(B, 320, 250, 0, 150, 10);
  return { shifted: m.linesSimilarity(t1.t, t2.t), rotated: m.linesSimilarity(t1.t, t3.t), other: m.linesSimilarity(t1.t, tb.t), q: t1.q };
}
"""
with sync_playwright() as p:
    b = p.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"]); pg = b.new_page(); pg.goto("http://localhost:8123/index.html")
    r = pg.evaluate(JS); print(r); bad = 0
    for n, c in [("same palm moved + resized reads alike", r["shifted"] > 0.8), ("same palm rotated + resized reads alike", r["rotated"] > 0.8), ("a different palm reads differently", r["other"] < 0.5), ("quality gate passes a clear palm", r["q"] > 1.5)]:
        print(("PASS " if c else "FAIL ") + n); bad += not c
    print(f"{bad} failed"); b.close()

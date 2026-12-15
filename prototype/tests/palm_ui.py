"""End-to-end test of the palm scan screen with a stand-in detector (the real model needs internet).
Run:  python3 -m http.server 8123 --directory ../public   (in another shell), then  python3 palm_ui.py"""
import re, sys, json
from playwright.sync_api import sync_playwright
OUT = __file__.rsplit("/", 1)[0] + "/shots/"
URL = "http://localhost:8123/index.html"
MOCK = r"""
(() => {
  let seed = 11; const rnd = () => (seed = (seed * 1664525 + 1013904223) % 4294967296) / 4294967296;
  const gauss = () => Math.sqrt(-2 * Math.log(rnd() || 1e-9)) * Math.cos(2 * Math.PI * rnd());
  const P = { alice: [[.04,.032,.028],[.040,.024,.021],[.044,.027,.023],[.041,.025,.022],[.032,.019,.019]] };
  P.bob = P.alice.map((f,i)=>f.map(v=>v*(1+[.09,-.08,.1,-.09,.08][i])));
  function build(person) {
    const w = new Array(21); w[0] = {x:0,y:0,z:0};
    const mx=[-.030,-.014,.004,.021,.036], my=[.030,.090,.094,.088,.076]; w[1]={x:-.018,y:.015,z:0};
    [2,5,9,13,17].forEach((i0,f)=>{ let x=mx[f],y=my[f]; w[i0]={x,y,z:0}; const dx=f===0?-.5:(f-2)*.06,n=Math.hypot(dx,1);
      for(let b=0;b<(f===0?2:3);b++){x+=dx/n*P[person][f][b];y+=1/n*P[person][f][b];w[i0+1+b]={x,y,z:0};} });
    return w;
  }
  window.__scene = { mode: "good", person: "alice", noise: 0.0015, calls: 0 };
  window.__palmMock = { detect() {
    const s = window.__scene; s.calls++;
    if (s.mode === "none") return { landmarks: [], worldLandmarks: [], handednesses: [] };
    const size = s.mode === "far" ? 0.15 : 0.55, cy = s.mode === "edge" ? 0.995 : 0.82, jit = s.mode === "shake" ? 0.08 * Math.sin(s.calls) : 0;
    const w = build(s.person), k = size / 0.19, W = 640, H = 480;
    const A=[.2*gauss(),.2*gauss(),.1*gauss()];
    const rot=p=>{let{x,y,z}=p;[y,z]=[y*Math.cos(A[0])-z*Math.sin(A[0]),y*Math.sin(A[0])+z*Math.cos(A[0])];[x,z]=[x*Math.cos(A[1])+z*Math.sin(A[1]),-x*Math.sin(A[1])+z*Math.cos(A[1])];[x,y]=[x*Math.cos(A[2])-y*Math.sin(A[2]),x*Math.sin(A[2])+y*Math.cos(A[2])];return{x,y,z}};
    const lm = w.map(p => ({ x: 0.5 + jit + p.x * k * H / W, y: cy - p.y * k, z: 0 }));
    const wl = w.map((p,i) => { const r = rot(p); const curl = s.mode === "curl" && [8,12,16,20].includes(i) ? 0.4 : 1;
      return { x: r.x + s.noise*gauss(), y: r.y*curl + s.noise*gauss(), z: r.z + s.noise*gauss() }; });
    return { landmarks: [lm], worldLandmarks: [wl], handednesses: [[{ categoryName: "Right" }]] };
  }, close() {} };
  // stand-in for the palm-line reader: each person has their own fixed pattern, plus a little noise each frame
  const pat = name => { let z = name === "alice" ? 5 : 99; const r = () => (z = (z * 1664525 + 1013904223) % 4294967296) / 4294967296; return Array.from({ length: 144 }, () => r() * r() * 2); };
  const PAT = { alice: pat("alice"), bob: pat("bob") };
  window.__palmTexMock = () => { const s = window.__scene; if (s.mode === "dim") return { t: PAT.alice, q: 0.4 };
    return { t: PAT[s.lines || s.person].map(v => Math.max(0, v + 0.05 * gauss())), q: 6 }; };
})();
"""
FAKECAM = ["--no-sandbox", "--use-fake-device-for-media-stream", "--use-fake-ui-for-media-stream", "--autoplay-policy=no-user-gesture-required"]
res = []
def ok(name, cond, extra=""):
    res.append((name, bool(cond))); print(("PASS " if cond else "FAIL ") + name + (" " + str(extra) if extra else ""))

def to_palm(pg, theme="mid"):
    pg.goto(URL); pg.wait_for_selector("#intro.s-pick [data-who]", timeout=8000); pg.click('[data-who="customer"]'); pg.click(f'.ip[data-start="{theme}"]'); pg.click('[data-go="1"]')
    pg.fill('input[name="name"]', "Test"); pg.fill("#emailIn", "test"); pg.click('[data-mail="@gmail.com"]'); pg.fill('input[name="password"]', "password123")
    pg.click('button[type="submit"]'); pg.click('[data-bank="NBK"]'); pg.click("#connect"); pg.wait_for_selector("#otp")
    pg.fill("#otp", pg.inner_text("#demoCode")); pg.click("#confirm:not([disabled])"); pg.wait_for_selector("text=Bank linked"); pg.click('button[data-go="3"]')
    pg.wait_for_selector('[data-method="palm"]'); pg.click('[data-method="palm"]')

def scene(pg, **kw): pg.evaluate("kw => Object.assign(window.__scene, kw)", kw)
def hint(pg): return pg.inner_text("#phint")

with sync_playwright() as p:
    b = p.chromium.launch(executable_path="/usr/bin/google-chrome", args=FAKECAM)
    # --- A. full happy path, then the mismatch path
    ctx = b.new_context(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True, permissions=["camera"]); ctx.route(re.compile(r"^https?://(?!localhost)"), lambda r: r.abort())
    ctx.add_init_script(MOCK); pg = ctx.new_page(); errs = []; pg.on("pageerror", lambda e: errs.append(str(e)))
    to_palm(pg)
    pg.wait_for_selector("#palmscan[data-state]", timeout=5000)
    scene(pg, mode="none"); pg.wait_for_function("document.querySelector('#phint').textContent.includes('Show your palm')", timeout=15000)
    ok("asks for a palm when no hand is visible", True, hint(pg)); pg.screenshot(path=OUT + "01_none.png")
    for mode, word in [("far", "closer"), ("edge", "whole hand"), ("curl", "Open your hand"), ("shake", "Hold still"), ("dim", "better light")]:
        scene(pg, mode=mode); pg.wait_for_function("w => document.querySelector('#phint').textContent.includes(w)", arg=word, timeout=8000)
        ok(f"coaching for '{mode}'", True, hint(pg)); 
        if mode == "curl": pg.screenshot(path=OUT + "02_open.png")
    scene(pg, mode="good"); pg.wait_for_function("document.querySelector('#palmscan').dataset.state==='scan'", timeout=8000)
    pg.screenshot(path=OUT + "03_scanning.png"); ok("scanning state shown for a good hand", True, hint(pg))
    pg.wait_for_function("document.querySelector('#phint').textContent.includes('Lift')", timeout=20000); ok("first scan completes, asks to lift hand", True)
    scene(pg, mode="none"); pg.wait_for_function("document.querySelector('#phint').textContent.includes('again to confirm')", timeout=8000); ok("after lifting, asks to confirm", True)
    scene(pg, mode="good", person="bob")   # a different hand on the confirm scan
    pg.wait_for_function("document.querySelector('#phint').textContent.includes('try again')", timeout=20000)
    ok("a different hand is rejected on confirm", "Shape" in pg.inner_text("#pnote"), pg.inner_text("#pnote")); pg.screenshot(path=OUT + "04_mismatch.png")
    ok("Continue is still locked after a mismatch", pg.is_disabled("#next"))
    ok("the rejection shows both scores", "Shape" in pg.inner_text("#pnote") and "Lines" in pg.inner_text("#pnote"), pg.inner_text("#pnote"))
    # same hand SHAPE but different palm LINES must also be rejected (this is the new check)
    scene(pg, mode="good", person="alice", lines="alice")
    pg.wait_for_function("document.querySelector('#phint').textContent.includes('Lift')", timeout=20000)
    scene(pg, mode="none"); pg.wait_for_function("document.querySelector('#phint').textContent.includes('again to confirm')", timeout=8000)
    scene(pg, mode="good", person="alice", lines="bob")
    pg.wait_for_function("document.querySelector('#phint').textContent.includes('try again')", timeout=20000)
    ok("same hand shape but different palm lines is rejected", "Lines" in pg.inner_text("#pnote"), pg.inner_text("#pnote"))
    scene(pg, mode="good", person="alice", lines="alice")
    scene(pg, mode="good", person="alice")
    pg.wait_for_function("document.querySelector('#phint').textContent.includes('Lift')", timeout=20000)
    scene(pg, mode="none"); pg.wait_for_function("document.querySelector('#phint').textContent.includes('again to confirm')", timeout=8000)
    scene(pg, mode="good", person="alice"); pg.wait_for_function("document.querySelector('#phint').textContent.includes('Palm saved')", timeout=20000)
    pg.screenshot(path=OUT + "05_saved.png")
    ok("same hand confirms and saves", True, pg.inner_text("#pnote"))
    ok("template is 169 numbers (25 shape + 144 lines), in memory only", pg.evaluate("state.palmTemplate?.f?.length") == 169 and pg.evaluate("!JSON.stringify(localStorage).includes('palmTemplate')"))
    ok("camera is released after saving", pg.evaluate("camStream === null"))
    ok("Continue unlocked", not pg.is_disabled("#next"))
    pg.click("#next"); pg.wait_for_selector("#activate"); ok("goes on to activate with palm ID", "PWY-" in pg.inner_text("main, #stage, body"))
    ok("no JS errors (flow A)", not errs, errs[:2]); ctx.close()
    # --- B. detector cannot load -> clear message + demo fallback still works
    ctx = b.new_context(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True, permissions=["camera"]); ctx.route(re.compile(r"^https?://(?!localhost)"), lambda r: r.abort())
    ctx.add_init_script("window.__palmMock = null;"); pg = ctx.new_page(); errs = []; pg.on("pageerror", lambda e: errs.append(str(e)))
    to_palm(pg); pg.wait_for_selector("#pfail:not([hidden])", timeout=20000); ok("offline: shows an error and two buttons", "could not load" in hint(pg), hint(pg)); pg.screenshot(path=OUT + "06_offline.png")
    ok("offline: camera is switched off", pg.evaluate("camStream === null"))
    pg.click("#palmDemo"); pg.wait_for_selector("#scan"); ok("demo scan fallback appears", True)
    ok("no JS errors (flow B)", not errs, errs[:2]); ctx.close()
    # --- C. camera blocked
    ctx = b.new_context(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True); ctx.route(re.compile(r"^https?://(?!localhost)"), lambda r: r.abort())
    ctx.add_init_script(MOCK + "navigator.mediaDevices.getUserMedia = () => Promise.reject(new DOMException('denied','NotAllowedError'));"); pg = ctx.new_page()
    to_palm(pg); pg.wait_for_selector("#pfail:not([hidden])", timeout=8000); ok("camera blocked: clear message", "camera is off" in hint(pg).lower(), hint(pg)); ctx.close()
    # --- D. leaving the screen mid-scan stops camera and loop
    ctx = b.new_context(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True, permissions=["camera"]); ctx.route(re.compile(r"^https?://(?!localhost)"), lambda r: r.abort())
    ctx.add_init_script(MOCK); pg = ctx.new_page(); to_palm(pg); pg.wait_for_selector("#palmscan[data-state='scan'], #palmscan[data-state='aim']", timeout=15000)
    pg.click('[data-go="3"]'); pg.wait_for_selector("[data-method]"); pg.wait_for_timeout(500)
    c1 = pg.evaluate("window.__scene.calls"); pg.wait_for_timeout(600); c2 = pg.evaluate("window.__scene.calls")
    ok("leaving the screen stops the detector", c1 == c2, (c1, c2)); ok("leaving the screen releases the camera", pg.evaluate("camStream === null")); ctx.close()
    b.close()
bad = [n for n, c in res if not c]; print("\n%d checks, %d failed" % (len(res), len(bad))); sys.exit(1 if bad else 0)

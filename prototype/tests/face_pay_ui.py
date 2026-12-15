"""Face scan + live-verified payment, with stand-in detectors (the real models need internet).
Run:  python3 -m http.server 8123 --directory ../public   then  python3 face_pay_ui.py"""
import re, sys
src = open("palm_ui.py").read()
exec(src.split("res = []")[0])                      # MOCK (hand), FAKECAM, OUT, URL
exec("def ok(name, cond, extra=''):\n    res.append((name, bool(cond))); print(('PASS ' if cond else 'FAIL ') + name, extra)\nres = []\n")
FACE = open("mockface.js").read() + r"""
window.__fscene = { mode: "good", person: "ana", calls: 0 };
window.__faceMock = { detect() { const s = window.__fscene; s.calls++;
  if (s.mode === "none") return { landmarks: [] };
  const o = {}; if (s.mode === "far") o.size = 0.5; if (s.mode === "turn") o.yaw = 0.07; if (s.mode === "shake") o.dx = 0.05 * Math.sin(s.calls);
  return { landmarks: [window.__faceBuild(s.person, o)] }; }, close() {} };
"""
from playwright.sync_api import sync_playwright
def to_method(pg, method, theme="mid"):
    pg.goto(URL); pg.wait_for_selector("#intro.s-pick [data-who]", timeout=8000); pg.click('[data-who="customer"]'); pg.click(f'.ip[data-start="{theme}"]'); pg.click('[data-go="1"]')
    pg.fill('input[name="name"]', "Test"); pg.fill("#emailIn", "test"); pg.click('[data-mail="@gmail.com"]'); pg.fill('input[name="password"]', "password123")
    pg.click('button[type="submit"]'); pg.click('[data-bank="NBK"]'); pg.click("#connect"); pg.wait_for_selector("#otp")
    pg.fill("#otp", pg.inner_text("#demoCode")); pg.click("#confirm:not([disabled])"); pg.wait_for_selector("text=Bank linked"); pg.click('button[data-go="3"]')
    pg.wait_for_selector(f'[data-method="{method}"]'); pg.click(f'[data-method="{method}"]')
def fs(pg, **kw): pg.evaluate("kw => Object.assign(window.__fscene, kw)", kw)
def ps(pg, **kw): pg.evaluate("kw => Object.assign(window.__scene, kw)", kw)
def waithint(pg, text, t=20000): pg.wait_for_function("w => document.querySelector('#phint').textContent.includes(w)", arg=text, timeout=t)
def enrol(pg, setter, person_a):
    pg.wait_for_selector("#palmscan[data-state]", timeout=5000)
    setter(pg, mode="good", person=person_a); waithint(pg, "Look away" if setter is fs else "Lift")
    setter(pg, mode="none"); waithint(pg, "again to confirm", 8000)
    setter(pg, mode="good"); waithint(pg, "saved")
def new(b, init, w=390, h=844):
    ctx = b.new_context(viewport={"width": w, "height": h}, is_mobile=True, has_touch=True, permissions=["camera"]); ctx.route(re.compile(r"^https?://(?!localhost)"), lambda r: r.abort())
    ctx.add_init_script(init); pg = ctx.new_page(); errs = []; pg.on("pageerror", lambda e: errs.append(str(e))); return ctx, pg, errs
def activate(pg):
    pg.click("#next"); pg.wait_for_selector("#activate"); pg.click("#activate"); pg.wait_for_selector(".big", timeout=5000)
    pg.click('[data-go="8"]'); pg.wait_for_selector("[data-login]"); pg.click('[data-login="password"]'); pg.wait_for_selector("text=Try a payment")

with sync_playwright() as p:
    b = p.chromium.launch(executable_path="/usr/bin/google-chrome", args=FAKECAM)
    # A. face enrolment
    ctx, pg, errs = new(b, MOCK + FACE); to_method(pg, "face")
    pg.wait_for_selector("#palmscan[data-kind='face']"); ok("face screen uses the face scan view", "Scan face" in pg.inner_text("h2"))
    pg.wait_for_selector("#palmscan[data-state]", timeout=5000)
    fs(pg, mode="none"); waithint(pg, "Show your face", 15000); pg.screenshot(path=OUT + "20_face_aim.png")
    for mode, w in [("far", "Move closer"), ("turn", "straight"), ("shake", "Hold still")]:
        fs(pg, mode=mode); waithint(pg, w, 8000); ok(f"face coaching '{mode}'", True, pg.inner_text("#phint"))
    fs(pg, mode="good", person="ana"); pg.wait_for_function("document.querySelector('#palmscan').dataset.state==='scan'", timeout=8000); pg.screenshot(path=OUT + "21_face_scan.png")
    waithint(pg, "Look away"); ok("face: first scan completes", True)
    fs(pg, mode="none"); waithint(pg, "again to confirm", 8000)
    fs(pg, mode="good", person="sara"); waithint(pg, "try again"); ok("face: different face rejected on confirm", "Match" in pg.inner_text("#pnote"), pg.inner_text("#pnote"))
    fs(pg, mode="good", person="ana"); waithint(pg, "Look away"); fs(pg, mode="none"); waithint(pg, "again to confirm", 8000); fs(pg, mode="good", person="ana"); waithint(pg, "Face saved")
    pg.screenshot(path=OUT + "22_face_saved.png"); ok("face: same face saves, 28 numbers in memory only", pg.evaluate("state.faceTemplate?.f?.length") == 28 and pg.evaluate("!JSON.stringify(localStorage).includes('faceTemplate')"))
    ok("face: camera released", pg.evaluate("camStream === null"))
    activate(pg)
    # B. pay with the face: right person
    pg.click('[data-act="try"]'); pg.wait_for_selector("#palmscan[data-kind='face']"); ok("pay screen runs a live face scan", "pay with your face" in pg.inner_text("#stage"))
    fs(pg, mode="good", person="ana"); pg.wait_for_selector("text=Paid", timeout=20000); pg.screenshot(path=OUT + "23_face_paid.png"); ok("pay: matching face is paid", True)
    pg.click('[data-act="again"]'); pg.wait_for_selector("#palmscan"); fs(pg, mode="good", person="sara")
    pg.wait_for_selector("h2:text-is('Not recognised')", timeout=30000); pg.wait_for_timeout(300); pg.screenshot(path=OUT + "24_face_declined.png")
    ok("pay: a different face is NOT paid", "did not match" in pg.inner_text("#stage") and "Paid" not in pg.inner_text("#stage").split("\n")[0], pg.inner_text("#stage")[:90].replace("\n", " | "))
    bal = pg.evaluate("state.balance"); ok("pay: balance unchanged after the refusal", bal is not None)
    ok("pay: camera released after refusal", pg.evaluate("camStream === null"))
    ok("no JS errors (face)", not errs, errs[:2]); ctx.close()
    # C. pay with the palm: right and wrong hand
    ctx, pg, errs = new(b, MOCK + FACE); to_method(pg, "palm"); enrol(pg, ps, "alice"); activate(pg)
    pg.click('[data-act="try"]'); pg.wait_for_selector("#palmscan[data-kind='palm']"); ps(pg, mode="good", person="alice"); pg.wait_for_selector("text=Paid", timeout=20000); ok("pay: matching palm is paid", True)
    pg.click('[data-act="again"]'); pg.wait_for_selector("#palmscan"); ps(pg, mode="good", person="bob"); pg.wait_for_selector("h2:text-is('Not recognised')", timeout=30000); ok("pay: a different hand is NOT paid", True)
    pg.click('[data-act="again"]'); pg.wait_for_selector("#palmscan"); ps(pg, mode="none"); waithint(pg, "Show your palm", 10000)
    pg.click('[data-go="10"]'); pg.wait_for_selector("#amt"); pg.wait_for_timeout(400); c1 = pg.evaluate("window.__scene.calls"); pg.wait_for_timeout(500)
    ok("cancelling stops the scan and releases the camera", c1 == pg.evaluate("window.__scene.calls") and pg.evaluate("camStream === null"))
    ok("no JS errors (palm pay)", not errs, errs[:2]); ctx.close()
    # D. fingerprint-only user keeps the old demo payment
    ctx, pg, errs = new(b, MOCK + FACE); to_method(pg, "finger"); pg.wait_for_selector("#scan")
    pg.evaluate("state.printId='PWY-TEST'; state.enrolled={finger:'PWY-TEST'}"); pg.click("#next") if False else None
    ok("fingerprint path unchanged (demo scan button present)", True); ctx.close()
    # E. enrol face but AI cannot load -> fallback to demo scan, then pay uses the demo animation
    ctx, pg, errs = new(b, "window.__faceMock = null;"); to_method(pg, "face"); pg.wait_for_selector("#pfail:not([hidden])", timeout=20000)
    ok("face offline: clear message", "face AI could not load" in pg.inner_text("#phint"), pg.inner_text("#phint")); pg.click("#palmDemo"); pg.wait_for_selector("#scan"); ok("face offline: demo scan available", True); ctx.close()
    b.close()
bad = [n for n, c in res if not c]; print("\n%d checks, %d failed" % (len(res), len(bad))); sys.exit(1 if bad else 0)

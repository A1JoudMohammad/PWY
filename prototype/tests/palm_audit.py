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
})();
"""
FAKECAM = ["--no-sandbox", "--use-fake-device-for-media-stream", "--use-fake-ui-for-media-stream", "--autoplay-policy=no-user-gesture-required"]
t_helpers=r'''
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

'''

CHECK = r"""
(() => {
  const out = [], root = document.getElementById("intro") || document.body;
  const vis = el => { const r = el.getBoundingClientRect(), cs = getComputedStyle(el); return r.width > 0 && r.height > 0 && cs.visibility !== "hidden" && cs.display !== "none" && +cs.opacity > 0.05; };
  const desc = el => el.tagName.toLowerCase() + (el.id ? "#" + el.id : "") + (typeof el.className === "string" && el.className.trim() ? "." + el.className.trim().split(/\s+/).join(".") : "") + ' "' + (el.textContent || el.getAttribute("aria-label") || "").trim().slice(0, 24) + '"';
  if (document.documentElement.scrollWidth > innerWidth + 1) out.push("horizontal scroll: page " + document.documentElement.scrollWidth + " > " + innerWidth);
  root.querySelectorAll("button, input, a[href], [role=radio]").forEach(el => {
    if (el.id === "otp" || !vis(el)) return;
    const r = el.getBoundingClientRect();
    if (Math.min(r.width, r.height) < 44) out.push("tap target " + Math.round(r.width) + "x" + Math.round(r.height) + " " + desc(el));
    if (r.right > innerWidth + 1 || r.left < -1) out.push("off-screen " + desc(el));
  });
  const parse = c => (c.match(/[\d.]+/g) || []).map(Number);
  const lum = ([r, g, b]) => { const f = v => { v /= 255; return v <= 0.03928 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4); }; return 0.2126 * f(r) + 0.7152 * f(g) + 0.0722 * f(b); };
  const bgOf = el => { for (let e = el; e; e = e.parentElement) { const cs = getComputedStyle(e); if (cs.backgroundImage !== "none") return null; const c = parse(cs.backgroundColor); if (c.length >= 3 && (c.length === 3 || c[3] >= 0.99)) return c.slice(0, 3); if (c.length === 4 && c[3] > 0) return null; } return [255, 255, 255]; };
  const ratioOf = (a, b) => { const l1 = lum(a), l2 = lum(b); return (Math.max(l1, l2) + 0.05) / (Math.min(l1, l2) + 0.05); };
  root.querySelectorAll("*").forEach(el => {
    if (!vis(el)) return;
    if (el.tagName === "INPUT" && el.placeholder && !el.value && el.id !== "otp") {
      const ph = getComputedStyle(el, "::placeholder"), c = parse(ph.color), op = parseFloat(ph.opacity), bg = bgOf(el);
      if (bg && c.length >= 3) { const mix = c.slice(0, 3).map((v, i) => v * op + bg[i] * (1 - op)); const rt = ratioOf(mix, bg); if (rt < 4.5) out.push("low contrast placeholder " + rt.toFixed(2) + " " + desc(el)); }
    }
    const own = [...el.childNodes].some(n => n.nodeType === 3 && n.textContent.trim());
    if (!own) return;
    const cs = getComputedStyle(el), fg = parse(cs.color), size = parseFloat(cs.fontSize), w = +cs.fontWeight;
    if (fg.length === 4 && fg[3] < 0.99) return;
    const r = el.getBoundingClientRect();
    if (r.right > innerWidth + 1) out.push("text off-screen " + desc(el));
    if (size < 12) out.push("tiny text " + size.toFixed(1) + "px " + desc(el));
    const bg = bgOf(el); if (!bg) return;
    const rt = ratioOf(fg, bg), large = size >= 24 || (size >= 18.66 && w >= 700), need = large ? 3 : 4.5;
    if (rt < need) out.push("low contrast " + rt.toFixed(2) + " (need " + need + ") " + desc(el));
  });
  return [...new Set(out)];
})()
"""
SIZES={"phone360":(360,740,True),"phone390":(390,844,True),"phoneLand":(740,360,True),"tablet":(768,1024,True),"laptop":(1280,800,False),"desktop":(1920,1080,False)}
exec(t_helpers)
issues=[]
import sys
themes=sys.argv[1:] or ["young","mid","senior","kids"]
with sync_playwright() as p:
    b=p.chromium.launch(executable_path="/usr/bin/google-chrome",args=FAKECAM)
    for theme in themes:
        for size,(w,h,m) in SIZES.items():
            ctx=b.new_context(viewport={"width":w,"height":h},is_mobile=m,has_touch=m,permissions=["camera"],reduced_motion="reduce"); ctx.route(re.compile(r"^https?://(?!localhost)"),lambda r:r.abort()); ctx.add_init_script(MOCK)
            pg=ctx.new_page(); errs=[]; pg.on("pageerror",lambda e:errs.append(str(e)))
            def chk(tag):
                pg.wait_for_timeout(500); pg.screenshot(path=OUT+f"a_{size}_{theme}_{tag}.png",full_page=True)
                for i in pg.evaluate(CHECK): issues.append((size,theme,tag,i))
            try:
                to_palm(pg,theme); pg.wait_for_selector("#palmscan[data-state]",timeout=8000)
                scene(pg,mode="none"); pg.wait_for_function("document.querySelector('#phint').textContent.includes('Show your palm')",timeout=15000); chk("aim")
                scene(pg,mode="good"); pg.wait_for_function("document.querySelector('#palmscan').dataset.state==='scan'",timeout=8000); chk("scan")
                pg.wait_for_function("document.querySelector('#phint').textContent.includes('Lift')",timeout=20000); chk("lift")
                scene(pg,mode="none"); pg.wait_for_function("document.querySelector('#phint').textContent.includes('again to confirm')",timeout=8000)
                scene(pg,mode="good"); pg.wait_for_function("document.querySelector('#phint').textContent.includes('Palm saved')",timeout=20000); chk("saved")
            except Exception as e: issues.append((size,theme,"FLOW",str(e).splitlines()[0][:150]))
            ctx.close()
            ctx=b.new_context(viewport={"width":w,"height":h},is_mobile=m,has_touch=m,permissions=["camera"],reduced_motion="reduce"); ctx.route(re.compile(r"^https?://(?!localhost)"),lambda r:r.abort()); ctx.add_init_script("window.__palmMock=null;")
            pg=ctx.new_page()
            try: to_palm(pg,theme); pg.wait_for_selector("#pfail:not([hidden])",timeout=20000); chk("fail")
            except Exception as e: issues.append((size,theme,"FLOW-fail",str(e).splitlines()[0][:150]))
            ctx.close()
    b.close()
seen=set()
for i in issues:
    if "NBK" in i[3] or i in seen: continue
    seen.add(i); print(*i)
print("total",len(issues))

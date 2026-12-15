"""Front door (customer or business), business landing, hero, step labels, and layout at 4 themes x 6 sizes.
Run:  python3 -m http.server 8123 --directory ../public   then  python3 front_door.py"""
import re, sys
exec(open("palm_ui.py").read().split("res = []")[0])
CHECK = re.search(r'CHECK = r"""(.*?)"""', open("palm_audit.py").read(), re.S).group(1)
SIZES = {"phone360": (360, 740, True), "phone390": (390, 844, True), "phoneLand": (740, 360, True), "tablet": (768, 1024, True), "laptop": (1280, 800, False), "desktop": (1920, 1080, False)}
res = []; issues = []
def ok(n, c, x=""): res.append((n, bool(c))); print(("PASS " if c else "FAIL ") + n, x)
def new(b, w=390, h=844, reduced="no-preference"):
    ctx = b.new_context(viewport={"width": w, "height": h}, is_mobile=w < 800, has_touch=w < 800, reduced_motion=reduced); ctx.route(re.compile(r"^https?://(?!localhost)"), lambda r: r.abort())
    pg = ctx.new_page(); errs = []; pg.on("pageerror", lambda e: errs.append(str(e))); return ctx, pg, errs
def audit(pg, tag, size, theme):
    pg.wait_for_timeout(450)
    for i in pg.evaluate(CHECK):
        if "NBK" not in i: issues.append((size, theme, tag, i))
with sync_playwright() as p:
    b = p.chromium.launch(executable_path="/usr/bin/google-chrome", args=FAKECAM)
    ctx, pg, errs = new(b); pg.goto(URL)
    pg.wait_for_selector("#intro.s-pick [data-who]", timeout=8000)
    ok("first question is customer or business", pg.is_visible('[data-who="customer"]') and pg.is_visible('[data-who="business"]') and not pg.is_visible(".ip"))
    pg.screenshot(path=OUT + "30_who.png")
    pg.click('[data-who="customer"]'); ok("customer shows the age groups", pg.is_visible(".ip.young") and not pg.is_visible('[data-who="business"]'))
    pg.click("#introBack"); ok("back returns to the first question", pg.is_visible('[data-who="business"]') and not pg.is_visible(".ip"))
    pg.click('[data-who="customer"]'); pg.click('.ip[data-start="mid"]'); pg.wait_for_selector("h1:text('Pay with you.')", timeout=5000)
    ok("customer lands on the hero with how-it-works", pg.locator(".how li").count() == 3 and "Own a business?" in pg.inner_text("#stage")); pg.screenshot(path=OUT + "31_hero.png")
    ok("age chips visible for customers", pg.is_visible("#age"))
    pg.click('[data-act="biz"]'); pg.wait_for_selector("h1:text('Let customers pay')"); pg.screenshot(path=OUT + "32_biz.png")
    ok("hero link opens the business page", True); ok("business page hides age chips and progress", not pg.is_visible("#age") and pg.evaluate("document.querySelector('#progress').classList.contains('off')"))
    pg.click('[data-go="21"]'); pg.wait_for_selector("h2:text('Company account')"); pg.click('[data-go="20"]'); pg.wait_for_selector("h1:text('Let customers pay')"); ok("company sign-up placeholder and back work", True)
    pg.click('[data-act="cust"]'); pg.wait_for_selector("h1:text('Pay with you.')"); ok("business page links back to customers", pg.is_visible("#age"))
    pg.click('[data-go="1"]'); pg.wait_for_selector('input[name="name"]'); ok("customer sign-up still opens", True)
    pg.fill('input[name="name"]', "T"); pg.fill("#emailIn", "t"); pg.click('[data-mail="@gmail.com"]'); pg.fill('input[name="password"]', "password123"); pg.click('button[type="submit"]'); pg.wait_for_selector('[data-bank="NBK"]')
    ok("step label reads 'Step 2 of 6 · Bank'", pg.inner_text("#stepName") == "Step 2 of 6 · Bank", pg.inner_text("#stepName")); ok("no JS errors (customer + business)", not errs, errs[:2]); ctx.close()
    # business straight from the first question
    ctx, pg, errs = new(b); pg.goto(URL); pg.wait_for_selector("#intro.s-pick [data-who]", timeout=8000); pg.click('[data-who="business"]'); pg.wait_for_selector("h1:text('Let customers pay')", timeout=5000)
    pg.wait_for_function("!document.getElementById('intro')", timeout=4000); ok("business from the first question: intro gone, business page shown, calm theme", pg.evaluate("document.documentElement.dataset.theme") == "mid"); ok("no JS errors (business entry)", not errs, errs[:2]); ctx.close()
    # reduced motion + keyboard
    ctx, pg, errs = new(b, reduced="reduce"); pg.goto(URL); pg.wait_for_selector("#intro.s-pick [data-who]"); pg.keyboard.press("Tab"); pg.keyboard.press("Tab"); pg.keyboard.press("Enter")
    pg.wait_for_selector("h1:text('Let customers pay')", timeout=4000); ok("keyboard: Tab, Tab, Enter opens the business page", True); ctx.close()
    # layout
    for theme in ["young", "mid", "senior", "kids"]:
        for size, (w, h, m) in SIZES.items():
            ctx, pg, errs = new(b, w, h, "reduce")
            try:
                pg.goto(URL); pg.wait_for_selector("#intro.s-pick [data-who]", timeout=8000); audit(pg, "who", size, theme)
                pg.click('[data-who="customer"]'); audit(pg, "age", size, theme); pg.click(f'.ip[data-start="{theme}"]'); pg.wait_for_selector("h1:text('Pay with you.')"); audit(pg, "hero", size, theme)
                pg.click('[data-act="biz"]'); pg.wait_for_selector("h1:text('Let customers pay')"); audit(pg, "biz", size, theme)
                pg.click('[data-go="21"]'); pg.wait_for_selector("h2:text('Company account')"); audit(pg, "biz21", size, theme)
            except Exception as e: issues.append((size, theme, "FLOW", str(e).splitlines()[0][:140]))
            ctx.close()
    b.close()
for i in sorted(set(issues)): print("ISSUE", *i)
bad = [n for n, c in res if not c]; print("\n%d checks, %d failed, %d layout findings" % (len(res), len(bad), len(set(issues)))); sys.exit(1 if bad or issues else 0)

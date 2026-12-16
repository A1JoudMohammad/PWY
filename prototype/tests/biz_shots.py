"""Screenshots of the company screens at desktop and phone size, for eyeballing. Needs the local server on 8123."""
exec(open("company_ui.py").read().split("EVIL = ")[0])
EVIL = "Northwind Trading & Catering Co."
with sync_playwright() as p:
    b = p.chromium.launch(executable_path="/usr/bin/google-chrome", args=FAKECAM)
    for tag, w, h in [("d", 1280, 820), ("m", 390, 844)]:
        ctx, pg, errs = new(b, w, h); biz(pg); cfg(pg, confirm=False)
        pg.screenshot(path=OUT + f"b1_land_{tag}.png", full_page=True)
        pg.click('[data-go="21"]'); pg.wait_for_selector("#bizSignup"); pg.screenshot(path=OUT + f"b2_signup_{tag}.png", full_page=True)
        fill(pg, "#bizSignup", company=EVIL, owner="Sam Lee", email="sam@northwind.com", password="longenough1", again="longenough1"); pg.click('#bizSignup [type="submit"]')
        pg.wait_for_selector("#dashBody .card", timeout=5000); pg.wait_for_timeout(500); pg.screenshot(path=OUT + f"b3_dash_{tag}.png", full_page=True)
        pg.click('[data-act="bizout"]'); pg.wait_for_selector("h1:text('Let customers pay')"); pg.click('[data-go="23"]'); pg.wait_for_selector("#bizLogin"); pg.screenshot(path=OUT + f"b4_login_{tag}.png", full_page=True)
        print(tag, errs); ctx.close()

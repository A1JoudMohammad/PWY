"""Company accounts (sign-up, check email, log in, forgot/reset password, dashboard, email links), with a stand-in
Supabase client. Run:  python3 -m http.server 8123 --directory ../public   then  python3 company_ui.py"""
import re, sys, json
exec(open("palm_ui.py").read().split("res = []")[0])
CHECK = re.search(r'CHECK = r"""(.*?)"""', open("palm_audit.py").read(), re.S).group(1)
MM = r"""
(() => {
  const L = k => { try { return JSON.parse(localStorage.getItem(k)); } catch { return null; } }, S = (k, v) => localStorage.setItem(k, JSON.stringify(v));
  const cfg = () => L("mm.cfg") || { confirm: true, down: false };
  const users = () => L("mm.users") || {};
  const guard = () => { if (cfg().down) throw new TypeError("Failed to fetch"); };
  let cbs = [];
  const sess = () => L("sb-test-auth-token");
  globalThis.__merchantMock = {
    auth: {
      async signUp({ email, password, options }) { guard(); const u = users(), m = options.data || {};
        if (!u[email]) { u[email] = { id: "u-" + Object.keys(u).length, pw: password, confirmed: !cfg().confirm, meta: m }; S("mm.users", u); }
        const s = !cfg().confirm ? { user: { id: u[email].id, email, user_metadata: m } } : null; if (s) S("sb-test-auth-token", s);
        return { data: { user: { id: "x" }, session: s }, error: null }; },
      async signInWithPassword({ email, password }) { guard(); const u = users()[email];
        if (!u || u.pw !== password) return { error: { message: "Invalid login credentials" } };
        if (!u.confirmed) return { error: { message: "Email not confirmed" } };
        S("sb-test-auth-token", { user: { id: u.id, email, user_metadata: u.meta } }); return { data: {}, error: null }; },
      async signOut() { localStorage.removeItem("sb-test-auth-token"); return { error: null }; },
      async getSession() { return { data: { session: sess() } }; },
      async resetPasswordForEmail(email) { guard(); const r = L("mm.resets") || []; r.push(email); S("mm.resets", r); return { error: null }; },
      async updateUser({ password }) { guard(); const s = sess(); const u = users(); for (const e in u) if (u[e].id === s.user.id) u[e].pw = password; S("mm.users", u); return { data: {}, error: null }; },
      onAuthStateChange(cb) { cbs.push(cb); if (location.hash.includes("type=recovery")) setTimeout(() => cb("PASSWORD_RECOVERY"), 30); return { data: { subscription: {} } }; },
    },
    from() { const q = { select() { return q; }, eq(_, id) { q.id = id; return q; },
      async maybeSingle() { const s = sess(); const u = Object.values(users()).find(x => x.id === q.id); return { data: u ? { company_name: u.meta.company_name, owner_name: u.meta.owner_name, status: "active" } : null }; } }; return q; },
  };
})();
"""
res = []; issues = []
def ok(n, c, x=""): res.append((n, bool(c))); print(("PASS " if c else "FAIL ") + n, x)
def new(b, w=390, h=844, extra=""):
    ctx = b.new_context(viewport={"width": w, "height": h}, is_mobile=w < 800, has_touch=w < 800, reduced_motion="reduce"); ctx.route(re.compile(r"^https?://(?!localhost)"), lambda r: r.abort())
    ctx.add_init_script(MM + extra); pg = ctx.new_page(); errs = []; pg.on("pageerror", lambda e: errs.append(str(e))); return ctx, pg, errs
def biz(pg):
    pg.goto(URL); pg.wait_for_selector("#intro.s-pick [data-who]", timeout=8000); pg.click('[data-who="business"]'); pg.wait_for_selector("h1:text('Let customers pay')")
def cfg(pg, **kw): pg.evaluate("kw => localStorage.setItem('mm.cfg', JSON.stringify(Object.assign(JSON.parse(localStorage.getItem('mm.cfg')||'{\"confirm\":true,\"down\":false}'), kw)))", kw)
def fill(pg, form, **kv):
    for k, v in kv.items(): pg.fill(f'#stage {form} [name="{k}"]', v)
def msg(pg): return pg.inner_text("#bizMsg")
def audit(pg, tag, size, theme):
    pg.wait_for_timeout(350)
    for i in pg.evaluate(CHECK):
        if "NBK" not in i: issues.append((size, theme, tag, i))
EVIL = "Evil <img src=x onerror=window.__xss=1> Cafe"
with sync_playwright() as p:
    b = p.chromium.launch(executable_path="/usr/bin/google-chrome", args=FAKECAM)
    ctx, pg, errs = new(b); biz(pg)
    pg.click('[data-go="21"]'); pg.wait_for_selector("#bizSignup"); pg.screenshot(path=OUT + "50_signup.png", full_page=True)
    fill(pg, "#bizSignup", company="Cafe", owner="Sam", email="sam@cafe.com", password="longenough1", again="different11"); pg.click('#bizSignup [type="submit"]')
    ok("mismatched passwords are caught", "not the same" in msg(pg), msg(pg))
    fill(pg, "#bizSignup", company=EVIL, owner="Sam <b>Lee</b>", email="sam@cafe.com", password="longenough1", again="longenough1"); pg.click('#bizSignup [type="submit"]')
    pg.wait_for_selector("h2:text('Check your email')", timeout=5000); pg.screenshot(path=OUT + "51_check.png")
    ok("sign-up asks to check email, shows the address", "sam@cafe.com" in pg.inner_text("#stage"))
    pg.click('[data-go="23"]'); fill(pg, "#bizLogin", email="sam@cafe.com", password="longenough1"); pg.click('#bizLogin [type="submit"]'); pg.wait_for_function("document.querySelector('#bizMsg')?.textContent.length>0")
    ok("log in before confirming is refused clearly", "confirm your email" in msg(pg), msg(pg))
    ok("button is usable again after an error", pg.is_enabled('#bizLogin [type="submit"]'))
    fill(pg, "#bizLogin", password="wrongwrong1"); pg.click('#bizLogin [type="submit"]'); pg.wait_for_function("document.querySelector('#bizMsg').textContent.includes('Wrong')"); ok("wrong password: friendly message", True, msg(pg))
    pg.evaluate("() => { const u = JSON.parse(localStorage.getItem('mm.users')); u['sam@cafe.com'].confirmed = true; localStorage.setItem('mm.users', JSON.stringify(u)); }")
    fill(pg, "#bizLogin", password="longenough1"); pg.click('#bizLogin [type="submit"]'); pg.wait_for_selector("#dashBody .card", timeout=5000); pg.screenshot(path=OUT + "52_dash.png", full_page=True)
    ok("dashboard shows company, owner and login", "sam@cafe.com" in pg.inner_text("#stage") and "Active" in pg.inner_text("#stage"))
    ok("company name is shown as text, never as HTML (no XSS)", pg.evaluate("window.__xss === undefined && !document.querySelector('#stage img')") and "Evil" in pg.inner_text("#dashTitle"))
    pg.reload(); pg.wait_for_selector("#intro.s-pick [data-who]", timeout=8000); pg.click('[data-who="business"]'); pg.wait_for_selector("#dashBody .card", timeout=6000); ok("session survives a reload: straight to the dashboard", True)
    pg.click('[data-act="bizout"]'); pg.wait_for_selector("h1:text('Let customers pay')"); pg.wait_for_timeout(500); ok("log out returns to the business page and stays logged out", pg.is_visible("h1:text('Let customers pay')"))
    pg.click('[data-go="23"]'); pg.click('[data-act="bizforgot"]'); ok("forgot password without an email asks for it", "Type your email" in msg(pg), msg(pg))
    fill(pg, "#bizLogin", email="nobody@nowhere.com"); pg.click('[data-act="bizforgot"]'); pg.wait_for_function("document.querySelector('#bizMsg').textContent.startsWith('If that email')")
    ok("forgot password never reveals whether the email exists", True, msg(pg)); ok("reset email was requested", "nobody@nowhere.com" in pg.evaluate("localStorage.getItem('mm.resets')"))
    ok("no JS errors (account flow)", not errs, errs[:2]); ctx.close()
    # signed in straight away when email confirmation is off
    ctx, pg, errs = new(b); biz(pg); cfg(pg, confirm=False); pg.click('[data-go="21"]'); fill(pg, "#bizSignup", company="Shop", owner="Lee", email="lee@shop.com", password="longenough1", again="longenough1"); pg.click('#bizSignup [type="submit"]')
    pg.wait_for_selector("#dashBody .card", timeout=5000); ok("confirmation off: straight to the dashboard", True); ctx.close()
    # email links
    ctx, pg, errs = new(b); pg.goto(URL); pg.evaluate("() => { localStorage.setItem('mm.users', JSON.stringify({'a@b.com':{id:'u-0',pw:'oldpassword1',confirmed:true,meta:{company_name:'Linked Co',owner_name:'Ann'}}})); localStorage.setItem('sb-test-auth-token', JSON.stringify({user:{id:'u-0',email:'a@b.com',user_metadata:{company_name:'Linked Co'}}})); }")
    pg.goto("about:blank"); pg.goto(URL + "#access_token=abc&type=signup"); pg.wait_for_selector("#dashBody .card", timeout=6000); ok("confirm-email link: no intro, straight to the dashboard", "Linked Co" in pg.inner_text("#dashTitle") and not pg.is_visible("#intro") if pg.query_selector("#intro") else "Linked Co" in pg.inner_text("#dashTitle"))
    ok("auth tokens are removed from the address bar", "access_token" not in pg.url, pg.url)
    pg.goto("about:blank"); pg.goto(URL + "#access_token=abc&type=recovery"); pg.wait_for_selector("#bizNewPw", timeout=6000); pg.screenshot(path=OUT + "53_newpw.png")
    fill(pg, "#bizNewPw", password="brandnew123", again="brandnew999"); pg.click('#bizNewPw [type="submit"]'); ok("new password must match", "not the same" in msg(pg))
    fill(pg, "#bizNewPw", password="brandnew123", again="brandnew123"); pg.click('#bizNewPw [type="submit"]'); pg.wait_for_selector("#dashBody .card", timeout=5000)
    ok("reset link: new password saved, dashboard opens", "brandnew123" in pg.evaluate("localStorage.getItem('mm.users')"))
    pg.goto("about:blank"); pg.goto(URL + "#error=access_denied&error_code=otp_expired&error_description=expired"); pg.wait_for_selector("#bizLogin", timeout=6000); ok("expired link: log in screen with a clear note", "expired" in msg(pg), msg(pg))
    ok("no JS errors (email links)", not errs, errs[:2]); ctx.close()
    # server down
    ctx, pg, errs = new(b); biz(pg); cfg(pg, down=True); pg.click('[data-go="23"]'); fill(pg, "#bizLogin", email="a@b.com", password="whatever123"); pg.click('#bizLogin [type="submit"]')
    pg.wait_for_function("document.querySelector('#bizMsg').textContent.length>0"); ok("server unreachable: friendly message, no crash", "Can't reach" in msg(pg) and pg.is_enabled('#bizLogin [type="submit"]'), msg(pg)); ok("no JS errors (server down)", not errs, errs[:2]); ctx.close()
    # real module with no mock and no network: must fail politely
    ctx = b.new_context(viewport={"width": 390, "height": 844}); ctx.route(re.compile(r"^https?://(?!localhost)"), lambda r: r.abort()); pg = ctx.new_page(); errs = []; pg.on("pageerror", lambda e: errs.append(str(e)))
    biz(pg); pg.click('[data-go="23"]'); fill(pg, "#bizLogin", email="a@b.com", password="whatever123"); pg.click('#bizLogin [type="submit"]'); pg.wait_for_function("document.querySelector('#bizMsg').textContent.length>0", timeout=20000)
    ok("real module offline: friendly message", "Can't reach" in msg(pg), msg(pg)); ok("no JS errors (offline)", not errs, errs[:2]); ctx.close()
    # layout, 3 themes x 6 sizes x 5 screens
    SIZES = {"phone360": (360, 740), "phone390": (390, 844), "phoneLand": (740, 360), "tablet": (768, 1024), "laptop": (1280, 800), "desktop": (1920, 1080)}
    for theme in ["mid", "senior", "kids"]:
        for size, (w, h) in SIZES.items():
            ctx, pg, errs = new(b, w, h)
            try:
                pg.goto(URL); pg.wait_for_selector("#intro.s-pick [data-who]", timeout=8000); pg.click('[data-who="customer"]'); pg.click(f'.ip[data-start="{theme}"]'); pg.wait_for_selector("h1:text('Pay with you.')"); pg.click('[data-act="biz"]'); pg.wait_for_selector("h1:text('Let customers pay')")
                pg.click('[data-go="21"]'); pg.wait_for_selector("#bizSignup"); audit(pg, "signup", size, theme)
                fill(pg, "#bizSignup", company="Cafe", owner="Sam", email="s@c.com", password="longenough1", again="x"); pg.click('#bizSignup [type="submit"]'); audit(pg, "signup-error", size, theme)
                fill(pg, "#bizSignup", again="longenough1"); pg.click('#bizSignup [type="submit"]'); pg.wait_for_selector("h2:text('Check your email')"); audit(pg, "check", size, theme)
                pg.click('[data-go="23"]'); pg.wait_for_selector("#bizLogin"); audit(pg, "login", size, theme)
                pg.evaluate("() => { const u = JSON.parse(localStorage.getItem('mm.users')); u['s@c.com'].confirmed = true; localStorage.setItem('mm.users', JSON.stringify(u)); }")
                fill(pg, "#bizLogin", email="s@c.com", password="longenough1"); pg.click('#bizLogin [type="submit"]'); pg.wait_for_selector("#dashBody .card"); audit(pg, "dash", size, theme)
            except Exception as e: issues.append((size, theme, "FLOW", str(e).splitlines()[0][:140]))
            ctx.close()
    b.close()
for i in sorted(set(issues)): print("ISSUE", *i)
bad = [n for n, c in res if not c]; print("\n%d checks, %d failed, %d layout findings" % (len(res), len(bad), len(set(issues)))); sys.exit(1 if bad or issues else 0)

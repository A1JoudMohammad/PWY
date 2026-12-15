/* Company accounts for Pay With You, on Supabase Auth.
   - Passwords are handled by Supabase, never stored or logged by this app.
   - The key below is Supabase's public "anon" key: it is meant to be in a web page. What a signed-in company can
     read or change is limited by row-level security in the database (a company only ever sees its own row).
   - Only the company's own details go to Supabase. No customer or biometric data passes through here. */

const SUPABASE_URL = "https://ukjfhcpfdhczjezxyiaj.supabase.co";
const ANON_KEY = "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJpc3MiOiJzdXBhYmFzZSIsInJlZiI6InVramZoY3BmZGhjemplenh5aWFqIiwicm9sZSI6ImFub24iLCJpYXQiOjE3OTQ4NDE5ODYsImV4cCI6MjExMDQxNzk4Nn0.-rZjG042sH7OJA2L0zuGAHXuOn4hDTSBRPonBT74NBY";
const SDK = "https://cdn.jsdelivr.net/npm/@supabase/supabase-js@2.45.4/+esm";

/* Test hook, only honoured on localhost or a local file. */
const local = () => typeof location !== "undefined" && (location.protocol === "file:" || ["localhost", "127.0.0.1"].includes(location.hostname));
let client = null;
async function db() {
  if (client) return client;
  if (local() && globalThis.__merchantMock) return (client = globalThis.__merchantMock);
  const { createClient } = await import(SDK);
  return (client = createClient(SUPABASE_URL, ANON_KEY, { auth: { persistSession: true, autoRefreshToken: true, detectSessionInUrl: true } }));
}

/* Plain-language errors, so the page never shows raw server text. */
export function friendly(err) {
  const m = String(err?.message || err || "").toLowerCase(), code = String(err?.code || err?.status || "");
  if (m.includes("invalid login")) return "Wrong email or password.";
  if (m.includes("not confirmed")) return "Please confirm your email first. Check your inbox for our link.";
  if (m.includes("rate limit") || code === "429" || m.includes("too many")) return "Too many tries. Please wait a few minutes and try again.";
  if (m.includes("password") && (m.includes("weak") || m.includes("least") || m.includes("short"))) return "Choose a longer password (8 characters or more).";
  if (m.includes("failed to fetch") || m.includes("network") || m.includes("load failed") || m.includes("import")) return "Can't reach the server. Check your internet and try again.";
  if (m.includes("database error")) return "We couldn't create the account. Check the company name and try again.";
  return "Something went wrong. Please try again.";
}

const redirect = () => location.origin + location.pathname;

/* { ok, signedIn }  signedIn is false when Supabase wants the email confirmed first. */
export async function signUp({ company, owner, email, password }) {
  try {
    const c = await db();
    const { data, error } = await c.auth.signUp({ email, password, options: { emailRedirectTo: redirect(), data: { account_type: "business", company_name: company, owner_name: owner } } });
    if (error) return { ok: false, error: friendly(error) };
    return { ok: true, signedIn: !!data?.session };
  } catch (e) { return { ok: false, error: friendly(e) }; }
}
export async function signIn(email, password) {
  try {
    const c = await db(); const { error } = await c.auth.signInWithPassword({ email, password });
    return error ? { ok: false, error: friendly(error) } : { ok: true };
  } catch (e) { return { ok: false, error: friendly(e) }; }
}
export async function signOut() { try { const c = await db(); await c.auth.signOut(); } catch {} }
/* The reset email always reports success, so the page never reveals which emails have accounts. */
export async function resetPassword(email) {
  try { const c = await db(); const { error } = await c.auth.resetPasswordForEmail(email, { redirectTo: redirect() }); if (error && /rate|too many/i.test(error.message)) return { ok: false, error: friendly(error) }; } catch (e) { return { ok: false, error: friendly(e) }; }
  return { ok: true };
}
export async function setNewPassword(password) {
  try { const c = await db(); const { error } = await c.auth.updateUser({ password }); return error ? { ok: false, error: friendly(error) } : { ok: true }; }
  catch (e) { return { ok: false, error: friendly(e) }; }
}
/* The signed-in company, or null: { id, email, company, owner, status } */
export async function current() {
  try {
    const c = await db(); const { data: s } = await c.auth.getSession(); const u = s?.session?.user; if (!u) return null;
    const { data: row } = await c.from("pwy_merchants").select("company_name, owner_name, status").eq("id", u.id).maybeSingle();
    return { id: u.id, email: u.email, company: row?.company_name || u.user_metadata?.company_name || "Your company", owner: row?.owner_name || u.user_metadata?.owner_name || "", status: row?.status || "active" };
  } catch { return null; }
}
/* Calls back with "recovery" when the person opens a password reset link. */
export async function onAuthEvent(cb) { const c = await db(); c.auth.onAuthStateChange(ev => cb(ev)); }

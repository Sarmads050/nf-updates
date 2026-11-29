"""Rozana NF Updates report (bina AI ke). state.json + GitHub runs parh kar Telegram par bhejta hai."""
import json, os, sys, time, urllib.request
from datetime import datetime, timezone, timedelta

PK = timezone(timedelta(hours=5))
now = datetime.now(PK)
today = now.strftime("%Y-%m-%d")
st = json.load(open("state.json"))
cfg = json.load(open("config.json"))
problems = []

def get(url):
    req = urllib.request.Request(url, headers={
        "Authorization": "Bearer " + os.environ.get("GH_TOKEN", ""),
        "Accept": "application/vnd.github+json"})
    return json.load(urllib.request.urlopen(req, timeout=30))

def today_of(key):
    d = st.get(key) or {}
    return d if d.get("date") == today else {}

# Runs
ok = bad = 0
last_ok = None
try:
    repo = os.environ.get("GITHUB_REPOSITORY", "Sarmads050/nf-updates")
    runs = get(f"https://api.github.com/repos/{repo}/actions/workflows/autopost.yml/runs?per_page=100")["workflow_runs"]
    for r in runs:
        t = datetime.fromisoformat(r["created_at"].replace("Z", "+00:00")).astimezone(PK)
        if t.strftime("%Y-%m-%d") != today:
            continue
        if r["conclusion"] == "success":
            ok += 1
            last_ok = last_ok or t
        elif r["conclusion"] in ("failure", "cancelled"):
            bad += 1
    if not last_ok or (now - last_ok) > timedelta(minutes=40):
        problems.append("Pichhle 40 minute mein koi kamyab run nahi — cron-job.org trigger ruk gaya ho sakta hai.")
except Exception as e:
    problems.append(f"Runs ki list nahi mil saki: {str(e)[:80]}")

allp = today_of("all_posts").get("count", 0)
rp = today_of("region_posts")
dist, sind, pak = rp.get("district", 0), rp.get("sindh", 0), rp.get("pakistan", 0)
rg = cfg.get("regions", {})
maxd = cfg.get("safety", {}).get("max_total_per_day", 50)
kw = st.get("kawish") or {}
kp = today_of("kawish_post").get("count", 0)
ai = today_of("ai_usage")
img = today_of("img_diag")
kawish_today = (kw.get("date") == today)

# AI
if ai:
    if ai.get("fail", 0) > ai.get("ok", 0):
        problems.append(f"AI: {ai.get('fail')} fail, sirf {ai.get('ok')} kamyab. Last error: {str(st.get('ai_last_error',''))[:120]}")
if str(st.get("gemini_off", "")).startswith("v2|" + today):
    problems.append("Gemini aaj band hai (backup chal raha hai).")
# Images
if img and img.get("tried", 0) and img.get("fail", 0) >= img.get("tried", 0) * 0.5:
    problems.append(f"Tasveerein: {img.get('tried')} mein se {img.get('fail')} fail.")
# Errors
steps = (st.get("last_errors") or {}).get("steps") or []
if steps:
    problems.append("Aakhri run ke errors: " + ", ".join(map(str, steps))[:150])
# Feeds
dead = []
for u, h in (st.get("source_health") or {}).items():
    if h.get("fail_streak", 0) >= 3 or (h.get("last_status") not in (200, None) and h.get("fail_streak", 0) >= 3):
        dead.append(u.split("/")[2])
if dead:
    problems.append("Feed masla: " + ", ".join(dead[:6]))
# Token
tc = st.get("token_check") or {}
if tc and not tc.get("valid", True):
    problems.append("Facebook token ghalat/expire hai — foran naya token lagayen.")
if tc.get("missing"):
    problems.append("Token mein permissions kam: " + ", ".join(tc["missing"]))
de = tc.get("data_expires") or 0
if de:
    days = (de - time.time()) / 86400
    if days < 30:
        problems.append(f"Token ka data access {int(days)} din mein khatam hoga.")
# Hourly report alive
rh = st.get("report_hour")
if rh and rh[:10] != today:
    problems.append("Hourly report aaj update nahi hui.")

lines = [f"📊 NF Updates — Rozana Report ({now.strftime('%d %b %Y')})", "",
         f"📝 Posts aaj {allp}/{maxd} (District {dist}, Sindh {sind}, Pakistan {pak})",
         f"   Sindh kul {dist+sind}/{rg.get('sindh_target','?')}, Pakistan {pak}/{rg.get('pakistan_max','?')}",
         f"📰 Kawish: {'aaj ka paper parha gaya' if kawish_today else 'aaj paper nahi parha gaya'}, {kp} khabrein lagin",
         f"⚙️ Runs: {ok} kamyab, {bad} naakaam" + (f", aakhri kamyab {last_ok.strftime('%H:%M')}" if last_ok else ""),
         f"🤖 AI: {ai.get('ok',0)} theek, {ai.get('fail',0)} fail" if ai else "🤖 AI: aaj ka data nahi",
         f"🖼️ Tasveerein: {img.get('tried',0)} koshish, {img.get('fail',0)} fail" if img else "🖼️ Tasveerein: aaj ka data nahi",
         ""]
if problems:
    lines.append("⚠️ Masle")
    lines += ["• " + p for p in problems]
    lines.append("Zaroori ho to Claude ko screenshot bhej dein.")
else:
    lines.append("✅ Koi masla nahi")
msg = "\n".join(lines)[:4000]
print(msg)

if os.environ.get("DRY") == "1":
    sys.exit(0)
data = json.dumps({"chat_id": os.environ["CHAT"], "text": msg, "disable_web_page_preview": True}).encode()
req = urllib.request.Request(f"https://api.telegram.org/bot{os.environ['TOKEN']}/sendMessage", data=data,
                             headers={"Content-Type": "application/json"})
print(urllib.request.urlopen(req, timeout=30).status)

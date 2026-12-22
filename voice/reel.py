"""Sindhi news REEL (1080x1920, ~1-1.5 minute): 3 taaza khabrein (asal baat + ahem tafseel), Sindhi anchor awaz, apna news music, AI tasveerein
(check ki hui), news channel jaisi screen. Phir Facebook page par Reel upload (REEL_DRY=true ho to sirf Telegram).

Khabrein state.json ke reel_pool se (bot har post hui khabar wahan rakhta hai); istemal hui khabrein voice/reels.json mein.
"""
import datetime as dt
import html
import json
import os
import re
import subprocess
import sys
import time
import traceback

import numpy as np
import requests

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, ROOT)
os.chdir(ROOT)

import bot  # noqa: E402  (AI, tasveer, footer, Sindhi qaide)
import news_video as nv  # noqa: E402  (png, boundaries)
import voice_sample as vs  # noqa: E402  (tts, music, sting, hit)

W, H, FPS, RATE = 1080, 1920, 25, 24000
TZ = dt.timezone(dt.timedelta(hours=5))
DRY = os.getenv("REEL_DRY", "true").lower() == "true"
SLOT = os.getenv("REEL_SLOT", "")
OUTD = os.path.join(HERE, "out")
os.makedirs(OUTD, exist_ok=True)
USED_F = os.path.join(HERE, "reels.json")
NUM_SD = ["پهرين خبر", "ٻي خبر", "ٽين خبر", "چوٿين خبر", "پنجين خبر", "ڇهين خبر", "ستين خبر", "اٺين خبر", "نائين خبر", "ڏهين خبر"]
NUM_SD += [f"خبر نمبر {i}" for i in range(len(NUM_SD) + 1, 60)]
EMO = ["1️⃣", "2️⃣", "3️⃣", "4️⃣", "5️⃣", "6️⃣", "7️⃣", "8️⃣", "9️⃣", "🔟"] + [f"{i}." for i in range(11, 60)]
IMG_Y, IMG_H = 600, 860
E = html.escape


def log(*a):
    print(*a, flush=True)
    with open(os.path.join(OUTD, "reel_log.txt"), "a", encoding="utf-8") as f:
        f.write(" ".join(str(x) for x in a) + "\n")


def tg(method, data=None, files=None):
    tok, chat = os.getenv("TELEGRAM_BOT_TOKEN", ""), os.getenv("TELEGRAM_CHAT_ID", "")
    if not (tok and chat):
        return {}
    try:
        return requests.post(f"https://api.telegram.org/bot{tok}/{method}", data=dict(data or {}, chat_id=chat),
                             files=files, timeout=300).json()
    except Exception as e:
        log("telegram error", e)
        return {}


# ------------------------------------------------------------------ khabrein chunna
def pick_stories(n):
    cfg = bot.CONFIG.get("reels", {})
    used = json.load(open(USED_F, encoding="utf-8")) if os.path.exists(USED_F) else {"used": [], "log": []}
    max_age = cfg.get("max_age_hours", 14) * 3600
    if cfg.get("since_midnight"):  # aaj raat 12 baje se ab tak ki saari khabrein (jo pehle kisi video mein nahi gayin)
        max_age = min(max_age, time.time() - dt.datetime.now(TZ).replace(hour=0, minute=0, second=0, microsecond=0).timestamp())
    pool = [x for x in bot.S.get("reel_pool", []) if x["k"] not in used["used"] and not x.get("s")
            and time.time() - x["t"] < max_age and not bot.blocked_reason(x["h"] + " " + x["x"])
            # ghalat huroof / Urdu mili / adhoori khabar: reel mein nahi
            and not bot.bad_script(x["h"] + " " + x["x"]) and not bot.looks_urdu(x["h"] + " " + x["x"])
            and len(x["x"]) >= 80]
    # pehle aap ki shehron wali list (1 = Naushahro Feroze ...), phir baqi; har darje mein taaza pehle
    pool.sort(key=lambda x: (x.get("r") or 99, -x["t"]))
    out, seen = [], set()
    # pichli ~3 din ki reels (10 roz) ki sarkhiyan + asal khabron ki sarkhiyan: koi khabar dobara nahi
    used_heads = [bot._tokens(h) for e in used.get("log", [])[-30:] for h in e.get("heads", []) + e.get("src", [])]
    for x in pool:
        tk = bot._tokens(x["h"])
        similar = any(len(tk) >= 3 and len(o) >= 3 and len(tk & o) / min(len(tk), len(o)) >= 0.75
                      for o in [bot._tokens(y["h"]) for y in out] + used_heads)
        if x["k"] in seen or similar:  # ek jaisi khabar dobara nahi
            continue
        seen.add(x["k"])
        out.append(x)
        if len(out) == n:
            break
    return out, used


def cap_words(text, n):
    """Bolne wala hissa had se lamba ho to poore jumlon tak kaat do (reel 90 second se kam rahe)."""
    if len(text.split()) <= n:
        return text
    import re
    out = ""
    for sent in re.split(r"(?<=[.۔؟!])\s+", text):
        if len((out + " " + sent).split()) > n:
            break
        out = (out + " " + sent).strip()
    return out or " ".join(text.split()[:n])


def write_script(stories):
    """Har khabar: pehle jaanch (alfaz sahih? baat saaf?), phir anchor ka hissa (asal baat + ahem tafseel),
    screen ki sarkhi aur ek line. Wapas: [(khabar, item)] sirf theek khabron ke, usi tarteeb mein."""
    listing = "\n\n".join(f"[{i}] {s['h']}\n{s['x'][:1200]}" for i, s in enumerate(stories))
    prompt = ("You write a short Sindhi TV news reel for a Sindhi Facebook page. News items (in Sindhi):\n" + listing +
              "\n\nFor EACH item, in this order, return:\n"
              "- \"ok\": true ONLY if the item text is clean and clear. Set false if it has misspelled, broken, garbled "
              "or wrongly written words, wrong/mixed letters (Urdu or English letters inside Sindhi words), incomplete "
              "or confusing sentences, or if the main facts are unclear. When unsure, false.\n"
              "- \"say\": what the news anchor will SAY, in correct Sindhi: 3 short spoken sentences (35-45 words, NEVER more than 50) "
              "giving the MAIN point of the news and its key details and facts: who, what, where, when, and any "
              "numbers, amounts, names or decisions mentioned. Only facts from the item, nothing invented, no opinion; "
              "numbers written as words where natural;\n"
              "- \"head\": on-screen headline, max 7 words;\n"
              "- \"line\": one on-screen sentence (max 18 words) with the most important fact.\n"
              "Write head/line/say in Sindhi (Arabic script) with correct spelling.\n"
              "Return JSON: {\"items\": [{\"ok\": boolean, \"say\": string, \"head\": string, \"line\": string}]}")
    res = None
    for attempt in range(3):  # AI kabhi quota/busy ho: dobara, phir doosra provider
        res = (bot.ask_gemini(prompt) if bot.GEMINI_KEY and attempt != 2 else None) or bot.ask_openrouter(prompt)
        if isinstance(res, dict) and isinstance(res.get("items"), list):
            break
        log("script AI jawab nahi, dobara koshish", attempt + 1)
        time.sleep(20)
    items = (res or {}).get("items") if isinstance(res, dict) else None
    if not isinstance(items, list) or len(items) < len(stories):
        return None
    out = []
    for s, it in zip(stories, items):
        if not isinstance(it, dict) or str(it.get("ok", "")).lower() != "true":
            log("chhor di (alfaz/baat saaf nahi):", s["h"][:60])
            continue
        say = cap_words(bot.clean_text(str(it.get("say", ""))), 52)
        head = bot.cut_words(bot.clean_text(str(it.get("head", ""))), 70) or bot.cut_words(s["h"], 70)
        line = bot.trim_sentences(bot.clean_text(str(it.get("line", ""))), 140)
        if (len(say) < 30 or bot.bad_script(say + head + line) or bot.looks_urdu(say + " " + head)
                or bot.blocked_reason(say + " " + head)):
            log("chhor di (script theek nahi bana):", s["h"][:60])
            continue
        out.append((s, {"say": say, "head": head, "line": line}))
    return out


# ------------------------------------------------------------------ awaz
def tts_models():
    key = bot.GEMINI_KEY
    r = requests.get("https://generativelanguage.googleapis.com/v1beta/models", headers={"x-goog-api-key": key},
                     params={"pageSize": 200}, timeout=30).json()
    ms = [m["name"].split("/")[-1] for m in r.get("models", []) if "tts" in m["name"]]

    def rank(m):
        import re
        v = re.findall(r"(\d+(?:\.\d+)?)", m)
        return ("lite" in m, "pro" in m, -float(v[0]) if v else 0)
    return sorted(ms, key=rank)


def speed_up(pcm, factor):
    import scipy.io.wavfile as wav
    a, b = os.path.join(nv.TMP, "sp_in.wav"), os.path.join(nv.TMP, "sp_out.wav")
    wav.write(a, RATE, (np.clip(pcm, -1, 1) * 32767).astype("int16"))
    run(["ffmpeg", "-y", "-i", a, "-filter:a", f"atempo={factor:.4f}", "-ar", str(RATE), "-ac", "1", b])
    out = wav.read(b)[1].astype(np.float32) / 32768
    log("awaz tez ki", round(factor, 3))
    return out


def make_audio(paras, max_s=88.5):
    """TTS hisson (<=120 lafz) mein (lambi bulletin ke liye); phir khamoshi se har hisse ka waqt. Music, intro/outro sting, whoosh.
    max_s=None: lambi video, awaz tez nahi ki jati."""
    chunks, cur, words = [], [], 0
    for p in paras:
        w = len(p.split())
        if cur and words + w > 120:
            chunks.append(cur)
            cur, words = [], 0
        cur.append(p)
        words += w
    if cur:
        chunks.append(cur)
    models = tts_models()
    gap = 0.6
    parts, starts, t = [], [], 0.0
    for ch in chunks:
        pcm = None
        for attempt in range(3):
            pcm = vs.tts("\n\n".join(ch), models, bot.GEMINI_KEY)
            if pcm is not None:
                break
            time.sleep(25)
        if pcm is None:
            return None
        bb = nv.boundaries(pcm, ch)
        starts += [t + x for x in bb[:-1]]
        parts += [pcm, np.zeros(int(gap * RATE), np.float32)]
        t += len(pcm) / RATE + gap
    pcm = np.concatenate(parts[:-1])
    t -= gap
    lead, tail = 3.2, 3.6
    if max_s and len(chunks) == 1:
        need = (max_s - lead - tail) * RATE
        if len(pcm) > need and len(pcm) <= need * 1.15:  # thori si lambi: awaz halki tez (pitch wahi), dobara TTS nahi
            pcm = speed_up(pcm, len(pcm) / need)
            starts = [x * (len(pcm) / RATE) / t for x in starts]
            t = len(pcm) / RATE
    b = starts + [len(pcm) / RATE]  # [0, ..., dur] har paragraph ka shuru
    total = lead + len(pcm) / RATE + tail
    bed = vs.music(total)
    n = len(bed)
    v = np.zeros(n, np.float32)
    s0 = int(lead * RATE)
    v[s0:s0 + len(pcm)] = pcm
    level = np.full(n, 0.95, np.float32)
    level[s0:s0 + len(pcm)] = 0.28
    k = np.ones(int(0.6 * RATE)) / int(0.6 * RATE)
    level = np.convolve(level, k, mode="same")
    mix = bed * level + v
    h = vs.hit()
    for t in b[1:-1]:
        j = s0 + int(t * RATE) - len(h) // 3
        if 0 <= j < n - len(h):
            mix[j:j + len(h)] += 0.7 * h
    intro, outro = vs.sting(True), vs.sting(False)
    mix[:len(intro)] += intro
    mix[n - len(outro):] += outro[:n]
    fade = int(2.0 * RATE)
    mix[-fade:] *= np.linspace(1, 0, fade)
    mix /= max(1e-6, np.abs(mix).max()) / 0.95
    import scipy.io.wavfile as wav
    path = os.path.join(nv.TMP, "reel.wav")
    wav.write(path, RATE, (mix * 32767).astype("int16"))
    spans = [(lead + b[i], lead + b[i + 1]) for i in range(len(paras))]
    return path, total, spans


# ------------------------------------------------------------------ tasveer
def fallback_bg(i):
    from PIL import Image, ImageDraw, ImageFilter
    rng = np.random.default_rng(i + 11)
    im = Image.new("RGB", (W, IMG_H), (20, 33, 61))
    d = ImageDraw.Draw(im)
    for _ in range(12):
        x, y, r_ = rng.integers(0, W), rng.integers(0, IMG_H), rng.integers(80, 320)
        c = [(122, 27, 27), (31, 47, 87), (179, 38, 30), (60, 80, 130)][int(rng.integers(0, 4))]
        d.ellipse((x - r_, y - r_, x + r_, y + r_), fill=c)
    p = os.path.join(nv.TMP, f"bg{i}.jpg")
    im.filter(ImageFilter.GaussianBlur(60)).save(p)
    return p


_COVER = []


def page_cover():
    """Page ki cover photo (Facebook se, ek dafa); na mile to None."""
    if _COVER:
        return _COVER[0]
    path = None
    try:
        pid, tok = os.getenv("FB_PAGE_ID", ""), os.getenv("FB_PAGE_TOKEN", "")
        G = f"https://graph.facebook.com/{bot.CONFIG.get('graph_version', 'v23.0')}"
        src = (requests.get(f"{G}/{pid}", params={"fields": "cover", "access_token": tok}, timeout=30).json()
               .get("cover") or {}).get("source")
        if src:
            r = requests.get(src, timeout=60)
            if r.status_code == 200 and len(r.content) > 5000:
                path = os.path.join(nv.TMP, "cover.jpg")
                open(path, "wb").write(r.content)
    except Exception as e:
        log("cover error", e)
    if not path and os.path.exists(os.path.join(HERE, "assets", "cover.jpg")):
        path = os.path.join(HERE, "assets", "cover.jpg")
    _COVER.append(path)
    log("cover", "ok" if path else "nahi mila")
    return path


def text_panel(it, i):
    """Tasveer na bane to: page ka cover halka (transparent) pas-manzar mein, oopar khabar Sindhi mein likhi hui."""
    cover = page_cover()
    bg = (f'<img src="file://{cover}" style="position:absolute;inset:0;width:100%;height:100%;object-fit:cover;'
          f'opacity:.20;filter:blur(4px)">') if cover else ""
    logo = "file://" + os.path.join(HERE, "assets", "logo.png")
    body = E(it.get("say") or it.get("line") or "")
    out = nv.png(f"""
      <div style="position:absolute;inset:0;background:linear-gradient(160deg,#14213D 0%,#1f2f57 60%,#5a1620 100%)"></div>
      {bg}
      <div style="position:absolute;inset:0;background:linear-gradient(to bottom,rgba(20,33,61,.45),rgba(20,33,61,.65))"></div>
      <img src="{logo}" style="position:absolute;top:34px;right:40px;width:110px;height:110px;border-radius:50%;
        border:4px solid #F4EFE6;opacity:.95">
      <div style="position:absolute;left:60px;right:60px;top:170px;bottom:60px;direction:rtl;display:flex;
        flex-direction:column;justify-content:center;gap:26px">
        <div style="width:120px;height:8px;background:#B3261E;border-radius:4px"></div>
        <div style="font-size:46px;font-weight:700;line-height:1.7;text-shadow:0 3px 10px rgba(0,0,0,.6);
          display:-webkit-box;-webkit-line-clamp:7;-webkit-box-orient:vertical;overflow:hidden">{body}</div>
      </div>""", W, IMG_H, f"r_panel{i}", False)
    return out


def story_image(s, it, i):
    p = None
    if not (DRY and os.getenv("REEL_FORCE_PANEL", "") == str(i)):
        try:
            p = bot.news_image(s["h"], s["x"][:600], size=(W, IMG_H))
        except Exception as e:
            log("image error", e)
    if p:
        log("image", i, "ok")
        return p, True
    log("image", i, "panel (Sindhi text + cover)")
    try:
        return text_panel(it, i), False
    except Exception as e:
        log("panel error", e)
        return fallback_bg(i), False


# ------------------------------------------------------------------ screen
def date_sd(now):
    return f"{nv.SD_DAYS[now.weekday()]}، {now.day} {nv.SD_MONTHS[now.month - 1]} {now.year}"


def slot_name(now):
    h = now.hour
    if re.match(r"^\d{1,2}:\d{2}$", SLOT or ""):  # publish ka muqarrar waqt (workflow thora pehle chalta hai)
        h = int(SLOT.split(":")[0])
    return ("صبح جون خبرون" if h < 11 else "منجهند جون خبرون" if h < 16 else
            "شام جون خبرون" if h < 20 else "رات جون خبرون")


def screens(items, now, n):
    logo = "file://" + os.path.join(HERE, "assets", "logo.png")
    card_css = ("position:absolute;inset:0;background:linear-gradient(160deg,#14213D 0%,#1f2f57 55%,#7A1B1B 100%);"
                "display:flex;flex-direction:column;align-items:center;justify-content:center;gap:30px;direction:rtl;"
                "text-align:center")
    pill = ("<div style=\"font-family:Arial;font-weight:700;font-size:44px;direction:ltr;background:#F4EFE6;"
            "color:#14213D;padding:10px 30px;border-radius:60px\">Naushahro Feroze Updates <span style=\"background:"
            "#1877F2;color:#fff;border-radius:40px;padding:4px 22px\">+ Follow</span></div>")
    intro = nv.png(f"""<div style="{card_css}"><img src="{logo}" style="width:330px;height:330px;border-radius:50%;
      border:10px solid #F4EFE6"><div style="font-size:96px;font-weight:700">سنڌي خبرون</div>
      <div style="font-size:60px;background:#B3261E;padding:6px 46px;border-radius:14px">{slot_name(now)}</div>
      <div style="font-size:46px;opacity:.92">{date_sd(now)}</div></div>""", W, H, "r_intro", False)
    outro = nv.png(f"""<div style="{card_css}"><img src="{logo}" style="width:300px;height:300px;border-radius:50%;
      border:10px solid #F4EFE6"><div style="font-size:74px;font-weight:700;line-height:1.5;padding:0 60px">
      وڌيڪ خبرن لاءِ<br>پيج کي فالو ڪريو</div>{pill}
      <div style="font-size:42px;opacity:.9">نوشهروفيروز، پڊعيدن ۽ سڄي سنڌ جون تازيون خبرون</div></div>""",
                   W, H, "r_outro", False)
    frame = nv.png(f"""
      <div style="position:absolute;top:0;left:0;right:0;height:170px;background:#14213D;border-bottom:6px solid #B3261E"></div>
      <img src="{logo}" style="position:absolute;top:22px;right:30px;width:126px;height:126px;border-radius:50%;border:4px solid #F4EFE6">
      <div style="position:absolute;top:26px;right:176px;font-size:54px;font-weight:700;direction:rtl">سنڌي خبرون</div>
      <div style="position:absolute;top:104px;right:178px;font-size:30px;opacity:.9;direction:rtl">{date_sd(now)}</div>
      <div style="position:absolute;top:44px;left:30px;background:#D62828;font-family:Arial;font-weight:700;font-size:34px;
        padding:6px 20px;border-radius:6px">● LIVE</div>
      <div style="position:absolute;top:110px;left:30px;background:#7A1B1B;font-size:28px;padding:0 16px;border-radius:6px;
        direction:rtl">{slot_name(now)}</div>
      <div style="position:absolute;left:0;right:0;top:{IMG_Y + IMG_H}px;height:6px;background:#B3261E"></div>
      <div style="position:absolute;right:0;top:{IMG_Y + IMG_H + 6}px;width:250px;height:80px;background:#B3261E;
        display:flex;align-items:center;justify-content:center;font-size:36px;font-weight:700">تازيون خبرون</div>
      <div style="position:absolute;left:0;right:0;top:{IMG_Y + IMG_H + 86}px;bottom:0;
        background:linear-gradient(to bottom,#14213D,#0b1430)"></div>
      <div style="position:absolute;left:0;right:0;top:{IMG_Y + IMG_H + 120}px;display:flex;justify-content:center">{pill}</div>
    """, W, H, "r_frame")
    ticker_text = "  ◆  ".join(E(it["head"]) for it in items[:8]) + "  ◆  "
    tick = nv.png(f"""<div style="height:80px;display:flex;align-items:center;white-space:nowrap;font-size:40px;
      font-weight:600;direction:rtl;padding:0 40px">{ticker_text}</div>""", 7000, 80, "r_ticker")
    from PIL import Image
    with Image.open(tick) as im:
        bb = im.getbbox()
        one = im.crop((max(0, bb[0] - 30), 0, bb[2] + 30, 80))
        tw = one.width
        two = Image.new("RGBA", (tw * 2, 80), (0, 0, 0, 0))
        two.paste(one, (0, 0))
        two.paste(one, (tw, 0))
        two.save(tick)
    texts = []
    for i, it in enumerate(items):
        texts.append(nv.png(f"""
          <div style="position:absolute;left:34px;right:34px;top:196px;height:{IMG_Y - 216}px;direction:rtl;
            display:flex;flex-direction:column;justify-content:center">
            <div><span style="display:inline-block;background:#B3261E;font-size:34px;font-weight:700;padding:2px 24px;
              border-radius:10px 10px 0 0">{NUM_SD[i]}  {i + 1}/{n}</span></div>
            <div style="background:rgba(31,47,87,.96);border-right:12px solid #B3261E;padding:14px 28px 20px;
              border-radius:0 0 14px 14px">
              <div style="font-size:60px;font-weight:700;line-height:1.4;display:-webkit-box;-webkit-line-clamp:2;
                -webkit-box-orient:vertical;overflow:hidden">{E(it['head'])}</div>
              <div style="font-size:38px;line-height:1.6;opacity:.95;margin-top:8px;display:-webkit-box;
                -webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden">{E(it['line'])}</div>
            </div></div>""", W, H, f"r_text{i}"))
    return intro, outro, frame, tick, tw, texts


def run(cmd):
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode:
        log(r.stderr[-1500:])
        raise RuntimeError("ffmpeg fail")


def build_video(items, imgs, audio, total, spans, now):
    """imgs: [(path, zoom)] — asal tasveer par halka zoom, likhi khabar wala panel seedha (padhne mein aasan)."""
    n = len(items)
    intro, outro, frame, tick, tw, texts = screens(items, now, n)
    # scenes: intro (para 0), har khabar (para 1..n), outro (para n+1 tak aakhir)
    scenes = [(0.0, spans[1][0], "intro")] + [(spans[i + 1][0], spans[i + 2][0], i) for i in range(n)] + \
        [(spans[n + 1][0], total, "outro")]
    segs = []
    for k, (a, b, kind) in enumerate(scenes):
        d = max(0.5, b - a)
        seg = os.path.join(nv.TMP, f"rseg{k}.mp4")
        if kind in ("intro", "outro"):
            run(["ffmpeg", "-y", "-loop", "1", "-t", f"{d:.3f}", "-i", intro if kind == "intro" else outro,
                 "-vf", f"scale={W}:{H},format=yuv420p", "-r", str(FPS), "-c:v", "libx264", "-preset", "veryfast", seg])
        else:
            frames = int(d * FPS) + 1
            path, zoom = imgs[kind]
            if not zoom:
                run(["ffmpeg", "-y", "-f", "lavfi", "-i", f"color=c=0x14213D:s={W}x{H}:d={d:.3f}:r={FPS}", "-loop", "1",
                     "-i", path, "-filter_complex", f"[1:v]scale={W}:{IMG_H}[z];[0:v][z]overlay=0:{IMG_Y}:shortest=1,format=yuv420p",
                     "-frames:v", str(frames), "-c:v", "libx264", "-preset", "veryfast", seg])
                segs.append(seg)
                continue
            fc = (f"[1:v]scale={W * 2}:{IMG_H * 2}:force_original_aspect_ratio=increase,crop={W * 2}:{IMG_H * 2},"
                  f"zoompan=z='min(zoom+0.0008,1.2)':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={frames}:"
                  f"s={W}x{IMG_H}:fps={FPS},eq=saturation=1.08[z];[0:v][z]overlay=0:{IMG_Y},format=yuv420p")
            run(["ffmpeg", "-y", "-f", "lavfi", "-i", f"color=c=0x14213D:s={W}x{H}:d={d:.3f}:r={FPS}", "-i", path,
                 "-filter_complex", fc, "-frames:v", str(frames), "-c:v", "libx264", "-preset", "veryfast", seg])
        segs.append(seg)
    lst = os.path.join(nv.TMP, "rlist.txt")
    open(lst, "w").write("".join(f"file '{s}'\n" for s in segs))
    bg = os.path.join(nv.TMP, "rbg.mp4")
    run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", lst, "-c", "copy", bg])

    a0, a1 = scenes[0][1], scenes[-1][0]
    inputs = ["-i", bg, "-i", audio, "-loop", "1", "-i", frame, "-loop", "1", "-i", tick]
    for p in texts:
        inputs += ["-loop", "1", "-i", p]
    ty = IMG_Y + IMG_H + 6
    fc = [f"[0:v]setpts=PTS-STARTPTS[v0]",
          f"[v0][2:v]overlay=0:0:enable='between(t,{a0:.2f},{a1:.2f})'[f]",
          f"[f]drawbox=x=0:y={ty}:w={W - 250}:h=80:color=0x1f2f57@1:t=fill:enable='between(t,{a0:.2f},{a1:.2f})'[band]",
          f"[band][3:v]overlay=x='-{tw}+mod(t*110\\,{tw})':y={ty}:enable='between(t,{a0:.2f},{a1:.2f})'[tk]",
          # ticker ko "تازيون خبرون" ke daftar ke neeche se guzarne se roko: wo hissa dobara frame se dhak do
          f"[tk][2:v]overlay=0:0:enable='between(t,{a0:.2f},{a1:.2f})'[tk2]"]
    last = "tk2"
    for i in range(len(items)):
        a, b, _ = scenes[i + 1]
        fc.append(f"[{last}][{4 + i}:v]overlay=0:0:enable='between(t,{a:.2f},{b:.2f})'[t{i}]")
        last = f"t{i}"
    fc.append(f"[{last}]format=yuv420p[vout]")
    out = os.path.join(OUTD, "reel.mp4")
    run(["ffmpeg", "-y", *inputs, "-filter_complex", ";".join(fc), "-map", "[vout]", "-map", "1:a", "-t", f"{total:.2f}",
         "-r", str(FPS), "-c:v", "libx264", "-preset", "veryfast", "-crf", "24", "-profile:v", "high", "-c:a", "aac",
         "-b:a", "128k", "-ar", "48000", "-movflags", "+faststart", out])
    # check ke liye kuch frames
    for k, (a, b, kind) in enumerate(scenes):
        t = (a + b) / 2
        subprocess.run(["ffmpeg", "-y", "-ss", f"{t:.2f}", "-i", out, "-frames:v", "1", "-vf", "scale=540:-1",
                        os.path.join(OUTD, f"frame{k}.jpg")], capture_output=True)
    return out


# ------------------------------------------------------------------ Facebook Reel
def fb_reel(path, description):
    pid, tok = os.getenv("FB_PAGE_ID", ""), os.getenv("FB_PAGE_TOKEN", "")
    G = f"https://graph.facebook.com/{bot.CONFIG.get('graph_version', 'v23.0')}"
    r = requests.post(f"{G}/{pid}/video_reels", data={"upload_phase": "start", "access_token": tok}, timeout=60).json()
    vid = r.get("video_id")
    if not vid:
        raise RuntimeError("reel start: " + json.dumps(r)[:300])
    size = os.path.getsize(path)
    with open(path, "rb") as f:
        u = requests.post(f"https://rupload.facebook.com/video-upload/{bot.CONFIG.get('graph_version', 'v23.0')}/{vid}",
                          headers={"Authorization": f"OAuth {tok}", "offset": "0", "file_size": str(size)},
                          data=f, timeout=600).json()
    if not u.get("success"):
        raise RuntimeError("reel upload: " + json.dumps(u)[:300])
    fin = requests.post(f"{G}/{pid}/video_reels", timeout=60,
                        data={"upload_phase": "finish", "video_id": vid, "video_state": "PUBLISHED",
                              "description": description, "access_token": tok}).json()
    if not fin.get("success"):
        raise RuntimeError("reel finish: " + json.dumps(fin)[:300])
    st = {}
    for _ in range(30):  # Facebook process kare
        time.sleep(10)
        st = requests.get(f"{G}/{vid}", params={"fields": "status,permalink_url", "access_token": tok}, timeout=30).json()
        vs_ = (st.get("status") or {}).get("video_status")
        if vs_ in ("ready", "error"):
            break
    return vid, st


def fb_long_video(path, description):
    """90 second se lambi bulletin: Reel ki jagah normal vertical Page video (Reel ki had 90 second)."""
    pid, tok = os.getenv("FB_PAGE_ID", ""), os.getenv("FB_PAGE_TOKEN", "")
    G = f"https://graph.facebook.com/{bot.CONFIG.get('graph_version', 'v23.0')}"
    with open(path, "rb") as f:
        r = requests.post(f"{G}/{pid}/videos", data={"description": description, "access_token": tok},
                          files={"source": ("video.mp4", f, "video/mp4")}, timeout=900).json()
    vid = r.get("id")
    if not vid:
        raise RuntimeError("video upload: " + json.dumps(r)[:300])
    time.sleep(20)
    st = requests.get(f"{G}/{vid}", params={"fields": "permalink_url,status", "access_token": tok}, timeout=30).json()
    return vid, st


def main():
    bot.S.update(json.load(open("state.json", encoding="utf-8")))
    cfg = bot.CONFIG.get("reels", {})
    n = cfg.get("stories_per_reel", 3)
    now = dt.datetime.now(TZ)
    stories, used = pick_stories(n + 3)  # kuch zyada: jo jaanch mein reh jayen un ki jagah
    if not DRY and SLOT and SLOT not in ("manual", "test") and any(
            e.get("slot") == SLOT and e.get("t", "").startswith(now.strftime("%Y-%m-%d")) for e in used.get("log", [])):
        log("is waqt ki reel aaj pehle hi ban chuki:", SLOT)
        return
    if len(stories) < 2 and DRY:  # test: pool khaali ho to purani namoona khabrein
        smp = json.load(open(os.path.join(HERE, "stories.json"), encoding="utf-8"))[:n]
        stories = [{"k": bot.item_key(x["head"]), "h": x["head"], "x": x["summary"], "t": time.time()} for x in smp]
    log("stories", len(stories), [s["h"][:50] for s in stories])
    if len(stories) < 2:
        log("khabrein kam hain, reel nahi bani")
        if DRY:
            tg("sendMessage", {"text": "🎬 Reel test: abhi reel ke liye kafi nayi khabrein nahi (kam az kam 2 chahiye)."})
        return
    pairs = []
    for i in range(0, len(stories), 5):  # 5-5 khabrein ek dafa (lambi bulletin mein ek hi bari request na ho)
        part = write_script(stories[i:i + 5])
        if part is None and i == 0:
            raise RuntimeError("script nahi bana")
        pairs += part or []
        if len(pairs) >= n:
            break
    pairs = pairs[:n]
    if len(pairs) < 2:
        log("saaf khabrein kam hain, reel nahi bani")
        if DRY:
            tg("sendMessage", {"text": "🎬 Reel test: jaanch ke baad 2 saaf khabrein nahi milin, reel nahi bani."})
        return
    stories, items = [p[0] for p in pairs], [p[1] for p in pairs]
    intro_say = f"السلام عليڪم! نوشهروفيروز اپڊيٽس ۾ ڀليڪار. هي آهن هن وقت جون اهم خبرون."
    outro_say = "وڌيڪ خبرن لاءِ نوشهروفيروز اپڊيٽس کي فالو ڪريو. الله حافظ."
    # TTS ka quota kam hai: pehle hi andaza (takreeban 2.3 lafz/second) — lambi ho to aakhri khabar hata do
    bulletin = bool(cfg.get("bulletin"))
    max_words = cfg.get("max_words", 520) if bulletin else 170
    while len(items) > 2 and len(" ".join([intro_say, outro_say] + [it["say"] for it in items]).split()) > max_words:
        stories, items = stories[:-1], items[:-1]
    while True:
        paras = [intro_say] + [f"{NUM_SD[i]}. {it['say']}" for i, it in enumerate(items)] + [outro_say]
        aud = make_audio(paras, None if bulletin else 88.5)
        if not aud:
            raise RuntimeError("awaz (TTS) nahi bani")
        audio, total, spans = aud
        log("audio seconds", round(total, 1), "khabrein", len(items), "lafz", len(" ".join(paras).split()))
        if bulletin or total <= 89:
            break
        if len(items) <= 2:
            raise RuntimeError(f"reel lambi ho gayi ({total:.0f}s)")
        stories, items = stories[:-1], items[:-1]  # Facebook Reel 90 second tak: aakhri khabar hata kar dobara
    imgs = [story_image(s, it, i) for i, (s, it) in enumerate(zip(stories, items))]
    out = build_video(items, imgs, audio, total, spans, now)
    log("video", out, round(os.path.getsize(out) / 1e6, 1), "MB")
    desc = (f"📺 {slot_name(now)} | {date_sd(now)}\n\n" +
            "\n\n".join(f"{EMO[i]} {it['head']}" + (f"\n{it['line']}" if it['line'] else "")
                         for i, it in enumerate(items)) +
            f"\n\n{bot.footer()}")
    if DRY:
        with open(out, "rb") as f:
            tg("sendVideo", {"caption": "🎬 Namoona Reel (Facebook par post NAHI hui)\n\n" + desc[:900],
                             "supports_streaming": "true"}, {"video": ("reel.mp4", f, "video/mp4")})
        return
    vid, st = fb_reel(out, desc) if total <= 89 else fb_long_video(out, desc)
    link = st.get("permalink_url") or ""
    if link.startswith("/"):
        link = "https://www.facebook.com" + link
    log("reel posted", vid, st.get("status"))
    used["used"] = (used["used"] + [s["k"] for s in stories])[-400:]
    used["log"] = (used.get("log", []) + [{"t": now.strftime("%Y-%m-%d %H:%M"), "slot": SLOT, "video": vid,
                                           "heads": [it["head"] for it in items],
                                           "src": [s["h"] for s in stories]}])[-60:]
    json.dump(used, open(USED_F, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    tg("sendMessage", {"text": f"🎬 Reel post ho gayi ({slot_name(now)})\n\n" +
                       "\n".join("• " + it["head"] for it in items) + (f"\n\n{link}" if link else ""),
                       "disable_web_page_preview": "true"})


if __name__ == "__main__":
    try:
        main()
    except Exception:
        err = traceback.format_exc()
        log(err)
        tg("sendMessage", {"text": "⚠️ Reel nahi ban saki: " + err.strip().splitlines()[-1][:300]})
        sys.exit(1)

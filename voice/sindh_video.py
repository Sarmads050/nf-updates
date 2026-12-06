"""Sindh (tareekh / research) Reel: research file (sindh/queue/<id>.json) -> video -> Telegram par "Post karo / Reject".
Aap "Post karo" dabate hain to mode=post chalta hai aur video Facebook page par Reel ban kar lagti hai.

Modes (env SV_MODE): render | post | reject.  SV_ID = queue file ka naam (bina .json).
Awaz, tasveer, music, video wahi hai jo news reel (voice/reel.py) mein hai; sirf labels Sindh-content ke hain.
"""
import datetime as dt
import inspect
import json
import os
import subprocess
import sys
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, ROOT)
os.chdir(ROOT)

import reel as R  # noqa: E402
import bot  # noqa: E402

MODE = os.getenv("SV_MODE", "render")
SID = os.getenv("SV_ID", "")
QF = os.path.join(ROOT, "sindh", "queue", SID + ".json")
STATUS_F = os.path.join(ROOT, "sindh", "status.json")
KIND_LABEL = {"history": "سنڌ جي تاريخ", "research": "سنڌ تي تحقيق", "culture": "سنڌ جي ثقافت"}
NUM = ["پهريون نقطو", "ٻيو نقطو", "ٽيون نقطو", "چوٿون نقطو"]
FILES = os.path.join(ROOT, "sindh", "out")


def status():
    try:
        return json.load(open(STATUS_F, encoding="utf-8"))
    except Exception:
        return {}


def save_status(s):
    json.dump(s, open(STATUS_F, "w", encoding="utf-8"), ensure_ascii=False, indent=1)


def patched_screens(label):
    """reel.screens ka naya roop: 'khabrein' wale labels ki jagah Sindh-content ke labels."""
    src = inspect.getsource(R.screens)
    for a, b in [("سنڌي خبرون</div>\n      <div style=\"font-size:60px", "سنڌ جي ڄاڻ</div>\n      <div style=\"font-size:60px"),
                 ("سنڌي خبرون</div>\n      <div style=\"position:absolute;top:104px", "سنڌ جي ڄاڻ</div>\n      <div style=\"position:absolute;top:104px"),
                 ("تازيون خبرون</div>", "اهم نقطا</div>"),
                 ("● LIVE", "◆ SINDH"),
                 ("وڌيڪ خبرن لاءِ<br>پيج کي فالو ڪريو", "وڌيڪ سنڌ جي ڄاڻ لاءِ<br>پيج کي فالو ڪريو"),
                 ("نوشهروفيروز، پڊعيدن ۽ سڄي سنڌ جون تازيون خبرون", "سنڌ جي تاريخ، ثقافت ۽ تحقيق"),
                 ("{slot_name(now)}", label)]:
        src = src.replace(a, b)
    ns = R.__dict__
    exec(src, ns)
    return ns["screens"]


def proof(d):
    """Sindhi ki ghaltiyan theek karne ka ek AI pass (haqeeqat/number na badle). Na chale to asal hi rahe."""
    try:
        payload = {"say": [s["say"] for s in d["items"]], "head": [s["head"] for s in d["items"]],
                   "line": [s["line"] for s in d["items"]]}
        res = bot.ask_gemini("Proofread this Sindhi (Arabic script) text for a Facebook video. Fix ONLY spelling, wrong letters "
                             "(Urdu letters inside Sindhi words), and grammar. Do NOT change facts, names, numbers or years, "
                             "and keep the length about the same. Return the same JSON shape with the same list lengths:\n" +
                             json.dumps(payload, ensure_ascii=False)) if bot.GEMINI_KEY else None
        if isinstance(res, dict):
            for k in ("say", "head", "line"):
                v = res.get(k)
                if isinstance(v, list) and len(v) == len(d["items"]) and all(isinstance(x, str) and x.strip() for x in v):
                    for it, x in zip(d["items"], v):
                        it[k] = bot.clean_text(x)
    except Exception as e:
        R.log("proof error", e)
    return d


def render():
    d = json.load(open(QF, encoding="utf-8"))
    d = proof(d)
    label = KIND_LABEL.get(d.get("kind"), "سنڌ جي ڄاڻ")
    items = d["items"][:4]
    R.NUM_SD = NUM
    R.slot_name = lambda now: label
    R.IMG_Y  # noqa
    for it in items:
        if bot.bad_script(it["say"] + it["head"] + it["line"]) or bot.looks_urdu(it["say"] + " " + it["head"]):
            raise RuntimeError("Sindhi script mein ghalti/Urdu alfaz: " + it["head"][:40])
    now = dt.datetime.now(R.TZ)
    intro_say = d.get("intro") or f"السلام عليڪم! سنڌ جي {label.split(' ')[-1]} بابت هي ڄاڻ ٻڌو."
    outro_say = "وڌيڪ اهڙي ڄاڻ لاءِ نوشهروفيروز اپڊيٽس کي فالو ڪريو. الله حافظ."
    while len(items) > 2 and len(" ".join([intro_say, outro_say] + [i["say"] for i in items]).split()) > 175:
        items = items[:-1]
    while True:
        paras = [intro_say] + [f"{NUM[i]}. {it['say']}" for i, it in enumerate(items)] + [outro_say]
        aud = R.make_audio(paras)
        if not aud:
            raise RuntimeError("awaz (TTS) nahi bani")
        audio, total, spans = aud
        if total <= 89 or len(items) <= 2:
            break
        items = items[:-1]
    R.screens = patched_screens(label)
    imgs = []
    for i, it in enumerate(items):
        s = {"h": it.get("img_title") or it["head"], "x": it.get("img") or it["line"]}
        imgs.append(R.story_image(s, it, i))
    out = R.build_video(items, imgs, audio, total, spans, now)
    os.makedirs(FILES, exist_ok=True)
    final = os.path.join(FILES, SID + ".mp4")
    os.replace(out, final)
    caption = (f"{label}\n\n📌 {d['title']}\n\n" +
               "\n\n".join(f"{['1️⃣', '2️⃣', '3️⃣', '4️⃣'][i]} {it['head']}\n{it['line']}" for i, it in enumerate(items)) +
               ("\n\n📚 ماخذ: " + d["source_text"] if d.get("source_text") else "") + f"\n\n{bot.footer()}")
    json.dump({"caption": caption}, open(os.path.join(FILES, SID + ".json"), "w", encoding="utf-8"), ensure_ascii=False)
    st = status()
    st[SID] = {"state": "pending", "title": d["title"], "kind": d.get("kind"), "t": now.strftime("%Y-%m-%d %H:%M")}
    save_status(st)
    with open(final, "rb") as f:
        r = R.tg("sendVideo", {
            "caption": ("🎬 Sindh video tayyar (abhi page par NAHI lagi)\n" + d["title"] + "\n\nMaakhaz: " +
                        (d.get("source_text") or "")[:300] + "\n\nPost karne ke liye ✅ dabayen."),
            "supports_streaming": "true",
            "reply_markup": json.dumps({"inline_keyboard": [[{"text": "✅ Post karo", "callback_data": "svok:" + SID},
                                                              {"text": "❌ Reject", "callback_data": "svno:" + SID}]]})},
            {"video": (SID + ".mp4", f, "video/mp4")})
    R.log("telegram", json.dumps(r)[:200])
    if not r.get("ok"):
        raise RuntimeError("Telegram par video nahi gayi")


def post():
    st = status()
    cur = st.get(SID, {})
    if cur.get("state") != "pending":
        R.log("pehle hi handle ho chuki:", cur.get("state"))
        return
    final = os.path.join(FILES, SID + ".mp4")
    meta = json.load(open(os.path.join(FILES, SID + ".json"), encoding="utf-8"))
    cap = meta["caption"] + "\n\n🖼️ تصويرون AI سان ٺهيل نمائندگي آهن."
    vid, s = R.fb_reel(final, cap)
    link = s.get("permalink_url") or ""
    if link.startswith("/"):
        link = "https://www.facebook.com" + link
    st[SID].update(state="posted", video=vid, link=link)
    save_status(st)
    R.tg("sendMessage", {"text": f"✅ Sindh video page par post ho gayi\n{cur.get('title','')}\n{link}",
                         "disable_web_page_preview": "true"})


def reject():
    st = status()
    if st.get(SID, {}).get("state") == "pending":
        st[SID]["state"] = "rejected"
        save_status(st)
        R.tg("sendMessage", {"text": f"❌ Reject ho gayi (page par nahi lagi): {st[SID].get('title','')}"})


if __name__ == "__main__":
    try:
        bot.S.update(json.load(open("state.json", encoding="utf-8")))
        {"render": render, "post": post, "reject": reject}[MODE]()
    except Exception:
        err = traceback.format_exc()
        R.log(err)
        R.tg("sendMessage", {"text": f"⚠️ Sindh video ({MODE}) nahi ban saki: " + err.strip().splitlines()[-1][:300]})
        sys.exit(1)

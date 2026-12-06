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
import time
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
NUM = ["پهريون حصو", "ٻيو حصو", "ٽيون حصو", "چوٿون حصو", "پنجون حصو", "ڇهون حصو"]
FILES = os.path.join(ROOT, "sindh", "out")


STORY_STYLE = ("You are a warm, calm documentary storyteller narrating a Sindhi history and culture story for a Sindhi Facebook page. "
               "Read the following text aloud in SINDHI with a gentle, expressive, story-telling delivery: unhurried pace, natural "
               "pauses between sentences and a slightly longer pause between parts, soft emphasis on key moments, clear "
               "pronunciation of Sindhi letters. Read exactly the text, nothing else:\n\n")
MIN_SECONDS, MAX_SECONDS = 120, 200


def story_music(seconds):
    """Apni banayi naram 'kahani' music (koi copyright nahi): 60 bpm, A minor, garam pad + halka arpeggio + door ki bansuri jaisi dhun.
    Koi dhol/tik-tik/news sting nahi."""
    import numpy as np
    vs = R.vs
    RATE = vs.RATE
    n = int(seconds * RATE)
    out = np.zeros(n + 6 * RATE, np.float32)
    beat = 1.0
    bar = 4 * beat
    prog = [(110.0, [220.0, 261.63, 329.63]),    # Am
            (87.31, [174.61, 220.0, 261.63]),    # F
            (130.81, [261.63, 329.63, 392.0]),   # C
            (98.0, [196.0, 246.94, 293.66])]     # G
    rng = np.random.default_rng(21)
    L = int(bar * RATE) + RATE
    pads, basses = [], []
    for root, tones in prog:
        tt = np.arange(L) / RATE
        pad = sum(vs.note(f, bar + 0.8, "pad")[:L] for f in tones) * 0.11
        pads.append(np.pad(pad, (0, max(0, L - len(pad)))).astype(np.float32))
        bt = np.arange(L) / RATE
        b = (np.sin(2 * np.pi * root * bt) * 0.5 + np.sin(2 * np.pi * root * 2 * bt) * 0.12) * \
            np.minimum(1, bt / 0.8) * np.minimum(1, (bar + 0.8 - bt).clip(0) / 0.8)
        basses.append((b * 0.30).astype(np.float32))
    pluck_cache = {}

    def pluck(f):
        if f not in pluck_cache:
            ln = int(2.2 * RATE)
            tt = np.arange(ln) / RATE
            w = (np.sin(2 * np.pi * f * tt) + 0.35 * np.sin(2 * np.pi * 2 * f * tt) + 0.12 * np.sin(2 * np.pi * 3 * f * tt))
            pluck_cache[f] = (w * np.minimum(1, tt / 0.01) * np.exp(-tt / 0.7) * 0.20).astype(np.float32)
        return pluck_cache[f]

    penta = [440.0, 523.25, 587.33, 659.25, 783.99, 880.0]  # A minor pentatonic
    nb = int(seconds / bar) + 2
    for bi in range(nb):
        i = int(bi * bar * RATE)
        k = bi % 4
        for arr in (pads[k], basses[k]):
            seg = arr[:max(0, min(len(arr), len(out) - i))]
            out[i:i + len(seg)] += seg
        tones = prog[k][1]
        for e in range(8):                       # aahista arpeggio (har aadha beat)
            if rng.random() < 0.72:
                f = tones[[0, 1, 2, 1, 2, 1, 0, 2][e]] * (2 if e % 3 == 0 else 1)
                j = i + int(e * 0.5 * beat * RATE)
                pk = pluck(f)
                seg = pk[:max(0, min(len(pk), len(out) - j))]
                out[j:j + len(seg)] += seg * (0.9 if e % 2 == 0 else 0.6)
        if bi % 2 == 1:                          # har doosre bar mein door ki bansuri jaisi chhoti dhun
            f = penta[int(rng.integers(0, len(penta)))]
            ln = int(2.6 * RATE)
            tt = np.arange(ln) / RATE
            vib = 1 + 0.004 * np.sin(2 * np.pi * 5.0 * tt)
            fl = (np.sin(2 * np.pi * f * vib * tt) + 0.18 * np.sin(2 * np.pi * 2 * f * tt)) * \
                np.minimum(1, tt / 0.35) * np.minimum(1, (2.6 - tt).clip(0) / 0.9) * 0.10
            j = i + int(rng.integers(0, 3) * beat * RATE)
            seg = fl[:max(0, min(len(fl), len(out) - j))]
            out[j:j + len(seg)] += seg.astype(np.float32)
    out = vs.reverb(out[:n], 1.6, 0.35)
    fi, fo = int(3 * RATE), int(4 * RATE)
    out[:fi] *= np.linspace(0, 1, fi)
    out[-fo:] *= np.linspace(1, 0, fo)
    return out.astype(np.float32)


def story_audio(paras):
    """Lambi kahani ki awaz: hisson (<=~110 lafz) mein alag TTS call, phir jod kar kahani wali music neeche."""
    import numpy as np
    import scipy.io.wavfile as wav
    vs, nv = R.vs, R.nv
    RATE = R.RATE
    vs.STYLE = STORY_STYLE
    chunks, cur, words = [], [], 0
    for p in paras:
        w = len(p.split())
        if cur and words + w > 110:
            chunks.append(cur)
            cur, words = [], 0
        cur.append(p)
        words += w
    if cur:
        chunks.append(cur)
    models = R.tts_models()
    lead, tail, gap = 3.0, 4.5, 0.7
    pcm_all, spans, t = [], [], lead
    for ch in chunks:
        pcm = None
        for attempt in range(3):
            pcm = vs.tts("\n\n".join(ch), models, bot.GEMINI_KEY)
            if pcm is not None:
                break
            time.sleep(25)
        if pcm is None:
            return None
        b = nv.boundaries(pcm, ch)
        for i in range(len(ch)):
            spans.append((t + b[i], t + b[i + 1]))
        pcm_all.append(pcm)
        t += len(pcm) / RATE + gap
        pcm_all.append(np.zeros(int(gap * RATE), np.float32))
    voice = np.concatenate(pcm_all)
    total = lead + len(voice) / RATE + tail
    n = int(total * RATE)
    bed = story_music(total)[:n]
    v = np.zeros(n, np.float32)
    s0 = int(lead * RATE)
    v[s0:s0 + len(voice)] = voice[:n - s0]
    level = np.full(n, 0.85, np.float32)
    level[s0:s0 + len(voice)] = 0.30
    k = np.ones(int(1.2 * RATE)) / int(1.2 * RATE)
    level = np.convolve(level, k, mode="same")
    mix = bed * level + v
    mix /= max(1e-6, np.abs(mix).max()) / 0.95
    path = os.path.join(R.nv.TMP, "story.wav")
    wav.write(path, RATE, (mix * 32767).astype("int16"))
    return path, total, spans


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
    items = d["items"][:6]
    R.NUM_SD = NUM
    R.slot_name = lambda now: label
    for it in items:
        if bot.bad_script(it["say"] + it["head"] + it["line"]) or bot.looks_urdu(it["say"] + " " + it["head"]):
            raise RuntimeError("Sindhi script mein ghalti/Urdu alfaz: " + it["head"][:40])
    now = dt.datetime.now(R.TZ)
    intro_say = d.get("intro") or f"السلام عليڪم! اڄ اسين سنڌ جي {label.split(' ')[-1]} جي هڪ ڪهاڻي ٻڌائينداسين."
    outro_say = "وڌيڪ اهڙين ڪهاڻين لاءِ نوشهروفيروز اپڊيٽس کي فالو ڪريو. الله حافظ."
    paras = [intro_say] + [it["say"] for it in items] + [outro_say]
    nwords = len(" ".join(paras).split())
    R.log("lafz", nwords)
    aud = story_audio(paras)
    if not aud:
        raise RuntimeError("awaz (TTS) nahi bani")
    audio, total, spans = aud
    R.log("audio seconds", round(total, 1))
    if total < MIN_SECONDS:
        raise RuntimeError(f"video sirf {total:.0f} second ki bani (kam az kam {MIN_SECONDS}); queue file mein zyada/lambe hisse likhein ({nwords} lafz the)")
    if total > MAX_SECONDS:
        raise RuntimeError(f"video {total:.0f} second ki hai (zyada se zyada {MAX_SECONDS}); hisse chhote karein ({nwords} lafz the)")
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
               "\n\n".join(f"{['1️⃣', '2️⃣', '3️⃣', '4️⃣', '5️⃣', '6️⃣'][i]} {it['head']}\n{it['line']}" for i, it in enumerate(items)) +
               ("\n\n📚 ماخذ: " + d["source_text"] if d.get("source_text") else "") + f"\n\n{bot.footer()}")
    json.dump({"caption": caption}, open(os.path.join(FILES, SID + ".json"), "w", encoding="utf-8"), ensure_ascii=False)
    st = status()
    st[SID] = {"state": "pending", "title": d["title"], "kind": d.get("kind"), "seconds": round(total), "t": now.strftime("%Y-%m-%d %H:%M")}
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


def fb_long_video(path, description):
    """90 second se lambi vertical video: Reel ki jagah normal Page video (Reel ki had 90 second)."""
    import requests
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


def post():
    st = status()
    cur = st.get(SID, {})
    if cur.get("state") != "pending":
        R.log("pehle hi handle ho chuki:", cur.get("state"))
        return
    final = os.path.join(FILES, SID + ".mp4")
    meta = json.load(open(os.path.join(FILES, SID + ".json"), encoding="utf-8"))
    cap = meta["caption"] + "\n\n🖼️ تصويرون AI سان ٺهيل نمائندگي آهن."
    secs = cur.get("seconds") or 0
    if secs and secs <= 89:
        vid, s = R.fb_reel(final, cap)
    else:
        vid, s = fb_long_video(final, cap)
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

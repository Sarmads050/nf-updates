"""Sirf parhna: page ke posts/reels ka waqt vs reach/engagement, aur 'fans online' (agar Facebook de). Nateeja out/fb_timing.json."""
import json, os, requests, datetime as dt
PID, TOK = os.environ["FB_PAGE_ID"], os.environ["FB_PAGE_TOKEN"]
G = "https://graph.facebook.com/v23.0"
def get(url, params=None):
    try:
        return requests.get(url, params=params, timeout=60).json()
    except Exception as e:
        return {"error": {"message": str(e)}}
out = {"errors": {}}
# 1) page ke fans kab online hote hain
for m in ("page_fans_online", "page_fans_online_per_day"):
    out[m] = get(f"{G}/{PID}/insights", {"access_token": TOK, "metric": m, "period": "day"})
# 2) posts + reels
rows, url = [], f"{G}/{PID}/published_posts"
params = {"access_token": TOK, "limit": 50,
          "fields": "id,created_time,status_type,permalink_url,message,"
                    "reactions.summary(total_count).limit(0),comments.summary(total_count).limit(0),shares"}
while url and len(rows) < 600:
    r = get(url, params)
    if "error" in r:
        out["errors"]["posts"] = r["error"].get("message"); break
    rows += r.get("data", []); url = (r.get("paging") or {}).get("next"); params = None
vids, url = [], f"{G}/{PID}/video_reels"
params = {"access_token": TOK, "limit": 50, "fields": "id,created_time,permalink_url,description,video_insights"}
while url and len(vids) < 300:
    r = get(url, params)
    if "error" in r:
        out["errors"]["reels"] = r["error"].get("message"); break
    vids += r.get("data", []); url = (r.get("paging") or {}).get("next"); params = None
# 3) har post ka reach (jo metric chale)
METRICS = ["post_impressions_unique", "post_media_view", "post_total_media_view_unique", "post_impressions", "post_video_views"]
for p in rows[:150]:
    p["ins"] = {}
    for m in METRICS:
        r = get(f"{G}/{p['id']}/insights", {"access_token": TOK, "metric": m})
        if "error" in r:
            p["ins"][m] = "ERR " + r["error"].get("message", "")[:60]
        else:
            d = r.get("data") or []
            p["ins"][m] = d[0]["values"][0]["value"] if d and d[0].get("values") else None
out["posts"], out["reels"] = rows, vids
os.makedirs("out", exist_ok=True)
json.dump(out, open("out/fb_timing.json", "w"), ensure_ascii=False, indent=1)
print(len(rows), len(vids), out["errors"])

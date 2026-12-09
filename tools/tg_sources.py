"""Каналдар-булактар / Каналы-источники СНГ (автор 09.12: «собирай на многих площадках каналов СНГ и с небольшим изменением
создаёшь почти сразу; срочные — сразу»).

Ачык Telegram-каналдардын веб-көрүнүшүн окуйт (https://t.me/s/<канал>, кирүү/бот керек эмес). Биз ПОСТТУ КӨЧҮРБӨЙБҮЗ:
бир окуя бир нече каналда чыкса — ал факт; ИИ аны өз сөзүбүз менен, жөнөкөй тилде кайра жазат (tg_analyst.py).
Сүрөттөрүн, скриншотторун алынбайт — сүрөттү өзүбүз жасайбыз.

    python tools/tg_sources.py              # акыркы 3 сааттагы посттор, топтолгон окуялар
    python tools/tg_sources.py --hours 12
"""
import argparse
import concurrent.futures as cf
import datetime as dt
import html
import json
import re
import time
import urllib.request

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131 Safari/537.36"

# (username, тема) — ачык каналдар, 09.12.2026 текшерилген (t.me/s жооп берет)
CHANNELS = [
    ("coinpost", "crypto"), ("forklog", "crypto"), ("incrypted", "crypto"), ("bitsmedia", "crypto"),
    ("markettwits", "markets"), ("if_market_news", "markets"), ("finamalert", "markets"), ("cbrstocks", "markets"),
    ("bitkogan", "markets"), ("banksta", "finance"), ("prime1", "economy"), ("interfaxonline", "news"),
    ("rbc_news", "news"), ("tass_agency", "news"),
    ("akipress", "kg"), ("kaktus_media", "kg"), ("economist_kg", "kg"),
]

MSG_RX = re.compile(r'<div class="tgme_widget_message_wrap.*?(?=<div class="tgme_widget_message_wrap|\Z)', re.S)
ID_RX = re.compile(r'data-post="([^"/]+)/(\d+)"')
TXT_RX = re.compile(r'<div class="tgme_widget_message_text[^"]*"[^>]*>(.*?)</div>', re.S)
TIME_RX = re.compile(r'<time datetime="([^"]+)"')
VIEWS_RX = re.compile(r'<span class="tgme_widget_message_views">([^<]+)</span>')
TITLE_RX = re.compile(r'<meta property="og:title" content="([^"]*)"')


def fetch(url, timeout=20):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Language": "ru,en;q=0.8"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode("utf-8", "replace")


def plain(h):
    h = re.sub(r"<br\s*/?>", "\n", h)
    h = re.sub(r"<[^>]+>", "", h)
    return html.unescape(h).strip()


def views(s):
    s = s.strip().upper().replace(",", ".")
    k = 1000 if s.endswith("K") else 1_000_000 if s.endswith("M") else 1
    try:
        return int(float(s.rstrip("KM")) * k)
    except ValueError:
        return 0


def channel(user, topic):
    page = fetch("https://t.me/s/%s" % user)
    m = TITLE_RX.search(page)
    title = html.unescape(m.group(1)) if m else user
    out = []
    for block in MSG_RX.findall(page):
        i, t = ID_RX.search(block), TIME_RX.search(block)
        tx = TXT_RX.search(block)
        if not (i and t and tx):
            continue
        text = plain(tx.group(1))
        if len(text) < 40:
            continue
        v = VIEWS_RX.search(block)
        out.append({"ch": user, "title": title, "topic": topic, "id": int(i.group(2)),
                    "t": int(dt.datetime.fromisoformat(t.group(1)).timestamp()), "text": text,
                    "views": views(v.group(1)) if v else 0, "url": "https://t.me/%s/%s" % (user, i.group(2))})
    return out


def collect(hours=3, log=print):
    since = time.time() - hours * 3600
    posts = []
    with cf.ThreadPoolExecutor(6) as ex:
        futs = {ex.submit(channel, u, tp): u for u, tp in CHANNELS}
        for f in cf.as_completed(futs):
            try:
                posts += [p for p in f.result() if p["t"] >= since]
            except Exception as e:  # noqa: BLE001
                log("! %s: %s" % (futs[f], str(e)[:80]))
    posts.sort(key=lambda p: -p["t"])
    return posts


# ---------- окшош окуяларды топтоо (бир нече канал жазса — маанилүү) ----------
STOP = set("и в во на по с со к из за от до для о об что как это не но а же уже ещё еще его ее её их они он она мы вы "
           "был была были будет может могут при также так более менее после через под над между года году лет млн млрд "
           "трлн тыс the a of to in on for and is are".split())


def keys(text):
    w = re.findall(r"[A-Za-zА-Яа-яЁёӨөҮүҢң0-9$%]{3,}", text.lower())
    return {x[:6] for x in w if x not in STOP}


def cluster(posts, thr=0.22):
    groups = []
    for p in posts:
        k = keys(p["text"][:400])
        best, bs = None, 0
        for g in groups:
            inter = len(k & g["k"])
            s = inter / (min(len(k), len(g["k"])) or 1)
            if s > bs:
                best, bs = g, s
        if best and bs >= thr and p["ch"] not in {x["ch"] for x in best["posts"]}:
            best["posts"].append(p)
            best["k"] |= k
        else:
            groups.append({"k": k, "posts": [p]})
    for g in groups:
        g["n"] = len(g["posts"])
        g["views"] = sum(x["views"] for x in g["posts"])
        g["t"] = max(x["t"] for x in g["posts"])
    groups.sort(key=lambda g: (-g["n"], -g["views"]))
    return groups


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--hours", type=float, default=3)
    ap.add_argument("--json")
    a = ap.parse_args()
    posts = collect(a.hours)
    gs = cluster(posts)
    print("постов: %d, сюжетов: %d" % (len(posts), len(gs)))
    for g in gs[:25]:
        p = g["posts"][0]
        print("\n[%d кан. · %d просм.] %s" % (g["n"], g["views"], ", ".join(x["ch"] for x in g["posts"])))
        print("  " + p["text"][:220].replace("\n", " "))
    if a.json:
        with open(a.json, "w", encoding="utf-8") as f:
            json.dump([{k: v for k, v in g.items() if k != "k"} for g in gs], f, ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()

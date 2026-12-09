"""ИИ-аналитик / ИИ-аналитик: «📈 Аналитика дня» — пост как у большого канала про рынки (автор 09.12:
«представь, ты знаменитый канал по инвестициям и трейдингу: собираешь данные из интернета, анализируешь, делаешь
посты в бот и генерируешь подходящие картинки через ChatGPT»).

    python tools/tg_analyst.py --out <папка>      # пробный пост: post_kg.html, post_ru.html, image_kg.png, image_ru.png
    python tools/tg_analyst.py --out <папка> --no-image
    python tools/tg_analyst.py --facts            # маалыматты гана көрсөтөт (API'ге кайрылбайт)

Иштөө тартиби:
  1. FACTS — ачык маалымат: Yahoo Finance (индекстер, VIX, доллар, облигациялар, алтын, мунай, EUR/USD), BingX (крипта),
     Fear & Greed (alternative.me), календарь (aitrading.kg/assets/data/calendar.json), жаңылык аталыштары (news_feed).
  2. OpenAI (AI_ANALYST_MODEL, демейки gpt-6.2-sol) + web_search: эмне үчүн кыймылдады, эмнени күтүү керек.
     Кыргызча (негизги) жана орусча, JSON: аталыш, пост, сүрөт үчүн сахна, булактар.
  3. Текшерүү: посттогу ар бир % жана $ сан FACTS'тан так алынганбы, тыюу салынган сөздөр (киреше убадасы,
     «сатып ал»), узундугу (Telegram сүрөт жазуусу ≤1024). Ката болсо бир жолу кайра жаздырат; экинчи жолу да
     ката — пост ЖОК (эч нерсе жөнөтүлбөйт).
  4. Сүрөт: OpenAI Images (AI_IMAGE_MODEL, демейки gpt-image-2) — текстсиз иллюстрация; аталыш, күн жана
     AITRADING.KG белгиси PIL менен үстүнөн жазылат (ИИ сүрөттөгү жалган сандар/тамгалар болбосун).
Тобокелдик сүйлөмү коддон кошулат (модель алып салалбайт). Ачкыч: OPENAI_API_KEY (чатка чыгарылбайт).
"""
import argparse
import base64
import datetime as dt
import html
import io
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

BISHKEK = dt.timezone(dt.timedelta(hours=6))
UA = "Mozilla/5.0 (compatible; AITRADING.KG analyst)"
MODEL = os.environ.get("AI_ANALYST_MODEL", "gpt-6.2-sol")
IMAGE_MODEL = os.environ.get("AI_IMAGE_MODEL", "gpt-image-2")
IMAGE_QUALITY = os.environ.get("AI_IMAGE_QUALITY", "medium")
CAL_URL = "https://aitrading.kg/assets/data/calendar.json"
CAL_LOCAL = os.path.join(os.path.dirname(HERE), "site", "assets", "data", "calendar.json")
MAX_POST = 860                     # моделдин тексти; + тобокелдик + хештег ≤ 1024 (Telegram caption)

RISK = {
    "kg": "⚠️ <i>Соода тобокелдиктүү. Бул — анализ, сатып ал/сат деген кеңеш эмес.</i>",
    "ru": "⚠️ <i>Торговля рискованна. Это анализ, а не совет покупать или продавать.</i>",
}
TAGS = {"kg": "#аналитика #AITRADING", "ru": "#аналитика #AITRADING"}
BADGE = {"kg": "АНАЛИТИКА", "ru": "АНАЛИТИКА"}


def E(s):
    return html.escape(str(s or ""), quote=False)


def get_json(url, timeout=15):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def num(v, nd=2):
    s = format(round(v, nd), ",.%df" % nd).replace(",", " ")
    return s


def sgn(p):
    return ("+" if p >= 0 else "−") + "%.1f%%" % abs(p * 100)


# ======================================================================
#  1. FACTS
# ======================================================================
MACRO = [
    ("^GSPC", "S&P 500", 1), ("^IXIC", "Nasdaq", 1), ("^DJI", "Dow Jones", 0),
    ("^VIX", "VIX (индекс страха)", 2), ("DX-Y.NYB", "Индекс доллара DXY", 2),
    ("^TNX", "Доходность 10-летних облигаций США, %", 3), ("GC=F", "Золото, $/унция", 1),
    ("CL=F", "Нефть WTI, $/баррель", 2), ("EURUSD=X", "EUR/USD", 4),
]


def yahoo(sym):
    """(акыркы баа, 1 сессиядагы өзгөрүү, 5 сессиядагы өзгөрүү, сессиянын күнү)."""
    j = get_json("https://query1.finance.yahoo.com/v8/finance/chart/%s?interval=1d&range=1mo" % urllib.parse.quote(sym), 12)
    r = j["chart"]["result"][0]
    rows = [(t, c) for t, c in zip(r["timestamp"], r["indicators"]["quote"][0]["close"]) if c is not None]
    if len(rows) < 6:
        raise RuntimeError("мало данных")
    c = rows[-1][1]
    d = dt.datetime.fromtimestamp(rows[-1][0], dt.timezone(dt.timedelta(hours=-5))).strftime("%d.%m")
    return c, c / rows[-2][1] - 1, c / rows[-6][1] - 1, d


def fear_greed():
    j = get_json("https://api.alternative.me/fng/?limit=8", 12)
    xs = j.get("data") or []
    if not xs:
        return None
    return {"now": int(xs[0]["value"]), "cls": xs[0]["value_classification"], "week": int(xs[-1]["value"])}


def calendar(now_ms):
    try:
        d = get_json(CAL_URL, 12)
    except Exception:  # noqa: BLE001
        with open(CAL_LOCAL, encoding="utf-8") as f:
            d = json.load(f)
    out = []
    evs = [e for e in d.get("events") or [] if e.get("imp") == 3 and now_ms - 3600e3 < e["t"] < now_ms + 36 * 3600e3]
    has_ru = {(e["t"], e.get("cur")) for e in evs if e.get("ru")}
    for e in evs:
        if not e.get("ru") and (e["t"], e.get("cur")) in has_ru:
            continue                                   # ошол эле окуянын англисче көчүрмөсү
        t = dt.datetime.fromtimestamp(e["t"] / 1000, BISHKEK)
        out.append("%s %s (Бишкек) · %s · %s%s%s" % (t.strftime("%d.%m"), t.strftime("%H:%M"), e.get("cur", ""),
                                                      e.get("ru") or e.get("en"),
                                                      " · прогноз " + e["fc"] if e.get("fc") else "",
                                                      " · пред. " + e["pv"] if e.get("pv") else ""))
    return out[:8]


def headlines(errors):
    import news_feed as NF
    snap = NF.snapshot(errors)
    xs = [("%s — %s" % (x.get("src", ""), x["orig"])) for x in snap["main"][:14]]
    xs += [("%s (мнение) — %s" % (x.get("src", ""), x["orig"])) for x in snap["opinions"][:6]]
    return xs


def collect(log=print):
    now_ms = int(time.time() * 1000)
    facts, errors = [], []
    for sym, name, nd in MACRO:
        try:
            c, d1, d5, day = yahoo(sym)
            facts.append("%s: %s (сессия %s: %s; за 5 сессий: %s)" % (name, num(c, nd), day, sgn(d1), sgn(d5)))
        except Exception as e:  # noqa: BLE001
            errors.append("Yahoo %s: %s" % (sym, str(e)[:60]))
    try:
        import tg_content as TC
        cr = TC.crypto_data()
        if cr:
            for k in ("btc", "eth"):
                x = cr.get(k)
                if x:
                    facts.append("%s: %s (24 ч, BingX: %s)" % (x["b"], TC.price(x["px"]), TC.pct(x["ch"])))
            facts.append("Лидер роста за 24 ч среди %d крупнейших монет BingX: %s %s" % (cr["n"], cr["best"]["b"], TC.pct(cr["best"]["ch"])))
            facts.append("Сильнее всех упала за 24 ч среди них: %s %s" % (cr["worst"]["b"], TC.pct(cr["worst"]["ch"])))
    except Exception as e:  # noqa: BLE001
        errors.append("BingX: %s" % str(e)[:60])
    try:
        fg = fear_greed()
        if fg:
            facts.append("Индекс страха и жадности крипторынка: %d из 100 (%s), неделю назад %d" % (fg["now"], fg["cls"], fg["week"]))
    except Exception as e:  # noqa: BLE001
        errors.append("Fear&Greed: %s" % str(e)[:60])
    try:
        ev = calendar(now_ms)
    except Exception as e:  # noqa: BLE001
        ev, _ = [], errors.append("календарь: %s" % str(e)[:60])
    try:
        hl = headlines(errors)
    except Exception as e:  # noqa: BLE001
        hl, _ = [], errors.append("новости: %s" % str(e)[:60])
    for e in errors:
        log("! " + e)
    return {"date": dt.datetime.now(BISHKEK).strftime("%d.%m.%Y %H:%M"), "facts": facts, "events": ev, "news": hl}


# ======================================================================
#  2. Анализ (OpenAI Responses + web_search)
# ======================================================================
SYSTEM = """Сен — AITRADING.KG Аналитика: Борбордук Азиядагы эң белгилүү инвестиция жана трейдинг каналынын башкы аналитигисиң.
Окурмандар — Кыргызстандагы жаңы жана орто деңгээлдеги трейдерлер (крипта, форекс, акциялар). Күн сайын бир күчтүү пост жазасың:
эмне болду → эмне үчүн → бүгүн эмнени көзөмөлдөө керек. Интернеттен (web_search) акыркы 24–48 сааттын себептерин текшер:
ири агенттиктер, борбордук банктар, компаниялардын билдирүүлөрү. Ушак, бир булактуу «инсайд», соцтармак хайпы — жок.

Катуу эрежелер:
- Пайыз жана $ сандарын ЖАЛГЫЗ гана FACTS тизмесинен ал, так ошол жазылыштай көчүр (мисалы «+0.4%», «−1.2%»). Интернеттен
  башка % же $ сан кошпо. Себепти сансыз айт («ФРС ставка боюнча сигнал берди», «отчёт күткөндөн жакшы чыкты»).
- Убада жана чакырык жок: «сатып ал», «сат», «кир», «кепилдик», «сөзсүз», «x10», «акча табасың» — жазба. Бул — анализ.
- Сценарийлерди эки жакка тең жаз: «эгер …, анда …; эгер …, анда …». Божомол — ыктымалдык, факт эмес.
- Структура (ар бир тилде): 1) күчтүү биринчи сап (хук, <b>калың</b>), 2) 3–4 негизги пункт «эмне + эмне үчүн маанилүү»
  (эмодзи 📌/📉/📈/🛢/🪙/🏦 менен), 3) «👀 Бүгүн көзөмөлдө:» — календарь окуялары убакыты менен (Бишкек), 4) бир сүйлөм жыйынтык.
- Кыргызча — туура грамматика, ң ө ү тамгалары, элге түшүнүктүү; терминди бир сөз менен түшүндүр (мисалы «VIX — коркуу индекси»).
  Орусча — сауаттуу, кыска, «каналдык» стиль. Котормо эмес — ар бир тилде табигый жаз.
- Telegram HTML гана: <b>, <i>. Жаңы сап — \\n. Башка тег, markdown (** же #) — жок. Шилтеме посттун ичинде жок.
- Ар бир пост (post_kg, post_ru) {MAX} символдон ашпасын (тегдерсиз). Тобокелдик сүйлөмүн жазба — аны система кошот.
- title_kg / title_ru — сүрөттөгү аталыш: 3–7 сөз, сансыз, 48 символго чейин, интрига менен, бирок кликбейтсиз.
- image_prompt — АНГЛИСЧЕ, сүрөт үчүн бир метафоралык сахна (мисалы «a golden bull and a steel bear on a tightrope above a
  glowing city at night»). Тамга, сан, логотип, график огу, реалдуу адамдардын жүзү — жок.
- sources — сен колдонгон 2–5 булак (аты + URL).
Жоопту JSON гана кайтар.""".replace("{MAX}", str(MAX_POST))

PROMPT = """Бүгүн: {date} (Бишкек).

FACTS (сандар ушундан гана):
{facts}

Календарь — маанилүү окуялар (жакынкы 36 саат):
{events}

Акыркы жаңылык аталыштары (контекст, текшерүү керек):
{news}
{fix}"""

SCHEMA = {
    "type": "object", "additionalProperties": False,
    "required": ["title_kg", "title_ru", "post_kg", "post_ru", "image_prompt", "sources"],
    "properties": {
        "title_kg": {"type": "string"}, "title_ru": {"type": "string"},
        "post_kg": {"type": "string"}, "post_ru": {"type": "string"},
        "image_prompt": {"type": "string"},
        "sources": {"type": "array", "items": {"type": "object", "additionalProperties": False, "required": ["name", "url"],
                                                "properties": {"name": {"type": "string"}, "url": {"type": "string"}}}},
    },
}


def openai(path, payload, timeout=300):
    key = os.environ.get("OPENAI_API_KEY", "").strip()
    if not key:
        raise RuntimeError("OPENAI_API_KEY жок")
    req = urllib.request.Request("https://api.openai.com/v1/" + path, data=json.dumps(payload).encode("utf-8"),
                                 headers={"Authorization": "Bearer " + key, "Content-Type": "application/json"})
    # Тармак үзүлсө (DNS/туташуу) кайра аракет: суроо OpenAI'га жетпегендиктен акча эки жолу кетпейт.
    # Таймаутта кайталабайбыз — суроо жетип, төлөнгөн болушу мүмкүн.
    for attempt in range(4):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return json.loads(r.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            if e.code in (502, 503) and attempt < 3:
                time.sleep(10 * (attempt + 1))
                continue
            raise RuntimeError("OpenAI %s: %s" % (e.code, e.read().decode("utf-8", "replace")[:300]))
        except urllib.error.URLError as e:
            if isinstance(e.reason, TimeoutError) or attempt >= 3:
                raise
            time.sleep(15 * (attempt + 1))


def ask(data, fix=""):
    p = PROMPT.format(date=data["date"], facts="\n".join("- " + x for x in data["facts"]),
                      events="\n".join("- " + x for x in data["events"]) or "- (нет важных событий)",
                      news="\n".join("- " + x for x in data["news"]) or "- (нет)", fix=fix)
    r = openai("responses", {
        "model": MODEL, "instructions": SYSTEM, "input": p, "max_output_tokens": 6000,
        "tools": [{"type": "web_search"}],
        "text": {"format": {"type": "json_schema", "name": "analyst_post", "schema": SCHEMA, "strict": True}},
    })
    txt = r.get("output_text") or "".join(c.get("text", "") for o in r.get("output", []) if o.get("type") == "message"
                                           for c in o.get("content", []))
    u = r.get("usage") or {}
    return json.loads(txt), {"in": u.get("input_tokens"), "out": u.get("output_tokens")}


# ======================================================================
#  3. Текшерүү
# ======================================================================
NUM_RX = re.compile(r"[+−\-–]?\$?\d[\d\s ]*(?:[.,]\d+)?\s?%|\$\s?\d[\d\s ]*(?:[.,]\d+)?")
BAN_RX = re.compile(r"сатып ал(?:ыңыз|гыла|)\b|сатып алгыла|\bсаткыла|покупайте|продавайте|\bкупите\b|"
                    r"(?<!не )(?<!эмес )гарант|кепилдик берем|сөзсүз өсөт|обязательно вырастет|x10|иксы|"
                    r"легкие деньги|оңой акча", re.I)
TAG_RX = re.compile(r"</?(?!b>|/b>|i>|/i>)[a-z][^>]*>", re.I)


def norm(s):
    return re.sub(r"[\s ]", "", s).replace("−", "-").replace("–", "-").replace(",", ".").lstrip("+")


def visible(s):
    return re.sub(r"<[^>]+>", "", s)


def num_key(m):
    """«−5,2%» → ('-', '5.2%'), «$47 424» → ('', '47424$'). Белги (+/−) САКТАЛАТ — «−5%» менен «5%» ар башка
    (Codex 09.12: мурда белги алынып салынып, «өсүү» «түшүү» болуп өтүп кетиши мүмкүн эле)."""
    s = re.sub(r"[\s ]", "", m).replace("−", "-").replace("–", "-").replace(",", ".")
    sign = s[0] if s[:1] in "+-" else ""
    val = s.lstrip("+-")
    if "$" in val:
        val = val.replace("$", "") + "$"
    return sign, val


def nums_of(texts):
    ok = set()
    for t in texts:
        for m in NUM_RX.findall(t):
            ok.add(num_key(m))
    return ok


def num_ok(m, ok):
    """Белгисиз сан — маани булакта болсо жетиштүү; белгилүү сан — ошол эле белги же булакта белгисиз болсо гана."""
    sign, val = num_key(m)
    if not sign:
        return any(v == val for _s, v in ok)
    return (sign, val) in ok or ("", val) in ok


def check(j, data):
    ok_nums = nums_of(data["facts"] + data["events"])
    errs = []
    for k in ("post_kg", "post_ru", "title_kg", "title_ru"):
        s = j.get(k) or ""
        if not s.strip():
            errs.append("%s бош" % k)
            continue
        for m in NUM_RX.findall(s):
            if not num_ok(m, ok_nums):
                errs.append("%s: «%s» FACTS'та жок" % (k, m.strip()))
        b = BAN_RX.search(visible(s))
        if b:
            errs.append("%s: тыюу салынган сөз «%s»" % (k, b.group(0)))
        if TAG_RX.search(s) or "**" in s:
            errs.append("%s: <b>/<i>'дан башка тег же markdown" % k)
    for k in ("post_kg", "post_ru"):
        if len(visible(j.get(k) or "")) > MAX_POST + 40:
            errs.append("%s: %d символ (чек %d)" % (k, len(visible(j[k])), MAX_POST))
    for k in ("title_kg", "title_ru"):
        if len(j.get(k) or "") > 60:
            errs.append("%s өтө узун" % k)
    return errs


def write_post(data, log=print):
    j, use = ask(data)
    errs = check(j, data)
    if errs:
        log("! 1-аракет: " + "; ".join(errs))
        fix = "\nМУРУНКУ ЖООПТО КАТАЛАР БАР — оңдоп, кайра жаз:\n" + "\n".join("- " + e for e in errs)
        j, use2 = ask(data, fix)
        use = {k: (use.get(k) or 0) + (use2.get(k) or 0) for k in use}
        errs = check(j, data)
        if errs:
            raise RuntimeError("пост текшерүүдөн өткөн жок: " + "; ".join(errs))
    j["usage"] = use
    return j


def caption(j, lang):
    return "%s\n\n%s\n%s" % (j["post_" + lang].strip(), RISK[lang], TAGS[lang])


# ======================================================================
#  4. Сүрөт
# ======================================================================
# Автор 09.12: «картинки все похожие». Ар бир сүрөт — башка стилде (айланма, катары менен эки жолу кайталанбайт),
# сахнаны ИИ ар бир жаңылыкка өзүнчө жазат. Түстөр — бренддин (кара көк + жалбыз + алтын) акценти катары гана.
STYLES = [
    "cinematic photorealistic 3D render, dramatic volumetric light, shallow depth of field",
    "bold flat vector editorial illustration, clean geometric shapes, magazine cover look",
    "isometric miniature diorama, tilt-shift, tiny detailed objects on a dark stage",
    "paper-cut collage, layered textured paper, soft shadows, handmade feel",
    "retro-futuristic synthwave poster, neon grid, glowing horizon",
    "ink and watercolor editorial sketch with splashes of color on dark paper",
    "claymation style 3D characters and objects, soft studio light",
    "dramatic oil painting, classical composition, rich textures",
    "minimalist Swiss-style poster, huge simple symbolic object, lots of negative space",
    "comic book panel, bold outlines, halftone dots, dynamic angle",
]
BASE = ("Cover image for a premium Telegram channel about markets. Brand accents: neon mint (#5ce8aa) and warm gold (#ffcc15) "
        "on a dark background. Wide 3:2 composition, main subject in the upper two thirds, the lower third darker and calm "
        "for a caption. STRICTLY no text, no letters, no numbers, no logos, no ticker symbols, no chart labels, no watermarks, "
        "no recognizable real people. Style: {style}. Scene: ")
_LAST_STYLE = {"i": -1}


def pick_style(seed=None):
    import random
    i = random.Random(seed).randrange(len(STYLES)) if seed is not None else random.randrange(len(STYLES))
    if i == _LAST_STYLE["i"]:
        i = (i + 1) % len(STYLES)
    _LAST_STYLE["i"] = i
    return STYLES[i]


def gen_image(scene, style=None):
    prompt = BASE.replace("{style}", style or pick_style()) + scene
    r = openai("images/generations", {"model": IMAGE_MODEL, "prompt": prompt, "size": "1536x1024",
                                      "quality": IMAGE_QUALITY, "n": 1}, timeout=240)
    return base64.b64decode(r["data"][0]["b64_json"])


def _font(size, bold=True):
    import tg_cards as TCD
    for p in TCD._font_paths(bold):
        if os.path.exists(p):
            from PIL import ImageFont
            return ImageFont.truetype(p, size)
    raise RuntimeError("шрифт табылган жок")


def _wrap(draw, text, font, width):
    words, lines, cur = text.split(), [], ""
    for w in words:
        t = (cur + " " + w).strip()
        if draw.textlength(t, font=font) <= width or not cur:
            cur = t
        else:
            lines.append(cur)
            cur = w
    return lines + ([cur] if cur else [])


def cover(png, title, lang, when, badge=None, badge_bg=(92, 232, 170), badge_fg=(6, 18, 14)):
    """ИИ-сүрөттүн үстүнө: үстүндө «AITRADING.KG · АНАЛИТИКА» + күн, ылдыйда аталыш (градиент фондо)."""
    from PIL import Image, ImageDraw
    im = Image.open(io.BytesIO(png)).convert("RGB").resize((1280, 853), Image.LANCZOS)
    W, H = im.size
    shade = Image.new("L", (1, H))
    for y in range(H):
        a = 0 if y < H * 0.45 else int(235 * ((y - H * 0.45) / (H * 0.55)) ** 1.3)
        shade.putpixel((0, y), min(235, a))
    dark = Image.new("RGB", (W, H), (6, 10, 18))
    im = Image.composite(dark, im, shade.resize((W, H)))
    top = Image.new("L", (1, 140))
    for y in range(140):
        top.putpixel((0, y), int(170 * (1 - y / 140)))
    im.paste(dark.crop((0, 0, W, 140)), (0, 0), top.resize((W, 140)))
    d = ImageDraw.Draw(im)
    f_brand, f_badge, f_date = _font(30), _font(22), _font(24, False)
    x, y = 48, 40
    d.text((x, y), "AITRADING", font=f_brand, fill=(255, 255, 255))
    x2 = x + d.textlength("AITRADING", font=f_brand)
    d.text((x2, y), ".KG", font=f_brand, fill=(255, 204, 21))
    bx = x2 + d.textlength(".KG", font=f_brand) + 20
    badge = badge or BADGE[lang]
    bw = d.textlength(badge, font=f_badge) + 28
    d.rounded_rectangle((bx, y + 2, bx + bw, y + 38), radius=18, fill=badge_bg)
    d.text((bx + 14, y + 7), badge, font=f_badge, fill=badge_fg)
    dw = d.textlength(when, font=f_date)
    d.text((W - 48 - dw, y + 4), when, font=f_date, fill=(200, 210, 225))
    size = 64
    while size > 40:
        f_t = _font(size)
        lines = _wrap(d, title, f_t, W - 96)
        if len(lines) <= 2:
            break
        size -= 4
    lh = int(size * 1.18)
    ty = H - 64 - lh * len(lines)
    d.rectangle((48, ty - 26, 48 + 90, ty - 20), fill=(255, 204, 21))
    for i, ln in enumerate(lines):
        d.text((48, ty + i * lh), ln, font=f_t, fill=(255, 255, 255))
    out = io.BytesIO()
    im.save(out, "PNG", optimize=True)
    return out.getvalue()


# ======================================================================
def make(out_dir=None, image=True, log=print):
    """Толук пост: {'post': j, 'cap': {kg, ru}, 'img': {kg: png, ru: png} | None, 'facts': data}."""
    data = collect(log)
    if len(data["facts"]) < 5:
        raise RuntimeError("маалымат аз (%d факт)" % len(data["facts"]))
    j = write_post(data, log)
    res = {"post": j, "facts": data, "cap": {l: caption(j, l) for l in ("kg", "ru")}, "img": None}
    if image:
        raw = gen_image(j["image_prompt"])
        when = dt.datetime.now(BISHKEK).strftime("%d.%m.%Y")
        res["img"] = {l: cover(raw, j["title_" + l], l, when) for l in ("kg", "ru")}
        res["raw"] = raw
    if out_dir:
        os.makedirs(out_dir, exist_ok=True)
        for l in ("kg", "ru"):
            with open(os.path.join(out_dir, "post_%s.html" % l), "w", encoding="utf-8") as f:
                f.write(res["cap"][l])
            if res["img"]:
                with open(os.path.join(out_dir, "image_%s.png" % l), "wb") as f:
                    f.write(res["img"][l])
        if res.get("raw"):
            with open(os.path.join(out_dir, "image_raw.png"), "wb") as f:
                f.write(res["raw"])
        with open(os.path.join(out_dir, "post.json"), "w", encoding="utf-8") as f:
            json.dump({"post": j, "facts": data}, f, ensure_ascii=False, indent=1)
    return res


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out")
    ap.add_argument("--no-image", action="store_true")
    ap.add_argument("--facts", action="store_true")
    a = ap.parse_args()
    if a.facts:
        print(json.dumps(collect(), ensure_ascii=False, indent=1))
        return
    r = make(a.out, image=not a.no_image)
    print("OK · токены: %s · символов: kg %d, ru %d" % (r["post"]["usage"], len(visible(r["cap"]["kg"])), len(visible(r["cap"]["ru"]))))


if __name__ == "__main__":
    main()

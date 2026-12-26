"""Дайджест жана Шашылыш / Дайджест и Срочно — посты «как большой канал» (автор 09.12: Coin Post-стиль, «3-й скрин почти то,
что я хочу»; новости и «Ключевые факты» TradingView, список событий + «Курсы»; срочные — сразу; источники не писать).

Эки түрү:
  1. 🔶 ДАЙДЖЕСТ (TG_DIGEST_SLOTS, демейки 09:00 жана 21:00 Бишкек) — текст:
        бир-эки сүйлөм маанай → «Түнкү/Шейшембинин окуялары:» → 6–9 пункт 🔶 → 🔷 Курстар (актив · баа · ↑↓%) → тобокелдик.
     Булак: TradingView (ар бир активдин «Главное: …» = Ключевые факты, Reuters/ForkLog/BeInCrypto…) + СНГ каналдары
     (tg_sources). ИИ (OpenAI) эң маанилүүлөрүн тандап, ӨЗ СӨЗҮБҮЗ менен жөнөкөй кайра жазат. Булактын аты, шилтеме — жок.
  2. ⚡ ШАШЫЛЫШ (ар 5 мүн текшерет) — бир окуяны ≥3 канал 60 мүнөттүн ичинде жазса, же «⚡/СРОЧНО» белгиси менен ≥2 канал,
     же TradingView urgency=1. ИИ «чынында шашылышпы, трейдерге тиешелүүбү» деп чечет; ооба болсо — ChatGPT сүрөтү +
     кыска текст + «💬 Бул эмнени билдирет». Күнүнө ≤ TG_URGENT_MAX (4), арасы ≥ 40 мүн, бир окуя бир жолу.
Текшерүү (tg_analyst.check'тей): посттогу ар бир % жана $ сан булак тексттеринде так болушу керек, «сатып ал/покупайте»,
кепилдик — тыюу; эки жолу өтпөсө — пост ЖОК. Курстарды ИИ эмес, код жазат (BingX, Yahoo, Нацбанк КР).

    python tools/tg_digest.py --rates                 # курстар гана (ИИсиз)
    python tools/tg_digest.py --candidates            # дайджестке талапкер окуялар (ИИсиз)
    python tools/tg_digest.py --digest --out <папка>  # дайджест (OpenAI)
    python tools/tg_digest.py --urgent --out <папка>  # шашылыш талапкерди текшерүү (OpenAI)
Ботто: /digest — админге гана үлгү (дайджест + шашылыш талапкер). Өчүрүү: TG_DIGEST=0, TG_URGENT=0.
"""
import argparse
import concurrent.futures as cf
import datetime as dt
import html
import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import tg_analyst as AN  # noqa: E402
import tg_sources as SRC  # noqa: E402
import tg_visuals as VIS  # noqa: E402

BISHKEK = dt.timezone(dt.timedelta(hours=6))
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131 Safari/537.36"
DEFAULT_SLOTS = "09:00=morning,15:00=data,21:00=evening"
try:
    URGENT_MAX = max(0, min(20, int(os.environ.get("TG_URGENT_MAX") or 4)))
except ValueError:
    URGENT_MAX = 4
URGENT_GAP = 40 * 60
WINDOW_S = 3 * 3600                      # слот өткөндөн 3 саат ичинде гана


def get_json(url, timeout=15):
    h = {"User-Agent": UA, "Accept": "application/json"}
    if "tradingview.com" in url:                       # TradingView'го гана (BingX бул баштар менен 403 берет)
        h.update({"Origin": "https://ru.tradingview.com", "Referer": "https://ru.tradingview.com/"})
    req = urllib.request.Request(url, headers=h)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


# ======================================================================
#  1. 🔷 Курстар
# ======================================================================
# (ачкыч, булак, символ, ru, kg, эмодзи, баанын түрү). Валюталар — Нацбанк КР (расмий, күнүнө бир жолу; Yahoo'нун FX
# маалыматы «секирип» кетет). USD/RUB жана USD/KZT — Нацбанктын кросс-курсунан.
RATES = [
    ("btc", "bingx", "BTC", "Bitcoin", "Биткоин", "🟠", "usd"),
    ("eth", "bingx", "ETH", "Ethereum", "Эфириум", "💠", "usd"),
    ("spx", "yahoo", "^GSPC", "S&P 500", "S&P 500", "🇺🇸", "pts"),
    ("ndx", "yahoo", "^IXIC", "Nasdaq", "Nasdaq", "💻", "pts"),
    ("gold", "yahoo", "GC=F", "Золото", "Алтын", "🥇", "usd"),
    ("oil", "yahoo", "BZ=F", "Нефть Brent", "Мунай Brent", "🛢", "usd"),
    ("kgs", "nbkr", "USD", "USD/KGS", "USD/KGS", "🇰🇬", "som"),
    ("rub", "nbkr", "RUB", "USD/RUB", "USD/RUB", "🇷🇺", "fx"),
    ("kzt", "nbkr", "KZT", "USD/KZT", "USD/KZT", "🇰🇿", "fx"),
]


def yahoo_last(sym):
    j = get_json("https://query1.finance.yahoo.com/v8/finance/chart/%s?interval=1d&range=10d" % urllib.parse.quote(sym), 12)
    r = j["chart"]["result"][0]
    closes = [c for c in r["indicators"]["quote"][0]["close"] if c is not None]
    px = r["meta"].get("regularMarketPrice") or closes[-1]
    # акыркы күндүк шам азыркы баа менен бирдей болсо (сессия жүрүп же жабылып жатат) — мурунку жабылуу менен салыштырабыз
    prev = closes[-2] if len(closes) >= 2 and abs(closes[-1] - px) / max(px, 1e-9) < 1e-3 else closes[-1]
    return px, px / prev - 1


def bingx_all():
    j = get_json("https://open-api.bingx.com/openApi/spot/v1/ticker/24hr?timestamp=%d" % int(time.time() * 1000), 15)
    out = {}
    for t in j.get("data") or []:
        s = t.get("symbol") or ""
        if s.endswith("-USDT"):
            try:
                out[s[:-5]] = (float(t["lastPrice"]), float(str(t.get("priceChangePercent", "0")).rstrip("%")) / 100)
            except (TypeError, ValueError, KeyError):
                pass
    return out


def nbkr():
    """{'day': 'дд.мм.гггг', 'USD': сом, 'RUB': сом, 'KZT': сом, ...}"""
    req = urllib.request.Request("https://www.nbkr.kg/XML/daily.xml", headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=12) as r:
        x = r.read().decode("cp1251")
    out = {"day": re.search(r'Date="([\d.]+)"', x).group(1)}
    for code, nom, val in re.findall(r'ISOCode="(\w+)">\s*<Nominal>(\d+)</Nominal>\s*<Value>([\d,]+)</Value>', x):
        out[code] = float(val.replace(",", ".")) / int(nom)
    return out


def rates(kv=None):
    """{ключ: (баа, өзгөрүү | None)}. kv(k[, v]) — бот базасы: Нацбанктын мурунку күнкү курсун сактоо үчүн
    (Нацбанк тарыхты бербейт, ошондуктан өзгөрүү экинчи күндөн баштап көрүнөт)."""
    out = {}

    def safe(fn, *a):
        try:
            return fn(*a)
        except Exception as e:  # noqa: BLE001
            print("! курс %s: %s" % (a[0] if a else fn.__name__, str(e)[:80]))
            return None

    with cf.ThreadPoolExecutor(6) as ex:
        fb, fn = ex.submit(safe, bingx_all), ex.submit(safe, nbkr)
        fy = {row[0]: ex.submit(safe, yahoo_last, row[2]) for row in RATES if row[1] == "yahoo"}
        bx, nb = fb.result(), fn.result()
        for k, f in fy.items():
            if f.result():
                out[k] = f.result()
    for key, src, sym, *_ in RATES:
        if src == "bingx" and bx and sym in bx:
            out[key] = bx[sym]
    if nb and nb.get("USD"):
        cur = {"kgs": nb["USD"]}
        for key, code in (("rub", "RUB"), ("kzt", "KZT")):
            if nb.get(code):
                cur[key] = nb["USD"] / nb[code]
        prev = None
        if kv is not None:
            st = kv("dg_nbkr") or {}
            if st.get("day") != nb["day"]:
                st = {"day": nb["day"], "cur": cur, "prev": st.get("cur")}
                kv("dg_nbkr", st)
            prev = st.get("prev")
        for k, v in cur.items():
            out[k] = (v, (v / prev[k] - 1) if prev and prev.get(k) else None)
    return out


def safe_html(s):
    """ИИ текстин Telegram HTML'ге коопсуз кылат: баары экрандалат, <b> жана <i> гана калат
    (экрандалбаган «&» же «<» болсо Telegram постту толугу менен четке кагат)."""
    s = html.escape(html.unescape(s or ""), quote=False)
    out = re.sub(r"&lt;(/?)(b|i)&gt;", r"<\1\2>", s)
    return out if tags_ok(out) else re.sub(r"</?(?:b|i)>", "", out)   # жуп эмес теги болсо — тегсиз (Codex 09.12)


def tags_ok(s):
    """<b>/<i> туура жупталганбы (Telegram «can't parse entities» деп постту четке какпашы үчүн)."""
    st = []
    for close, t in re.findall(r"<(/?)(b|i)>", s):
        if not close:
            if t in st:
                return False
            st.append(t)
        elif not st or st.pop() != t:
            return False
    return not st


TG_MAX = 3900   # Telegram тексти ≤4096 белги (тегсиз); запас менен


def tg_len(s):
    return len(html.unescape(re.sub(r"<[^>]+>", "", s)).encode("utf-16-le")) // 2   # Telegram UTF-16 менен санайт (Codex)


def _n(v, nd):
    s = format(v, ",.%df" % nd).replace(",", " ").replace(".", ",")
    return s


def fmt_price(v, kind):
    if kind == "usd":
        return "$" + (_n(v, 0) if v >= 1000 else _n(v, 2))
    if kind == "pts":
        return _n(v, 0)
    return _n(v, 2)


def fmt_ch(ch):
    if ch is None:
        return ""
    if abs(ch) < 0.00005:
        return " (0,00%)"
    return " (%s%s%%)" % ("↑" if ch > 0 else "↓", _n(abs(ch) * 100, 2))


def rates_block(r, lang):
    head = "🔷 <b>Курсы:</b>" if lang == "ru" else "🔷 <b>Курстар:</b>"
    rows = []
    for key, _src, _sym, ru, kg, emo, kind in RATES:
        if key not in r:
            continue
        v, ch = r[key]
        price = fmt_price(v, kind) + (" сом" if kind == "som" else "")
        rows.append("%s %s — %s%s" % (emo, html.escape(ru if lang == "ru" else kg), price, fmt_ch(ch)))
    return head + "\n" + "\n".join(rows) if rows else ""


# ======================================================================
#  2. Талапкер окуялар: TradingView + СНГ каналдары
# ======================================================================
TV_WATCH = ["BITSTAMP:BTCUSD", "BITSTAMP:ETHUSD", "NASDAQ:NVDA", "NASDAQ:TSLA", "NASDAQ:AAPL", "NASDAQ:MSFT", "NASDAQ:AMZN",
            "NASDAQ:META", "NASDAQ:GOOGL", "NASDAQ:ANT", "NASDAQ:SPCX", "NASDAQ:COIN", "NASDAQ:MSTR", "SP:SPX", "TVC:GOLD",
            "TVC:UKOIL", "FX:EURUSD", "TVC:DXY"]
TV_OK = {"tradingview", "reuters", "oninvest", "forklog", "beincrypto", "cointelegraph", "bitsmedia", "coindar", "rbc", "interfax"}
FIN_RX = re.compile(r"BTC|биткоин|биткойн|крипт|эфир|ETH|стейбл|Tether|USDT|Binance|бирж|акци|индекс|S&P|Nasdaq|Dow|ФРС|ставк|"
                    r"ЦБ|центробанк|нефт|Brent|OPEC|ОПЕК|золот|доллар|рубл|тенге|сом\b|юан|евро|инфляц|ВВП|облигац|ETF|IPO|"
                    r"выручк|прибыл|отчёт|отчет|санкц|пошлин|тариф|Nvidia|Tesla|Apple|Microsoft|Anthropic|OpenAI|SpaceX|"
                    r"Кыргыз|Бишкек|Казахстан|майнинг|рынок|рынк|трейдер|инвест|банк", re.I)
AD_RX = re.compile(r"реклама|erid|вебинар|эфир о|скачивайте|подписывайтесь|подписаться на|промокод|бонус|кешбэк|кэшбэк|"
                   r"розыгрыш|забираем|успевайте|оставляйте заявку|регистрируйтесь|#партнер|#партнёр|Telegram \| Max", re.I)
HARD_RX = re.compile(r"#[Пп]олитика|Главные новости к этому часу|Кратко:|Что было сегодня", re.I)  # саясат, башка каналдардын жыйынтыктары
POL_RX = re.compile(r"парковк|Билеты|\bВС РФ\b|пленн|обстрел|поразили|ракет|фронт|СВО|Рособрнадзор|ЕГЭ|скончал|футбол|выставк", re.I)


def tv_collect(hours):
    since = time.time() - hours * 3600
    seen, items = set(), []

    def feed(sym):
        u = "https://news-headlines.tradingview.com/v2/headlines?client=web&lang=ru" + ("&symbol=" + sym if sym else "")
        return sym, get_json(u, 15).get("items") or []

    with cf.ThreadPoolExecutor(6) as ex:
        for f in [ex.submit(feed, s) for s in [None] + TV_WATCH]:
            try:
                sym, xs = f.result()
            except Exception as e:  # noqa: BLE001
                print("! TradingView: %s" % str(e)[:80])
                continue
            for x in xs:
                if x["id"] in seen or x.get("published", 0) < since or x.get("provider") not in TV_OK:
                    continue
                seen.add(x["id"])
                t = x["title"]
                if x["provider"] == "tradingview" and not t.startswith(("Главное", "Сводка")):
                    continue
                t = re.sub(r"\s*Эта сводка создана с помощью ИИ.*", "", t, flags=re.S)
                items.append({"id": "tv:" + x["id"], "kind": "tv", "key": t.startswith("Главное"), "t": x["published"],
                              "title": t, "text": t, "urgency": x.get("urgency", 2), "n": 1, "views": 0,
                              "sym": sym or "", "story": x["id"]})
    # «Главное» (= Ключевые факты) — толук текстин алабыз
    keyf = [x for x in items if x["key"]][:16]

    def story(x):
        j = get_json("https://news-headlines.tradingview.com/v2/story?id=%s&lang=ru" % urllib.parse.quote(x["story"]), 15)
        return x, j.get("shortDescription") or ""

    with cf.ThreadPoolExecutor(6) as ex:
        for f in [ex.submit(story, x) for x in keyf]:
            try:
                x, d = f.result()
                if d:
                    d = re.sub(r"Эта сводка создана с помощью ИИ.*", "", d, flags=re.S).strip()
                    x["text"] = x["title"] + ". " + d
            except Exception:  # noqa: BLE001
                pass
    return items


def cis_collect(hours):
    out = []
    for g in SRC.cluster(SRC.collect(hours, log=lambda s: None)):
        p = g["posts"][0]
        txt = p["text"]
        if AD_RX.search(txt) or HARD_RX.search(txt[:200]) or (POL_RX.search(txt) and not FIN_RX.search(txt[:300])) or not FIN_RX.search(txt):
            continue
        out.append({"id": "tg:%s/%s" % (p["ch"], p["id"]), "kind": "tg", "t": g["t"], "title": txt.split("\n")[0][:160],
                    "text": txt[:700], "n": g["n"], "views": g["views"],
                    "hot": bool(re.search(r"⚡|‼️|❗️|срочно|молния", txt[:80], re.I)),
                    "all": [x["text"][:500] for x in g["posts"][1:3]],
                    "ids": ["tg:%s/%s" % (x["ch"], x["id"]) for x in g["posts"]]})
    return out


def candidates(hours, limit=40):
    tv, cis = [], []
    with cf.ThreadPoolExecutor(2) as ex:
        a, b = ex.submit(tv_collect, hours), ex.submit(cis_collect, hours)
        try:
            tv = a.result()
        except Exception as e:  # noqa: BLE001
            print("! TV: %s" % e)
        try:
            cis = b.result()
        except Exception as e:  # noqa: BLE001
            print("! каналы: %s" % e)
    cis.sort(key=lambda x: (-x["n"], -x["views"]))
    tv.sort(key=lambda x: (not x["key"], -x["t"]))
    out, i, j = [], 0, 0
    while len(out) < limit and (i < len(cis) or j < len(tv)):     # аралаштырабыз: канал, TV, канал, TV…
        if i < len(cis):
            out.append(cis[i])
            i += 1
        if j < len(tv) and len(out) < limit:
            out.append(tv[j])
            j += 1
    return out


# ======================================================================
#  3. ИИ: дайджест жана шашылыш
# ======================================================================
RULES = """Ты — главный редактор AITRADING.KG, крупного канала о рынках для людей из Кыргызстана (новички и средний уровень).
Пишешь живо и ПРОСТО, как умный друг, а не как аналитик-робот. Каждый текст — на кыргызском (kg, основной) и русском (ru).
Кыргызский — грамотный, с буквами ң ө ү, естественный (не дословный перевод). Русский — грамотный и короткий.

Жёсткие правила:
- Только факты из МАТЕРИАЛОВ ниже. Ничего не выдумывай. Проценты и суммы в $ копируй ровно так, как в материале
  (можно менять только запятую/точку). Нет числа в материале — пиши без числа.
- НЕ указывай источники, названия каналов, СМИ, ссылки, хештеги. Если факт не подтверждён, пиши «по данным СМИ» / «пишут, что».
- Никаких призывов и обещаний: «покупайте», «продавайте», «сатып алыңыз», «гарантия», «кепилдик», «x10», «лёгкие деньги».
- Сложный термин объясняй 2–4 словами в скобках, например «шорт (ставка на падение)».
- Telegram HTML: только <b> и <i>. Никакого markdown (**, #), никаких ссылок.
"""

DIGEST_TASK = """{rules}
ЗАДАЧА: дайджест «{period}». Выбери 6–9 самых важных для трейдера/инвестора событий: крипта, крупные компании США (ИИ,
техгиганты), ставки и ФРС, нефть, золото, доллар, сделки и отчёты, регулирование, важное для денег в Кыргызстане/Казахстане.
НЕ бери: войну и политику без прямого влияния на рынок, рекламу, вебинары, прогнозы целевых цен по мелким компаниям,
культуру, спорт, повторы одного события (объедини).
Каждый пункт: 1 предложение (максимум 2), конкретно «кто — что сделал — сколько», начинай с главного субъекта.
Можно 1 эмодзи в конце пункта, если уместно (⚠️ 💸 🚀 📉). Без маркера в начале — маркер добавит система.
lead_kg / lead_ru — 1–2 коротких предложения о настроении рынка за период (без чисел, если их нет в материалах).
image_prompt — на английском, сцена для обложки по ГЛАВНОМУ событию периода (конкретные предметы, место, действие;
без текста, цифр, логотипов, реальных лиц). Каждый раз новый образ, не шаблон «бык и медведь» и не «графики на экране».
Верни JSON.

Сейчас: {now} (Бишкек).
МАТЕРИАЛЫ:
{items}
{fix}"""

URGENT_TASK = """{rules}
ЗАДАЧА: реши, СРОЧНАЯ ли это новость для наших подписчиков. Срочно = прямо сейчас двигает крипту/акции/нефть/золото/доллар
или напрямую касается денег людей в Кыргызстане/СНГ: решение по ставке, взлом/банкротство биржи, запрет/разрешение крипты,
резкое движение BTC, обвал крупной компании, крупные санкции против банков, скачок курса сома/рубля/тенге.
НЕ срочно: мнения, прогнозы, целевые цены аналитиков, плановые события без сюрприза, политика без влияния на рынок, реклама.
Если срочно — напиши пост:
- headline_kg / headline_ru: одна строка, суть новости (без «СРОЧНО» — его добавит система), до 110 символов.
- body_kg / body_ru: 2–3 коротких предложения: что произошло и детали из материалов.
- meaning_kg / meaning_ru: 1–2 предложения «что это значит для вас» простыми словами, без советов покупать/продавать.
- title_kg / title_ru: 3–6 слов для картинки, без чисел.
- image_kind: какая картинка лучше: "illustration" (ИИ-иллюстрация) или график с реальными данными —
  "btc" (цена биткоина за неделю), "fng" (индекс страха), "longshort" (лонги/шорты на фьючерсах), "stable" (стейблкоины).
  График — когда новость про цену BTC, настроение рынка, ликвидации/плечи или приток денег в крипту; иначе illustration.
- image_prompt: на английском, метафорическая сцена именно этой новости (конкретные предметы, место, действие; без
  текста, цифр, логотипов, реальных лиц). Не повторяй шаблон «бык и медведь», придумай свой образ.
Если не срочно — urgent=false и пустые строки.
Верни JSON.

Сейчас: {now} (Бишкек).
МАТЕРИАЛЫ:
{items}
{fix}"""

DIGEST_SCHEMA = {
    "type": "object", "additionalProperties": False, "required": ["lead_kg", "lead_ru", "items", "image_prompt"],
    "properties": {
        "lead_kg": {"type": "string"}, "lead_ru": {"type": "string"}, "image_prompt": {"type": "string"},
        "items": {"type": "array", "items": {"type": "object", "additionalProperties": False, "required": ["kg", "ru"],
                                             "properties": {"kg": {"type": "string"}, "ru": {"type": "string"}}}},
    },
}
URGENT_KEYS = ["headline_kg", "headline_ru", "body_kg", "body_ru", "meaning_kg", "meaning_ru", "title_kg", "title_ru", "image_prompt"]
IMAGE_KINDS = ["illustration"] + VIS.KINDS
URGENT_SCHEMA = {
    "type": "object", "additionalProperties": False, "required": ["urgent", "reason", "image_kind"] + URGENT_KEYS,
    "properties": dict({"urgent": {"type": "boolean"}, "reason": {"type": "string"},
                        "image_kind": {"type": "string", "enum": IMAGE_KINDS}}, **{k: {"type": "string"} for k in URGENT_KEYS}),
}


def ask(task, schema, name, fix=""):
    r = AN.openai("responses", {
        "model": AN.MODEL, "input": task.replace("{fix}", fix), "max_output_tokens": 5000,
        "text": {"format": {"type": "json_schema", "name": name, "schema": schema, "strict": True}},
    })
    txt = r.get("output_text") or "".join(c.get("text", "") for o in r.get("output", []) if o.get("type") == "message"
                                           for c in o.get("content", []))
    return json.loads(txt)


def corpus_nums(texts):
    return AN.nums_of(texts)


def check_texts(fields, ok_nums):
    errs = []
    for k, s in fields.items():
        if not (s or "").strip():
            continue
        for m in AN.NUM_RX.findall(s):
            if not AN.num_ok(m, ok_nums):
                errs.append("%s: число «%s» нет в материалах" % (k, m.strip()))
        b = AN.BAN_RX.search(AN.visible(s))
        if b:
            errs.append("%s: запрещённое слово «%s»" % (k, b.group(0)))
        if AN.TAG_RX.search(s) or "**" in s or "http" in s or "t.me/" in s or "@" in s:
            errs.append("%s: лишний тег, markdown, ссылка или @канал" % k)
    return errs


def mat_text(cands):
    rows = []
    for i, x in enumerate(cands, 1):
        extra = "".join("\n   + " + a.replace("\n", " ") for a in x.get("all") or [])
        rows.append("%d. [%s, каналов: %d] %s%s" % (i, dt.datetime.fromtimestamp(x["t"], BISHKEK).strftime("%d.%m %H:%M"),
                                                     x.get("n", 1), x["text"].replace("\n", " "), extra))
    return "\n".join(rows)


def with_retry(task, schema, name, fields_of, ok_nums, log=print):
    j = ask(task, schema, name)
    errs = check_texts(fields_of(j), ok_nums)
    if errs:
        log("! 1-я попытка: " + "; ".join(errs[:6]))
        j = ask(task, schema, name, "\nВ ПРОШЛОМ ОТВЕТЕ ОШИБКИ — исправь:\n" + "\n".join("- " + e for e in errs[:12]))
        errs = check_texts(fields_of(j), ok_nums)
        if errs:
            raise RuntimeError("не прошло проверку: " + "; ".join(errs[:6]))
    return j


WEEK_RU = ["понедельника", "вторника", "среды", "четверга", "пятницы", "субботы", "воскресенья"]
WEEK_KG = ["Дүйшөмбүнүн", "Шейшембинин", "Шаршембинин", "Бейшембинин", "Жуманын", "Ишембинин", "Жекшембинин"]
RISK = {"ru": "<i>⚠️ Это обзор, а не совет покупать или продавать.</i>",
        "kg": "<i>⚠️ Бул — сереп, сатып ал же сат деген кеңеш эмес.</i>"}


def period_names(kind, now):
    if kind == "morning":
        return "Түнкү окуялар:", "События ночи:", "ночь (с вечера до утра)"
    d = now.weekday()
    return "%s окуялары:" % WEEK_KG[d], "События %s:" % WEEK_RU[d], "день (с утра до вечера)"


def make_digest(kind="evening", hours=12, kv=None, log=print):
    """→ {'kg': html, 'ru': html, 'n': пунктов} же None (материал аз)."""
    now = dt.datetime.now(BISHKEK)
    cands = candidates(hours)
    if len(cands) < 5:
        log("! дайджест: материалов мало (%d)" % len(cands))
        return None
    h_kg, h_ru, per = period_names(kind, now)
    task = (DIGEST_TASK.replace("{rules}", RULES).replace("{period}", per).replace("{now}", now.strftime("%d.%m.%Y %H:%M"))
            .replace("{items}", mat_text(cands)))
    ok = corpus_nums([x["text"] + " " + " ".join(x.get("all") or []) for x in cands])
    j = with_retry(task, DIGEST_SCHEMA, "digest",
                   lambda j: dict({"lead_kg": j["lead_kg"], "lead_ru": j["lead_ru"]},
                                  **{"%d_%s" % (i, l): it[l] for i, it in enumerate(j["items"]) for l in ("kg", "ru")}), ok, log)
    items = [it for it in j["items"] if it["kg"].strip() and it["ru"].strip()][:9]
    if len(items) < 4:
        return None
    r = rates(kv)
    out = {"n": len(items), "cands": len(cands)}
    out["image_prompt"] = j.get("image_prompt") or ""
    for l, head in (("kg", h_kg), ("ru", h_ru)):
        keep = len(items)
        out["title_" + l] = head.rstrip(":")
        out["cap_" + l] = safe_html(j["lead_" + l].strip())            # сүрөттүн астындагы кыска жазуу
        while True:
            body = "\n\n".join("🔶 " + safe_html(it[l].strip()) for it in items[:keep])
            out["body_" + l] = "<b>%s</b>\n\n%s\n\n%s%s" % (head, body, rates_block(r, l), foot(l, head + now.strftime("%d%H")))
            out[l] = "%s\n\n%s" % (out["cap_" + l], out["body_" + l])   # автор 09.12: эскертүү сабы жок
            if tg_len(out[l]) <= TG_MAX or keep <= 3:
                break
            keep -= 1                                  # өтө узун — акыркы пунктту алып салабыз (Codex 09.12)
        if tg_len(out[l]) > TG_MAX:
            log("! дайджест %s: өтө узун (%d)" % (l, tg_len(out[l])))
            return None
    return out


URG_PRE = {"ru": "⚡️ <b>СРОЧНО:</b> ", "kg": "⚡️ <b>ШАШЫЛЫШ:</b> "}
URG_MEAN = {"ru": "💬 Что это значит: ", "kg": "💬 Бул эмнени билдирет: "}


def urgent_candidates(minutes=60):
    """Шашылыш болушу мүмкүн окуялар: ≥3 канал, же ⚡/СРОЧНО + ≥2 канал, же TV urgency=1."""
    hours = minutes / 60
    out = [x for x in cis_collect(hours) if x["n"] >= 3 or (x["hot"] and x["n"] >= 2)]
    try:
        out += [x for x in tv_collect(hours) if x.get("urgency") == 1]
    except Exception as e:  # noqa: BLE001
        print("! TV срочно: %s" % e)
    out.sort(key=lambda x: (-x.get("n", 1), -x.get("views", 0)))
    return out


def make_urgent(c, log=print):
    """c — талапкер. → {'kg','ru' (тексттер ≤1024), 'title_kg','title_ru','image_prompt'} же None (шашылыш эмес)."""
    now = dt.datetime.now(BISHKEK)
    task = (URGENT_TASK.replace("{rules}", RULES).replace("{now}", now.strftime("%d.%m.%Y %H:%M"))
            .replace("{items}", mat_text([c])))
    ok = corpus_nums([c["text"]] + (c.get("all") or []))
    j = with_retry(task, URGENT_SCHEMA, "urgent", lambda j: {k: j[k] for k in URGENT_KEYS if k != "image_prompt"}, ok, log)
    if not j["urgent"]:
        log("· не срочно: %s" % j.get("reason", "")[:120])
        return None
    out = {k: j[k] for k in ("title_kg", "title_ru", "image_prompt", "image_kind")}
    for l in ("kg", "ru"):
        t = "%s<b>%s</b>\n\n%s\n\n<blockquote>%s%s</blockquote>" % (
            URG_PRE[l], safe_html(re.sub(r"</?b>", "", j["headline_" + l].strip())), safe_html(j["body_" + l].strip()),
            URG_MEAN[l], safe_html(j["meaning_" + l].strip()))
        t += foot(l, j["headline_ru"])
        if tg_len(t) > 1020:
            raise RuntimeError("срочный пост длиннее 1020 символов")
        out[l] = t
    return out


def urgent_images(u):
    """Маалымат графиги (image_kind = btc/fng/…) же ChatGPT сүрөтү + кызыл «СРОЧНО/ШАШЫЛЫШ» белгиси. → {kg, ru} же None."""
    if u.get("image_kind") in VIS.KINDS:
        try:
            return VIS.card(u["image_kind"])["png"]
        except Exception as e:  # noqa: BLE001
            print("! график %s: %s — ИИ-сүрөт тартабыз" % (u["image_kind"], str(e)[:100]))
    try:
        raw = AN.gen_image(u["image_prompt"])
    except Exception as e:  # noqa: BLE001
        print("! сүрөт: %s" % str(e)[:150])
        return None
    when = dt.datetime.now(BISHKEK).strftime("%d.%m.%Y")
    kw = {"badge_bg": (255, 77, 79), "badge_fg": (255, 255, 255)}
    return {"kg": AN.cover(raw, u["title_kg"], "kg", when, badge="ШАШЫЛЫШ", **kw),
            "ru": AN.cover(raw, u["title_ru"], "ru", when, badge="СРОЧНО", **kw)}


def foot(l, seed):
    """Посттун аягы tg_news'тагыдай: AITRADING.KG шилтемеси + «текшерилген биржалар 👇» (баскычтар — BingX/BinoDex)."""
    try:
        import tg_news as N
        return "\n\n" + N.promo_foot({"orig": seed}, l)
    except Exception as e:  # noqa: BLE001
        print("! foot: %s" % str(e)[:80])
        return ""


def digest_images(d):
    """Дайджесттин мукабасы: ChatGPT сүрөтү (ар жолу башка стиль) + «ДАЙДЖЕСТ» белгиси. → {kg, ru} же None."""
    if not d.get("image_prompt"):
        return None
    try:
        raw = AN.gen_image(d["image_prompt"])
    except Exception as e:  # noqa: BLE001
        print("! дайджест сүрөтү: %s" % str(e)[:150])
        return None
    when = dt.datetime.now(BISHKEK).strftime("%d.%m.%Y")
    kw = {"badge_bg": (255, 176, 32), "badge_fg": (20, 14, 0)}
    return {"kg": AN.cover(raw, d["title_kg"], "kg", when, badge="ДАЙДЖЕСТ", **kw),
            "ru": AN.cover(raw, d["title_ru"], "ru", when, badge="ДАЙДЖЕСТ", **kw)}


# ======================================================================
#  4. Боттогу «столчо» (tg_bot.App ичинде, tg_content.ContentDesk'тей)
# ======================================================================
def slots():
    out = []
    for part in (os.environ.get("TG_DIGEST_SLOTS") or DEFAULT_SLOTS).split(","):
        if "=" in part:
            t, k = part.strip().split("=", 1)
            try:
                hh, mm = [int(v) for v in t.split(":")]
                if 0 <= hh <= 23 and 0 <= mm <= 59 and k.strip() in ("morning", "evening", "data"):
                    out.append((hh, mm, k.strip()))
            except ValueError:
                pass
    return out


def kw_of(text):
    return SRC.keys(text[:400])


def similar(a, b):
    return len(a & b) / (min(len(a), len(b)) or 1)


def has_ai():
    """OpenAI ачкычы барбы. Жок болсо — ИИ тексттери (дайджест, шашылыш) өткөрүлөт, 📊 карточка гана чыгат."""
    return bool((os.environ.get("OPENAI_API_KEY") or "").strip())


class DigestDesk:
    def __init__(self, app, news):
        self.app, self.news, self.db = app, news, app.db
        self.state = "күтүүдө"
        self.urgent_on = os.environ.get("TG_URGENT", "1") != "0"

    def _kv(self, k, v=None):
        """rates() үчүн: kv(k) — окуу, kv(k, v) — жазуу."""
        if v is None:
            return self.db.kv(k)
        self.db.kv_set(k, v)
        return v

    def lang_ch(self):
        return os.environ.get("TG_CH_LANG", "ru")

    def broadcast(self, texts, imgs=None, admin_only=None):
        """texts {kg, ru}; imgs {kg, ru} PNG же None. Канал/тема + «📰 Жаңылыктар» күйүк колдонуучулар, үнсүз."""
        img = None
        if imgs:
            img = lambda l: imgs.get(self.lang_ch() if l == "both" else l)  # noqa: E731
        if admin_only:
            for l in ("ru", "kg"):
                self.news.send_pic(admin_only, texts[l], None, img=img, lang=l, silent=True)
            return {"preview": True}
        ch = self.news.to_channel(texts[self.lang_ch()], img=img)
        n = self.news.to_users(lambda l: texts.get(l) or texts["kg"], img=img, silent=True)
        return {"channel": bool(ch), "users": n}

    def send_digest(self, d, imgs=None, admin_only=None):
        """Дайджест: мукаба-сүрөт + кыска жазуу (lead), анан дароо толук тизме. Сүрөт жок болсо — бир текст.
        Колдонуучуга экөө тең катары менен жөнөтүлөт (бирин бүт базага, анан экинчисин эмес)."""
        import tg_news as N                      # ботто мурунтан жүктөлгөн; CLI үчүн бул жерде гана
        if not imgs or any(N.cap_len(d["cap_" + l]) > 1000 for l in ("kg", "ru")):
            return self.broadcast(d, None, admin_only=admin_only)
        img = lambda l: imgs.get(self.lang_ch() if l == "both" else l)  # noqa: E731
        if admin_only:
            for l in ("ru", "kg"):
                self.news.send_pic(admin_only, d["cap_" + l], None, img=img, lang=l, silent=True)
                self.app.send(admin_only, d["body_" + l], silent=True)
            return {"preview": True}
        l = self.lang_ch()
        ch = self.news.to_channel(d["cap_" + l], img=img, cap=d["cap_" + l])
        if ch:
            self.news.to_channel(d["body_" + l])
        n, fids = 0, {}
        kb = N.add_exch(None)
        for u in self.db.q("SELECT * FROM users WHERE status<>'blocked' AND COALESCE(news,1)=1"):
            ul = u.get("lang") if u.get("lang") in ("kg", "ru") else "kg"
            try:
                if self.news.send_pic(u["id"], d["cap_" + ul], None, img=img, lang=ul, fids=fids, silent=True):
                    if self.app.send(u["id"], d["body_" + ul], kb, silent=True):   # тизме жеткенде гана эсептейбиз (Codex)
                        n += 1
                    else:
                        print("! дайджест %s: тизме жеткен жок" % u["id"])
            except Exception as e:  # noqa: BLE001
                print("! дайджест %s: %s" % (u["id"], str(e)[:80]))
            time.sleep(0.08)
        return {"channel": bool(ch), "users": n}

    # ---------- 📊 маалымат карточкасы (күнүнө бир, айланма: btc → fng → longshort → stable) ----------
    def build_data(self, kind=None):
        """→ (тексттер, сүрөттөр, түрү) же None. Бирөө иштебесе (API жок) — кийинкиси."""
        i = int(self.db.kv("dg_data_i") or 0) % len(VIS.KINDS)
        for k in ([kind] if kind else VIS.KINDS[i:] + VIS.KINDS[:i]):
            try:
                c = VIS.card(k)
                txt = {l: c["text"][l] + foot(l, k + dt.datetime.now(BISHKEK).strftime("%d")) for l in ("kg", "ru")}
                return txt, c["png"], k
            except Exception as e:  # noqa: BLE001
                print("! карточка %s: %s" % (k, str(e)[:100]))
        return None

    def do_data(self, admin_only=None, kind=None):
        b = self.build_data(kind)
        return self.broadcast(b[0], b[1], admin_only=admin_only) if b else None

    # ---------- дайджест ----------
    def build_digest(self, kind):
        last = self.db.kv("dg_last_t") or 0
        hours = min(14, max(6, (time.time() - last) / 3600)) if last else 12
        return make_digest(kind, hours, kv=self._kv)

    def due(self, now):
        t = dt.datetime.fromtimestamp(now, BISHKEK)
        day = t.strftime("%Y-%m-%d")
        st = self.db.kv("dg_day") or {}
        done = st.get("done", []) if st.get("d") == day else []
        for hh, mm, kind in slots():
            at = t.replace(hour=hh, minute=mm, second=0, microsecond=0)
            key = "%02d:%02d=%s" % (hh, mm, kind)
            if key in done or t < at:
                continue
            return key, kind, (now - at.timestamp()) > WINDOW_S
        return None

    def set_done(self, now, key):
        day = dt.datetime.fromtimestamp(now, BISHKEK).strftime("%Y-%m-%d")
        st = self.db.kv("dg_day") or {}
        if st.get("d") != day:
            st = {"d": day, "done": []}
        st["done"].append(key)
        self.db.kv_set("dg_day", st)

    # ---------- шашылыш ----------
    def urgent_tick(self, admin_only=None):
        now = time.time()
        st = self.db.kv("dg_urg") or {}
        day = dt.datetime.fromtimestamp(now, BISHKEK).strftime("%Y-%m-%d")
        if st.get("d") != day:
            st = {"d": day, "n": 0, "t": st.get("t", 0), "seen": st.get("seen", [])[-400:], "posted": st.get("posted", [])[-30:]}
        if not admin_only and (st["n"] >= URGENT_MAX or now - st.get("t", 0) < URGENT_GAP):
            return None
        seen = set(st["seen"])
        for c in urgent_candidates():
            ids = c.get("ids") or [c["id"]]
            if not admin_only and any(i in seen for i in ids):
                continue
            k = kw_of(c["text"])
            if any(similar(k, set(p)) >= 0.35 for p in st["posted"]):    # бул окуя мурун жазылган
                st["seen"] += ids
                continue
            if admin_only:                         # превью эч нерсени белгилебейт (Codex 09.12)
                u = make_urgent(c)
            else:
                fails = st.setdefault("fail", {})
                try:
                    u = make_urgent(c)
                except Exception:                  # тармак/API — кийинки тикте кайра, бирок 2 жолудан ашпайт
                    f = fails[ids[0]] = fails.get(ids[0], 0) + 1
                    if f >= 2:
                        st["seen"] += ids
                    st["fail"] = dict(list(fails.items())[-50:])
                    self.db.kv_set("dg_urg", st)
                    raise
                st["seen"] += ids                  # ИИ чечим чыгарды — бул окуя кайра текшерилбейт
                self.db.kv_set("dg_urg", st)
            if not u:
                if admin_only:
                    continue
                return None
            imgs = urgent_images(u)
            if not admin_only:                    # ЖӨНӨТҮҮДӨН МУРУН белгилейбиз: жарым-жартылай ката болсо да кайталанбайт
                st.update(n=st["n"] + 1, t=int(now))
                st["posted"].append(sorted(k))
                self.db.kv_set("dg_urg", st)
            return self.broadcast(u, imgs, admin_only=admin_only)
        if not admin_only:
            self.db.kv_set("dg_urg", st)
        return None

    # ---------- цикл ----------
    def tick(self):
        if self.db.kv("content_paused") or self.db.kv("digest_paused"):
            return None
        now = time.time()
        d = self.due(now)
        if d:
            key, kind, late = d
            if late:
                self.set_done(now, key)
            elif kind != "data" and not has_ai():
                self.set_done(now, key)                      # ачкыч жок — дайджест бүгүн өткөрүлөт, ката эмес
                self.state = "— %s %s: OPENAI_API_KEY жок" % (time.strftime("%H:%M"), kind)
            else:
                # 1) Даярдоо (ИИ, графиктер) — ката болсо кийинки тикте кайра (≤3 жолу), эч ким эч нерсе алган жок
                payload = None
                try:
                    if kind == "data":
                        b = self.build_data()
                        payload = (b[0], b[1]) if b else None
                        data_kind = b[2] if b else None
                    else:
                        d = self.build_digest(kind)
                        payload = (d, digest_images(d)) if d else None     # сүрөт чыкпаса — текст гана
                except Exception as e:  # noqa: BLE001
                    print("! %s даярдалган жок: %s" % (kind, self.app.tg.redact(e)))
                if not payload:
                    tries = (self.db.kv("dg_try:" + key) or 0) + 1
                    self.db.kv_set("dg_try:" + key, None if tries >= 3 else tries)
                    if tries >= 3:
                        self.set_done(now, key)
                    self.state = "✗ %s %s: даяр эмес (%d/3)" % (time.strftime("%H:%M"), kind, tries)
                    return None
                # 2) Слотту ЖӨНӨТҮҮДӨН МУРУН «бүттү» деп белгилейбиз — рассылка жарым жолдо үзүлсө да кайталанбайт
                self.set_done(now, key)
                self.db.kv_set("dg_try:" + key, None)
                if kind == "data":
                    self.db.kv_set("dg_data_i", VIS.KINDS.index(data_kind) + 1)
                else:
                    self.db.kv_set("dg_last_t", int(time.time()))
                res = self.broadcast(*payload) if kind == "data" else self.send_digest(*payload)
                self.state = "✓ %s %s: жөнөтүлдү" % (time.strftime("%H:%M"), kind)
                return res
        if self.urgent_on and has_ai():
            r = self.urgent_tick()
            if r:
                self.state = "⚡ %s шашылыш жөнөтүлдү" % time.strftime("%H:%M")
            return r
        return None

    def loop(self):
        time.sleep(60)
        while True:
            try:
                self.tick()
            except Exception as e:  # noqa: BLE001
                self.state = "ката: %s" % str(e)[:80]
                print("! дайджест: %s" % self.app.tg.redact(e))
            time.sleep(300)

    def preview(self, aid):
        """/digest — админге гана: дайджест + биринчи шашылыш талапкер (эч нерсе «жөнөтүлдү» деп белгиленбейт)."""
        self.app.send(aid, "🔶 Дайджест, 📊 карточка жана ⚡ шашылыш — үлгү (каналга жана колдонуучуларга жөнөтүлгөн жок)…")
        for name, fn in (("дайджест", lambda: make_digest("evening", 12)),):
            try:
                d = fn()
                if d:
                    self.send_digest(d, digest_images(d), admin_only=aid)
                else:
                    self.app.send(aid, "— %s: материал аз" % name)
            except Exception as e:  # noqa: BLE001
                self.app.send(aid, "! %s: %s" % (name, html.escape(str(e)[:200])))
        try:
            pi = int(self.db.kv("dg_prev_i") or 0)               # превью ар жолу башка карточка (графиктин түрү)
            self.db.kv_set("dg_prev_i", pi + 1)
            if not self.do_data(admin_only=aid, kind=VIS.KINDS[pi % len(VIS.KINDS)]):
                self.app.send(aid, "— 📊 маалымат карточкасы: булактар жооп берген жок")
        except Exception as e:  # noqa: BLE001
            self.app.send(aid, "! карточка: %s" % html.escape(str(e)[:200]))
        try:
            if not self.urgent_tick(admin_only=aid):
                self.app.send(aid, "— ⚡ азыр шашылыш окуя жок")
        except Exception as e:  # noqa: BLE001
            self.app.send(aid, "! шашылыш: %s" % html.escape(str(e)[:200]))
        return True

    def status_line(self, ru=False):
        st = self.db.kv("dg_urg") or {}
        return ("🔶 Дайджест%s: %s · ⚡ сегодня %d/%d · %s" if ru else "🔶 Дайджест%s: %s · ⚡ бүгүн %d/%d · %s") % ("" if has_ai() else " (нет OPENAI_API_KEY, только 📊)" if ru else " (OPENAI_API_KEY жок — 📊 гана)"," ".join("%02d:%02d" % (h, m) for h, m, _ in slots()),
                                                      st.get("n", 0) if st.get("d") == dt.datetime.now(BISHKEK).strftime("%Y-%m-%d") else 0,
                                                      URGENT_MAX, self.state)


# ======================================================================
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--rates", action="store_true")
    ap.add_argument("--candidates", action="store_true")
    ap.add_argument("--digest", action="store_true")
    ap.add_argument("--urgent", action="store_true")
    ap.add_argument("--hours", type=float, default=12)
    ap.add_argument("--out")
    a = ap.parse_args()
    if a.rates:
        r = rates()
        print(rates_block(r, "ru") + "\n\n" + rates_block(r, "kg"))
    if a.candidates:
        for x in candidates(a.hours):
            print("[%s n=%d] %s" % (x["kind"], x.get("n", 1), x["text"][:170].replace("\n", " ")))
    if a.digest:
        d = make_digest("evening", a.hours)
        if d and a.out:
            os.makedirs(a.out, exist_ok=True)
            for l in ("kg", "ru"):
                with open(os.path.join(a.out, "digest_%s.html" % l), "w", encoding="utf-8") as f:
                    f.write(d[l])
        print(d["ru"] if d else "— нет дайджеста")
    if a.urgent:
        for c in urgent_candidates(90)[:3]:
            print("кандидат: [n=%d] %s" % (c.get("n", 1), c["text"][:150].replace("\n", " ")))
            u = make_urgent(c)
            if u:
                print(u["ru"])
                if a.out:
                    os.makedirs(a.out, exist_ok=True)
                    imgs = urgent_images(u) or {}
                    for l in ("kg", "ru"):
                        with open(os.path.join(a.out, "urgent_%s.html" % l), "w", encoding="utf-8") as f:
                            f.write(u[l])
                        if imgs.get(l):
                            with open(os.path.join(a.out, "urgent_%s.png" % l), "wb") as f:
                                f.write(imgs[l])
                break


if __name__ == "__main__":
    main()

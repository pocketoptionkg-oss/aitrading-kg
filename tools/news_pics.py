"""Жаңылык постторуна сүрөт / Картинка к новостям (автордун өтүнүчү 05.12.2026, Shark | AKULA каналынын стилинде).

Бот жаңылык, шашылыш билдирүү, твит, рынок окуясы жиберсе — текстке бир сүрөт кошулат:
  • жаңылык белгилүү адам жөнүндө болсо (Трамп, Пауэлл, Маск, Сэйлор, Дуров, Жапаров…) — анын чоң таза сүрөтү
    1080×1080 (Wikipedia → Wikimedia Commons, эркин лицензия гана; автору жана лицензиясы бурчта жазылат);
  • болбосо — ошол жаңылыкка тиешелүү активдин графиги жана статистикасы 1280×720 (баа, 24 саат, 7 күн, макс/мин):
    биткоин, эфир…, алтын, мунай, доллар индекси, EUR/USD, S&P 500, Tesla, Nvidia… Актив тексттен табылат,
    табылбаса — адамга же категорияга жараша (крипто → BTC, валюта → DXY, акциялар → S&P 500);
  • эртең менен «Кутман таң, крипто!» панели: капитализация, BTC графиги, коркуу/ач көздүк индекси, ликвидациялар.
Маалымат: Binance (крипто), Yahoo Finance (валюта, металлдар, мунай, индекстер, акциялар) — 1 сааттык шамдар, 7 күн.
Эч нерсе табылбаса же булак жооп бербесе — None (пост мурункудай текст менен кетет).

Текшерүү (эч кимге жөнөтпөйт, сүрөттөрдү папкага тартат):
    python tools/news_pics.py ~/Desktop/news_pics_demo
"""
import html
import io
import json
import os
import re
import sys
import tempfile
import time
import urllib.parse
import urllib.request
from datetime import datetime

try:
    from PIL import Image, ImageChops, ImageDraw
    import tg_cards as TC
    OK = TC.available()
except Exception:  # noqa: BLE001 — Pillow/шрифт жок болсо сүрөтсүз иштейт
    TC, OK = None, False

import news_feed as NF

UA = "AITRADING.KG-bot/1.0 (+https://aitrading.kg; news images)"
PHOTO_DAYS = 30                      # адамдын сүрөтү дискте ушунча күн сакталат
MARKET_TTL = 300                     # графиктин маалыматы 5 мүнөт кэште (KG/RU/канал үчүн бир жолу алынат)
CAPTION = 1024                       # Telegram: сүрөттүн жазуусу ≤1024 белги

# ---------------------------------------------------------------- адамдар
# news_feed.PEOPLE'ге кошумча (ал жакта — «пикир» бөлүмү үчүн гана)
EXTRA_PEOPLE = [
    ("putin", "Владимир Путин", "Владимир Путин", r"Путин\w*|Putin"),
    ("xi", "Си Цзиньпин", "Си Цзиньпин", r"Си Цзиньпин\w*|Xi Jinping"),
    ("japarov", "Садыр Жапаров", "Садыр Жапаров", r"Жапаров\w*|Japarov"),
    ("ueda", "Кадзуо Уэда", "Кадзуо Уэда", r"Уэд[аыеу]|Kazuo Ueda"),
    ("bailey", "Эндрю Бейли", "Эндрю Бейли", r"Эндрю Бейли|Andrew Bailey"),
    ("atkins", "Пол Аткинс", "Пол Аткинс", r"Аткинс\w*|Paul Atkins"),
    ("gensler", "Гэри Генслер", "Гэри Генслер", r"Генслер\w*|Gensler"),
    ("hassett", "Кевин Хассетт", "Кевин Хассетт", r"Хассет\w*|Hassett"),
    ("warsh", "Кевин Уорш", "Кевин Уорш", r"Уорш\w*|Warsh"),
    ("waller", "Кристофер Уоллер", "Кристофер Уоллер", r"Уоллер\w*|Waller"),
    ("sacks", "Дэвид Сакс", "Дэвид Сакс", r"Дэвид\w* Сакс\w*|David Sacks"),
    ("bezos", "Джефф Безос", "Джефф Безос", r"Безос\w*|Bezos"),
    ("cook", "Тим Кук", "Тим Кук", r"Тим\w* Кук\w*|Tim Cook"),
    ("durov", "Павел Дуров", "Павел Дуров", r"Дуров\w*|Durov"),
    ("armstrong", "Брайан Армстронг", "Брайан Армстронг", r"Брайан\w* Армстронг\w*|Brian Armstrong"),
    ("garlinghouse", "Брэд Гарлингхаус", "Брэд Гарлингхаус", r"Гарлингхаус\w*|Garlinghouse"),
]
PEOPLE = [(pid, ru, ky, re.compile(r"(?<![\w-])(?:%s)(?![\w-])" % rx)) for pid, ru, ky, rx in list(NF.PEOPLE) + EXTRA_PEOPLE]
NAMES = {pid: (ky, ru) for pid, ru, ky, _ in PEOPLE}

# id → (Wikipedia'дагы макаласы, ким экени KG, RU, демейки актив)
WIKI = {
    "buffett": ("Warren_Buffett", "Berkshire Hathaway", "Berkshire Hathaway", "sp500"),
    "musk": ("Elon_Musk", "Tesla, SpaceX", "Tesla, SpaceX", "tsla"),
    "trump": ("Donald_Trump", "АКШнын президенти", "Президент США", None),
    "powell": ("Jerome_Powell", "ФРС (АКШнын борбордук банкы)", "ФРС (центробанк США)", "dxy"),
    "saylor": ("Michael_Saylor", "Strategy (MicroStrategy)", "Strategy (MicroStrategy)", "btc"),
    "dalio": ("Ray_Dalio", "Bridgewater Associates", "Bridgewater Associates", None),
    "wood": ("Cathie_Wood", "ARK Invest", "ARK Invest", None),
    "dimon": ("Jamie_Dimon", "JPMorgan Chase", "JPMorgan Chase", "sp500"),
    "fink": ("Larry_Fink", "BlackRock", "BlackRock", None),
    "burry": ("Michael_Burry", "инвестор", "инвестор", "sp500"),
    "huang": ("Jensen_Huang", "Nvidia", "Nvidia", "nvda"),
    "bessent": ("Scott_Bessent", "АКШнын Финансы министрлиги", "Минфин США", "dxy"),
    "lagarde": ("Christine_Lagarde", "Европа борбордук банкы", "Европейский центробанк", "eurusd"),
    "cz": ("Changpeng_Zhao", "Binance'тин негиздөөчүсү", "основатель Binance", "bnb"),
    "buterin": ("Vitalik_Buterin", "Ethereum'дун негиздөөчүсү", "сооснователь Ethereum", "eth"),
    "hayes": ("Arthur_Hayes", "BitMEX'тин негиздөөчүсү", "сооснователь BitMEX", "btc"),
    "kiyosaki": ("Robert_Kiyosaki", "«Бай ата, кедей ата» китебинин автору", "автор «Богатый папа, бедный папа»", "btc"),
    "schiff": ("Peter_Schiff", "экономист", "экономист", "gold"),
    "ackman": ("Bill_Ackman", "Pershing Square", "Pershing Square", "sp500"),
    "novogratz": ("Michael_Novogratz", "Galaxy Digital", "Galaxy Digital", "btc"),
    "altman": ("Sam_Altman", "OpenAI", "OpenAI", "nasdaq"),
    "nabiullina": ("Elvira_Nabiullina", "Россия Банкы", "Банк России", "usdrub"),
    "zuckerberg": ("Mark_Zuckerberg", "Meta", "Meta", "meta"),
    "putin": ("Vladimir_Putin", "Россиянын президенти", "Президент России", None),
    "xi": ("Xi_Jinping", "Кытайдын төрагасы", "Председатель КНР", "usdcny"),
    "japarov": ("Sadyr_Japarov", "Кыргыз Республикасынын президенти", "Президент Кыргызстана", None),
    "ueda": ("Kazuo_Ueda", "Япония Банкы", "Банк Японии", "usdjpy"),
    "bailey": ("Andrew_Bailey_(banker)", "Англия Банкы", "Банк Англии", "gbpusd"),
    "atkins": ("Paul_S._Atkins", "SEC (АКШ)", "SEC (США)", None),
    "gensler": ("Gary_Gensler", "SEC'тин мурдагы төрагасы", "экс-глава SEC", None),
    "hassett": ("Kevin_Hassett", "", "", "dxy"),
    "warsh": ("Kevin_Warsh", "", "", "dxy"),
    "waller": ("Christopher_Waller", "ФРС", "ФРС", "dxy"),
    "sacks": ("David_O._Sacks", "Ак үй: крипто жана ИИ", "Белый дом: крипто и ИИ", "btc"),
    "bezos": ("Jeff_Bezos", "Amazon", "Amazon", "amzn"),
    "cook": ("Tim_Cook", "Apple", "Apple", "aapl"),
    "durov": ("Pavel_Durov", "Telegram'дын негиздөөчүсү", "основатель Telegram", "ton"),
    "armstrong": ("Brian_Armstrong_(businessman)", "Coinbase", "Coinbase", "coin"),
    "garlinghouse": ("Brad_Garlinghouse", "Ripple", "Ripple", "xrp"),
}
# X'теги аккаунт → адам (твит посттору үчүн)
HANDLES = {"elonmusk": "musk", "realdonaldtrump": "trump", "potus": "trump", "saylor": "saylor", "vitalikbuterin": "buterin",
           "cz_binance": "cz", "cathiedwood": "wood", "billackman": "ackman", "peterschiff": "schiff", "therealkiyosaki": "kiyosaki",
           "novogratz": "novogratz", "sama": "altman", "raydalio": "dalio", "michaeljburry": "burry", "cryptohayes": "hayes",
           "durov": "durov", "brian_armstrong": "armstrong", "bgarlinghouse": "garlinghouse", "davidsacks": "sacks",
           "jeffbezos": "bezos", "tim_cook": "cook", "lagarde": "lagarde"}

# ---------------------------------------------------------------- активдер
# (id, KG аты, RU аты, белги, булак, символ, формат, топ, регекс, крипто жаңылыкта гана)
_A = [
    ("btc", "Биткоин", "Биткоин", "BTC/USDT", "binance", "BTCUSDT", "usd", "crypto", r"биткоин\w*|биткойн\w*|bitcoin|BTC", False),
    ("eth", "Эфириум", "Эфириум", "ETH/USDT", "binance", "ETHUSDT", "usd", "crypto", r"Ethereum|ETH|Ether|эфириум\w*|эфир(?:а|у|ом|е)?", True),
    ("sol", "Solana", "Solana", "SOL/USDT", "binance", "SOLUSDT", "usd", "crypto", r"Solana|SOL|солан\w*", False),
    ("xrp", "XRP", "XRP", "XRP/USDT", "binance", "XRPUSDT", "usd", "crypto", r"XRP|Ripple|рипл\w*", False),
    ("bnb", "BNB", "BNB", "BNB/USDT", "binance", "BNBUSDT", "usd", "crypto", r"BNB", False),
    ("doge", "Dogecoin", "Dogecoin", "DOGE/USDT", "binance", "DOGEUSDT", "usd", "crypto", r"Dogecoin|DOGE|догикоин\w*|догекоин\w*", False),
    ("ton", "Toncoin", "Toncoin", "TON/USDT", "binance", "TONUSDT", "usd", "crypto", r"Toncoin|TON|тонкоин\w*", False),
    ("ada", "Cardano", "Cardano", "ADA/USDT", "binance", "ADAUSDT", "usd", "crypto", r"Cardano|ADA|кардано", False),
    ("link", "Chainlink", "Chainlink", "LINK/USDT", "binance", "LINKUSDT", "usd", "crypto", r"Chainlink|LINK", False),
    ("avax", "Avalanche", "Avalanche", "AVAX/USDT", "binance", "AVAXUSDT", "usd", "crypto", r"Avalanche|AVAX", False),
    ("trx", "TRON", "TRON", "TRX/USDT", "binance", "TRXUSDT", "usd", "crypto", r"TRON|TRX|Tron", False),
    ("gold", "Алтын", "Золото", "GC · COMEX", "yahoo", "GC=F", "usd", "fx", r"золот\w*|gold|XAU\w*", False),
    ("silver", "Күмүш", "Серебро", "SI · COMEX", "yahoo", "SI=F", "usd", "fx", r"серебр\w*|silver|XAG\w*", False),
    ("oil", "Brent мунайы", "Нефть Brent", "BZ · ICE", "yahoo", "BZ=F", "usd", "fx", r"нефт\w*|Brent|WTI|oil|ОПЕК\w*|OPEC\w*", False),
    ("dxy", "Доллар индекси", "Индекс доллара", "DXY", "yahoo", "DX-Y.NYB", "fx", "fx",
     r"курс\w* доллар\w*|индекс\w* доллар\w*|DXY|ФРС|FOMC|Fed|Федрезерв\w*|доллар\w* США (?:укреп|ослаб|подешев|подорож|вырос|упал)\w*", False),
    ("eurusd", "Евро / доллар", "Евро / доллар", "EUR/USD", "yahoo", "EURUSD=X", "fx", "fx", r"евро|EUR/USD|EURUSD|ЕЦБ|ECB", False),
    ("usdjpy", "Доллар / иена", "Доллар / иена", "USD/JPY", "yahoo", "JPY=X", "fx", "fx", r"иен[аыеу]\w*|USD/JPY|USDJPY|yen|Банк\w* Японии|BoJ", False),
    ("gbpusd", "Фунт / доллар", "Фунт / доллар", "GBP/USD", "yahoo", "GBPUSD=X", "fx", "fx", r"фунт\w*|GBP/USD|GBPUSD|Банк\w* Англии|BoE", False),
    ("usdcny", "Доллар / юань", "Доллар / юань", "USD/CNY", "yahoo", "CNY=X", "fx", "fx", r"юан\w*|yuan|USD/CNY", False),
    ("usdrub", "Доллар / рубль", "Доллар / рубль", "USD/RUB", "yahoo", "RUB=X", "fx", "fx", r"рубл[ьяеюи]\w*|USD/RUB|Банк\w* России|ЦБ РФ", False),
    ("sp500", "S&P 500", "S&P 500", "SPX", "yahoo", "^GSPC", "idx", "stock", r"S&P ?500|S&P|Уолл-?стрит\w*|Wall Street|Dow|Доу", False),
    ("nasdaq", "Nasdaq", "Nasdaq", "Nasdaq Composite", "yahoo", "^IXIC", "idx", "stock", r"Nasdaq|Насдак\w*", False),
    ("tsla", "Tesla", "Tesla", "TSLA", "yahoo", "TSLA", "usd", "stock", r"Tesla|Тесл\w*", False),
    ("nvda", "Nvidia", "Nvidia", "NVDA", "yahoo", "NVDA", "usd", "stock", r"Nvidia|NVIDIA|Нвидиа", False),
    ("aapl", "Apple", "Apple", "AAPL", "yahoo", "AAPL", "usd", "stock", r"Apple", False),
    ("msft", "Microsoft", "Microsoft", "MSFT", "yahoo", "MSFT", "usd", "stock", r"Microsoft|Майкрософт\w*", False),
    ("amzn", "Amazon", "Amazon", "AMZN", "yahoo", "AMZN", "usd", "stock", r"Amazon|Амазон\w*", False),
    ("meta", "Meta", "Meta", "META", "yahoo", "META", "usd", "stock", r"Meta", False),
    ("googl", "Alphabet (Google)", "Alphabet (Google)", "GOOGL", "yahoo", "GOOGL", "usd", "stock", r"Google|Alphabet|Гугл\w*", False),
    ("mstr", "Strategy", "Strategy", "MSTR", "yahoo", "MSTR", "usd", "stock", r"MicroStrategy|Strategy|MSTR", False),
    ("coin", "Coinbase", "Coinbase", "COIN", "yahoo", "COIN", "usd", "stock", r"Coinbase|Коинбейс\w*", False),
]
def _rx(alts):
    """Сөздөр — баш/кичине тамгага карабай (Золото = золото); латын баш тамгасы бар тикерлер (SOL, TON, Fed) — так ошондой гана."""
    parts = ["(?-i:%s)" % s if re.search(r"[A-Z]", s) and not re.search(r"[а-яё]", s, re.I) else s for s in alts.split("|")]
    return re.compile(r"(?<![\w$-])(?:%s)(?![\w-])" % "|".join(parts), re.I)


ASSETS = {a[0]: {"id": a[0], "kg": a[1], "ru": a[2], "label": a[3], "src": a[4], "sym": a[5], "fmt": a[6], "grp": a[7],
                 "re": _rx(a[8]), "crypto_only": a[9]} for a in _A}
CAT_DEFAULT = {"crypto": "btc", "fx": "dxy", "stock": "sp500"}

# ---------------------------------------------------------------- жазуулар
LAB = {
    "price": ("Баа", "Цена"), "d1": ("24 саат", "24 часа"), "d7": ("7 күн", "7 дней"),
    "hi": ("7 күндүн макс.", "Макс. за 7 дней"), "lo": ("7 күндүн мин.", "Мин. за 7 дней"),
    "chart": ("1 сааттык шамдар · 7 күн", "свечи 1 час · 7 дней"), "data": ("Маалымат", "Данные"),
    "bish": ("Бишкек", "Бишкек"),
}
TAGS = {
    "opinion": ("ПИКИР", "МНЕНИЕ", "blue"), "hot": ("ШАШЫЛЫШ", "СРОЧНО", "red"), "top": ("МААНИЛҮҮ", "ВАЖНО", "yellow"),
    "urgent": ("ШАШЫЛЫШ", "СРОЧНО", "red"), "tweet": ("X / TWITTER", "X / TWITTER", "blue"), "market": ("РЫНОК", "РЫНОК", "yellow"),
    "liq": ("ЛИКВИДАЦИЯ", "ЛИКВИДАЦИЯ", "red"), "whale": ("КИТ", "КИТ", "blue"),
}


def lab(pair, lang):
    kg, ru = pair
    if lang == "kg":
        return kg
    if lang == "ru":
        return ru
    return kg if kg == ru else kg + " · " + ru


def cap_len(text):
    """Telegram санаган узундук: HTML тегдерисиз."""
    return len(html.unescape(re.sub(r"<[^>]+>", "", text or "")))


# ---------------------------------------------------------------- табуу
def find_person(texts):
    """Тексттерден (биринчиси — аталыш) эң биринчи аталган адамдын id'си."""
    for t in texts:
        if not t:
            continue
        best = None
        for pid, _, _, rx in PEOPLE:
            m = rx.search(t)
            if m and pid in WIKI and (best is None or m.start() < best[0]):
                best = (m.start(), pid)
        if best:
            return best[1]
    return None


def find_asset(texts, cat=None):
    """Тексттен актив: аталыштагысы мааниге ээ, категорияга дал келгени артык."""
    best = None
    for k, t in enumerate(texts):
        if not t:
            continue
        for a in ASSETS.values():
            if a["crypto_only"] and cat not in (None, "crypto"):
                continue
            m = a["re"].search(t)
            if m:
                score = k * 1000 + m.start() + (0 if (not cat or a["grp"] == cat) else 500)
                if best is None or score < best[0]:
                    best = (score, a["id"])
    return best[1] if best else None


def asset_of_symbol(sym):
    """«BTCUSDT», «BTC-USDT», «BTC» → актив (тизмеде жок монета болсо — Binance'тен убактылуу)."""
    base = re.sub(r"[-_/]?(USDT|USDC|USD|PERP)$", "", (sym or "").upper()) or "BTC"
    if base in ("USDT", "USDC", "DAI", "FDUSD"):
        base = "BTC"                                       # стейблкоиндин графиги түз сызык — биткоин көрсөтөбүз
    for a in ASSETS.values():
        if a["src"] == "binance" and a["sym"] == base + "USDT":
            return a["id"]
    ASSETS.setdefault(base.lower(), {"id": base.lower(), "kg": base, "ru": base, "label": base + "/USDT", "src": "binance",
                                     "sym": base + "USDT", "fmt": "usd", "grp": "crypto", "re": re.compile(r"(?!x)x"), "crypto_only": True})
    return base.lower()


# ---------------------------------------------------------------- маалымат
def get(url, timeout=15):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "*/*"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def get_json(url, timeout=15):
    return json.loads(get(url, timeout).decode("utf-8"))


def _binance(sym):
    err = None
    for host in ("https://api.binance.com", "https://data-api.binance.vision"):
        try:
            k = get_json("%s/api/v3/klines?symbol=%s&interval=1h&limit=168" % (host, sym), 10)
            return [(int(r[0]) // 1000, float(r[1]), float(r[2]), float(r[3]), float(r[4])) for r in k], "Binance"
        except Exception as e:  # noqa: BLE001
            err = e
    base = sym[:-4]
    j = get_json("https://open-api.bingx.com/openApi/spot/v2/market/kline?symbol=%s-USDT&interval=1h&limit=168" % base, 10)
    rows = sorted(j.get("data") or [], key=lambda r: int(r[0]))
    if not rows:
        raise RuntimeError("Binance/BingX: %s" % err)
    return [(int(r[0]) // 1000, float(r[1]), float(r[2]), float(r[3]), float(r[4])) for r in rows], "BingX"


def _yahoo(sym):
    j = get_json("https://query1.finance.yahoo.com/v8/finance/chart/%s?interval=1h&range=7d" % urllib.parse.quote(sym), 10)
    res = ((j.get("chart") or {}).get("result") or [None])[0]
    if not res or not res.get("timestamp"):
        raise RuntimeError("Yahoo: маалымат жок")
    q = res["indicators"]["quote"][0]
    out = [(int(t), o, h, l, c) for t, o, h, l, c in zip(res["timestamp"], q["open"], q["high"], q["low"], q["close"]) if None not in (o, h, l, c)]
    return out, "Yahoo Finance"


_MK = {}


def candles(aid):
    """[(t, o, h, l, c)], булак — 1 сааттык, 7 күн. Ката болсо (None, None)."""
    hit = _MK.get(aid)
    if hit and time.time() - hit[0] < MARKET_TTL:
        return hit[1]
    a = ASSETS[aid]
    try:
        cs, src = _binance(a["sym"]) if a["src"] == "binance" else _yahoo(a["sym"])
        res = (cs, src) if len(cs) >= 10 else (None, None)
    except Exception as e:  # noqa: BLE001
        print("! график %s: %s" % (a["label"], e))
        res = (None, None)
    _MK[aid] = (time.time(), res)
    return res


def stats(cs):
    last = cs[-1]
    ref = next((c for c in reversed(cs) if c[0] <= last[0] - 86400), cs[0])
    return {"last": last[4], "t": last[0], "d1": last[4] / ref[4] - 1, "d7": last[4] / cs[0][1] - 1,
            "hi": max(c[2] for c in cs), "lo": min(c[3] for c in cs)}


def fmt(v, kind):
    if v is None:
        return "—"
    if kind == "usd":
        return TC.money(v, False)
    if kind == "idx":
        return "{:,.2f}".format(v).replace(",", " ")
    return ("%.4f" if v < 10 else "%.2f") % v


def pct(v):
    return ("+" if v > 0 else "−" if v < 0 else "") + "%.2f%%" % abs(v * 100)


# ---------------------------------------------------------------- адамдын сүрөтү
def pic_dir():
    p = os.environ.get("TG_PIC_DIR")
    if not p:
        db = os.environ.get("TG_DB")
        p = os.path.join(os.path.dirname(os.path.abspath(db)), "pics") if db else os.path.join(tempfile.gettempdir(), "aitrading_pics")
    os.makedirs(p, exist_ok=True)
    return p


def _plain(s, n=60):
    s = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s or ""))).strip()
    return s if len(s) <= n else s[:n - 1].rstrip() + "…"


def person_photo(pid):
    """(PIL сүрөт, «Фото: автор · лицензия · Wikimedia Commons») же (None, None).
    Wikipedia'дагы башкы сүрөт, Commons'то эркин лицензиясы бар болсо гана (fair use — жок)."""
    if pid not in WIKI:
        return None, None
    d = pic_dir()
    jp, mp = os.path.join(d, pid + ".jpg"), os.path.join(d, pid + ".json")
    meta = {}
    try:
        with open(mp, encoding="utf-8") as f:
            meta = json.load(f)
    except (OSError, ValueError):
        pass
    age = time.time() - meta.get("t", 0)
    if meta.get("credit") and os.path.exists(jp) and age < PHOTO_DAYS * 86400:
        return Image.open(jp).convert("RGB"), meta["credit"]
    if meta.get("none") and age < 86400:                       # сүрөт жок экени — бир күн кайра суралбайт
        return None, None
    try:
        s = get_json("https://en.wikipedia.org/api/rest_v1/page/summary/" + urllib.parse.quote(WIKI[pid][0]))
        src = (s.get("originalimage") or {}).get("source") or (s.get("thumbnail") or {}).get("source")
        if not src:
            raise ValueError("макалада сүрөт жок")
        parts = src.split("?")[0].split("/")                         # «?utm_source=…» куйругу файлдын атына кирбейт
        fname = urllib.parse.unquote(parts[-2] if "thumb" in parts else parts[-1])
        q = urllib.parse.urlencode({"action": "query", "format": "json", "prop": "imageinfo", "iiprop": "url|extmetadata",
                                    "iiurlwidth": "960", "titles": "File:" + fname})
        pages = get_json("https://commons.wikimedia.org/w/api.php?" + q)["query"]["pages"]
        info = next(iter(pages.values()))["imageinfo"][0]           # Commons'то жок болсо — KeyError
        ext = info.get("extmetadata") or {}
        lic = _plain((ext.get("LicenseShortName") or {}).get("value"), 30)
        if not lic or re.search(r"fair use|non-free", lic, re.I):
            raise ValueError("лицензия: %s" % (lic or "белгисиз"))
        artist = _plain((ext.get("Artist") or {}).get("value"), 48)
        img = Image.open(io.BytesIO(get(info.get("thumburl") or info["url"], 30))).convert("RGB")
        img.save(jp, "JPEG", quality=92)
        credit = "Фото: %s%s · Wikimedia Commons" % ((artist + " · ") if artist else "", lic)
        meta = {"t": time.time(), "credit": credit, "file": fname}
        res = (img, credit)
    except Exception as e:  # noqa: BLE001
        print("! сүрөт %s: %s" % (pid, e))
        meta, res = {"t": time.time(), "none": True}, (None, None)
    try:
        with open(mp, "w", encoding="utf-8") as f:
            json.dump(meta, f, ensure_ascii=False)
    except OSError:
        pass
    return res


# ---------------------------------------------------------------- тартуу
def _cover(img, w, h, top=0.16):
    """Кутучаны толтуруп кесет; бет көбүнчө жогору жакта — жогорураак калтырабыз."""
    iw, ih = img.size
    r = max(w / iw, h / ih)
    nw, nh = max(w, int(iw * r + 0.5)), max(h, int(ih * r + 0.5))
    img = img.resize((nw, nh), Image.LANCZOS)
    x, y = (nw - w) // 2, int((nh - h) * top)
    return img.crop((x, y, x + w, y + h))


def _paste_round(base, img, box, radius):
    x0, y0, x1, y1 = TC.S(*box)
    im = _cover(img, x1 - x0, y1 - y0)
    mask = Image.new("L", im.size, 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, im.size[0] - 1, im.size[1] - 1], radius=radius * TC.K, fill=255)
    base.paste(im, (x0, y0), mask)


def _pill(d, x, y, text, col):
    f = TC.font(17, True)
    w = TC.tw(d, text, f) + 32
    d.rounded_rectangle(TC.S(x, y, x + w, y + 34), radius=17 * TC.K, fill=TC.mix(TC.C["bg"], col, 0.22), outline=col, width=2 * TC.K)
    d.text(TC.S(x + w / 2, y + 17), text, font=f, fill=col, anchor="mm")
    return w


def _wrap(d, s, f, maxw):
    lines, cur = [], ""
    for w in (s or "").split():
        t = (cur + " " + w).strip()
        if cur and TC.tw(d, t, f) > maxw:
            lines.append(cur)
            cur = w
        else:
            cur = t
    return lines + ([cur] if cur else [])


def _area(img, d, box, cs, kind, col, caption):
    """Сызык график + градиент толтуруу, оң жакта баалар, ылдыйда күндөр."""
    C, S, K = TC.C, TC.S, TC.K
    x0, y0, x1, y1 = box
    d.rounded_rectangle(S(x0, y0, x1, y1), radius=18 * K, fill=TC.mix(C["bg"], C["panel"], 0.85), outline=C["line"], width=2 * K)
    d.text(S(x0 + 18, y0 + 14), caption, font=TC.font(16), fill=C["muted"])
    px0, px1, py0, py1 = x0 + 18, x1 - 118, y0 + 50, y1 - 34
    cl = [c[4] for c in cs]
    lo, hi = min(cl), max(cl)
    pad = (hi - lo) * 0.1 or hi * 0.002
    lo, hi = lo - pad, hi + pad
    n = len(cl)

    def X(i):
        return px0 + (px1 - px0) * i / (n - 1)

    def Y(v):
        return py1 - (v - lo) / (hi - lo) * (py1 - py0)
    for i in range(4):
        v = lo + (hi - lo) * (i + 0.5) / 4
        d.line(S(px0, Y(v), px1, Y(v)), fill=C["grid"], width=1 * K)
        d.text(S(px1 + 12, Y(v)), fmt(v, kind), font=TC.font(14), fill=C["dim"], anchor="lm")
    lastx = -999
    prev = None
    for i, c in enumerate(cs):                                           # күндөрдүн чеги (Бишкек)
        day = datetime.fromtimestamp(c[0], TC.BISHKEK).strftime("%d.%m")
        if prev is not None and day != prev and X(i) - lastx > 60:
            d.line(S(X(i), py0, X(i), py1), fill=TC.mix(C["bg"], C["grid"], 0.7), width=1 * K)
            d.text(S(X(i), y1 - 17), day, font=TC.font(13), fill=C["dim"], anchor="mm")
            lastx = X(i)
        prev = day
    pts = [(X(i) * K, Y(v) * K) for i, v in enumerate(cl)]
    mask = Image.new("L", img.size, 0)
    ImageDraw.Draw(mask).polygon(pts + [(px1 * K, py1 * K), (px0 * K, py1 * K)], fill=255)
    grad = Image.new("L", (1, img.size[1]), 0)
    top, bot = int(min(p[1] for p in pts)), int(py1 * K)
    for y in range(top, bot + 1):
        grad.putpixel((0, y), int(120 * (1 - (y - top) / max(1, bot - top)) ** 1.4))
    alpha = ImageChops.multiply(mask, grad.resize(img.size))
    img.paste(Image.new("RGB", img.size, col), (0, 0), alpha)
    d.line(pts, fill=col, width=3 * K, joint="curve")
    lx, ly = pts[-1][0] / K, pts[-1][1] / K
    d.ellipse(S(lx - 7, ly - 7, lx + 7, ly + 7), fill=col, outline=C["bg"], width=2 * K)
    d.rounded_rectangle(S(px1 + 6, ly - 15, x1 - 8, ly + 15), radius=8 * K, fill=col)
    d.text(S((px1 + x1) / 2 - 1, ly), fmt(cl[-1], kind), font=TC.fit(d, fmt(cl[-1], kind), 15, x1 - px1 - 20, True, 11), fill=C["bg"], anchor="mm")


def _tiles(d, box, items):
    C, S, K = TC.C, TC.S, TC.K
    x0, y0, x1, y1 = box
    gap = 14
    w = (x1 - x0 - gap * (len(items) - 1)) / len(items)
    for i, (label, value, col) in enumerate(items):
        a = x0 + i * (w + gap)
        d.rounded_rectangle(S(a, y0, a + w, y1), radius=14 * K, fill=TC.mix(C["bg"], C["panel"], 0.9), outline=C["line"], width=2 * K)
        d.text(S(a + 16, y0 + 14), label, font=TC.fit(d, label, 15, w - 28, False, 11), fill=C["muted"])
        d.text(S(a + 16, y1 - 14), value, font=TC.fit(d, value, 28, w - 28, True, 14), fill=col, anchor="ls")


def _sign_col(v):
    return TC.C["mint"] if v > 0 else TC.C["red"] if v < 0 else TC.C["text"]


def _png(img, w, h):
    out = img.resize((w, h), Image.LANCZOS)
    b = io.BytesIO()
    out.save(b, "PNG", optimize=True)
    return b.getvalue()


def _foot(d, text):
    C, S = TC.C, TC.S
    d.line(S(48, TC.H - 64, TC.W - 48, TC.H - 64), fill=C["line"], width=2 * TC.K)
    d.text(S(48, TC.H - 40), text, font=TC.fit(d, text, 15, TC.W - 260, False, 10), fill=C["dim"], anchor="lm")
    d.text(S(TC.W - 48, TC.H - 40), "aitrading.kg", font=TC.font(22, True), fill=C["yellow"], anchor="rm")


def usd_short(v):
    if v is None:
        return "—"
    for div, s in ((1e12, "T"), (1e9, "B"), (1e6, "M"), (1e3, "K")):
        if abs(v) >= div:
            return "$%.2f%s" % (v / div, s)
    return "$%.0f" % v


# ---------------------------------------------------------------- 1) адам жөнүндө: чоң таза сүрөт (Shark | AKULA стилинде)
def person_card(pid, lang="kg", tag="top"):
    """1080×1080: адамдын сүрөтү гана — бурчта кичинекей AITRADING.KG, ылдыйда майда автору/лицензиясы. Сүрөт жок болсо — None."""
    if not OK or pid not in WIKI:
        return None
    photo, credit = person_photo(pid)
    if photo is None:
        return None
    C, S, K = TC.C, TC.S, TC.K
    side = 1080
    img = _cover(photo, side * K, side * K, top=0.10).convert("RGBA")
    ov = Image.new("RGBA", img.size, (0, 0, 0, 0))
    grad = Image.new("L", (1, side * K), 0)                              # ылдыйкы 10% бир аз караңгы — майда жазуу окулсун
    y0 = int(side * K * 0.90)
    for y in range(y0, side * K):
        grad.putpixel((0, y), int(150 * (y - y0) / (side * K - y0)))
    ov.paste(Image.new("RGBA", img.size, (0, 0, 0, 255)), (0, 0), grad.resize(img.size))
    od = ImageDraw.Draw(ov)
    od.rounded_rectangle(S(28, 28, 72, 72), radius=11 * K, fill=C["yellow"] + (230,))              # кичинекей логотип
    od.text(S(50, 50), "AI", font=TC.font(19, True), fill=C["bg"] + (255,), anchor="mm")
    od.text(S(82, 50), "TRADING.KG", font=TC.font(20, True), fill=(255, 255, 255, 215), anchor="lm")
    od.text(S(side - 22, side - 16), credit, font=TC.fit(od, credit, 13, side - 60, False, 9), fill=(225, 228, 235, 190), anchor="rs")
    img = Image.alpha_composite(img, ov).convert("RGB")
    return _png(img, side, side)


# ---------------------------------------------------------------- 2) рынок: TradingView сыяктуу шам график
TV = {"bg": (19, 23, 34), "grid": (36, 41, 54), "text": (209, 212, 220), "dim": (120, 123, 134),
      "up": (38, 166, 154), "dn": (239, 83, 80)}


def _bars(cs, sec=4 * 3600):
    """1 сааттык шамдарды 4 сааттыкка бириктирет (7 күн ≈ 42 шам — TradingView'догудай даана көрүнөт)."""
    out = []
    for t, o, h, l, c in cs:
        k = t // sec
        if out and out[-1][0] == k:
            _, oo, hh, ll, _ = out[-1]
            out[-1] = (k, oo, max(hh, h), min(ll, l), c)
        else:
            out.append((k, o, h, l, c))
    return [(k * sec, o, h, l, c) for k, o, h, l, c in out]


def chart_card(lang="kg", asset="btc", tag="top", title=None, tiles=None, ms=None):
    """1280×720, TradingView стилинде: актив, баа, өзгөрүү, бир сап статистика, 4 сааттык шамдар 7 күн. Маалымат жок — None.
    tiles — [(белги, маани, түс)]: статистика сабын алмаштырат (мис. рынок пульсунун медианасы)."""
    if not OK or asset not in ASSETS:
        return None
    S, K = TC.S, TC.K
    cs, src = candles(asset)
    if not cs:
        return None
    st = stats(cs)
    a = ASSETS[asset]
    kind = a["fmt"]
    img = Image.new("RGB", (TC.W * K, TC.H * K), TV["bg"])
    d = ImageDraw.Draw(img)
    up_c, dn_c = TV["up"], TV["dn"]
    # башы: аты · белги · мөөнөт | логотип
    ttl = lab(title or (a["kg"], a["ru"]), lang)
    d.text(S(40, 34), "%s · %s · 4%s" % (ttl, a["label"], lab(("с", "ч"), lang) if lang != "both" else "H"), font=TC.font(22, True), fill=TV["text"], anchor="lt")
    d.rounded_rectangle(S(TC.W - 238, 28, TC.W - 202, 64), radius=9 * K, fill=TC.C["yellow"])
    d.text(S(TC.W - 220, 46), "AI", font=TC.font(16, True), fill=TC.C["bg"], anchor="mm")
    d.text(S(TC.W - 194, 46), "TRADING.KG", font=TC.font(19, True), fill=TV["text"], anchor="lm")
    price = fmt(st["last"], kind)
    fp = TC.font(46, True)
    d.text(S(40, 74), price, font=fp, fill=TV["text"], anchor="lt")
    ch = "%s %s" % (pct(st["d1"]), lab(("24 саат", "24 ч"), lang) if lang != "both" else "24h")
    d.text(S(40 + TC.tw(d, price, fp) + 18, 104), ch, font=TC.font(26, True), fill=up_c if st["d1"] >= 0 else dn_c, anchor="ls")
    if tiles:
        parts = [(l_, v_, c_) for l_, v_, c_ in tiles]
    else:
        parts = [(lab(LAB["d7"], lang), pct(st["d7"]), up_c if st["d7"] >= 0 else dn_c),
                 (lab(("макс.", "макс."), lang), fmt(st["hi"], kind), TV["text"]), (lab(("мин.", "мин."), lang), fmt(st["lo"], kind), TV["text"])]
    x = 40
    for i, (l_, v_, c_) in enumerate(parts):
        f1, f2 = TC.font(17), TC.font(17, True)
        d.text(S(x, 160), l_ + " ", font=f1, fill=TV["dim"], anchor="ls")
        x += TC.tw(d, l_ + " ", f1)
        d.text(S(x, 160), v_, font=f2, fill=c_ if c_ not in (TC.C["mint"], TC.C["red"]) else (up_c if c_ == TC.C["mint"] else dn_c), anchor="ls")
        x += TC.tw(d, v_, f2) + 26
    # шамдар
    bars = _bars(cs)
    px0, px1, py0, py1 = 40, TC.W - 130, 190, TC.H - 70
    lo, hi = min(b[3] for b in bars), max(b[2] for b in bars)
    pad = (hi - lo) * 0.06 or hi * 0.002
    lo, hi = lo - pad, hi + pad

    def Y(v):
        return py1 - (v - lo) / (hi - lo) * (py1 - py0)
    for i in range(6):
        v = lo + (hi - lo) * (i + 0.5) / 6
        d.line(S(px0, Y(v), px1, Y(v)), fill=TV["grid"], width=1 * K)
        d.text(S(px1 + 14, Y(v)), fmt(v, kind), font=TC.font(14), fill=TV["dim"], anchor="lm")
    n = len(bars)
    step = (px1 - px0) / n
    bw = max(2.0, step * 0.68)
    prev = None
    lastx = -999
    for i, (t, o, h, l, c) in enumerate(bars):
        xc = px0 + step * (i + 0.5)
        day = datetime.fromtimestamp(t, TC.BISHKEK).strftime("%d.%m")
        if prev is not None and day != prev and xc - lastx > 70:
            d.line(S(xc, py0, xc, py1), fill=TV["grid"], width=1 * K)
            d.text(S(xc, py1 + 22), day, font=TC.font(14), fill=TV["dim"], anchor="mm")
            lastx = xc
        prev = day
        col = up_c if c >= o else dn_c
        d.line(S(xc, Y(h), xc, Y(l)), fill=col, width=max(1, int(1.4 * K)))
        top, bot = Y(max(o, c)), Y(min(o, c))
        d.rectangle(S(xc - bw / 2, top, xc + bw / 2, max(bot, top + 1)), fill=col)
    lc = bars[-1][4]
    col = up_c if bars[-1][4] >= bars[-1][1] else dn_c
    yl = Y(lc)
    xx = px0
    while xx < px1:                                                      # акыркы бааның пунктири
        d.line(S(xx, yl, min(xx + 6, px1), yl), fill=col, width=1 * K)
        xx += 11
    d.rectangle(S(px1 + 4, yl - 14, TC.W - 8, yl + 14), fill=col)
    d.text(S(px1 + 12, yl), fmt(lc, kind), font=TC.fit(d, fmt(lc, kind), 15, TC.W - px1 - 24, True, 10), fill=(255, 255, 255), anchor="lm")
    ft = "%s: %s · %s (%s)" % (lab(LAB["data"], lang), src, datetime.fromtimestamp(st["t"], TC.BISHKEK).strftime("%d.%m %H:%M"), lab(LAB["bish"], lang))
    d.text(S(40, TC.H - 18), ft, font=TC.font(13), fill=TV["dim"], anchor="ls")
    d.text(S(TC.W - 40, TC.H - 18), "aitrading.kg", font=TC.font(16, True), fill=TC.C["yellow"], anchor="rs")
    return TC.png(img)


# ---------------------------------------------------------------- 3) эртең мененки панель («Кутман таң, крипто»)
FNG_NAME = {"extreme fear": ("Катуу коркуу", "Крайний страх"), "fear": ("Коркуу", "Страх"), "neutral": ("Нейтралдуу", "Нейтрально"),
            "greed": ("Ач көздүк", "Жадность"), "extreme greed": ("Катуу ач көздүк", "Крайняя жадность")}


def _gauge(d, cx, cy, r, v):
    C, S, K = TC.C, TC.S, TC.K
    segs = [(0, 25, C["red"]), (25, 45, (255, 159, 67)), (45, 55, C["yellow"]), (55, 75, (163, 230, 120)), (75, 100, C["mint"])]
    for a, b, col in segs:
        d.arc(S(cx - r, cy - r, cx + r, cy + r), start=180 + a * 1.8 + 1, end=180 + b * 1.8 - 1, fill=col, width=16 * K)
    import math
    ang = math.radians(180 + max(0, min(100, v)) * 1.8)
    mx, my = cx + r * math.cos(ang), cy + r * math.sin(ang)
    d.ellipse(S(mx - 14, my - 14, mx + 14, my + 14), fill=C["text"], outline=C["bg"], width=4 * K)


def morning_card(d, lang="kg"):
    """tg_market.day_data() → 1280×720 панель: капитализация, BTC графиги, коркуу/ач көздүк индекси, ликвидациялар, BTC/ETH."""
    if not OK:
        return None
    C, S = TC.C, TC.S
    cap, fng, liq, coins = d.get("cap"), d.get("fng"), d.get("liq"), d.get("coins") or {}
    if not (cap or fng or coins):
        return None
    chg = (cap or {}).get("chg") or (coins.get("BTC") or {}).get("chg") or 0
    img = TC.background(C["mint"] if chg > 0 else C["red"])
    dr = ImageDraw.Draw(img)
    TC.brand(dr, "ru" if lang == "ru" else "kg", d.get("t"))
    ttl = lab(("Кутман таң, крипто!", "Доброе утро, крипто!"), lang)
    dr.text(S(48, 116), ttl, font=TC.fit(dr, ttl, 40, 1180, True, 24), fill=C["text"], anchor="lt")
    panel = TC.mix(C["bg"], C["panel"], 0.88)
    # капитализация
    dr.rounded_rectangle(S(48, 176, 760, 290), radius=18 * TC.K, fill=panel, outline=C["line"], width=2 * TC.K)
    lt = lab(("Крипто рыногунун капиталы", "Капитализация крипторынка"), lang)
    dr.text(S(68, 192), lt, font=TC.fit(dr, lt, 17, 440, False, 11), fill=C["muted"])
    if cap:
        v = usd_short(cap["usd"])
        dr.text(S(68, 272), v, font=TC.font(46, True), fill=C["text"], anchor="ls")
        dr.text(S(68 + TC.tw(dr, v, TC.font(46, True)) + 16, 266), pct(cap["chg"] / 100), font=TC.font(24, True), fill=_sign_col(cap["chg"]), anchor="ls")
        dom = "%s %.1f%%" % (lab(("BTC үлүшү", "Доля BTC"), lang), cap["btc_dom"])
        dr.text(S(740, 266), dom, font=TC.fit(dr, dom, 20, 220, True, 12), fill=C["yellow"], anchor="rs")
    cs, src = candles("btc")
    if cs:
        _area(img, dr, (48, 306, 760, 540), cs, "usd", C["mint"] if stats(cs)["d1"] >= 0 else C["red"],
              "BTC/USDT · " + lab(LAB["chart"], lang))
    # коркуу / ач көздүк
    dr.rounded_rectangle(S(784, 176, 1232, 400), radius=18 * TC.K, fill=panel, outline=C["line"], width=2 * TC.K)
    lt = lab(("Коркуу жана ач көздүк индекси", "Индекс страха и жадности"), lang)
    dr.text(S(1008, 196), lt, font=TC.fit(dr, lt, 16, 420, False, 10), fill=C["muted"], anchor="mt")
    if fng:
        _gauge(dr, 1008, 340, 104, fng["v"])
        dr.text(S(1008, 336), str(fng["v"]), font=TC.font(46, True), fill=C["text"], anchor="ms")
        nm = lab(FNG_NAME.get(fng["cls"], (fng["cls"], fng["cls"])), lang)
        dr.text(S(1008, 372), nm, font=TC.fit(dr, nm, 20, 400, True, 12), fill=C["red"] if fng["v"] < 45 else C["mint"] if fng["v"] > 55 else C["yellow"], anchor="mt")
    # ликвидациялар
    dr.rounded_rectangle(S(784, 416, 1232, 540), radius=18 * TC.K, fill=panel, outline=C["line"], width=2 * TC.K)
    h = int(round(liq["cov_h"])) if liq else 24
    lt = lab(("Ликвидациялар · %d саат" % h, "Ликвидации · %d ч" % h), lang)
    dr.text(S(804, 432), lt, font=TC.fit(dr, lt, 16, 400, False, 10), fill=C["muted"])
    if liq and liq.get("total"):
        dr.text(S(1212, 430), usd_short(liq["total"]), font=TC.font(26, True), fill=C["text"], anchor="rt")
        frac = liq["long"] / liq["total"]
        bx0, bx1 = 804, 1212
        mid = bx0 + (bx1 - bx0) * frac
        dr.rounded_rectangle(S(bx0, 478, bx1, 494), radius=8 * TC.K, fill=C["red"])
        if frac > 0.02:
            dr.rounded_rectangle(S(bx0, 478, max(bx0 + 16, mid), 494), radius=8 * TC.K, fill=C["mint"])
        dr.text(S(bx0, 506), "%s %s" % (lab(("Лонг", "Лонг"), lang), usd_short(liq["long"])), font=TC.font(16, True), fill=C["mint"], anchor="lt")
        dr.text(S(bx1, 506), "%s %s" % (lab(("Шорт", "Шорт"), lang), usd_short(liq["short"])), font=TC.font(16, True), fill=C["red"], anchor="rt")
    elif d.get("up") is not None:                                    # ликвидация маалыматы жок (бот жаңы башталды) — монеталар
        dr.rectangle(S(800, 428, 1216, 456), fill=panel)
        lt = lab(("10 ири монета · 24 саат", "10 крупных монет · 24 ч"), lang)
        dr.text(S(804, 432), lt, font=TC.fit(dr, lt, 16, 400, False, 10), fill=C["muted"])
        dr.text(S(804, 500), "▲ %d" % d["up"], font=TC.font(30, True), fill=C["mint"], anchor="lm")
        dr.text(S(1212, 500), "▼ %d" % d["dn"], font=TC.font(30, True), fill=C["red"], anchor="rm")
    # плиткалар
    items = []
    for sym in ("BTC", "ETH"):
        c = coins.get(sym)
        if c and c.get("last"):
            items.append(("%s · %s" % (sym, pct(c["chg"] / 100)), TC.money(c["last"], False), _sign_col(c.get("chg") or 0)))
    if d.get("best"):
        items.append((lab(("24 саат лидери", "Лидер 24 ч"), lang), "%s %s" % (d["best"][0], pct(d["best"][1] / 100)), _sign_col(d["best"][1])))
    if d.get("worst"):
        items.append((lab(("24 саат аутсайдери", "Аутсайдер 24 ч"), lang), "%s %s" % (d["worst"][0], pct(d["worst"][1] / 100)), _sign_col(d["worst"][1])))
    if items:
        _tiles(dr, (48, 556, 1232, 640), items)
    _foot(dr, "%s: %s · CoinGecko · alternative.me" % (lab(LAB["data"], lang), " · ".join(d.get("src") or ["Binance"])))
    return TC.png(img)


# ---------------------------------------------------------------- постторго
def detect(x):
    """news_feed'дин жаңылыгы → (адам, актив)."""
    desc = NF.clean(x.get("desc") or "")[:300]
    texts = [x.get("orig"), x.get("ru"), desc]
    pid = x.get("who") if x.get("who") in WIKI else find_person(texts)
    aid = find_asset(texts, x.get("cat")) or (WIKI[pid][3] if pid else None) or CAT_DEFAULT.get(x.get("cat"), "btc")
    return pid, aid


def cashtag(aid):
    """Telegram'дагы басылуучу тег: $BTC, $TSLA (валюта/металлдарга жок)."""
    a = ASSETS.get(aid) or {}
    if a.get("grp") == "crypto":
        return "$" + a["label"].split("/")[0]
    if a.get("grp") == "stock" and a.get("fmt") == "usd":
        return "$" + a["label"]
    return ""


def best_card(lang, pid, aid, tag):
    """Адам аталса — анын сүрөтү (Shark | AKULA сыяктуу), болбосо — активдин графиги."""
    if pid:
        png = person_card(pid, lang, tag)
        if png:
            return png
    return chart_card(lang, aid, tag) if aid else None


def news_card(x, lang):
    pid, aid = detect(x)
    tag = "opinion" if x.get("who_ru") else ("hot" if x.get("imp") == "hot" else "top")
    return best_card(lang, pid, aid, tag)


def text_card(ky, ru, lang, tag="urgent", handle=None):
    """Админдин шашылыш жаңылыгы же твит: адам/актив тексттен (твитте — аккаунттан)."""
    texts = [ru, ky]
    pid = HANDLES.get((handle or "").lower()) or find_person(texts)
    aid = find_asset(texts) or (WIKI[pid][3] if pid else None) or "btc"
    return best_card(lang, pid, aid, tag)


def pulse_card(p, lang):
    """Рынок эрежеси (market_pulse): биткоиндин графиги + 10 монетанын медианасы."""
    cs = candles("btc")[0]
    st = stats(cs) if cs else {"d7": 0}
    return chart_card(lang, "btc", "market", title=("Крипто рыногу", "Крипторынок"), tiles=[
        (lab(("Медиана · 24 саат", "Медиана · 24 часа"), lang), pct(p["m24"] / 100), _sign_col(p["m24"])),
        (lab(("Медиана · 1 саат", "Медиана · 1 час"), lang), pct(p["m1h"] / 100), _sign_col(p["m1h"])),
        (lab(("Өстү / түштү (24 с)", "Рост / падение (24 ч)"), lang), "%d / %d" % (p.get("up24", 0), p.get("dn24", 0)), TC.C["text"]),
        (lab(("BTC · 7 күн", "BTC · 7 дней"), lang), pct(st["d7"]), _sign_col(st["d7"]))])


def asset_card(sym, lang, tag="market"):
    """Ликвидация, кит ж.б.: ошол монетанын графиги."""
    return chart_card(lang, asset_of_symbol(sym), tag)


def multipart(fields, files):
    """Telegram'га файл жүктөө (multipart/form-data)."""
    b = "----aitradingnews%d" % int(time.time() * 1000)
    out = io.BytesIO()
    for k, v in fields.items():
        out.write(('--%s\r\nContent-Disposition: form-data; name="%s"\r\n\r\n' % (b, k)).encode("utf-8"))
        out.write(str(v).encode("utf-8") + b"\r\n")
    for k, (fn, data, ct) in files.items():
        out.write(('--%s\r\nContent-Disposition: form-data; name="%s"; filename="%s"\r\nContent-Type: %s\r\n\r\n' % (b, k, fn, ct)).encode("utf-8"))
        out.write(bytes(data) + b"\r\n")
    out.write(("--%s--\r\n" % b).encode("utf-8"))
    return out.getvalue(), "multipart/form-data; boundary=" + b


# ---------------------------------------------------------------- текшерүү
def _save(out, name, png):
    if png:
        with open(os.path.join(out, name + ".png"), "wb") as f:
            f.write(png)
    print("%-28s %s" % (name, "✓" if png else "— (сүрөт жок)"))


def _demo(out):
    os.makedirs(out, exist_ok=True)
    now = int(time.time() * 1000)
    samples = [
        ("01_pauell", {"orig": "Пауэлл заявил, что ФРС не спешит снижать ставку", "who": "powell", "who_ru": "Джером Пауэлл", "cat": "fx", "t": now}),
        ("02_tramp", {"orig": "Трамп пообещал сделать США мировой столицей биткоина", "cat": "crypto", "imp": "top", "t": now}),
        ("03_sejlor", {"orig": "Сэйлор намекнул на новую покупку биткоинов компанией Strategy", "who": "saylor", "who_ru": "Майкл Сэйлор", "cat": "crypto", "t": now}),
        ("04_mask", {"orig": "Илон Маск рассказал о планах Tesla на 2027 год", "who": "musk", "who_ru": "Илон Маск", "cat": "stock", "t": now}),
        ("05_durov", {"orig": "Дуров объявил о новых функциях для Toncoin в Telegram", "cat": "crypto", "t": now}),
        ("06_zoloto", {"orig": "Золото обновило исторический максимум на фоне ослабления доллара", "cat": "fx", "imp": "top", "t": now}),
        ("07_neft", {"orig": "Нефть Brent подешевела после решения ОПЕК+", "cat": "fx", "imp": "top", "t": now}),
        ("08_eth_vzlom", {"orig": "Хакеры похитили $40 млн в Ethereum с DeFi-протокола", "cat": "crypto", "imp": "hot", "t": now}),
        ("09_nvidia", {"orig": "Акции Nvidia выросли после отчета о выручке", "cat": "stock", "imp": "top", "t": now}),
        ("10_japarov", {"orig": "Жапаров подписал закон о виртуальных активах", "cat": "crypto", "imp": "top", "t": now}),
    ]
    for name, x in samples:
        for lang in (("both", "kg", "ru") if name.startswith(("01", "06")) else ("both",)):
            _save(out, "%s_%s" % (name, lang), news_card(x, lang))
    _save(out, "11_rynok_pulse_both", pulse_card({"m24": -5.4, "m1h": -1.2, "up24": 1, "dn24": 9}, "both"))
    _save(out, "12_likvidaciya_sol_both", asset_card("SOLUSDT", "both", "liq"))
    _save(out, "13_tvit_mask_both", text_card("Маск X'те жазды: Dogecoin — элдин валютасы", "Маск написал в X: Dogecoin — народная валюта", "both", "tweet", handle="elonmusk"))
    try:
        import tg_market as TM
        d = TM.day_data()
    except Exception as e:  # noqa: BLE001
        print("! day_data: %s" % e)
        d = {}
    for lang in ("both", "kg", "ru"):
        _save(out, "14_kutman_tan_%s" % lang, morning_card(d, lang))


if __name__ == "__main__":
    _demo(os.path.expanduser(sys.argv[1] if len(sys.argv) > 1 else "news_pics_demo"))

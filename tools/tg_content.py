"""Боттогу күнүмдүк контент / Ежедневный контент бота (автор 06.12: «приходит только ликвидация и рынок вверх/вниз —
нет новостей, интересных публикаций, теории, стратегий, идей с TradingView, новостей ИИ, лучшей монеты и акции»).

tools/tg_bot.py ичинде иштейт (App.content). Күнүнө 6 пост, баары ҮНСҮЗ (disable_notification), убакыт — Бишкек:
  10:00 📊 Рынки утром — АКШ акциялары (акыркы сессия): S&P 500, Nasdaq, алтын, лидер/аутсайдер 14 ири акциядан;
        крипта 24 с (BingX): BTC, ETH, лидер/аутсайдер оборот боюнча 40 ири монетадан. Жаңы сессия жок болсо (дем алыш) — крипта гана.
  11:30 🪙 Крипто-жаңылык (ForkLog, Bits.media — news_feed)
  13:30 🤖 ИИ жаңылыгы (3DNews, iXBT, Хабр: OpenAI, Nvidia, Google, Anthropic, Маск, DeepSeek…)
  15:30 💡 TradingView'дан күндүн идеясы (график шилтеменин сүрөтүндө)
  17:30 📈 Акциялар жаңылыгы (Investing.com, РБК/Коммерсант)
  19:30 📚 Сабак / стратегия (14 сабак айланма менен)
Кайда: жаңылыктар менен бирдей — tg_news.NewsDesk.dest (форумдагы /news темасы → TELEGRAM_CHANNEL) жана ботто
«📰 Жаңылыктар» күйүк колдонуучулар (ар бири өз тилинде).
Сандар — ачык маалыматтан гана (Yahoo Finance, BingX); «лидер» — баанын өзгөрүшү боюнча, сатып ал деген кеңеш эмес
([[trader-kg-honest-numbers]]). Админ: /kontent — бардык 6 посттун алдын ала көрүнүшү өзүнө гана.

Чөйрө: TG_CONTENT=0 — өчүрүү; TG_CONTENT_SLOTS="10:00=markets,11:30=crypto,..." — убакыттарды өзгөртүү.
"""
import datetime as dt
import html
import json
import os
import re
import time
import urllib.parse
import urllib.request

import news_feed as NF

BISHKEK = dt.timezone(dt.timedelta(hours=6))
UA = "Mozilla/5.0 (compatible; AITRADING.KG bot)"
LINE = "━━━━━━━━━━━━━━"
WINDOW_MS = 3 * 3600 * 1000            # слот өткөндөн 3 саат ичинде гана (бот кеч иштеп калса эскилери топтолуп кетпесин)
DEFAULT_SLOTS = "10:00=markets,11:30=crypto,13:30=ai,15:30=idea,17:30=stocks,19:30=lesson"


def E(s):
    return html.escape(str(s or ""), quote=False)


def slots():
    out = []
    for part in (os.environ.get("TG_CONTENT_SLOTS") or DEFAULT_SLOTS).split(","):
        if "=" in part:
            t, k = part.strip().split("=", 1)
            try:
                hh, mm = [int(v) for v in t.split(":")]
                out.append((hh, mm, k.strip()))
            except ValueError:
                pass
    return out


def get_json(url, timeout=15):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def pct(v):
    return ("+" if v >= 0 else "−") + ("%.1f%%" % abs(v * 100))


def price(v):
    if v >= 1000:
        return "$" + format(round(v), ",").replace(",", " ")
    if v >= 1:
        return "$%.2f" % v
    return "$%.4g" % v


# ======================================================================
#  1. Рынки: акциялар (Yahoo) + крипта (BingX)
# ======================================================================
STOCKS = [("NVDA", "NVIDIA"), ("AAPL", "Apple"), ("MSFT", "Microsoft"), ("GOOGL", "Alphabet (Google)"), ("AMZN", "Amazon"),
          ("META", "Meta"), ("TSLA", "Tesla"), ("AVGO", "Broadcom"), ("AMD", "AMD"), ("NFLX", "Netflix"), ("PLTR", "Palantir"),
          ("ORCL", "Oracle"), ("COIN", "Coinbase"), ("MSTR", "Strategy (MicroStrategy)")]
INDEX = [("^GSPC", "S&P 500"), ("^IXIC", "Nasdaq"), ("GC=F", {"ru": "Золото", "kg": "Алтын"})]
STABLE = {"USDC", "FDUSD", "TUSD", "DAI", "USDE", "USDD", "PYUSD", "USDP", "BUSD", "EUR", "USD1"}


def yahoo_day(sym):
    """Акыркы жабылган сессия: (өзгөрүү, жабылуу, сессиянын unix убактысы)."""
    j = get_json("https://query1.finance.yahoo.com/v8/finance/chart/%s?interval=1d&range=7d" % urllib.parse.quote(sym), 12)
    r = j["chart"]["result"][0]
    rows = [(t, c) for t, c in zip(r["timestamp"], r["indicators"]["quote"][0]["close"]) if c is not None]
    if len(rows) < 2:
        raise RuntimeError("Yahoo %s: маалымат аз" % sym)
    (_, c0), (t1, c1) = rows[-2], rows[-1]
    return c1 / c0 - 1, c1, t1


def stocks_data(now_s=None):
    """{'date': 'дд.мм', 'ts': ..., 'rows': [(sym, name, ch, close)], 'idx': [(name, ch)]} же None."""
    now_s = now_s or time.time()
    rows, idx, ts = [], [], 0
    for sym, name in STOCKS:
        try:
            ch, c, t = yahoo_day(sym)
            rows.append((sym, name, ch, c))
            ts = max(ts, t)
        except Exception as e:  # noqa: BLE001
            print("! акция %s: %s" % (sym, str(e)[:80]))
    for sym, name in INDEX:
        try:
            ch, c, t = yahoo_day(sym)
            idx.append((name, ch))
        except Exception as e:  # noqa: BLE001
            print("! индекс %s: %s" % (sym, str(e)[:80]))
    if len(rows) < 5:
        return None
    # Сессия ушул убакта ачык болсо (АКШ 20:30–03:00 Бишкек) — акыркы шам толук эмес; эртең мененки пост үчүн маселе эмес.
    d = dt.datetime.fromtimestamp(ts, dt.timezone(dt.timedelta(hours=-5)))
    return {"date": d.strftime("%d.%m"), "ts": int(d.strftime("%Y%m%d")), "rows": rows, "idx": idx}


def crypto_data():
    j = get_json("https://open-api.bingx.com/openApi/spot/v1/ticker/24hr?timestamp=%d" % int(time.time() * 1000), 15)
    xs = []
    for t in j.get("data") or []:
        s = t.get("symbol") or ""
        if not s.endswith("-USDT"):
            continue
        b = s[:-5]
        if b in STABLE:
            continue
        try:
            ch = float(str(t.get("priceChangePercent", "0")).rstrip("%")) / 100
            xs.append({"b": b, "ch": ch, "px": float(t["lastPrice"]), "vol": float(t.get("quoteVolume") or 0)})
        except (TypeError, ValueError, KeyError):
            continue
    xs.sort(key=lambda x: -x["vol"])
    top = xs[:40]
    if len(top) < 10:
        return None
    by = {x["b"]: x for x in top}
    srt = sorted(top, key=lambda x: -x["ch"])
    return {"btc": by.get("BTC"), "eth": by.get("ETH"), "best": srt[0], "worst": srt[-1], "n": len(top)}


TX = {
    "ru": {
        "mk_head": "📊 <b>Рынки утром · {d}</b>",
        "st_head": "🇺🇸 <b>Акции США — сессия {d}</b>",
        "st_best": "🏆 Лучшая акция: <b>{n}</b> ${s} {p}",
        "st_worst": "🔻 Слабее всех: <b>{n}</b> ${s} {p}",
        "st_best_neg": "🛡 Меньше всех упала: <b>{n}</b> ${s} {p} (в эту сессию снизились все 14)",
        "risky": "⚠️ Движение больше 30% за сутки — очень высокий риск, такие монеты часто так же резко падают.",
        "st_up": "Рост: {x}",
        "st_down": "Падение: {x}",
        "cr_head": "🪙 <b>Криптовалюта за 24 ч</b> (BingX)",
        "cr_best": "🏆 Лучшая монета: <b>#{b}</b> {p} ({px})",
        "cr_worst": "🔻 Слабее всех: <b>#{b}</b> {p}",
        "cr_note": "среди {n} крупнейших монет по объёму",
        "mk_foot": "ℹ️ «Лучшая» — по изменению цены за период. Это не совет покупать: вчерашний рост не значит рост сегодня.",
        "mk_closed": "🇺🇸 Биржи США в выходные закрыты — итоги акций будут после следующей сессии.",
        "idea_head": "💡 <b>Идея дня с TradingView</b>",
        "idea_by": "{s} · автор: {a}",
        "idea_foot": "⚠️ Это мнение автора идеи, а не сигнал и не рекомендация. Проверяйте уровни сами и ставьте стоп.",
        "btn_tv": "📈 Открыть график на TradingView",
        "lesson_head": "📚 <b>Урок дня · {n}/{m}</b>",
        "btn_learn": "📖 Все уроки на сайте",
    },
    "kg": {
        "mk_head": "📊 <b>Эртең мененки рыноктор · {d}</b>",
        "st_head": "🇺🇸 <b>АКШ акциялары — {d} сессиясы</b>",
        "st_best": "🏆 Эң мыкты акция: <b>{n}</b> ${s} {p}",
        "st_worst": "🔻 Эң начар: <b>{n}</b> ${s} {p}",
        "st_best_neg": "🛡 Эң аз түшкөнү: <b>{n}</b> ${s} {p} (бул сессияда 14түн баары түштү)",
        "risky": "⚠️ Бир суткада 30%дан ашык кыймыл — тобокел абдан жогору, мындай монеталар көп учурда ошондой эле катуу түшөт.",
        "st_up": "Өскөндөр: {x}",
        "st_down": "Түшкөндөр: {x}",
        "cr_head": "🪙 <b>Криптовалюта 24 саатта</b> (BingX)",
        "cr_best": "🏆 Эң мыкты монета: <b>#{b}</b> {p} ({px})",
        "cr_worst": "🔻 Эң начар: <b>#{b}</b> {p}",
        "cr_note": "оборот боюнча эң ири {n} монетанын ичинен",
        "mk_foot": "ℹ️ «Эң мыкты» — мезгил ичиндеги баанын өзгөрүшү боюнча. Бул сатып ал деген кеңеш эмес: кечээ өскөнү бүгүн да өсөт дегени эмес.",
        "mk_closed": "🇺🇸 АКШ биржалары дем алышта жабык — акциялардын жыйынтыгы кийинки сессиядан кийин.",
        "idea_head": "💡 <b>TradingView'дан күндүн идеясы</b>",
        "idea_by": "{s} · автор: {a}",
        "idea_foot": "⚠️ Бул идеянын авторунун пикири — сигнал же кеңеш эмес. Деңгээлдерди өзүңүз текшериңиз жана стоп коюңуз.",
        "btn_tv": "📈 TradingView'да графикти ачуу",
        "lesson_head": "📚 <b>Күндүн сабагы · {n}/{m}</b>",
        "btn_learn": "📖 Бардык сабактар сайтта",
    },
}


def L(lang):
    return TX["ru" if lang == "ru" else "kg"]


def markets_msg(st, cr, lang):
    t = L(lang)
    lines = [t["mk_head"].format(d=dt.datetime.now(BISHKEK).strftime("%d.%m")), LINE]
    if st:
        lines.append(t["st_head"].format(d=st["date"]))
        if st["idx"]:
            lines.append(" · ".join("%s: %s" % (E(n if isinstance(n, str) else n["ru" if lang == "ru" else "kg"]), pct(c)) for n, c in st["idx"]))
        rows = sorted(st["rows"], key=lambda r: -r[2])
        b, w = rows[0], rows[-1]
        lines.append(t["st_best" if b[2] >= 0 else "st_best_neg"].format(n=E(b[1]), s=b[0], p=pct(b[2])))
        lines.append(t["st_worst"].format(n=E(w[1]), s=w[0], p=pct(w[2])))
        up = [r for r in rows[1:4] if r[2] > 0]
        dn = [r for r in rows[-4:-1][::-1] if r[2] < 0]
        if up:
            lines.append(t["st_up"].format(x=" · ".join("$%s %s" % (r[0], pct(r[2])) for r in up)))
        if dn:
            lines.append(t["st_down"].format(x=" · ".join("$%s %s" % (r[0], pct(r[2])) for r in dn)))
    else:
        lines.append(t["mk_closed"])
    if cr:
        lines += [LINE, t["cr_head"]]
        majors = [x for x in (cr["btc"], cr["eth"]) if x]
        if majors:
            lines.append(" · ".join("#%s %s (%s)" % (x["b"], price(x["px"]), pct(x["ch"])) for x in majors))
        lines.append(t["cr_best"].format(b=E(cr["best"]["b"]), p=pct(cr["best"]["ch"]), px=price(cr["best"]["px"])))
        lines.append(t["cr_worst"].format(b=E(cr["worst"]["b"]), p=pct(cr["worst"]["ch"])))
        lines.append("<i>%s</i>" % E(t["cr_note"].format(n=cr["n"])))
        if max(abs(cr["best"]["ch"]), abs(cr["worst"]["ch"])) > 0.30:
            lines.append(E(t["risky"]))
    lines += [LINE, E(t["mk_foot"]), "#рынки #акции #крипта"]
    return "\n".join(lines)


# ======================================================================
#  2. Жаңылыктар: крипта / ИИ / акциялар
# ======================================================================
AI_FEEDS = [
    {"id": "3dnews", "name": "3DNews", "url": "https://3dnews.ru/news/rss/"},
    {"id": "ixbt", "name": "iXBT", "url": "https://www.ixbt.com/export/news.rss"},
    {"id": "habr_ai", "name": "Хабр", "url": "https://habr.com/ru/rss/hub/artificial_intelligence/news/?fl=ru"},
]
STOCK_FEEDS = [
    {"id": "investing", "name": "Investing.com", "url": "https://ru.investing.com/rss/news_25.rss"},
]
AI_RX = re.compile(r"\bИИ\b|искусственн\w* интеллект|нейросет|\bAI\b|ChatGPT|OpenAI|Anthropic|Claude|Gemini|DeepSeek|Grok|xAI|"
                   r"Copilot|LLM|Альтман|Altman|Хуанг|Nvidia|NVIDIA|Llama|Mistral|Qwen|Perplexity|Sora|AGI|ИИ-", re.I)
AI_BIG = re.compile(r"OpenAI|Anthropic|Nvidia|NVIDIA|Google|Microsoft|Meta\b|Apple|Маск|Musk|xAI|DeepSeek|Альтман|Хуанг|"
                    r"Amazon|Tesla|млрд|миллиард|\$", re.I)
STOCK_RX = re.compile(r"акци|S&P|Nasdaq|Dow\b|Уолл-?стрит|фондов|бирж|IPO|отчётност|отчетност|выручк|капитализац|"
                      r"Apple|Nvidia|Tesla|Microsoft|Amazon|Meta\b|Alphabet|Google|Netflix|Palantir|ФРС|ставк", re.I)
AD_RX = re.compile(r"InvestingPro|ProPicks|Наш ИИ|подписк|скидк|промокод|реклам", re.I)


def own_feed(feeds, rx, errors, cat):
    out = []
    for f in feeds:
        try:
            for it in NF.parse_feed(f):
                title = it["title"]
                if AD_RX.search(title) or (rx is not None and not rx.search(title + " " + NF.clean(it["desc"])[:200])):
                    continue
                out.append(NF.enrich({"id": NF.iid(it["url"]), "src": f["name"], "url": it["url"], "t": it["t"] or 0, "orig": title,
                                      "desc": NF.short(NF.clean(it["desc"]), 400), "lang": "ru", "kind": "main", "cat": cat}))
        except Exception as e:  # noqa: BLE001
            errors.append("%s: %s" % (f["name"], str(e)[:60]))
    return out


def pick_news(items, posted, now, max_age_h, score=None):
    """Жаңы (≤max_age_h, же убактысы жок), мурда жөнөтүлбөгөн; эң «салмактуусу», анан эң жаңысы."""
    ok = [x for x in items if x["id"] not in posted and x["url"] not in posted
          and (not x.get("t") or now - x["t"] < max_age_h * 3600000)]
    if not ok:
        return None
    return sorted(ok, key=lambda x: (-(score(x) if score else 0), -(x.get("n") or 1), -(x.get("t") or now)))[0]


# ======================================================================
#  3. TradingView идеясы
# ======================================================================
IDEA_PREF = re.compile(r"BTC|ETH|SOL|XRP|XAU|GOLD|EURUSD|GBPUSD|USDJPY|NAS|SPX|US100|US500|NVDA|TSLA|AAPL|BNB|DOGE", re.I)


def idea_msg(x, lang):
    t = L(lang)
    lines = [t["idea_head"], "", "<b>%s</b>" % E(x["orig"])]
    if x.get("sym") or x.get("author"):
        lines.append("📈 " + E(t["idea_by"].format(s=x.get("sym") or "—", a=x.get("author") or "TradingView")))
    if x.get("desc"):
        lines += ["", E(NF.short(NF.clean(x["desc"]), 320))]
    lines += ["", E(t["idea_foot"]), "#идея #TradingView"]
    return "\n".join(lines)


# ======================================================================
#  4. Сабактар / стратегиялар (айланма). Тексттер — жалпы билим, киреше убадасы жок.
# ======================================================================
LESSONS = [
    {"ru": ("Тренд и уровни", "Тренд — это направление: восходящий рисует всё более высокие максимумы и минимумы, нисходящий — всё более низкие. "
            "Уровень поддержки — цена, где покупатели уже не раз останавливали падение; сопротивление — где продавцы останавливали рост.\n\n"
            "✅ Правило: торгуйте по тренду старшего таймфрейма и входите от уровня, а не посередине движения."),
     "kg": ("Тренд жана деңгээлдер", "Тренд — бул багыт: өсүүчү тренд барган сайын жогорку максимум жана минимумдарды тартат, түшүүчү — төмөнкүлөрүн. "
            "Колдоо деңгээли — сатып алуучулар түшүүнү бир нече жолу токтоткон баа; каршылык — сатуучулар өсүүнү токтоткон баа.\n\n"
            "✅ Эреже: улук таймфреймдин тренди боюнча соода кылыңыз жана кыймылдын ортосунан эмес, деңгээлден кириңиз.")},
    {"ru": ("Риск 1–2% на сделку", "Профессионалы рискуют в одной сделке не больше 1–2% депозита. При депозите $500 это $5–10.\n\n"
            "Почему: даже хорошая стратегия даёт серии из 5–8 минусов подряд. С риском 2% после 8 минусов депозит уменьшится примерно на 15%, "
            "а с риском 20% — почти обнулится.\n\n✅ Сначала решите, сколько готовы потерять, и только потом — сколько хотите заработать."),
     "kg": ("Бир соодага 1–2% тобокелдик", "Кесипкөйлөр бир соодада депозиттин 1–2%-нан ашык тобокелге салбайт. $500 депозитте бул $5–10.\n\n"
            "Эмне үчүн: жакшы стратегия да катары менен 5–8 минус берет. 2% тобокелде 8 минустан кийин депозит болжол менен 15%-га азаят, "
            "ал эми 20%-да — дээрлик нөлгө түшөт.\n\n✅ Адегенде канча жоготууга даяр экениңизди чечиңиз, анан гана — канча тапкыңыз келерин.")},
    {"ru": ("Стоп-лосс и тейк-профит", "Стоп-лосс — заранее выбранная цена, где вы признаёте ошибку и выходите. Тейк-профит — цена, где фиксируете прибыль.\n\n"
            "Хорошее соотношение — 1:2: рискуете $10, цель $20. Тогда даже при 40% прибыльных сделок итог может быть в плюсе (без учёта комиссий).\n\n"
            "✅ Ставьте стоп сразу при входе и не отодвигайте его, когда цена идёт против вас."),
     "kg": ("Стоп-лосс жана тейк-профит", "Стоп-лосс — алдын ала тандалган баа: ушул жерде катаңызды мойнуңузга алып чыгасыз. Тейк-профит — пайданы бекитүүчү баа.\n\n"
            "Жакшы катыш — 1:2: $10 тобокел, $20 максат. Ошондо пайдалуу соодалар 40% болсо да жыйынтык плюс болушу мүмкүн (комиссиясыз).\n\n"
            "✅ Стопту кирген замат коюңуз жана баа сизге каршы жүргөндө аны жылдырбаңыз.")},
    {"ru": ("Свечи: пин-бар", "Пин-бар — свеча с маленьким телом и длинной тенью. Длинная нижняя тень у поддержки показывает: продавцы давили, "
            "но покупатели вернули цену.\n\n✅ Пин-бар сильнее, когда он на уровне и по тренду. Посреди «пилы» без уровня — это просто шум."),
     "kg": ("Шамдар: пин-бар", "Пин-бар — денеси кичине, көлөкөсү узун шам. Колдоо деңгээлиндеги узун төмөнкү көлөкө сатуучулар баскан, "
            "бирок сатып алуучулар бааны кайтарганын көрсөтөт.\n\n✅ Пин-бар деңгээлде жана тренд боюнча болсо күчтүүрөөк. Деңгээлсиз «араанын» ортосунда — жөн эле ызы-чуу.")},
    {"ru": ("Индикатор RSI", "RSI показывает силу движения от 0 до 100. Выше 70 — «перекупленность», ниже 30 — «перепроданность».\n\n"
            "Ошибка новичков — продавать только потому, что RSI выше 70: в сильном тренде он может держаться там неделями.\n\n"
            "✅ Ищите расхождение: цена делает новый максимум, а RSI — нет. Это ранний признак ослабления."),
     "kg": ("RSI индикатору", "RSI кыймылдын күчүн 0дөн 100гө чейин көрсөтөт. 70тен жогору — «ашыкча сатылып алынган», 30дан төмөн — «ашыкча сатылган».\n\n"
            "Жаңы баштагандардын катасы — RSI 70тен жогору болгону үчүн эле сатуу: күчтүү трендде ал ал жерде жумалап турушу мүмкүн.\n\n"
            "✅ Дивергенцияны издеңиз: баа жаңы максимум жасайт, а RSI — жок. Бул алсыроонун алгачкы белгиси.")},
    {"ru": ("Скользящие средние", "Скользящая средняя (MA) сглаживает цену. Популярные: MA 50 и MA 200 на дневном графике.\n\n"
            "Цена выше MA 200 — рынок в целом растущий, ниже — падающий. Пересечение MA 50 снизу вверх через MA 200 называют «золотым крестом».\n\n"
            "✅ MA запаздывает: используйте её как фильтр направления, а не как точный сигнал входа."),
     "kg": ("Жылма орточолор", "Жылма орточо (MA) бааны жылмалайт. Белгилүүлөрү: күндүк графиктеги MA 50 жана MA 200.\n\n"
            "Баа MA 200дөн жогору — рынок жалпысынан өсүүдө, төмөн — түшүүдө. MA 50 MA 200ду төмөндөн жогору кесип өтсө — «алтын кайчылаш».\n\n"
            "✅ MA кечигет: аны так кирүү сигналы катары эмес, багыттын чыпкасы катары колдонуңуз.")},
    {"ru": ("Пробой уровня и объём", "Пробой — когда цена закрывается за уровнем. Многие пробои ложные: цену «выносят» за уровень и возвращают.\n\n"
            "✅ Признаки настоящего пробоя: закрытие свечи за уровнем (не только тень), рост объёма, повторный тест уровня с другой стороны."),
     "kg": ("Деңгээлди бузуу жана көлөм", "Бузуу — баа деңгээлдин ары жагында жабылганда. Көп бузуулар жалган: бааны деңгээлден «чыгарып», кайра кайтарышат.\n\n"
            "✅ Чыныгы бузуунун белгилери: шам деңгээлдин ары жагында жабылат (көлөкөсү гана эмес), көлөм өсөт, деңгээл башка тараптан кайра текшерилет.")},
    {"ru": ("Торговля на новостях", "Во время важных новостей (ставка ФРС, данные по рабочим местам NFP, инфляция CPI) цена может за секунды пройти "
            "дневной диапазон в обе стороны, а спред расширяется.\n\n✅ За 15 минут до и после важной новости новичку лучше не открывать сделки. "
            "Анонсы важных событий бот присылает утром."),
     "kg": ("Жаңылыктарда соода", "Маанилүү жаңылыктар учурунда (ФРСтин чени, NFP жумуш орундары, CPI инфляциясы) баа бир нече секундда "
            "күндүк диапазонду эки тарапка тең басып өтүшү мүмкүн, спред кеңейет.\n\n✅ Маанилүү жаңылыктан 15 мүнөт мурун жана кийин жаңы баштаганга "
            "соода ачпаган жакшы. Маанилүү окуялардын анонсун бот эртең менен жөнөтөт.")},
    {"ru": ("Почему «догон» опасен", "Мартингейл (догон) — удваивать ставку после минуса, чтобы отыграться. На бумаге кажется надёжным, "
            "но серия из 6 минусов подряд требует ставки в 64 раза больше первой.\n\n⚠️ Одна такая серия может забрать весь депозит. "
            "Если используете догон — заранее ограничьте его одним шагом и общей суммой риска."),
     "kg": ("Эмне үчүн «догон» коркунучтуу", "Мартингейл (догон) — минустан кийин ставканы эки эсе көбөйтүп, кайтарып алууга аракет кылуу. "
            "Кагаз жүзүндө ишенимдүү көрүнөт, бирок катары менен 6 минус биринчи ставкадан 64 эсе чоң ставканы талап кылат.\n\n"
            "⚠️ Ушундай бир катар бүт депозитти алып кетиши мүмкүн. Догон колдонсоңуз — аны алдын ала бир кадам жана жалпы тобокел суммасы менен чектеңиз.")},
    {"ru": ("Психология: FOMO и «отыграться»", "FOMO — страх упустить движение: вход после того, как цена уже сильно выросла. "
            "«Отыграться» — желание сразу вернуть потерю увеличенной сделкой.\n\n✅ Правило: после 3 минусов подряд — пауза до следующего дня. "
            "Рынок будет и завтра, а депозит нужно сохранить."),
     "kg": ("Психология: FOMO жана «кайтарып алуу»", "FOMO — кыймылды өткөрүп жиберүүдөн коркуу: баа катуу өскөндөн кийин кирүү. "
            "«Кайтарып алуу» — жоготууну дароо чоңураак соода менен кайтарууну каалоо.\n\n✅ Эреже: катары менен 3 минустан кийин — эртеңкиге чейин тыныгуу. "
            "Рынок эртең да болот, а депозитти сактоо керек.")},
    {"ru": ("Несколько таймфреймов", "Старший таймфрейм (день, 4 часа) показывает направление, младший (15 минут, 5 минут) — точку входа.\n\n"
            "✅ Пример: на дневном графике восходящий тренд → на 15-минутном ждём отката к поддержке и только покупки. Сделки против старшего тренда — реже и с меньшим риском."),
     "kg": ("Бир нече таймфрейм", "Улук таймфрейм (күн, 4 саат) багытты, кичүүсү (15 мүнөт, 5 мүнөт) — кирүү чекитин көрсөтөт.\n\n"
            "✅ Мисал: күндүк графикте өсүүчү тренд → 15 мүнөттүктө колдоого чейин кайтууну күтөбүз жана сатып алуу гана. Улук трендге каршы соодалар — сейрек жана азыраак тобокел менен.")},
    {"ru": ("Дневник сделок", "Записывайте каждую сделку: дата, инструмент, причина входа, стоп, цель, результат и что чувствовали.\n\n"
            "Через 30–50 сделок станет видно, какие сетапы работают, а какие сливают депозит.\n\n✅ Без статистики нельзя понять, есть ли у вас преимущество."),
     "kg": ("Соода күндөлүгү", "Ар бир сооданы жазыңыз: күнү, инструмент, кирүү себеби, стоп, максат, жыйынтык жана эмнени сездиңиз.\n\n"
            "30–50 соодадан кийин кайсы сетаптар иштеп, кайсылары депозитти кетирерин көрөсүз.\n\n✅ Статистикасыз артыкчылыгыңыз бар-жогун түшүнүү мүмкүн эмес.")},
    {"ru": ("Плечо и ликвидация", "Плечо ×10 значит: движение цены на 1% меняет ваш результат на 10%. При движении против вас примерно на 10% (минус комиссии) "
            "позиция ликвидируется.\n\n✅ Новичкам — плечо не выше ×3–5 и обязательно стоп раньше цены ликвидации. Цену ликвидации биржа показывает до входа."),
     "kg": ("Левередж жана ликвидация", "×10 левередж: баанын 1% кыймылы жыйынтыгыңызды 10%-га өзгөртөт. Баа сизге каршы болжол менен 10% жылса (комиссиясыз) "
            "позиция ликвидацияланат.\n\n✅ Жаңы баштагандарга — ×3–5тен жогору эмес жана сөзсүз ликвидация баасынан мурун стоп. Ликвидация баасын биржа кирүүдөн мурун көрсөтөт.")},
    {"ru": ("Акции и крипта: в чём разница", "Акция — доля в компании: её цена зависит от прибыли, отчётов, ставок ФРС. Торгуется по расписанию биржи "
            "(США: примерно 20:30–03:00 по Бишкеку). Крипта торгуется 24/7 и обычно движется сильнее.\n\n"
            "✅ Не держите всё в одном активе: распределение между разными рынками снижает риск."),
     "kg": ("Акциялар жана крипта: айырмасы", "Акция — компаниядагы үлүш: анын баасы пайдага, отчетторго, ФРСтин ченине жараша. Биржанын графиги менен соода кылынат "
            "(АКШ: Бишкек убактысы менен болжол менен 20:30–03:00). Крипта 24/7 соода кылынат жана адатта катуураак кыймылдайт.\n\n"
            "✅ Баарын бир активке салбаңыз: ар кандай рынокторго бөлүштүрүү тобокелди азайтат.")},
]


def lesson_msg(i, lang):
    k = "ru" if lang == "ru" else "kg"
    title, body = LESSONS[i % len(LESSONS)][k]
    return "\n".join([L(lang)["lesson_head"].format(n=i % len(LESSONS) + 1, m=len(LESSONS)), "", "<b>%s</b>" % E(title), "", E(body),
                      "", "#обучение #стратегия"])


# ======================================================================
#  ContentDesk
# ======================================================================
class ContentDesk:
    def __init__(self, app, news):
        self.app, self.news, self.db = app, news, app.db
        self.state = "күтүүдө"

    @property
    def site(self):
        import tg_signals as S
        return S.SITE_URL

    def posted(self):
        return set(self.db.kv("ct_posted") or [])

    def mark(self, *ids):
        lst = list(self.db.kv("ct_posted") or [])
        lst += [i for i in ids if i]
        self.db.kv_set("ct_posted", lst[-800:])

    # ---------- жөнөтүү ----------
    def broadcast(self, make, kb=None, preview=False, admin_only=None):
        """make(lang) → HTML. Канал/тема (TG_CH_LANG) + «📰 Жаңылыктар» күйүк колдонуучулар, үнсүз."""
        if admin_only:
            for lang in ("ru", "kg"):
                self.app.send(admin_only, make(lang), kb(lang) if kb else None, preview=preview, silent=True)
            return {"preview": True}
        lang = os.environ.get("TG_CH_LANG", "ru")
        ch = self.news.to_channel(make(lang), preview=preview, kb=kb(lang) if kb else None)
        n = self.news.to_users(make, kb=kb, preview=preview, silent=True)
        return {"channel": bool(ch), "users": n}

    # ---------- ар бир слоттун посту ----------
    def do_markets(self, admin_only=None):
        try:
            st = stocks_data()
        except Exception as e:  # noqa: BLE001
            print("! акциялар: %s" % e)
            st = None
        try:
            cr = crypto_data()
        except Exception as e:  # noqa: BLE001
            print("! крипта: %s" % e)
            cr = None
        if not st and not cr:
            return None
        if st and not admin_only and st["ts"] <= int(self.db.kv("ct_stock_ts") or 0):
            st = None                                   # бул сессия мурун көрсөтүлгөн (дем алыш) — крипта гана
        r = self.broadcast(lambda l: markets_msg(st, cr, l), admin_only=admin_only)
        if st and not admin_only:
            self.db.kv_set("ct_stock_ts", st["ts"])
        return r

    def news_pool(self, kind):
        errors = []
        if kind == "crypto":
            snap = NF.snapshot(errors)
            items = [dict(x, kind="main") for x in snap["main"] if x.get("cat") == "crypto"]
            return items, 10, None
        if kind == "ai":
            items = own_feed(AI_FEEDS, AI_RX, errors, "stock")
            return items, 14, lambda x: 1 if AI_BIG.search(x["orig"]) else 0
        items = own_feed(STOCK_FEEDS, None, errors, "stock")
        snap = NF.snapshot(errors)
        items += [dict(x, kind="main") for x in snap["main"] if x.get("cat") == "stock" or STOCK_RX.search(x["orig"])]
        return items, 14, lambda x: 1 if STOCK_RX.search(x["orig"]) else 0

    def do_news(self, kind, admin_only=None):
        items, age, score = self.news_pool(kind)
        x = pick_news(items, self.posted(), int(time.time() * 1000), age, score)
        if not x:
            return None
        if x.get("lang", "ru") == "ru":
            x.setdefault("ru", x["orig"])
        r = self.news.post_news(x, admin_only=admin_only, silent=True)
        if not admin_only:
            self.mark(x["id"], x["url"], *NF.member_ids(x))
        return r

    def do_idea(self, admin_only=None):
        errors = []
        snap = NF.snapshot(errors)
        ideas = [x for x in snap["ta"] if x.get("src") == "TradingView"]
        x = pick_news(ideas, self.posted(), int(time.time() * 1000), 30,
                      lambda y: (1 if IDEA_PREF.search((y.get("sym") or "") + " " + y["orig"]) else 0) + (1 if y.get("img") else 0))
        if not x:
            return None
        kb = lambda l: {"inline_keyboard": [[{"text": L(l)["btn_tv"], "url": x["url"]}]]}  # noqa: E731
        r = self.broadcast(lambda l: idea_msg(x, l), kb=kb, preview=x["url"], admin_only=admin_only)
        if not admin_only:
            self.mark(x["id"], x["url"])
        return r

    def do_lesson(self, admin_only=None):
        i = int(self.db.kv("ct_lesson") or 0)
        kb = lambda l: {"inline_keyboard": [[{"text": L(l)["btn_learn"], "url": self.site + "/learn.html"}]]}  # noqa: E731
        r = self.broadcast(lambda l: lesson_msg(i, l), kb=kb, admin_only=admin_only)
        if not admin_only:
            self.db.kv_set("ct_lesson", i + 1)
        return r

    def run(self, kind, admin_only=None):
        if kind == "markets":
            return self.do_markets(admin_only)
        if kind in ("crypto", "ai", "stocks"):
            return self.do_news(kind, admin_only)
        if kind == "idea":
            return self.do_idea(admin_only)
        if kind == "lesson":
            return self.do_lesson(admin_only)
        return None

    # ---------- убакыт боюнча ----------
    def due(self, now_ms):
        """Азыр жөнөтүлө турган слот (kind) же None. Бир тикте бирөө гана."""
        t = dt.datetime.fromtimestamp(now_ms / 1000, BISHKEK)
        day = t.strftime("%Y-%m-%d")
        st = self.db.kv("ct_day") or {}
        done = st.get("done", []) if st.get("d") == day else []
        for hh, mm, kind in slots():
            at = t.replace(hour=hh, minute=mm, second=0, microsecond=0)
            key = "%02d:%02d=%s" % (hh, mm, kind)
            if key in done or t < at:
                continue
            return key, kind, (now_ms - at.timestamp() * 1000) > WINDOW_MS
        return None

    def set_done(self, now_ms, key):
        day = dt.datetime.fromtimestamp(now_ms / 1000, BISHKEK).strftime("%Y-%m-%d")
        st = self.db.kv("ct_day") or {}
        if st.get("d") != day:
            st = {"d": day, "done": []}
        st["done"].append(key)
        self.db.kv_set("ct_day", st)

    def tick(self, now_ms=None):
        if self.db.kv("content_paused"):
            return None
        now_ms = now_ms or int(time.time() * 1000)
        d = self.due(now_ms)
        if not d:
            return None
        key, kind, late = d
        if late:                                         # бот иштебей калган — бул слотту өткөрүп жиберебиз
            self.set_done(now_ms, key)
            return None
        res = self.run(kind)
        tries = self.db.kv("ct_try:" + key) or 0
        if res or tries >= 5:                            # маалымат жок болсо ~5 жолу кайра аракет (ар 10 мүн), анан өткөрүү
            self.set_done(now_ms, key)
            self.db.kv_set("ct_try:" + key, None)
        else:
            self.db.kv_set("ct_try:" + key, tries + 1)
        self.state = "✓ %s %s: %s" % (time.strftime("%H:%M"), kind, "жөнөтүлдү" if res else "маалымат жок")
        print("🗞 Контент %s: %s" % (kind, json.dumps(res, ensure_ascii=False) if res else "—"))
        return res

    def loop(self):
        time.sleep(45)
        while True:
            try:
                self.tick()
            except Exception as e:  # noqa: BLE001
                self.state = "ката: %s" % str(e)[:80]
                print("! контент: %s" % self.app.tg.redact(e))
            time.sleep(120)

    def preview(self, aid):
        """/kontent — бардык 6 посттун үлгүсү админге гана (эч нерсе «жөнөтүлдү» деп белгиленбейт)."""
        self.app.send(aid, "🗞 Күнүмдүк контент — үлгүлөр (каналга жана колдонуучуларга жөнөтүлгөн жок):\n" +
                      "\n".join("• %02d:%02d — %s" % (h, m, k) for h, m, k in slots()))
        for _h, _m, kind in slots():
            try:
                if not self.run(kind, admin_only=aid):
                    self.app.send(aid, "— %s: азыр жаңы материал жок" % kind)
            except Exception as e:  # noqa: BLE001
                self.app.send(aid, "! %s: %s" % (kind, E(str(e)[:150])))
        return True

    def status_line(self):
        return "🗞 Контент: %s · %s" % (" ".join("%02d:%02d" % (h, m) for h, m, _ in slots()), self.state)

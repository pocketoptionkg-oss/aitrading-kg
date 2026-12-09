"""Маалымат карточкалары / Карточки с данными (автор 09.12: «картинки все похожие — находи ончейн-данные в интернете,
делай свои картинки»). ИИ-сүрөт сан ойлоп табышы мүмкүн, ошондуктан САНДУУ сүрөттү код чиет — так маалыматтан:

  btc        — Биткоин 7 күн (BingX, саат сайын): баа, 24 с жана 7 күн өзгөрүү, жуманын макс/мин
  fng        — Коркуу жана ач көздүк индекси (alternative.me): шкала + 30 күн
  longshort  — Binance фьючерстери: лонгдогу аккаунттардын үлүшү 48 саат, фандинг, ачык позициялар (OI)
  stable     — Стейблкоиндердин жалпы көлөмү 90 күн (DefiLlama) — «рынокко кире турган акча»

Ар бири → {'png': {kg, ru}, 'text': {kg, ru}} — текст шаблондон (сандар маалыматтан, ИИсиз), «💬 Жөнөкөй сөз менен» менен.
Булактын аты посттордо жазылбайт (автордун талабы).

    python tools/tg_visuals.py --out <папка>          # бардык карточкалар
    python tools/tg_visuals.py --out <папка> --kind fng
"""
import argparse
import datetime as dt
import io
import json
import os
import time
import urllib.request

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import Wedge, FancyBboxPatch  # noqa: E402

BISHKEK = dt.timezone(dt.timedelta(hours=6))
UA = "Mozilla/5.0 (compatible; AITRADING.KG)"
BG, PANEL, GRID = "#0b1220", "#111a2e", "#1c2742"
MINT, GOLD, RED, BLUE, TXT, DIM = "#5ce8aa", "#ffcc15", "#ff5a5f", "#6ab3f3", "#f2f5fa", "#8a9ab0"
plt.rcParams["font.family"] = "DejaVu Sans"

KINDS = ["btc", "fng", "longshort", "stable"]


def get_json(url, timeout=20):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def need(ok, what):
    """Маалымат аз же нөл болсо — түшүнүктүү ката (карточка жасалбайт, бот кийинки түрүн алат)."""
    if not ok:
        raise RuntimeError("маалымат жетишсиз: %s" % what)


def n(v, nd=0):
    return format(v, ",.%df" % nd).replace(",", " ").replace(".", ",")


def pc(v, nd=1):
    return ("+" if v >= 0 else "−") + n(abs(v) * 100, nd) + "%"


def money(v):
    if v >= 1e9:
        return "$" + n(v / 1e9, 1) + (" млрд")
    if v >= 1e6:
        return "$" + n(v / 1e6, 1) + " млн"
    return "$" + n(v, 0)


L = {
    # Автор 09.12: жаңылык/маалымат посттордон эскертүү сабы алынды (сигналдарда калат).
    "ru": {"badge": "ДАННЫЕ", "bish": "Бишкек", "risk": "", "simple": "💬 Простыми словами: "},
    "kg": {"badge": "МААЛЫМАТ", "bish": "Бишкек", "risk": "", "simple": "💬 Жөнөкөй сөз менен: "},
}


# ---------------------------------------------------------------- жалпы рамка
def frame(lang, title, sub):
    fig = plt.figure(figsize=(12.8, 7.2), dpi=100, facecolor=BG)
    t = fig.text(0.04, 0.925, "AITRADING", color=TXT, fontsize=20, fontweight="bold", va="center")
    r = fig.canvas.get_renderer()
    x2 = fig.transFigure.inverted().transform(t.get_window_extent(r))[1][0]
    t2 = fig.text(x2, 0.925, ".KG", color=GOLD, fontsize=20, fontweight="bold", va="center")
    x3 = fig.transFigure.inverted().transform(t2.get_window_extent(r))[1][0] + 0.015
    fig.text(x3, 0.925, " %s " % L[lang]["badge"], color="#06120e", fontsize=12, fontweight="bold", va="center",
             bbox=dict(boxstyle="round,pad=0.35,rounding_size=0.8", fc=MINT, ec="none"))
    fig.text(0.96, 0.925, dt.datetime.now(BISHKEK).strftime("%d.%m.%Y · %H:%M ") + L[lang]["bish"], color=DIM, fontsize=12,
             ha="right", va="center")
    fig.text(0.04, 0.83, title, color=TXT, fontsize=30, fontweight="bold", va="center")
    if sub:
        fig.text(0.04, 0.765, sub, color=DIM, fontsize=15, va="center")
    return fig


def axes(fig, rect):
    ax = fig.add_axes(rect, facecolor=BG)
    for s in ax.spines.values():
        s.set_visible(False)
    ax.tick_params(colors=DIM, labelsize=11, length=0)
    ax.grid(True, color=GRID, lw=0.8)
    ax.set_axisbelow(True)
    return ax


def png(fig):
    b = io.BytesIO()
    fig.savefig(b, format="png", facecolor=BG)
    plt.close(fig)
    return b.getvalue()


def big(fig, x, y, value, label, color=TXT, size=34):
    fig.text(x, y, value, color=color, fontsize=size, fontweight="bold", ha="right", va="center")
    fig.text(x, y - 0.065, label, color=DIM, fontsize=13, ha="right", va="center")


def ticks_dates(ax, ts, fmt, every):
    idx = list(range(0, len(ts), every))
    ax.set_xticks([ts[i] for i in idx])
    ax.set_xticklabels([dt.datetime.fromtimestamp(ts[i], BISHKEK).strftime(fmt) for i in idx])


# ---------------------------------------------------------------- 1. Биткоин 7 күн
def card_btc():
    j = get_json("https://open-api.bingx.com/openApi/spot/v2/market/kline?symbol=BTC-USDT&interval=1h&limit=168&timestamp=%d"
                 % int(time.time() * 1000))
    rows = sorted(j["data"], key=lambda r: r[0])
    ts = [r[0] / 1000 for r in rows]
    cl = [float(r[4]) for r in rows]
    hi, lo = max(float(r[2]) for r in rows), min(float(r[3]) for r in rows)
    need(len(cl) >= 48 and min(cl) > 0, "BTC шамдары")
    px, d1, d7 = cl[-1], cl[-1] / cl[-25] - 1, cl[-1] / cl[0] - 1
    out = {"png": {}, "text": {}}
    for lang in ("ru", "kg"):
        T = {"ru": ("Биткоин за неделю", "Цена за 7 дней, каждый час", "за 24 часа", "за 7 дней", "макс", "мин"),
             "kg": ("Биткоин бир жумада", "7 күндүк баа, ар саат", "24 саатта", "7 күндө", "макс", "мин")}[lang]
        fig = frame(lang, T[0], T[1])
        big(fig, 0.96, 0.83, "$" + n(px), "BTC", TXT, 34)
        fig.text(0.70, 0.83, pc(d1), color=MINT if d1 >= 0 else RED, fontsize=22, fontweight="bold", ha="right", va="center")
        fig.text(0.70, 0.765, T[2], color=DIM, fontsize=12, ha="right", va="center")
        fig.text(0.56, 0.83, pc(d7), color=MINT if d7 >= 0 else RED, fontsize=22, fontweight="bold", ha="right", va="center")
        fig.text(0.56, 0.765, T[3], color=DIM, fontsize=12, ha="right", va="center")
        ax = axes(fig, [0.06, 0.09, 0.90, 0.6])
        col = MINT if d7 >= 0 else RED
        ax.plot(ts, cl, color=col, lw=2.6)
        ax.fill_between(ts, cl, min(cl) * 0.995, color=col, alpha=0.12)
        pad = (hi - lo) * 0.12
        ax.set_ylim(lo - pad, hi + pad)
        ax.yaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, _: "$" + n(v)))
        ticks_dates(ax, ts, "%d.%m", 24)
        imax, imin = cl.index(max(cl)), cl.index(min(cl))
        ax.annotate("%s $%s" % (T[4], n(cl[imax])), (ts[imax], cl[imax]), xytext=(0, 12), textcoords="offset points",
                    color=TXT, fontsize=11, ha="center")
        ax.annotate("%s $%s" % (T[5], n(cl[imin])), (ts[imin], cl[imin]), xytext=(0, -20), textcoords="offset points",
                    color=TXT, fontsize=11, ha="center")
        ax.scatter([ts[-1]], [px], color=col, s=60, zorder=5)
        out["png"][lang] = png(fig)
    rng = (max(cl) - min(cl)) / min(cl)
    out["text"]["ru"] = ("🟠 <b>Биткоин за неделю: %s</b>\nСейчас $%s, за 24 часа %s. Неделю цена ходила от $%s до $%s — разброс %s.\n\n"
                         "<blockquote>%s%s</blockquote>\n\n%s") % (
        pc(d7), n(px), pc(d1), n(min(cl)), n(max(cl)), pc(rng).lstrip("+"), L["ru"]["simple"],
        "рынок неспокойный — цена за неделю гуляла сильно. В такие дни особенно опасно торговать с большим плечом."
        if rng > 0.08 else "неделя относительно спокойная, цена держится в узком коридоре. Часто после затишья бывает резкое движение — в любую сторону.",
        L["ru"]["risk"])
    out["text"]["kg"] = ("🟠 <b>Биткоин бир жумада: %s</b>\nАзыр $%s, 24 саатта %s. Жума ичинде баа $%s менен $%s ортосунда жүрдү — айырмасы %s.\n\n"
                         "<blockquote>%s%s</blockquote>\n\n%s") % (
        pc(d7), n(px), pc(d1), n(min(cl)), n(max(cl)), pc(rng).lstrip("+"), L["kg"]["simple"],
        "рынок тынч эмес — баа жума ичинде катуу термелди. Мындай күндөрү чоң плечо менен соода өзгөчө коркунучтуу."
        if rng > 0.08 else "жума салыштырмалуу тынч, баа тар коридордо турат. Тынчтыктан кийин көп учурда кескин кыймыл болот — каалаган жакка.",
        L["kg"]["risk"])
    return out


# ---------------------------------------------------------------- 2. Коркуу жана ач көздүк
FNG_CLS = {"Extreme Fear": ("Экстремальный страх", "Өтө катуу коркуу", RED), "Fear": ("Страх", "Коркуу", "#ff9f43"),
           "Neutral": ("Нейтрально", "Нейтралдуу", GOLD), "Greed": ("Жадность", "Ач көздүк", "#9be15d"),
           "Extreme Greed": ("Экстремальная жадность", "Өтө ач көздүк", MINT)}


def card_fng():
    xs = get_json("https://api.alternative.me/fng/?limit=31")["data"]
    xs = sorted(xs, key=lambda x: int(x["timestamp"]))
    vals = [int(x["value"]) for x in xs]
    ts = [int(x["timestamp"]) for x in xs]
    need(len(vals) >= 8, "коркуу индекси")
    now, week, month = vals[-1], vals[-8], vals[0]
    ru, kg, col = FNG_CLS.get(xs[-1]["value_classification"], ("", "", GOLD))
    out = {"png": {}, "text": {}}
    for lang in ("ru", "kg"):
        T = {"ru": ("Индекс страха и жадности", "Настроение крипторынка: 0 — паника, 100 — эйфория", ru, "30 дней"),
             "kg": ("Коркуу жана ач көздүк индекси", "Крипторыноктун маанайы: 0 — дүрбөлөң, 100 — эйфория", kg, "30 күн")}[lang]
        fig = frame(lang, T[0], T[1])
        ax = fig.add_axes([0.04, 0.06, 0.40, 0.64], facecolor=BG)
        ax.set_xlim(-1.15, 1.15)
        ax.set_ylim(-0.35, 1.15)
        ax.axis("off")
        zones = [(0, 25, RED), (25, 45, "#ff9f43"), (45, 55, GOLD), (55, 75, "#9be15d"), (75, 100, MINT)]
        for a, b, c in zones:
            ax.add_patch(Wedge((0, 0), 1, 180 - b * 1.8, 180 - a * 1.8, width=0.26, color=c, alpha=0.9))
        import math
        ang = math.radians(180 - now * 1.8)
        ax.plot([0, 0.78 * math.cos(ang)], [0, 0.78 * math.sin(ang)], color=TXT, lw=4, solid_capstyle="round")
        ax.add_patch(plt.Circle((0, 0), 0.06, color=TXT))
        ax.text(0, -0.13, str(now), color=col, fontsize=40, fontweight="bold", ha="center", va="center")
        fig.text(0.24, 0.035, T[2], color=col, fontsize=17, fontweight="bold", ha="center")
        a2 = axes(fig, [0.52, 0.12, 0.44, 0.56])
        a2.plot(ts, vals, color=col, lw=2.6)
        a2.fill_between(ts, vals, 0, color=col, alpha=0.12)
        a2.set_ylim(0, 100)
        a2.axhspan(0, 25, color=RED, alpha=0.06)
        a2.axhspan(75, 100, color=MINT, alpha=0.06)
        ticks_dates(a2, ts, "%d.%m", 7)
        a2.set_title(T[3], color=DIM, fontsize=12, loc="left")
        out["png"][lang] = png(fig)
    trend_ru = "страх усилился" if now < week else "страх немного ослаб" if now > week else "без изменений"
    trend_kg = "коркуу күчөдү" if now < week else "коркуу бир аз басаңдады" if now > week else "өзгөрүүсүз"
    if now <= 25:
        m_ru = ("почти все участники боятся и продают. Исторически такие периоды часто были ближе ко дну, чем к вершине, "
                "но дно может длиться долго — спешить не нужно.")
        m_kg = ("дээрлик баары коркуп, сатып жатат. Тарыхта мындай мезгилдер көбүнчө чокудан көрө түпкө жакын болгон, "
                "бирок түп узакка созулушу мүмкүн — шашуунун кереги жок.")
    elif now >= 75:
        m_ru = "на рынке эйфория — все покупают. Именно в такие моменты чаще всего бывают резкие откаты, будьте осторожны."
        m_kg = "рынокто эйфория — баары сатып алууда. Дал ушундай учурда кескин түшүүлөр көп болот, этият болуңуз."
    else:
        m_ru = "настроение ровное, без паники и без эйфории. Рынок ждёт новостей."
        m_kg = "маанай бир калыпта — дүрбөлөң да, эйфория да жок. Рынок жаңылык күтүүдө."
    out["text"]["ru"] = ("😱 <b>Индекс страха и жадности — %d из 100</b> («%s»)\nНеделю назад — %d, месяц назад — %d: %s.\n\n"
                         "<blockquote>%s%s</blockquote>\n\n%s") % (now, ru.lower(), week, month, trend_ru, L["ru"]["simple"], m_ru, L["ru"]["risk"])
    out["text"]["kg"] = ("😱 <b>Коркуу жана ач көздүк индекси — 100дөн %d</b> («%s»)\nБир жума мурун — %d, бир ай мурун — %d: %s.\n\n"
                         "<blockquote>%s%s</blockquote>\n\n%s") % (now, kg.lower(), week, month, trend_kg, L["kg"]["simple"], m_kg, L["kg"]["risk"])
    return out


# ---------------------------------------------------------------- 3. Лонг/шорт, фандинг, OI
def card_longshort():
    ls = get_json("https://fapi.binance.com/futures/data/globalLongShortAccountRatio?symbol=BTCUSDT&period=1h&limit=48")
    oi = get_json("https://fapi.binance.com/futures/data/openInterestHist?symbol=BTCUSDT&period=1h&limit=48")
    fr = get_json("https://fapi.binance.com/fapi/v1/premiumIndex?symbol=BTCUSDT")
    ts = [x["timestamp"] / 1000 for x in ls]
    longs = [float(x["longAccount"]) * 100 for x in ls]
    oiv = [float(x["sumOpenInterestValue"]) for x in oi]
    fund = float(fr["lastFundingRate"])
    need(len(longs) >= 2 and len(oiv) >= 2 and oiv[0] > 0, "фьючерстер")
    lp, oich = longs[-1], oiv[-1] / oiv[0] - 1
    out = {"png": {}, "text": {}}
    for lang in ("ru", "kg"):
        T = {"ru": ("Кто ставит на рост, кто на падение", "Фьючерсы BTC, доля счетов в лонге — 48 часов", "в лонге (на рост)",
                    "открытые позиции", "за 48 ч", "фандинг"),
             "kg": ("Ким өсүүгө, ким түшүүгө коюп жатат", "BTC фьючерстери, лонгдогу эсептердин үлүшү — 48 саат",
                    "лонгдо (өсүүгө)", "ачык позициялар", "48 саатта", "фандинг")}[lang]
        fig = frame(lang, T[0], T[1])
        big(fig, 0.96, 0.83, n(lp, 1) + "%", T[2], MINT if lp >= 50 else RED, 34)
        ax = axes(fig, [0.06, 0.24, 0.90, 0.46])
        ax.plot(ts, longs, color=MINT, lw=2.6)
        ax.fill_between(ts, longs, 50, where=[v >= 50 for v in longs], color=MINT, alpha=0.12, interpolate=True)
        ax.fill_between(ts, longs, 50, where=[v < 50 for v in longs], color=RED, alpha=0.12, interpolate=True)
        ax.axhline(50, color=DIM, lw=1, ls="--")
        ax.yaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, _: "%d%%" % v))
        ticks_dates(ax, ts, "%d.%m %H:%M", 8)
        for i, (val, lab) in enumerate([(money(oiv[-1]), T[3]), (pc(oich), T[4]), (("%+.4f%%" % (fund * 100)).replace(".", ","), T[5])]):
            x = 0.06 + i * 0.31
            fig.patches.append(FancyBboxPatch((x, 0.035), 0.28, 0.13, boxstyle="round,pad=0,rounding_size=0.015",
                                              transform=fig.transFigure, fc=PANEL, ec="none"))
            fig.text(x + 0.02, 0.115, val, color=TXT, fontsize=22, fontweight="bold", va="center")
            fig.text(x + 0.02, 0.06, lab, color=DIM, fontsize=12, va="center")
        out["png"][lang] = png(fig)
    crowd = lp >= 65
    out["text"]["ru"] = ("⚖️ <b>%s%% трейдеров на фьючерсах BTC ставят на рост</b>\nОткрытых позиций — %s (%s за 48 часов), фандинг %s.\n\n"
                         "<blockquote>%s%s</blockquote>\n\n%s") % (
        n(lp, 1), money(oiv[-1]), pc(oich), ("%+.4f%%" % (fund * 100)).replace(".", ","), L["ru"]["simple"],
        ("большинство уже в лонге (ставка на рост). Когда «толпа» стоит в одну сторону, биржа часто выбивает именно её: "
         "резкий спуск ликвидирует лонги с плечом." if crowd else
         "перекоса почти нет — ставки на рост и на падение примерно уравновешены."), L["ru"]["risk"])
    out["text"]["kg"] = ("⚖️ <b>BTC фьючерстериндеги трейдерлердин %s%% өсүүгө коюп жатат</b>\nАчык позициялар — %s (48 саатта %s), фандинг %s.\n\n"
                         "<blockquote>%s%s</blockquote>\n\n%s") % (
        n(lp, 1), money(oiv[-1]), pc(oich), ("%+.4f%%" % (fund * 100)).replace(".", ","), L["kg"]["simple"],
        ("көпчүлүк лонгдо (өсүүгө коюм). «Эл» бир жакта турганда, рынок көбүнчө дал ошолорду чыгарып салат: "
         "кескин түшүү плечо менен ачылган лонгдорду ликвидациялайт." if crowd else
         "дээрлик тең салмак — өсүүгө жана түшүүгө коюмдар болжол менен бирдей."), L["kg"]["risk"])
    return out


# ---------------------------------------------------------------- 4. Стейблкоиндер
def card_stable():
    xs = get_json("https://stablecoins.llama.fi/stablecoincharts/all")[-91:]
    ts = [int(x["date"]) for x in xs]
    v = [x["totalCirculatingUSD"]["peggedUSD"] for x in xs]
    need(len(v) >= 31 and v[-31] > 0 and v[0] > 0, "стейблкоиндер")
    now, d30, d90 = v[-1], v[-1] / v[-31] - 1, v[-1] / v[0] - 1
    out = {"png": {}, "text": {}}
    for lang in ("ru", "kg"):
        T = {"ru": ("Деньги в стейблкоинах", "Сколько «цифровых долларов» (USDT, USDC…) ждёт на рынке — 90 дней", "за 30 дней"),
             "kg": ("Стейблкоиндердеги акча", "Рынокто канча «санариптик доллар» (USDT, USDC…) күтүп турат — 90 күн", "30 күндө")}[lang]
        fig = frame(lang, T[0], T[1])
        big(fig, 0.96, 0.83, money(now).replace(" млрд", " млрд"), pc(d30) + " " + T[2], MINT if d30 >= 0 else RED, 30)
        ax = axes(fig, [0.11, 0.09, 0.85, 0.6])
        col = MINT if d90 >= 0 else RED
        ax.plot(ts, [x / 1e9 for x in v], color=col, lw=2.6)
        ax.fill_between(ts, [x / 1e9 for x in v], min(v) / 1e9 * 0.995, color=col, alpha=0.12)
        ax.yaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda y, _: "$%s млрд" % n(y)))
        ticks_dates(ax, ts, "%d.%m", 15)
        out["png"][lang] = png(fig)
    grow = d30 >= 0
    out["text"]["ru"] = ("💵 <b>В стейблкоинах — %s</b>\nЗа 30 дней %s, за 90 дней %s.\n\n<blockquote>%s%s</blockquote>\n\n%s") % (
        money(now), pc(d30), pc(d90), L["ru"]["simple"],
        ("стейблкоины — это «цифровые доллары» внутри крипторынка. Их становится больше — значит, на рынок приходят новые деньги, "
         "которые потом могут пойти на покупку монет." if grow else
         "стейблкоины — это «цифровые доллары» внутри крипторынка. Их становится меньше — деньги уходят с рынка, покупателей меньше."),
        L["ru"]["risk"])
    out["text"]["kg"] = ("💵 <b>Стейблкоиндерде — %s</b>\n30 күндө %s, 90 күндө %s.\n\n<blockquote>%s%s</blockquote>\n\n%s") % (
        money(now), pc(d30), pc(d90), L["kg"]["simple"],
        ("стейблкоин — крипторыноктун ичиндеги «санариптик доллар». Алар көбөйүп жатат — демек рынокко жаңы акча келүүдө, "
         "кийин ал монеталарды сатып алууга кетиши мүмкүн." if grow else
         "стейблкоин — крипторыноктун ичиндеги «санариптик доллар». Алар азайып жатат — акча рыноктон чыгып, сатып алуучулар азаюуда."),
        L["kg"]["risk"])
    return out


CARDS = {"btc": card_btc, "fng": card_fng, "longshort": card_longshort, "stable": card_stable}


def card(kind):
    c = CARDS[kind]()
    c["text"] = {l: t.rstrip() for l, t in c["text"].items()}
    return c


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--kind")
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    for k in [a.kind] if a.kind else KINDS:
        try:
            c = card(k)
        except Exception as e:  # noqa: BLE001
            print("! %s: %s" % (k, e))
            continue
        for l in ("ru", "kg"):
            with open(os.path.join(a.out, "%s_%s.png" % (k, l)), "wb") as f:
                f.write(c["png"][l])
            with open(os.path.join(a.out, "%s_%s.html" % (k, l)), "w", encoding="utf-8") as f:
                f.write(c["text"][l])
        print("ok", k, len(c["text"]["ru"]), len(c["text"]["kg"]))


if __name__ == "__main__":
    main()

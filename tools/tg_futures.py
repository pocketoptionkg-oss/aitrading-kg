"""AITRADING.KG — BingX фьючерс сигналдары (жабык BingX каналы үчүн): кыска мөөнөт (15 мүн шамдар) жана орто мөөнөт (4 саат).

    python tools/tg_futures.py --scan          # бир скан: ар бир агымдын эң мыкты сунушун экранга чыгарат (эч нерсе жөнөтпөйт)

Эреже (сайттагы ИИ-анализатор менен бирдей, кошумча чыпкалар менен):
  1. Модель (tg_signals.model) — өсүү ыктымалдыгы p жана тесттеги тактык; judge(): edge > 1 п.п. жана p ≥ 55% же ≤ 45%.
  2. Тренд чыпкасы: EMA20 жана EMA50 сигналдын багытында; RSI каршы чекте эмес (лонгдо < 70, шортто > 30).
  3. Кирүү — акыркы баа (зона ±0.25 ATR). Стоп — акыркы 12 шамдын экстремумунан ары, аралыгы 1–3 ATR.
     TP1 = 1.5R, TP2 = 3R. Мөөнөт: кыска 8 саат, орто 4 күн. Мөөнөт бүтсө — рыноктук баа менен жабылат.
  4. Ар бир монетада бир агымга бир ачык соода; күнүнө: кыска ≤ 4, орто ≤ 2.
Натыйжалар ойлоп табылбайт: TP/SL BingX'тин 1 мүнөттүк шамдарынын high/low'у боюнча текшерилет.
"""
import datetime
import json
import math
import os
import re
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import tg_signals as S  # noqa: E402

API = "https://open-api.bingx.com/openApi/swap"
UNIVERSE = ["BTC", "ETH", "SOL", "XRP", "BNB", "DOGE", "ADA", "LINK", "AVAX", "SUI", "BCH", "TRX", "NEAR", "APT", "ATOM", "UNI",
            "ETC", "FIL", "HYPE", "ONDO", "TIA", "NCCOGOLD2USD", "NCSINASDAQ1002USD", "NCSKNVDA2USD"]   # акыркы үчөө: алтын, Nasdaq 100, NVIDIA
HZ = {
    # min_conf: модель ушунчадан ишенимдүү болбосо — сигнал жок. 30.11 бэктест (BingX 15m, 83 күн, 24 монета):
    # мурунку тандоо −0.07R/соода (38% плюс), ≥65% — +0.22R (54% плюс), эки жарымында тең плюс. Комиссия эсепке кирген эмес.
    "short": {"iv": "15m", "h": 4, "hold": 8 * 3600, "every": 15 * 60, "max_day": 4, "sl_lb": 12,
              "min_conf": float(os.environ.get("TG_FUT_MIN_CONF") or 0.65)},
    "mid": {"iv": "4h", "h": 3, "hold": 4 * 86400, "every": 2 * 3600, "max_day": 2, "sl_lb": 12},
}
# 04.12 автор: «фьючерс сигналдары алсыз, минус көп». Тирүү натыйжа 25.11–04.12: 18 плюс / 31 минус (37%); ≥65% чыпкадан кийин 7/16.
# Мындан ары кыска мөөнөт — «pullback» эрежеси (analyze_pullback): тренд боюнча оңдоодон кирүү, BTC ошол эле багытта жана
# ИИ-модель макул. Текшерүү (Binance 15m, 400 күн, 20 монета, комиссия 0.1% ичинде, акыркы 34% тандоого катышкан эмес):
# плюс 54–55%, орточо ≈ 0R комиссиядан кийин (модель каршы болгондо 44–47% жана −0.13…−0.23R, кокус кирүү −0.2R).
# Плюс = TP1 (1R) алынды же мөөнөт бүткөндө пайдада. «model» — мурунку эреже (TG_FUT_RULE=model).
# 29.12 автор: «Стан_код'го ишенимдүү сигнал, жакшы анализ, статистика». 27.12ден бери pullback бир да сигнал берген жок.
# Текшерүү (Binance USDT-M, 21 монета + алтын = 22 инструмент, 760 күн, комиссия+слиппедж 0.14% ичинде, акыркы 120 күн тандоого катышкан эмес,
# ар бирин өзүнчө агент «карап, жокко чыгарууга» аракет кылды): pullback жана анын 28 варианты ≈ 0R же минус;
# 1h пробой + ретест, 4h тренд, 50% 2R'де жабуу, калганы 4R (breakout) — +0.12R/соода, train'дин эки жарымында ≈ +0.09R,
# holdout +0.28R, оор комиссияда +0.10R, плюс ≈39%, 8 кварталдын 7си плюс, эң терең түшүү −26R. Кепилдик ЭМЕС.
# Мурунку эрежеге кайтуу: TG_FUT_RULE=pullback
FUT_RULE = os.environ.get("TG_FUT_RULE", "breakout")
GAP_MS = int(float(os.environ.get("TG_FUT_GAP_H") or 2) * 3600 * 1000)      # эки фьючерс сигналынын ортосу (түн ортосундагы топтолуу болбосун)
SAME_SYM_MS = 8 * 3600 * 1000                                               # ошол эле монета — жабылгандан 8 саат өтпөй кайра жок
# 13.12 автор: «VIP'те фьючерс боюнча минус көп». Кайра текшерүү (комиссия 0.1% ичинде, тирүү эреже кайталанды):
#   мурунку (стоп 1–2.5 ATR, TP 1R/2R, 8 саат): BingX 89 күн ≈ 0R/соода, Binance 267 күн −0.05R; 04–13.12: 9 соода, 2 плюс / 7 минус —
#   стоп 15 мүнөттүк «ызы-чуудан» эле урулат.
#   жаңы (стоп = 3 ATR, 24 саат): TP 1.5R/3R — BingX +0.18R (45 соода), Binance +0.07R (149 соода), плюс ≈45–47%;
#   14.12 автор TP 1R/2R тандады (плюс көбүрөөк, ар бир плюс кичирээк) — демейки ушул. Кепилдик эмес: 04–13.12 да минус болмок.
#   TP 1.5R/3R: TG_FUT_TP=1.5,3. Мурункуга толук кайтаруу: TG_FUT_SL_ATR=0 TG_FUT_TP=1,2 TG_FUT_HOLD_H=8
def _tp(v):
    try:
        a, b = [float(x) for x in (v or "").split(",")]
        if 0 < a < b <= 10:                      # nan/inf/терс/тескери маанилер — демейкиге
            return a, b
        return 1.0, 2.0
    except ValueError:
        return 1.0, 2.0


if FUT_RULE == "pullback":
    _t1, _t2 = _tp(os.environ.get("TG_FUT_TP") or "1,2")
    HZ["short"].update(tp1=_t1, tp2=_t2, limit=2000, min_conf=0.55,            # 2000 шам: EMA800 туруктуу болсун
                       sl_atr=float(os.environ.get("TG_FUT_SL_ATR") or 3),     # стоп = 3 ATR (0 — мурунку 1–2.5 ATR)
                       hold=int(float(os.environ.get("TG_FUT_HOLD_H") or 24) * 3600))
if os.environ.get("TG_FUT_MID", "0") != "1":   # 30.11 автор: «азыраак сигнал». Орто мөөнөт бэктестте ≈0 (+0.03R, 500 күн) — өчүк; күйгүзүү: TG_FUT_MID=1
    HZ.pop("mid")
# 29.12: «bo» — 1 саат пробой + ретест (grpbt/breakout1h). Шарттар бэктесттегидей:
#   пробой: 1h шам 36 мурунку шамдын максимумунан (шорт — минимумунан) жогору жабылды, мурунку шам андан жогору эмес эле;
#   ретест: кийинки 3 шамдын биринчиси деңгээлге тийди (≤ 0.25 ATR) жана андан жогору жабылды (ага чейин деңгээлден төмөн жабылган жок);
#   чыпкалар ретест шамында: 4h EMA50 > EMA200 жана 4h баа EMA50'дөн жогору, 1h ADX14 ≥ 20;
#   стоп = деңгээл − 1.5 ATR (0.5–4 ATR аралыгы), TP1 = 2R (50% жабуу, стоп кирүүгө), TP2 = 4R, мөөнөт 96 саат;
#   портфель: бир убакта ≤ 2 ачык, монетага 1, жабылгандан 8 саат өтпөй ошол монета жок, саатына ≤ 1 жаңы сигнал.
BO = {"iv": "1h", "h": 1, "N": 36, "K": 3, "tol": 0.25, "adx": 20, "stop": 1.5, "tp1": 2.0, "tp2": 4.0, "hold": 96 * 3600,
      "every": 60, "max_day": 6, "max_open": 2, "limit": 400, "late_min": 10, "min_conf": 0}
BO_UNIVERSE = [s for s in UNIVERSE if s not in ("NCSINASDAQ1002USD", "NCSKNVDA2USD")]   # Nasdaq/NVIDIA тарыхта текшерилген эмес
FEE_RT = float(os.environ.get("TG_FUT_FEE") or 0.0014)     # taker 0.05% × 2 + слиппедж 0.02% × 2 — бэктесттегидей (Codex 29.12)
if FUT_RULE == "breakout":
    HZ = {"bo": BO}
NAMES = {"BTC": "Bitcoin", "ETH": "Ethereum", "SOL": "Solana", "XRP": "XRP", "BNB": "BNB", "DOGE": "Dogecoin", "ADA": "Cardano",
         "LINK": "Chainlink", "AVAX": "Avalanche", "SUI": "Sui", "BCH": "Bitcoin Cash", "TRX": "TRON", "NEAR": "NEAR", "APT": "Aptos",
         "ATOM": "Cosmos", "UNI": "Uniswap", "ETC": "Ethereum Classic", "FIL": "Filecoin", "HYPE": "Hyperliquid", "ONDO": "Ondo", "TIA": "Celestia"}
PAIR = {"NCCOGOLD2USD": "GOLD (XAU/USD)", "NCSINASDAQ1002USD": "NASDAQ 100", "NCSKNVDA2USD": "NVIDIA (NVDA)"}
TAGS = {"NCCOGOLD2USD": "GOLD", "NCSINASDAQ1002USD": "NASDAQ100", "NCSKNVDA2USD": "NVIDIA"}


def hashtag(sym):
    """#BTC — Telegram'до басса ошол монетанын бардык сигналдары жана жыйынтыктары чыгат (автор 30.11)."""
    return "#" + TAGS.get(sym, sym)


_CT = {"t": 0, "map": {}}


def contracts():
    """BingX'тин бессрочный фьючерстеринин тирүү тизмеси {символ: колдонмодогу аты}, 6 саатта бир жаңырат.
    Тизмеде жок / сатылбай турган монета сигналга кирбейт."""
    if time.time() - _CT["t"] < 6 * 3600 and _CT["map"]:
        return _CT["map"]
    try:
        d = S.get_json(API.replace("/v3", "") + "/v2/quote/contracts", 15).get("data") or []
        m = {x["symbol"][:-5]: (x.get("displayName") or x["symbol"]) for x in d
             if str(x.get("symbol", "")).endswith("-USDT") and x.get("status") == 1 and x.get("apiStateOpen") in (True, "true")}
        if m:
            _CT.update(t=time.time(), map=m)
    except Exception as e:  # noqa: BLE001 — тизме алынбаса мурдагысы колдонулат
        print("! contracts: %s" % e)
    return _CT["map"]


def label(sym):
    return PAIR.get(sym, sym + "/USDT")

TX = {
    "kg": {
        "h_short": "ФЬЮЧЕРС · КЫСКА МӨӨНӨТ", "h_mid": "ФЬЮЧЕРС · ОРТО МӨӨНӨТ",
        "long": "ЛОНГ (өсүүгө)", "short": "ШОРТ (түшүүгө)",
        "zone": "Кирүү зонасы", "sl": "Стоп-лосс", "tp1": "Тейк-профит 1", "tp2": "Тейк-профит 2",
        "rr": "Тобокелдик/пайда", "valid": "Жарактуу", "tf_short": "15 мүн шамдар · {h} саатка чейин", "tf_mid": "4 саат шамдар · 4 күнгө чейин",
        "prob": "ыктымалдык", "model": "Модель: тест {a} / жөнөкөй {b}",
        "risk": "Плечо 1–3x · бир соодага депозиттин 1–2%", "open_fut": "BingX'те {c} фьючерсин ачуу", "reg_bx": "Катталуу",
        "r_tp1": "🎯 TP1 алынды · стоп кирүү баасына (безубыток) жылдырылды",
        "r_tp2": "✅ ПЛЮС · TP2 алынды", "r_sl": "❌ МИНУС · стоп-лосс", "r_be": "✅ ПЛЮС · TP1 алынды, калганы безубыток менен жабылды",
        "r_exp_w": "✅ ПЛЮС · мөөнөт бүттү, рыноктук баа менен жабылды", "r_exp_l": "❌ МИНУС · мөөнөт бүттү, рыноктук баа менен жабылды",
        "stats": "Фьючерс статистикасы ({d} бери, акыркы {n}): плюс {w} · минус {l} · {pc}%", "stats_few": "Фьючерс статистикасы ({d} бери, жаңы стратегия): плюс {w} · минус {l}",
    },
    "ru": {
        "h_short": "ФЬЮЧЕРС · КРАТКОСРОК", "h_mid": "ФЬЮЧЕРС · СРЕДНЕСРОК",
        "long": "ЛОНГ (на рост)", "short": "ШОРТ (на падение)",
        "zone": "Зона входа", "sl": "Стоп-лосс", "tp1": "Тейк-профит 1", "tp2": "Тейк-профит 2",
        "rr": "Риск/прибыль", "valid": "Действует", "tf_short": "свечи 15 мин · до {h} часов", "tf_mid": "свечи 4 часа · до 4 дней",
        "prob": "вероятность", "model": "Модель: тест {a} / угадывание {b}",
        "risk": "Плечо 1–3x · на сделку 1–2% депозита", "open_fut": "Открыть фьючерс {c} на BingX", "reg_bx": "Регистрация",
        "r_tp1": "🎯 TP1 взят · стоп перенесён в безубыток (цена входа)",
        "r_tp2": "✅ ПЛЮС · TP2 взят", "r_sl": "❌ МИНУС · стоп-лосс", "r_be": "✅ ПЛЮС · TP1 взят, остаток закрыт в безубыток",
        "r_exp_w": "✅ ПЛЮС · срок вышел, закрыто по рынку", "r_exp_l": "❌ МИНУС · срок вышел, закрыто по рынку",
        "stats": "Статистика фьючерсов (с {d}, последние {n}): плюс {w} · минус {l} · {pc}%", "stats_few": "Статистика фьючерсов (с {d}, новая стратегия): плюс {w} · минус {l}",
    },
}


# ---------------------------------------------------------------- маалымат
def klines(sym, iv, limit=500):
    if limit > 1000:                               # BingX бир суроого 1000 шамдан ашык бербейт — мурункусун endTime менен
        cs = klines(sym, iv, 1000)
        while len(cs) < limit:
            j = S.get_json("%s/v3/quote/klines?symbol=%s-USDT&interval=%s&limit=1000&endTime=%d" % (API, sym, iv, cs[0]["time"] * 1000 - 1), 12)
            rows = j.get("data")
            if not isinstance(rows, list) or not rows:
                break
            old = sorted(({"time": int(r["time"]) // 1000, "open": float(r["open"]), "high": float(r["high"]), "low": float(r["low"]),
                           "close": float(r["close"]), "volume": float(r["volume"])} for r in rows), key=lambda c: c["time"])
            old = [c for c in old if c["time"] < cs[0]["time"]]
            if not old:
                break
            cs = old + cs
        return cs[-limit:]
    rows = None
    for attempt in range(3):                       # BingX кээде бош жооп берет — кайра суроо
        j = S.get_json("%s/v3/quote/klines?symbol=%s-USDT&interval=%s&limit=%d" % (API, sym, iv, limit), 12)
        rows = j.get("data")
        if isinstance(rows, list) and rows:
            break
        time.sleep(0.8 * (attempt + 1))
    if not isinstance(rows, list) or not rows:
        raise S.Fetch("nodata %s %s" % (sym, iv))
    out = [{"time": int(r["time"]) // 1000, "open": float(r["open"]), "high": float(r["high"]), "low": float(r["low"]),
            "close": float(r["close"]), "volume": float(r["volume"])} for r in rows]
    out.sort(key=lambda c: c["time"])
    return out


def ema(vals, n):
    k, e, out = 2 / (n + 1), None, []
    for v in vals:
        e = v if e is None else v * k + e * (1 - k)
        out.append(e)
    return out


def atr(cs, n=14):
    tr = [max(c["high"] - c["low"], abs(c["high"] - p["close"]), abs(c["low"] - p["close"])) for p, c in zip(cs, cs[1:])]
    if len(tr) < n:
        return None
    a = sum(tr[:n]) / n
    for t in tr[n:]:
        a = (a * (n - 1) + t) / n
    return a


def rnd(x):
    return float("%.6g" % x)


def rma(vals, n):
    out, a = [], None
    for i, v in enumerate(vals):
        if i < n:
            a = (a or 0) + v / n
            out.append(a if i == n - 1 else None)
            continue
        a = (a * (n - 1) + v) / n
        out.append(a)
    return out


def adx(cs, n=14):
    """Wilder ADX (тренддин күчү)."""
    up = [0.0] + [c["high"] - p["high"] for p, c in zip(cs, cs[1:])]
    dn = [0.0] + [p["low"] - c["low"] for p, c in zip(cs, cs[1:])]
    tr = [cs[0]["high"] - cs[0]["low"]] + [max(c["high"] - c["low"], abs(c["high"] - p["close"]), abs(c["low"] - p["close"])) for p, c in zip(cs, cs[1:])]
    pdm = [u if u > d and u > 0 else 0.0 for u, d in zip(up, dn)]
    ndm = [d if d > u and d > 0 else 0.0 for u, d in zip(up, dn)]
    a, sp, sn = rma(tr, n), rma(pdm, n), rma(ndm, n)
    dx = []
    for x, y, z in zip(a, sp, sn):
        if not x:
            dx.append(0.0)
            continue
        pdi, ndi = 100 * y / x, 100 * z / x
        dx.append(100 * abs(pdi - ndi) / (pdi + ndi) if pdi + ndi else 0.0)
    return rma(dx[n:], n)[-1]


_BTC = {"t": 0, "v": 0}


def btc_regime():
    """BTC 15m: EMA200 (≈1 саат EMA50) EMA800'дөн (≈1 саат EMA200) жогору → +1, төмөн → −1. Альттар BTC'ге ээрчийт."""
    if time.time() - _BTC["t"] < 600:
        return _BTC["v"]
    cs = done(klines("BTC", "15m", 2000))
    c = [x["close"] for x in cs]
    v = 1 if ema(c, 200)[-1] > ema(c, 800)[-1] else -1
    _BTC.update(t=time.time(), v=v)
    return v


def done(cs, sec=900):
    """Бүткөн шамдар гана (акыркы түзүлүп жаткан шам эсепке кирбейт)."""
    now = time.time()
    return [c for c in cs if c["time"] + sec <= now + 1]


def analyze_pullback(sym, hz):
    """Тренд боюнча оңдоодон кирүү (15m). Бардыгы бир багытта болсо гана сигнал:
    1) Улуу тренд: EMA200 > EMA800 (≈1 саат EMA50/200), EMA50 > EMA200, баа EMA200'дөн жогору (шорт — тескериси);
    2) Оңдоо: акыркы 4 шамда баа EMA50 зонасына тийди (±0.3 ATR), азыр EMA20'дан жогору, шам багытта жабылды;
    3) RSI14: мурунку шамда 50дөн төмөн болуп, азыр өйдө бурулду (< 62); MACD гистограммасы өсүүдө; ADX > 18;
    4) BTC ошол эле багытта; 5) ИИ-модель (tg_signals.model, 4 шам) макул: ≥55% жана тест > жөнөкөй+1 п.п."""
    cfg = HZ[hz]
    cs = done(klines(sym, cfg["iv"], cfg.get("limit", 2000)))
    if len(cs) < 900:
        return None
    C = [c["close"] for c in cs]
    e20, e50, e200, e800 = ema(C, 20), ema(C, 50), ema(C, 200), ema(C, 800)
    a = atr(cs, 14)
    r = S.rsi(C, 14)
    m = [x - y for x, y in zip(ema(C, 12), ema(C, 26))]
    sg = ema(m, 9)
    mh, mh1 = m[-1] - sg[-1], m[-2] - sg[-2]
    last, o = cs[-1]["close"], cs[-1]["open"]
    row = {"sym": sym, "hz": hz, "p": 0.5, "acc": 0, "bl": 0, "edge": 0, "dir": 0, "price": last, "atr": a, "rsi": r[-1], "why": "", "rule": "pullback"}
    if not a or r[-1] is None or r[-2] is None:
        row["why"] = "маалымат аз"
        return row
    up = e800[-1] < e200[-1] and e200[-1] < e50[-1] and last > e200[-1]
    dn = e800[-1] > e200[-1] and e200[-1] > e50[-1] and last < e200[-1]
    d = 0
    if up and min(c["low"] - e50[-1 - k] for k, c in enumerate(reversed(cs[-4:]))) <= 0.3 * a and last > e20[-1] and last > o \
            and r[-2] < 50 and r[-2] < r[-1] < 62 and mh > mh1:
        d = 1
    elif dn and min(e50[-1 - k] - c["high"] for k, c in enumerate(reversed(cs[-4:]))) <= 0.3 * a and last < e20[-1] and last < o \
            and r[-2] > 50 and 38 < r[-1] < r[-2] and mh < mh1:
        d = -1
    if not d:
        row["why"] = "тренд/оңдоо шарты жок"
        return row
    if adx(cs) <= 18:
        row["why"] = "ADX ≤ 18 (тренд алсыз)"
        return row
    if btc_regime() != d:
        row["why"] = "BTC каршы багытта"
        return row
    ml = S.model(cs[-500:], cfg["h"])
    if not ml:
        row["why"] = "модель: маалымат аз"
        return row
    pd = ml["p"] if d > 0 else 1 - ml["p"]
    edge = ml["acc"] - ml["base"]
    row.update(p=ml["p"], acc=ml["acc"], bl=ml["base"], edge=edge)
    if pd < cfg.get("min_conf", 0.55) or edge <= 0.01:
        row["why"] = "ИИ-модель макул эмес (%d%%)" % round(pd * 100)
        return row
    lb = cs[-cfg["sl_lb"]:]
    sl = (min(c["low"] for c in lb) - 0.2 * a) if d > 0 else (max(c["high"] for c in lb) + 0.2 * a)
    dist = min(max(abs(last - sl), 1.0 * a), 2.5 * a)
    if cfg.get("sl_atr"):                       # 13.12: туруктуу кенен стоп — 15 мүн ызы-чуусу урбасын
        dist = cfg["sl_atr"] * a
    t1, t2 = cfg.get("tp1", 1.5), cfg.get("tp2", 3.0)
    row.update({"dir": d, "kind": "pullback", "entry": rnd(last), "zone": [rnd(last - 0.25 * a), rnd(last + 0.25 * a)], "sl": rnd(last - d * dist),
                "tp1": rnd(last + d * t1 * dist), "tp2": rnd(last + d * t2 * dist), "rr": [t1, t2],
                "_cs": [{k: c[k] for k in ("time", "open", "high", "low", "close")} for c in cs[-64:]]})
    return row


def atr_series(cs, n=14):
    """Wilder ATR ар бир шам үчүн (бэктесттегидей; алгачкы n−1 шамда None)."""
    out, a = [], None
    for i, c in enumerate(cs):
        p = cs[i - 1] if i else c
        tr = max(c["high"] - c["low"], abs(c["high"] - p["close"]), abs(c["low"] - p["close"]))
        if i < n - 1:
            a = (a or 0) + tr
            out.append(None)
            continue
        a = (a + tr) / n if i == n - 1 else (a * (n - 1) + tr) / n
        out.append(a)
    return out


def trend4h(sym):
    """4 саат: EMA50 vs EMA200 жана акыркы жабык 4h баа — (багыт ±1/0, close, ema50, ema200)."""
    cs = done(klines(sym, "4h", 1000), 4 * 3600)
    if len(cs) < 260:
        return 0, None, None, None
    c = [x["close"] for x in cs]
    e50, e200 = ema(c, 50)[-1], ema(c, 200)[-1]
    return (1 if e50 > e200 else -1 if e50 < e200 else 0), c[-1], e50, e200


def analyze_breakout(sym, hz="bo"):
    """1 саат пробой + ретест (BO түшүндүрмөсү жогоруда). Сигнал акыркы ЖАБЫК 1h шам ретест шамы болгондо гана."""
    cfg = HZ.get(hz) or BO
    N, K, tol = cfg["N"], cfg["K"], cfg["tol"]
    raw = klines(sym, cfg["iv"], cfg["limit"])
    cs = done(raw, 3600)
    row = {"sym": sym, "hz": hz, "p": 0.5, "acc": 0, "bl": 0, "edge": 0, "dir": 0, "price": raw[-1]["close"], "why": "", "rule": "breakout"}
    if raw[-1]["time"] < int(time.time()) // 3600 * 3600 or cs[-1]["time"] < int(time.time()) // 3600 * 3600 - 3600:
        row["why"] = "нет свежей цены"                     # Codex 29.12: биржа эски шам берсе — кирүү баасы туура эмес болот
        row.pop("rule", None)                              # ката катары: бул саат кайра текшерилет
        return row
    if len(cs) < N + K + 60:
        row["why"] = "маалымат аз"
        return row
    Hh, Ll, C, V = [x["high"] for x in cs], [x["low"] for x in cs], [x["close"] for x in cs], [x["volume"] for x in cs]
    A = atr_series(cs)
    j = len(cs) - 1
    found, why = None, "нет пробоя (36 ч)"
    for side in (1, -1):
        for b in range(j - K, j):
            if b - N - 1 < 0 or A[b] is None:
                continue
            if side > 0:
                lv, prev = max(Hh[b - N:b]), max(Hh[b - N - 1:b - 1])
                brk = C[b] > lv and not C[b - 1] > prev
            else:
                lv, prev = min(Ll[b - N:b]), min(Ll[b - N - 1:b - 1])
                brk = C[b] < lv and not C[b - 1] < prev
            if not brk:
                continue
            why = "пробой есть, ждём ретест"
            ok = True
            for m in range(b + 1, j):                   # j'ге чейинки шамдар: деңгээлден кайтпасын, тийбесин (тийсе — ошол шамда чечилген)
                if (C[m] < lv) if side > 0 else (C[m] > lv):
                    ok = False
                    break
                if (Ll[m] <= lv + tol * A[m]) if side > 0 else (Hh[m] >= lv - tol * A[m]):
                    ok = False
                    break
            if not ok:
                continue
            if (C[j] < lv) if side > 0 else (C[j] > lv):
                why = "пробой не удержался"
                continue
            if not ((Ll[j] <= lv + tol * A[j]) if side > 0 else (Hh[j] >= lv - tol * A[j])):
                continue
            found = (side, b, lv)
            break
        if found:
            break
    if not found:
        row["why"] = why
        return row
    d, b, lv = found
    a = A[j]
    t4, c4, e50, e200 = trend4h(sym)
    row.update(level=rnd(lv), ema50_4h=e50 and rnd(e50), ema200_4h=e200 and rnd(e200))
    if t4 != d or c4 is None or ((c4 <= e50) if d > 0 else (c4 >= e50)):
        row["why"] = "тренд 4ч против"
        return row
    ax = adx(cs)
    row["adx"] = round(ax, 1)
    if ax < cfg["adx"]:
        row["why"] = "ADX 1ч < %d" % cfg["adx"]
        return row
    E = raw[-1]["close"]                                   # азыркы баа ≈ кийинки шамдын ачылышы (бэктестте ушул)
    S_ = lv - d * cfg["stop"] * a
    dist = (E - S_) * d
    if not 0.5 * a <= dist <= 4.0 * a:
        row["why"] = "цена ушла от уровня"
        return row
    base = V[max(0, b - 20):b]
    vx = V[b] / (sum(base) / len(base)) if base and sum(base) > 0 else 0
    row.update({"dir": d, "kind": "breakout", "entry": rnd(E), "zone": [rnd(E - 0.15 * dist), rnd(E + 0.15 * dist)], "sl": rnd(S_),
                "tp1": rnd(E + d * cfg["tp1"] * dist), "tp2": rnd(E + d * cfg["tp2"] * dist), "rr": [cfg["tp1"], cfg["tp2"]],
                "risk": rnd(dist), "atr": a, "late": rnd(E + d * 0.5 * dist), "rank": round(vx, 2), "vol_x": round(vx, 2),
                "t_brk": cs[b]["time"], "close_4h": rnd(c4),
                "_cs": [{k: c[k] for k in ("time", "open", "high", "low", "close")} for c in cs[-64:]]})
    return row


# ---------------------------------------------------------------- анализ
def analyze(sym, hz):
    if hz == "bo":
        return analyze_breakout(sym, hz)
    if FUT_RULE == "pullback" and hz == "short":
        return analyze_pullback(sym, hz)
    cfg = HZ[hz]
    cs = klines(sym, cfg["iv"], 500)
    if len(cs) < 200:
        return None
    ml = S.model(cs, cfg["h"])
    if not ml:
        return None
    edge, d = S.judge(ml)
    closes = [c["close"] for c in cs]
    e20, e50 = ema(closes, 20)[-1], ema(closes, 50)[-1]
    r = S.rsi(closes, 14)
    r = r[-1] if isinstance(r, list) else r
    a = atr(cs, 14)
    last = closes[-1]
    row = {"sym": sym, "hz": hz, "p": ml["p"], "acc": ml["acc"], "bl": ml["base"], "edge": edge, "dir": d, "price": last, "atr": a,
           "ema20": e20, "ema50": e50, "rsi": r, "why": ""}
    if d == 0 and a:
        # Тренд сигналы: модель тренддин өзүн «утпай» калганда (тренд күчтүү базар) — таза тренд + MACD + RSI ырастаса.
        m = [x - y for x, y in zip(ema(closes, 12), ema(closes, 26))]
        sg = ema(m, 9)
        hist, hprev = m[-1] - sg[-1], m[-2] - sg[-2]
        if last > e20 > e50 and hist > 0 and hist >= hprev and r is not None and 48 <= r <= 68 and ml["p"] >= 0.5:
            d, row["kind"] = 1, "trend"
        elif last < e20 < e50 and hist < 0 and hist <= hprev and r is not None and 32 <= r <= 52 and ml["p"] <= 0.5:
            d, row["kind"] = -1, "trend"
        row["dir"] = d
    if d == 0 or not a:
        row["why"] = "модель: сигнал жок"
        return row
    if d > 0 and not (last > e20 > e50):
        row["why"], row["dir"] = "тренд каршы (EMA)", 0
    elif d < 0 and not (last < e20 < e50):
        row["why"], row["dir"] = "тренд каршы (EMA)", 0
    elif r is not None and ((d > 0 and r >= 70) or (d < 0 and r <= 30)):
        row["why"], row["dir"] = "RSI чекте", 0
    if row["dir"] == 0:
        return row
    lb = cs[-cfg["sl_lb"]:]
    if d > 0:
        sl = min(c["low"] for c in lb) - 0.2 * a
        dist = min(max(last - sl, 1.0 * a), 3.0 * a)
        sl = last - dist
    else:
        sl = max(c["high"] for c in lb) + 0.2 * a
        dist = min(max(sl - last, 1.0 * a), 3.0 * a)
        sl = last + dist
    row.update({"entry": rnd(last), "zone": [rnd(last - 0.25 * a), rnd(last + 0.25 * a)], "sl": rnd(sl),
                "tp1": rnd(last + d * 1.5 * dist), "tp2": rnd(last + d * 3.0 * dist), "rr": [1.5, 3.0],
                "_cs": [{k: c[k] for k in ("time", "open", "high", "low", "close")} for c in cs[-64:]]})
    return row


def scan(hz, skip=()):
    rows = []
    live = contracts()
    for sym in (BO_UNIVERSE if hz == "bo" else UNIVERSE):
        if sym in skip:
            continue
        if live and sym not in live:
            rows.append({"sym": sym, "hz": hz, "dir": 0, "why": "BingX фьючерсинде жок"})
            continue
        try:
            r = analyze(sym, hz)
            if r:
                rows.append(r)
        except Exception as e:  # noqa: BLE001 — бул монета азыр жеткиликсиз
            rows.append({"sym": sym, "hz": hz, "dir": 0, "why": str(e)[:60]})
        time.sleep(0.15)
    mc = HZ[hz].get("min_conf", 0)
    for r in rows:
        if r.get("dir") and max(r["p"], 1 - r["p"]) < mc:
            r["dir"], r["why"] = 0, "ишеним %d%% < %d%%" % (round(max(r["p"], 1 - r["p"]) * 100), round(mc * 100))
    good = [r for r in rows if r.get("dir")]
    if hz == "bo":
        good.sort(key=lambda r: -r.get("rank", 0))              # бэктесттегидей: пробойдогу көлөм эң күчтүүсү биринчи
    else:
        good.sort(key=lambda r: (-abs(r["p"] - 0.5), -r["edge"]))   # эң ишенимдүүсү биринчи
    return good, rows


# ---------------------------------------------------------------- тексттер
def hold_h(tr):
    """Сигналдын мөөнөтү саат менен (tEnd − t0; эски соодалар үчүн — азыркы HZ)."""
    if tr.get("tEnd") and tr.get("t0"):
        return int(round((tr["tEnd"] - tr["t0"]) / 3600000))
    return int(round(HZ.get(tr.get("hz"), HZ.get("short", {"hold": 8 * 3600}))["hold"] / 3600))


def money(x):
    return S.money(x, False)


# ---------------------------------------------------------------- 29.12: пробой-сигнал, R статистикасы
BTX = {
    "ru": {"long": "ЛОНГ", "short": "ШОРТ", "sig": "сигнал", "entry": "Вход", "now": "сейчас", "sl": "Стоп", "tp1_do": "закрыть 50%, стоп → вход",
           "rr": "R:R 1:{a:g} / 1:{b:g} · до {h} ч (свечи 1ч)", "why": "Почему",
           "w_brk_up": "Пробой {n}-часового максимума {lv} (свеча {t}) и ретест уровня сверху",
           "w_brk_dn": "Пробой {n}-часового минимума {lv} (свеча {t}) и ретест уровня снизу",
           "w_tr_up": "Тренд 4ч вверх: EMA50 {a} выше EMA200 {b}, цена выше EMA50",
           "w_tr_dn": "Тренд 4ч вниз: EMA50 {a} ниже EMA200 {b}, цена ниже EMA50",
           "w_adx": "ADX 1ч {x} — движение сильное · объём на пробое {v}× к среднему",
           "late": "Опоздали: если цена уже {cmp} {px} — не догонять, ждать следующий сигнал", "above": "выше", "below": "ниже",
           "size": "Риск 1%: позиция = депозит × 1% ÷ {sp:.2f}% (депозит $1000 → позиция ≈ ${pos:,.0f}). Плечо уменьшает маржу, но приближает ликвидацию — она должна быть дальше стопа",
           "warn": "Не гарантия прибыли. На истории (бэктест) плюс был примерно в 4 сделках из 10, серии минусов бывают длинными — риск на сделку не больше 1–2%.",
           "open": "BingX: {c}", "reg": "Регистрация",
           "st": "📊 Статистика с {d}: сделок {n} · {w}✅ / {l}❌ · итого <b>{r:+.1f}R</b> с комиссией", "st0": "📊 Статистика новой стратегии начнётся с этого сигнала",
           "u_tp1": "🎯 <b>#{n} {s} {sd} · TP1 взят</b> (+{r1:g}R на половину позиции ≈ +{h1:g}R)", "u_tp1_do": "👉 Закрыть 50%, стоп остатка → {px} (безубыток; комиссия и проскальзывание всё равно есть)",
           "u_tp2": "🏆 <b>#{n} {s} {sd} · TP2 взят", "u_be": "↩️ <b>#{n} {s} {sd} · остаток закрыт в безубыток",
           "u_sl": "❌ <b>#{n} {s} {sd} · стоп-лосс", "u_exp_w": "⏱ <b>#{n} {s} {sd} · срок вышел, закрыто по рынку",
           "u_exp_l": "⏱ <b>#{n} {s} {sd} · срок вышел, закрыто по рынку", "plus": "ПЛЮС", "minus": "МИНУС",
           "u_res": "Итог сделки: <b>{r:+.2f}R</b> с комиссией (при риске 1% ≈ {p:+.2f}% депозита) · {dur}", "last10": "Последние {k}: {s}",
           "h": "ч", "m": "мин"},
    "kg": {"long": "ЛОНГ", "short": "ШОРТ", "sig": "сигнал", "entry": "Кирүү", "now": "азыр", "sl": "Стоп", "tp1_do": "50% жабуу, стоп → кирүү",
           "rr": "R:R 1:{a:g} / 1:{b:g} · {h} саатка чейин (1 саат шамдар)", "why": "Эмне үчүн",
           "w_brk_up": "{n} сааттык максимум {lv} бузулду ({t} шамы) жана деңгээл үстүнөн кайра текшерилди",
           "w_brk_dn": "{n} сааттык минимум {lv} бузулду ({t} шамы) жана деңгээл астынан кайра текшерилди",
           "w_tr_up": "4 саат тренди өйдө: EMA50 {a} EMA200 {b}'дөн жогору, баа EMA50'дөн жогору",
           "w_tr_dn": "4 саат тренди ылдый: EMA50 {a} EMA200 {b}'дөн төмөн, баа EMA50'дөн төмөн",
           "w_adx": "1 саат ADX {x} — кыймыл күчтүү · бузулуудагы көлөм орточодон {v}×",
           "late": "Кечиктиңизби: баа {px}'дөн {cmp} болуп калса — кууп жетпеңиз, кийинки сигналды күтүңүз", "above": "жогору", "below": "төмөн",
           "size": "Тобокелдик 1%: позиция = депозит × 1% ÷ {sp:.2f}% ($1000 депозит → позиция ≈ ${pos:,.0f}). Плечо маржаны азайтат, бирок ликвидацияны жакындатат — ал стоптон алыс болсун",
           "warn": "Пайдага кепилдик жок. Тарыхта (бэктест) 10 соодадан болжол менен 4ү плюс болгон, минустардын катары узун болушу мүмкүн — бир соодага 1–2%дан ашык тобокелдик кылбаңыз.",
           "open": "BingX: {c}", "reg": "Катталуу",
           "st": "📊 {d} бери статистика: {n} соода · {w}✅ / {l}❌ · комиссия менен жалпы <b>{r:+.1f}R</b>", "st0": "📊 Жаңы стратегиянын статистикасы ушул сигналдан башталат",
           "u_tp1": "🎯 <b>#{n} {s} {sd} · TP1 алынды</b> (позициянын жарымына +{r1:g}R ≈ +{h1:g}R)", "u_tp1_do": "👉 50% жабыңыз, калганынын стобу → {px} (безубыток; комиссия жана слиппедж баары бир бар)",
           "u_tp2": "🏆 <b>#{n} {s} {sd} · TP2 алынды", "u_be": "↩️ <b>#{n} {s} {sd} · калганы безубыток менен жабылды",
           "u_sl": "❌ <b>#{n} {s} {sd} · стоп-лосс", "u_exp_w": "⏱ <b>#{n} {s} {sd} · мөөнөт бүттү, рыноктук баа менен жабылды",
           "u_exp_l": "⏱ <b>#{n} {s} {sd} · мөөнөт бүттү, рыноктук баа менен жабылды", "plus": "ПЛЮС", "minus": "МИНУС",
           "u_res": "Сооданын жыйынтыгы: комиссия менен <b>{r:+.2f}R</b> (1% тобокелдикте ≈ депозиттин {p:+.2f}%) · {dur}", "last10": "Акыркы {k}: {s}",
           "h": "саат", "m": "мүн"},
}


def trade_r(tr, kind, px):
    """Сооданын жыйынтыгы R менен (комиссия ичинде). TP1'де 50% жабылат, калганы стоп кирүүдө: be/tp2/мөөнөт ошого жараша."""
    risk = tr.get("risk") or abs(tr["entry"] - tr["sl"]) or 1e-12
    d = 1 if tr["dir"] > 0 else -1
    mv = (px - tr["entry"]) * d / risk
    fee = FEE_RT * tr["entry"] / risk
    if kind == "sl" and tr.get("state") != "tp1":
        return round(-1.0 - fee, 3)
    if tr.get("state") == "tp1" or kind in ("tp2", "be"):
        return round(0.5 * (tr.get("rr") or [1, 2])[0] + 0.5 * mv - fee, 3)
    return round(mv - fee, 3)


def rule_hist(hist, rule="breakout"):
    return [h for h in hist or [] if h.get("rule") == rule and h.get("res") in (0, 1) and "R" in h]


def _bk(ms, fmt="%d.%m"):
    return S.datetime.fromtimestamp(ms / 1000, S.BISHKEK).strftime(fmt)


def rstats_line(hist, lang):
    L = BTX.get(lang, BTX["kg"])
    a = rule_hist(hist)
    if not a:
        return L["st0"]
    w = sum(1 for h in a if h["res"] == 1)
    return L["st"].format(d=_bk(a[0]["t0"]), n=len(a), w=w, l=len(a) - w, r=sum(h["R"] for h in a))


def _dur(ms, lang):
    L = BTX.get(lang, BTX["kg"])
    m = max(0, int(ms // 60000))
    return ("%d %s %d %s" % (m // 60, L["h"], m % 60, L["m"])) if m >= 60 else "%d %s" % (m, L["m"])


def msg_signal_bo(tr, lang):
    L, e = BTX.get(lang, BTX["kg"]), S.html.escape
    up = tr["dir"] > 0
    E, sl, t1, t2 = tr["entry"], tr["sl"], tr["tp1"], tr["tp2"]
    sp = abs(E - sl) / E * 100
    pc = lambda x: "%+.2f%%" % ((x - E) / E * 100)
    ct = (contracts() or {}).get(tr["sym"], tr["sym"] + "-USDT")
    n = tr.get("n")
    lines = ["%s <b>%s · %s</b>%s" % ("🟢" if up else "🔴", L["long" if up else "short"], e(label(tr["sym"])), (" · %s #%d" % (L["sig"], n)) if n else ""),
             "🎯 %s: <b>%s – %s</b> (%s %s)" % (L["entry"], money(tr["zone"][0]), money(tr["zone"][1]), L["now"], money(E)),
             "🛑 %s: <b>%s</b> (%s)" % (L["sl"], money(sl), pc(sl)),
             "✅ TP1: <b>%s</b> (%s) · %s" % (money(t1), pc(t1), L["tp1_do"]),
             "🏆 TP2: <b>%s</b> (%s)" % (money(t2), pc(t2)),
             "⚖️ " + L["rr"].format(a=tr["rr"][0], b=tr["rr"][1], h=hold_h(tr)),
             "📐 <b>%s</b>" % L["why"],
             "• " + L["w_brk_up" if up else "w_brk_dn"].format(n=HZ.get(tr.get("hz"), BO).get("N", 36), lv=money(tr.get("level") or E),
                                                               t=_bk(tr["t_brk"] * 1000, "%d.%m %H:%M") if tr.get("t_brk") else "—")]
    if tr.get("ema50_4h") and tr.get("ema200_4h"):
        lines.append("• " + L["w_tr_up" if up else "w_tr_dn"].format(a=money(tr["ema50_4h"]), b=money(tr["ema200_4h"])))
    if tr.get("adx") is not None:
        lines.append("• " + L["w_adx"].format(x=int(round(tr["adx"])), v=("%.1f" % tr["vol_x"]) if tr.get("vol_x") else "—"))
    if tr.get("late"):
        lines.append("⏳ " + L["late"].format(cmp=L["above" if up else "below"], px=money(tr["late"])))
    lines += ["", "💰 " + e(L["size"].format(sp=sp, pos=1000 * 0.01 / (sp / 100) if sp else 0)),
              rstats_line(tr.get("_hist") or [], lang),
              "⚠️ <i>%s</i>" % e(L["warn"])]
    ln = '📲 <a href="%s">%s</a>' % (e(BINGX_FUT_URL % ct), e(L["open"].format(c=ct)))
    ref = bingx_ref()
    if ref:
        ln += ' · <a href="%s">%s</a>' % (e(ref), e(L["reg"]))
    lines.append(ln + " · " + hashtag(tr["sym"]) + (" #s%d" % n if n else ""))
    return "\n".join(lines)


def msg_update_bo(tr, kind, price, hist, lang):
    L, e = BTX.get(lang, BTX["kg"]), S.html.escape
    up = tr["dir"] > 0
    n, s, sd = tr.get("n") or 0, e(label(tr["sym"])), L["long" if up else "short"]
    ch = (price - tr["entry"]) / tr["entry"] * 100 * (1 if up else -1)
    if kind == "tp1":
        lines = [L["u_tp1"].format(n=n, s=s, sd=sd, r1=tr["rr"][0], h1=tr["rr"][0] / 2), "%s → <b>%s</b> (%+.2f%%)" % (money(tr["entry"]), money(price), ch),
                 L["u_tp1_do"].format(px=money(tr["entry"]))]
    else:
        r = tr.get("R")
        if r is None:
            r = trade_r(tr, kind, price)
        head = L["u_" + kind].format(n=n, s=s, sd=sd) + " · %s</b>" % L["plus" if r > 0 else "minus"]   # Codex 29.12: ПЛЮС/МИНУС — R боюнча
        lines = [head, "%s → <b>%s</b> (%+.2f%%)" % (money(tr["entry"]), money(price), ch),
                 L["u_res"].format(r=r, p=r * 1.0, dur=_dur((tr.get("tClose") or time.time() * 1000) - tr["t0"], lang))]
    lines.append(rstats_line(hist, lang))
    a = rule_hist(hist)[-10:]
    if a and kind != "tp1":
        lines.append(L["last10"].format(k=len(a), s="".join("✅" if h["res"] == 1 else "❌" for h in a)))
    lines.append(hashtag(tr["sym"]) + (" #s%d" % n if n else ""))
    return "\n".join(lines)


def msg_signal(tr, lang):
    if tr.get("rule") == "breakout":
        return msg_signal_bo(tr, lang)
    L, e = TX.get(lang, TX["kg"]), S.html.escape
    up = tr["dir"] > 0
    dp = S.pct(tr["p"] if up else 1 - tr["p"])
    risk = abs(tr["entry"] - tr["sl"])
    lines = ["%s <b>%s</b>" % ("🟢" if up else "🔴", e(L["h_" + tr["hz"]])), S.LINE,
             ("💎 <b>%s</b> · %s" % (e(label(tr["sym"])), e(NAMES[tr["sym"]]))) if tr["sym"] in NAMES else "💎 <b>%s</b> · BingX" % e(label(tr["sym"])),
             "%s <b>%s</b> · %s <b>%s</b>" % ("📈" if up else "📉", e(L["long"] if up else L["short"]), e(L["prob"]), dp),
             "🔎 %s: <b>%s</b>" % ("В BingX (фьючерсы)" if lang == "ru" else "BingX'тен издөө (фьючерс)", e((contracts() or {}).get(tr["sym"], tr["sym"] + "-USDT"))),
             ] + (["📐 " + ("Трендовый вход: EMA20/50, MACD и RSI подтверждают направление" if lang == "ru" else "Тренд боюнча кирүү: EMA20/50, MACD жана RSI багытты ырастайт")] if tr.get("kind") == "trend" else []) + (
                 ["📐 " + ("Тех. анализ: тренд 1ч %s · откат к EMA50 · разворот RSI и MACD · ADX > 18 · BTC в ту же сторону · ИИ-модель согласна" % ("вверх" if up else "вниз")
                           if lang == "ru" else "Тех. анализ: 1 саат тренди %s · EMA50'гө оңдоо · RSI жана MACD бурулду · ADX > 18 · BTC ошол эле багытта · ИИ-модель макул" % ("өйдө" if up else "ылдый"))]
                 if tr.get("kind") == "pullback" else []) + [
             "🎯 %s: <b>%s – %s</b>" % (e(L["zone"]), money(tr["zone"][0]), money(tr["zone"][1])),
             "🛑 %s: <b>%s</b>" % (e(L["sl"]), money(tr["sl"])),
             "✅ %s: <b>%s</b>" % (e(L["tp1"]), money(tr["tp1"])),
             "🏆 %s: <b>%s</b>" % (e(L["tp2"]), money(tr["tp2"])),
             "⚖️ %s: 1 : %g / 1 : %g · %s %.2f%%" % (e(L["rr"]), (tr.get("rr") or [1, 2])[0], (tr.get("rr") or [1, 2])[1], e(L["sl"]).lower(), risk / tr["entry"] * 100),
             "⏱ %s" % e(L["tf_" + tr["hz"]].format(h=hold_h(tr))),
             "🧠 " + e(L["model"].format(a=S.pct(tr["acc"]), b=S.pct(tr["bl"]))),
             S.LINE, "⚙️ %s" % e(L["risk"])]
    if os.environ.get("TG_FUT_LINK", "1") != "0":       # 14.12 автор: «шилтеме BingX фьючерсине болсун» (BinoDex'тин ордуна)
        ct = (contracts() or {}).get(tr["sym"], tr["sym"] + "-USDT")
        ln = '📲 <a href="%s">%s</a>' % (e(BINGX_FUT_URL % ct), e(L["open_fut"].format(c=ct)))
        ref = bingx_ref()
        if ref:
            ln += ' · <a href="%s">%s</a>' % (e(ref), e(L["reg_bx"]))
        lines.append(ln)
    lines.append(hashtag(tr["sym"]))
    return "\n".join(lines)


BINGX_FUT_URL = "https://bingx.com/ru/perpetual/%s"
_REF = {"t": 0, "u": ""}


def bingx_ref():
    """Автордун BingX рефкасы: боттун өзүнүкү (tg_signals.BOT_REF_URLS) же сайттын config.js'индеги BINGX_REF_URL."""
    if time.time() - _REF["t"] > 600:
        u = (S.BOT_REF_URLS.get("bingx") or "").strip()
        if not u:
            try:
                with open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "site", "assets", "js", "config.js"), encoding="utf-8") as f:
                    m = re.search(r'BINGX_REF_URL\s*:\s*"(https://[^"]+)"', f.read())
                u = m.group(1) if m else ""
            except OSError:
                u = ""
        _REF.update(t=time.time(), u=u if u.startswith("https://") else "")
    return _REF["u"]


# 15.12 автор: «эсепти 00дөн баштап статистика жүргүз» — жаңы стратегия (стоп 3 ATR, TP 1R/2R, 24 с) 15.12 00:00 (Бишкек) кийин
# ачылган соодалар гана эсептелет. Мурдагыдай бардыгын эсептөө: TG_FUT_STATS_FROM=0. Башка күн: TG_FUT_STATS_FROM=2026-12-20
def _stats_from():
    v = (os.environ.get("TG_FUT_STATS_FROM") or "2026-12-15").strip()
    if v == "0":
        return 0, ""
    try:
        y, m, d = [int(x) for x in v.split("-")]
        return int((datetime.datetime(y, m, d) - datetime.timedelta(hours=6) - datetime.datetime(1970, 1, 1)).total_seconds() * 1000), "%02d.%02d" % (d, m)
    except ValueError:
        return 0, ""


def stats(hist, lang):
    if FUT_RULE == "breakout":                       # 29.12: жаңы стратегиянын статистикасы R менен, биринчи сигналынан бери
        return re.sub(r"</?b>", "", rstats_line(hist, lang))[2:].strip()
    L = TX.get(lang, TX["kg"])
    t_from, d = _stats_from()
    a = [h for h in hist if h.get("res") in (0, 1) and h.get("t0", 0) >= t_from][-50:]
    if not a:
        return None
    w = sum(1 for h in a if h["res"] == 1)
    if not d:
        if len(a) < 10:
            return L["stats_few"].split(" (")[0] + ": " + L["stats_few"].split(": ", 1)[1].format(w=w, l=len(a) - w)
        return L["stats"].replace(" ({d} бери, ", " (").replace(" (с {d}, ", " (").format(n=len(a), w=w, l=len(a) - w, pc=int(round(w / len(a) * 100)))
    if len(a) < 10:
        return L["stats_few"].format(d=d, w=w, l=len(a) - w)
    return L["stats"].format(d=d, n=len(a), w=w, l=len(a) - w, pc=int(round(w / len(a) * 100)))


STALE_MS = 15 * 60000
PANEL = {
    "kg": {"stale": "⚠️ Акыркы текшерүү {t} болгон. Баасын биржадан караңыз.", "head": "📈 <b>BingX фьючерс сигналдары</b>", "open": "Азыр ачык: <b>{n}</b>", "none": "Азыр ачык сигнал жок. Бот алсыз сигнал бербейт — ылайыктуу учурду күтөт.",
           "last": "Акыркы жыйынтыктар:", "wait": "📊 Статистика жаңы башталды: жабылган сигнал азырынча жок.", "entry": "кирүү", "tp1": "TP1 алынды, стоп — кирүү баасында",
           "note": "Мурунку жыйынтык келечекти кепилдебейт. Фьючерсте акчаны жоготуп алса болот.", "all": "Фьючерс ({d}): {n} · плюс {w} · минус {l}", "from": "{d} бери", "lastn": "акыркы", "any": "баары"},
    "ru": {"stale": "⚠️ Последняя проверка была {t}. Цену смотрите на бирже.", "head": "📈 <b>Сигналы по фьючерсам BingX</b>", "open": "Сейчас открыто: <b>{n}</b>", "none": "Сейчас открытых сигналов нет. Слабых сигналов бот не даёт, ждёт подходящий момент.",
           "last": "Последние результаты:", "wait": "📊 Статистика только началась: закрытых сигналов пока нет.", "entry": "вход", "tp1": "TP1 взят, стоп на цене входа",
           "note": "Прошлые результаты не гарантируют будущих. На фьючерсах можно потерять деньги.", "all": "Закрыто ({d}): {n} · плюс {w} · минус {l}", "from": "с {d}", "lastn": "последние", "any": "всего"},
}


HIST_MAX = 1000                                          # базада сакталган акыркы соодалар (29.12: 200 → 1000 — айлык/жалпы статистика үчүн)


def _side(tr, L):
    return ("🟢 " if tr["dir"] > 0 else "🔴 ") + L["long" if tr["dir"] > 0 else "short"].split(" (")[0]


def live_stop(tr):
    """Азыр иштеп турган стоп: TP1'ден кийин — кирүү баасы (Desk.follow ушуну менен текшерет)."""
    return tr["entry"] if tr.get("state") == "tp1" else tr["sl"]


def closed(st):
    """Статистикага кирген жабык соодалар: stats() менен бир эле эсеп."""
    if FUT_RULE == "breakout":
        return rule_hist((st or {}).get("hist"))
    t_from, _ = _stats_from()
    return [h for h in (st or {}).get("hist") or [] if h.get("res") in (0, 1) and h.get("t0", 0) >= t_from]


def panel(st, lang, full=True, last=5):
    """⭐ Сигналдар бөлүмү: ачык соодалар (доступ барларга гана), акыркы жыйынтыктар (плюс да, минус да) жана чыныгы статистика."""
    lang = lang if lang in TX else "kg"
    L, P, e = TX[lang], PANEL[lang], S.html.escape
    st = st or {}
    lines = [P["head"]]
    if full:
        op = st.get("open") or []
        lines += ["", P["open"].format(n=len(op)) if op else P["none"]]
        for tr in op[-3:]:
            lines.append("%s <b>%s</b> · %s %s\n   🛑 %s · ✅ %s · 🏆 %s%s" % (
                _side(tr, L), e(label(tr["sym"])), P["entry"], money(tr["entry"]), money(live_stop(tr)), money(tr["tp1"]), money(tr["tp2"]),
                "\n   🎯 " + P["tp1"] if tr.get("state") == "tp1" else ""))
        seen = min([tr.get("chk") or tr.get("t0") or 0 for tr in op] or [0])
        if op and time.time() * 1000 - seen > STALE_MS:      # байкоо токтоп калса эски маалыматты «азыр» деп көрсөтпөйбүз
            lines.append(P["stale"].format(t=S.datetime.fromtimestamp(seen / 1000, S.BISHKEK).strftime("%d.%m %H:%M")))
    a = closed(st)
    if a:
        lines += ["", P["last"]]
        for h in reversed(a[-last:]):
            ch = (h["exit"] - h["entry"]) / h["entry"] * 100 * (1 if h["dir"] > 0 else -1)
            # TP1 алынып, калганы кирүү баасында жабылса — «+0.00%» эмес, «TP1»
            res = ("%+.2fR" % h["R"]) if "R" in h else "TP1" if h.get("state") == "be" or ("state" not in h and h["res"] == 1 and h["exit"] == h["entry"]) else "%+.2f%%" % ch
            lines.append("%s %s%s · %s · %s" % ("✅" if h["res"] == 1 else "❌", ("#%d " % h["n"]) if h.get("n") else "", e(label(h["sym"])),
                                                L["long" if h["dir"] > 0 else "short"].split(" (")[0], res))
    s = stats(st.get("hist") or [], lang)
    lines += ["", ("📊 <b>%s</b>" % e(s)) if s else P["wait"], "", "<i>%s</i>" % P["note"]]
    return "\n".join(lines)


def admin_stats(st, lang):
    """ADMIN PANEL үчүн кыска сап: ачык + бардык мезгил."""
    lang = lang if lang in TX else "kg"
    a, d, P = closed(st), _stats_from()[1], PANEL[lang]
    w = sum(1 for h in a if h["res"] == 1)
    if FUT_RULE == "breakout":
        d = _bk(a[0]["t0"]) if a else ""
    per = P["lastn"] if len((st or {}).get("hist") or []) >= HIST_MAX else P["from"].format(d=d) if d else P["any"]   # эскиси өчкөндөн кийин «баары» дебейбиз
    return "📈 " + P["open"].format(n=len((st or {}).get("open") or [])) + "\n📊 " + (
        P["all"].format(d=per, n=len(a), w=w, l=len(a) - w) + (" · %d%%" % int(round(w / len(a) * 100)) if len(a) >= 10 else "")
        + (" · %+.1fR" % sum(h["R"] for h in a) if a and all("R" in h for h in a) else "") if a else P["wait"][2:])


def msg_update(tr, kind, price, hist, lang):
    if tr.get("rule") == "breakout":
        return msg_update_bo(tr, kind, price, hist, lang)
    L, e = TX.get(lang, TX["kg"]), S.html.escape
    up = tr["dir"] > 0
    ch = (price - tr["entry"]) / tr["entry"] * 100 * (1 if up else -1)
    lines = ["%s" % e(L["r_" + kind]), "<b>%s</b> · %s · %s" % (e(label(tr["sym"])), e(L["long"] if up else L["short"]), e(L["h_" + tr["hz"]].split("·")[-1].strip())),
             "%s → <b>%s</b> (%+.2f%%)" % (money(tr["entry"]), money(price), ch)]
    if kind != "tp1":
        s = stats(hist, lang)
        if s:
            lines.append("📊 " + e(s))
    lines.append(hashtag(tr["sym"]))
    return "\n".join(lines)


# ---------------------------------------------------------------- соодаларды жүргүзүү
class Desk:
    """Ачык фьючерс соодалары: state = {"open": [...], "hist": [...], "last_scan": {hz: ts}, "day": {date: {hz: n}}}.
    publish(kind, tr, extra) — сигнал/жаңыртууну каналга жиберүү (tg_bot тарабынан берилет)."""

    def __init__(self, load, save, publish, log=print):
        self.load, self.save, self.publish, self.log = load, save, publish, log
        self.st = load() or {}
        for k, v in (("open", []), ("hist", []), ("last_scan", {}), ("day", {})):
            self.st.setdefault(k, v)

    def tick(self, new=True):
        """new=False (сигналдар тыныгууда): жаңы сигнал жок, бирок ачык соодалар аягына чейин байкалат — минустар да статистикага түшсүн."""
        now = time.time()
        self.follow(now)
        if not new:
            return
        today = time.strftime("%Y-%m-%d", time.gmtime(now + 6 * 3600))
        cnt = self.st["day"].setdefault(today, {})
        for k in list(self.st["day"]):
            if k != today:
                del self.st["day"][k]
        for hz, cfg in HZ.items():
            if now - self.st["last_scan"].get(hz, 0) < cfg["every"] or cnt.get(hz, 0) >= cfg["max_day"]:
                continue
            if hz == "bo":
                bar = int(now // 3600)                       # 1h шам жабылгандан кийин бир жолу гана, late_min мүнөттөн кечикпей
                if self.st["last_scan"].get("bo_bar") == bar or now % 3600 < 60:
                    continue
                if now % 3600 > cfg["late_min"] * 60 or len(self.st["open"]) >= cfg["max_open"]:   # Codex 29.12: бардык ачык соодалар (эски эреженики да)
                    self.st["last_scan"]["bo_bar"] = bar
                    self.save(self.st)
                    continue
            sent = [t.get("t0", 0) for t in self.st["open"]] + [h.get("t0", 0) for h in self.st["hist"]]
            if FUT_RULE == "pullback" and sent and now * 1000 - max(sent) < GAP_MS:
                continue                                  # 2 саатта бир сигналдан ашпайт (түн ортосундагы 4 сигнал топтолбосун)
            self.st["last_scan"][hz] = now
            busy = {t["sym"] for t in self.st["open"] if t["hz"] == hz or hz == "bo"}
            if FUT_RULE in ("pullback", "breakout"):
                busy |= {h["sym"] for h in self.st["hist"] if now * 1000 - h.get("tClose", 0) < SAME_SYM_MS}
            good, rows = scan(hz, busy)
            if hz == "bo":
                if not any(r.get("rule") for r in rows):      # Codex 29.12: биржа жооп берген жок — саат жоголбосун, кийинки тикте кайра
                    self.save(self.st)
                    continue
                self.st["last_scan"]["bo_bar"] = int(now // 3600)
            if FUT_RULE == "pullback":                    # бир багытта бир эле ачык соода: альттар чогуу кыймылдайт, чогуу минуска кетпесин
                dirs = {t["dir"] for t in self.st["open"]}
                good = [g for g in good if g["dir"] not in dirs]
            if good:
                tr = good[0]
                tr["id"], tr["t0"], tr["tEnd"], tr["state"] = int(now * 1000), int(now * 1000), int((now + cfg["hold"]) * 1000), "open"
                cs = tr.pop("_cs", None)
                if tr.get("rule") == "breakout":
                    self.st["seq"] = int(self.st.get("seq") or 0) + 1
                    tr["n"] = self.st["seq"]
                self.st["open"].append(tr)                    # Codex 29.12: адегенде сактайбыз, анан жөнөтөбүз — кайра күйгөндө кайталанбасын
                cnt[hz] = cnt.get(hz, 0) + 1
                self.save(self.st)
                tr["_hist"] = self.st["hist"]                 # билдирүүдөгү статистика сабы үчүн гана, сакталбайт
                try:
                    ok = self.publish("signal", tr, {"cs": cs})
                finally:
                    tr.pop("_hist", None)
                if ok is False and tr.get("rule") == "breakout":   # топко жеткен жок — статистикага кирбейт (көрбөгөн сигнал эсептелбейт)
                    self.st["open"].remove(tr)
                    self.log("фьючерс сигнал #%s топко жеткен жок — эсепке алынбайт" % tr.get("n"))
                else:
                    self.log("фьючерс сигнал: %s %s %s p=%.2f%s" % (hz, tr["sym"], "LONG" if tr["dir"] > 0 else "SHORT", tr["p"], (" #%d" % tr["n"]) if tr.get("n") else ""))
            self.save(self.st)

    def follow(self, now):
        """TP/SL текшерүү — ЖАБЫК 1 мүнөттүк шамдардын high/low'у боюнча, ар бир шам бир жолу гана (Codex 29.12):
        кирүүдөн мурунку шам эсепке кирбейт, TP1'ден кийин ошол эле шам кайра окулбайт, мөөнөттөн кийинки шамдар саналбайт."""
        changed = False
        for tr in list(self.st["open"]):
            try:
                gone = (now * 1000 - tr.get("chk", tr["t0"])) / 60000          # бот өчүп турган убакытты да толук текшеребиз
                cs = done(klines(tr["sym"], "1m", int(max(300, min(6000, gone + 10)))), 60)
            except Exception:  # noqa: BLE001
                continue
            end_s = tr["tEnd"] / 1000
            if tr.get("bar") is not None:
                last = tr["bar"]
            elif tr.get("chk") and tr.get("rule") != "breakout":           # эски соодалар: мурункудай акыркы текшерүүнүн мүнөтүнөн
                last = tr["chk"] // 1000 // 60 * 60 - 61
            else:
                last = -(-tr["t0"] // 60000) * 60 - 1                         # кирүүдөн кийинки биринчи толук мүнөт
            new = [c for c in cs if last < c["time"] and c["time"] + 60 <= end_s]
            up = tr["dir"] > 0
            fin = None
            for c in new:
                hi, lo = c["high"], c["low"]
                stop = live_stop(tr)
                hit_sl = lo <= stop if up else hi >= stop
                hit_tp1 = hi >= tr["tp1"] if up else lo <= tr["tp1"]
                hit_tp2 = hi >= tr["tp2"] if up else lo <= tr["tp2"]
                tr["bar"] = c["time"]
                if hit_sl:                                        # бир шамда экөө тең болсо — эң жаман жыйынтык (чынчыл)
                    fin = ("be", tr["entry"]) if tr["state"] == "tp1" else ("sl", tr["sl"])
                    break
                if tr["state"] == "open" and hit_tp1:
                    tr["state"], tr["t_tp1"] = "tp1", c["time"] * 1000
                    tr["chk"] = int(now * 1000)
                    self.save(self.st)                            # адегенде сактайбыз — кайра күйсө TP1 кайталанбайт
                    self.publish("update", tr, {"kind": "tp1", "price": tr["tp1"], "hist": self.st["hist"]})
                    changed = True
                if tr["state"] == "tp1" and hit_tp2:
                    fin = ("tp2", tr["tp2"])
                    break
            tr["chk"] = int(now * 1000)
            if not fin and now * 1000 >= tr["tEnd"]:
                inside = [c for c in cs if c["time"] + 60 <= end_s]            # мөөнөт чегиндеги баа менен жабабыз
                if inside or cs:
                    px = (inside or cs)[-1]["close"]
                    gain = (px - tr["entry"]) * (1 if up else -1)
                    fin = ("exp_w" if gain > 0 or tr["state"] == "tp1" else "exp_l", px)
            if fin:
                kind, px = fin
                if tr.get("rule") == "breakout":                          # 29.12: плюс/минус — R'дин белгиси боюнча (комиссия ичинде)
                    tr["R"] = trade_r(tr, kind, px)
                    tr["res"] = 1 if tr["R"] > 0 else 0
                    if kind.startswith("exp"):
                        kind = "exp_w" if tr["res"] else "exp_l"
                else:
                    tr["res"] = 0 if kind in ("sl", "exp_l") else 1       # «be» — TP1 алынгандан кийин: пайда бар
                tr["exit"], tr["state"] = px, kind
                tr["tClose"] = int(min(now * 1000, tr["tEnd"])) if kind.startswith("exp") else int((tr.get("bar", now) + 60) * 1000)
                self.st["open"].remove(tr)
                keep = ("id", "sym", "hz", "dir", "entry", "exit", "res", "t0", "tClose", "state", "n", "sl", "risk", "rr", "rule", "R")
                self.st["hist"] = (self.st["hist"] + [{k: tr[k] for k in keep if k in tr}])[-HIST_MAX:]
                self.save(self.st)                                # адегенде сактайбыз, анан жөнөтөбүз
                self.publish("update", tr, {"kind": kind, "price": px, "hist": self.st["hist"]})
            changed = True
        if changed:
            self.save(self.st)


if __name__ == "__main__":
    if "--scan" in sys.argv:
        try:
            sys.stdout.reconfigure(encoding="utf-8")
        except Exception:  # noqa: BLE001
            pass
        for hz in HZ:
            good, rows = scan(hz)
            print("\n=== %s ===" % hz)
            for r in rows:
                print("  %-5s %s p=%s edge=%s %s" % (r["sym"], {1: "LONG", -1: "SHORT", 0: "  - "}[r.get("dir", 0)],
                                                     ("%.2f" % r["p"]) if "p" in r else "-", ("%+.1f" % (r["edge"] * 100)) if "edge" in r else "-", r.get("why", "")))
            if good:
                print(msg_signal(good[0], "ru"))
    else:
        print(__doc__)

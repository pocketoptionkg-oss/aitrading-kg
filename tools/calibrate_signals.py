"""Сигналдарды күн сайын текшерүү / Ежедневная walk-forward калибровка сигналов ИИ-анализатора.

    python tools/calibrate_signals.py                  # всё: 30 форекс-пар × 7 экспираций + 14 крипто (BingX ⭐) → calib.json
    python tools/calibrate_signals.py --only EURUSD,BTC --out D:/tmp/c.json   # отладка
    python tools/calibrate_signals.py --exact          # медленный путь: tg_signals.model() на каждой точке (аудит)

Что делает. Для каждой связки «пара × экспирация» прогоняет ТУ ЖЕ модель, что и сайт (ai-engine.js → model(),
ai-analyst.js → judge()), по истории свечей шаг за шагом (walk-forward): в момент t модель видит только последние
W свечей до t включительно, даёт p / acc / base; потом сверяем со свечой t+h. Первые 2/3 точек — выбор порога
уверенности thr, последние 1/3 — честная проверка вне выборки (OOS). Результат → site/assets/data/calib.json:
    {"v":1,"updated":..,"method":..,"fx":{"EURUSD":{"3":{n,hit,lo,thr,st,ok,days,from,to},..},..},"bx":{"BTC":{"60":{..}},..}}
    n   — сколько проверенных сигналов (OOS) накоплено за последние 28 дней;  hit — доля верных;  lo — нижняя граница
          Уилсона 95%;  thr — минимальная уверенность сегодняшнего прогона (p ≥ thr ▲ / p ≤ 1−thr ▼);
    st  — решение автора (14.12): "weak" — n ≥ 10 и hit ≤ 50% → сайт ПРЯЧЕТ сигнал (ok = false);
          "good" — n ≥ 10 и hit > 50% → сайт показывает сигнал с этой цифрой и берёт thr;
          "few"  — n < 10 → сигнал показывается с пометкой «мало проверенных сигналов: n» (порог сайта 0.55);
    days — за сколько дней накоплено; from/to — первый и последний день (UTC). При n = 0: hit = 0, lo = 0, st = "few".
Накопление (calib_hist.json рядом): по каждой связке хранится {день UTC: [сигналов, верных]} OOS-участка. Полный день,
однажды записанный, больше не меняется («как было на тот момент»); первый (неполный) день OOS-участка и дни, где ещё
есть точки без исхода (день последней проверяемой точки и позже: у 240 мин в прогон 01:00 UTC это вчера — решения 22:00
и 23:00 ещё без исхода), не записываются, но входят в сегодняшний подсчёт. Храним 28 дней. Если calib_hist.json не
читается — calib.json не трогаем (иначе слабые связки по одному сегодняшнему дню снова стали бы «few» и показались бы):
скрипт выходит с кодом 3, сайт сам перестаёт верить calib.json старше 8 дней. Так n растёт день за днём, особенно у 1m
(Yahoo даёт всего 7 дней истории), и фильтр со временем точнее.

Модель. Берётся из tools/tg_signals.py (построчный порт ai-engine.js, сверяется с JS: tg_signals.py --compare-js).
Импорт tg_signals безопасен: только константы/функции, без сети, секретов и запуска бота (main() под __main__).
Для скорости признаки считаются один раз на всю историю там, где они не зависят от начала окна (доходности, std,
high-low), а RSI/SMA (зависят от начала окна) — функциями tg_signals.rsi/sma на каждом окне; scaler — последовательные
суммы (np.cumsum) как в tg_signals.scaler; обучение — tg_signals.train_np, прогноз — tg_signals.pred. Это та же
арифметика; в каждой связке одна точка дополнительно пересчитывается «в лоб» через tg_signals.model() и сравнивается
(если расхождение — скрипт падает и calib.json не трогает). Если edge ≤ 1 п.п., p не влияет на решение (dir = 0),
поэтому вторая модель (на всех данных) в таких точках не обучается (~80% точек) — результат тот же, быстрее.

Окна W (сколько свечей модель видит на сайте; сайт берёт Yahoo через functions/api/fx.js):
    1m  range=1d  — Yahoo отдаёт свечи с 00:00 UTC текущего дня: от 0 до ~1400 за день, в среднем ~720
                    (и Kraken для 7 мажоров отдаёт ровно 720) → W = 720;
    5m  range=5d  — 4–5 торговых дней: 1150–1440 (в выходные 1422) → W = 1300;
    15m range=5d  — 380–480 (в выходные 474) → W = 430;
    60m range=1mo — ~21–22 торговых дня: 500–528 → W = 500.
    Металлы (GC=F, SI=F — фьючерсы, у Yahoo короче сессия и есть пустые строки): 5m ~1030, 15m ~345, 60m ~435.
    Крипто (⭐ BingX на сайте): Binance 1h, limit=1000 → W = 1000, горизонт 1 свеча (ключ "60"), ▲ и ▼.
История: Yahoo 1m — 7d, 5m/15m — 60d, 60m — 6mo; Binance 1h — ~4000 свечей (data-api.binance.vision, т.к. из США
api.binance.com закрыт). Незакрытая последняя свеча и строки вне сетки интервала (у фьючерсов Yahoo в конце
сессии добавляет «огрызок», напр. 21:59 на 60m) отбрасываются.

Точки решения: от первого полного окна до конца, шаг = max(h, s), s подобран так, чтобы точек было ~POINTS (250),
то есть исходы не перекрываются. Пропускаются: ничьи (close[t+h] == close[t]), исходы через разрыв рынка
(время между t и t+h больше 2×h свечей — дыры в данных) и, как на сайте (ai-engine.js closedWithin → сигнала нет),
решения, у которых рынок закрыт хоть в какой-то момент от решения до экспирации: Forex и металлы — пятница 17:00 →
воскресенье 17:00 (Нью-Йорк), металлы ещё ежедневно 17:00–18:00 (пауза CME; на 60m она убирает ровно одну свечу,
и правило 2×h её не ловит).

Ограничения (честно): котировки Yahoo ≠ котировки брокера, объём у всех валютных свечей (и у металлов GC=F/SI=F)
обнуляется — как на сайте; 1m EURUSD у Yahoo грубый (половина соседних закрытий равны). Сайт берёт свечи сначала с Yahoo
(/api/fx), как здесь; если Yahoo не ответил или дал < 120 свечей (1m в 00:00–02:00 UTC) и данные пришли с
Kraken/Binance — calib.json к ним не применяется;
на сайте последняя свеча незакрытая, здесь решение — по закрытию свечи. Модель даёт сигнал редко (~10% точек),
поэтому на OOS-участке (~80 точек) обычно 0–25 сигналов за прогон — отсюда накопление по дням; даже при n ≈ 20
hit > 50% случается и у связки без преимущества (≈ как монетка), lo (нижняя граница) почти всегда < 50%.
Больше точек (--points 750) даёт больше n, но ~3× дольше. Время: ~700 CPU-с при 250 точках (i5-14400F).
"""
import os

# BLAS в одном потоке на процесс: матрицы маленькие, а процессов несколько (иначе потоки мешают друг другу)
for _k in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ.setdefault(_k, "1")

import argparse
import ast
import json
import math
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from multiprocessing import Pool
from zoneinfo import ZoneInfo   # на Windows нужен пакет tzdata (requirements.txt); в Linux — системная база

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import tg_signals as M  # noqa: E402 — модель сайта (features/rsi/sma/scaler/train_np/pred/model/live_interval)

np = M.np
OUT = os.path.join(ROOT, "site", "assets", "data", "calib.json")
HIST_OUT = os.path.join(ROOT, "site", "assets", "data", "calib_hist.json")   # ежедневный коммит добавляет site/assets/data/
UPDATE_BINGX = os.path.join(HERE, "update_bingx.py")
UA = "Mozilla/5.0 (site data updater)"
YAHOO_HOSTS = ["https://query1.finance.yahoo.com", "https://query2.finance.yahoo.com"]
BINANCE_HOSTS = ["https://data-api.binance.vision", "https://api.binance.com"]

EXPS = [3, 5, 15, 30, 60, 120, 240]                     # экспирации сайта, мин → M.live_interval → (свеча, горизонт)
IV_NAME = {1: "1m", 5: "5m", 15: "15m", 60: "60m"}
HIST = {1: "7d", 5: "60d", 15: "60d", 60: "6mo"}        # сколько истории даёт Yahoo на интервал
WIN_FX = {1: 720, 5: 1300, 15: 430, 60: 500}             # окно модели на сайте (см. docstring)
WIN_METAL = {1: 720, 5: 1030, 15: 345, 60: 435}
METALS = {"GC=F", "SI=F"}
BX = ["BTC", "ETH", "SOL", "XRP", "BNB", "DOGE", "ADA", "AVAX", "LINK", "SUI", "NEAR", "TAO", "FET", "PEPE"]   # POP без TON/PAXG
BX_WIN, BX_BARS, BX_H = 1000, 4000, 1

THRS = [0.55, 0.57, 0.60, 0.63, 0.66]
LOWER = {t: round(1 - t, 10) for t in THRS}             # 0.45 ровно как литерал в judge() сайта
EDGE = 0.01
POINTS = 250              # целевое число точек решения на связку (120–250)
MIN_POINTS = 90           # меньше — связка пропускается (OOS < 30 точек)
SEL_MIN = 15              # мин. сигналов на участке выбора, чтобы порог считался
ST_N, ST_HIT = 10, 0.5     # st: weak — n ≥ 10 и hit ≤ 50% (прячем), good — n ≥ 10 и hit > 50%, few — n < 10
HIST_DAYS = 28            # сколько дней хранится в calib_hist.json
MIN_SHARE = 0.2           # если записано < 20% ожидаемых связок — ошибка, calib.json не трогаем
Z = 1.96


# ----------------------------------------------------------------------------------------------------------------
#  Список пар: FX_PAIRS из update_bingx.py читается через ast (без импорта и без выполнения кода)
# ----------------------------------------------------------------------------------------------------------------
def fx_pairs():
    with open(UPDATE_BINGX, encoding="utf-8") as f:
        tree = ast.parse(f.read(), UPDATE_BINGX)
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "FX_PAIRS" for t in node.targets):
            rows = ast.literal_eval(node.value)
            return [(r[0], r[2]) for r in rows]
    raise RuntimeError("FX_PAIRS not found in update_bingx.py")


# ----------------------------------------------------------------------------------------------------------------
#  Данные
# ----------------------------------------------------------------------------------------------------------------
def get_json(url, timeout=20, deadline=45):
    """deadline — на весь ответ: медленная «струйка» (бывает у Yahoo) обрывается и уходит на повтор/зеркало."""
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json"})
    t0, buf = time.time(), bytearray()
    with urllib.request.urlopen(req, timeout=timeout) as r:
        while True:
            chunk = r.read(1 << 16)
            if not chunk:
                break
            buf += chunk
            if time.time() - t0 > deadline:
                raise TimeoutError("slow download: %d KB in %.0f s" % (len(buf) // 1024, time.time() - t0))
    return json.loads(buf.decode("utf-8"))


def get_retry(urls, tries=4, pause=0.3):
    """Несколько попыток с паузой 2/5/10 с, по очереди по зеркалам. Между запросами — небольшая пауза (вежливо)."""
    err = None
    for k in range(tries):
        url = urls[k % len(urls)]
        try:
            j = get_json(url)
            time.sleep(pause)
            return j
        except urllib.error.HTTPError as e:
            err = e
            if e.code in (400, 404):
                break
        except Exception as e:  # noqa: BLE001 — сеть/таймаут/плохой JSON → повтор
            err = e
        if k + 1 < tries:
            print("retry %d: %s (%s)" % (k + 1, url.split("?")[0], err), flush=True)
            time.sleep((2, 5, 10, 15)[min(k, 3)])
    raise RuntimeError("fetch failed: %s" % err)


def yahoo_hist(ysym, iv):
    path = "/v8/finance/chart/%s?interval=%s&range=%s" % (urllib.parse.quote(ysym, safe=""), IV_NAME[iv], HIST[iv])
    j = get_retry([h + path for h in YAHOO_HOSTS])
    res = ((j.get("chart") or {}).get("result") or [None])[0]
    if not res or not res.get("timestamp"):
        raise RuntimeError("no data")
    q = res["indicators"]["quote"][0]
    vol = q.get("volume") or [0] * len(res["timestamp"])
    rows, last_t = [], -1
    for t, o, h, l, c, v in zip(res["timestamp"], q["open"], q["high"], q["low"], q["close"], vol):
        if None in (o, h, l, c) or t <= last_t:          # как fx.js: строки с пустыми OHLC выбрасываются
            continue
        rows.append((int(t), o, h, l, c, v or 0))
        last_t = t
    while rows and rows[-1][0] + iv * 60 > time.time():  # незакрытая свеча
        rows.pop()
    return rows


def binance_hist(base):
    """Binance 1h, ~BX_BARS свечей постранично назад. Объём — quote volume r[7], как на сайте."""
    sym, out, end = base + "USDT", {}, None
    for _ in range(BX_BARS // 1000 + 2):                  # страниц не больше, чем нужно (без бесконечного цикла)
        if len(out) >= BX_BARS:
            break
        q = "/api/v3/klines?symbol=%s&interval=1h&limit=1000" % sym + ("&endTime=%d" % end if end else "")
        k = get_retry([h + q for h in BINANCE_HOSTS], pause=0.15)
        if not isinstance(k, list) or not k:
            break
        before = len(out)
        for r in k:
            out[int(r[0])] = r
        first = min(int(r[0]) for r in k)
        if len(k) < 1000 or len(out) == before:
            break
        end = first - 1
    now_ms = time.time() * 1000
    rows = []
    for t in sorted(out):
        r = out[t]
        if int(r[6]) >= now_ms:                           # незакрытая свеча
            continue
        rows.append((t // 1000, float(r[1]), float(r[2]), float(r[3]), float(r[4]), float(r[7])))
    return rows[-BX_BARS:]


def fetch(kind, sym, iv, cache=""):
    """(rows, секунды). cache — папка для локальных повторов (отладка/замер без сети); в CI не используется."""
    t0 = time.time()
    fn = os.path.join(cache, "%s_%s_%s.json" % (kind, sym.replace("=", "_"), iv)) if cache else ""
    if fn and os.path.exists(fn):
        with open(fn, encoding="utf-8") as f:
            rows = [tuple(r) for r in json.load(f)]
    else:
        rows = binance_hist(sym) if kind == "bx" else yahoo_hist(sym, iv)
        if fn and rows:
            os.makedirs(cache, exist_ok=True)
            with open(fn, "w", encoding="utf-8") as f:
                json.dump(rows, f, separators=(",", ":"))
    # Только свечи на сетке интервала: Yahoo в конце сессии фьючерсов добавляет «огрызок» (напр. 21:59 на 60m)
    rows = [r for r in rows if r[0] % (iv * 60) == 0]
    if kind == "fx":
        # Сайт (ai-engine.js liveFX) обнуляет объём у ВСЕХ валютных свечей, включая металлы (у GC=F/SI=F он есть) —
        # проверяем ровно ту модель, что работает на сайте (и для старых файлов --cache тоже).
        rows = [tuple(r[:5]) + (0,) for r in rows]
    return rows, time.time() - t0


# ----------------------------------------------------------------------------------------------------------------
#  Модель сайта на окне (быстрый путь, та же арифметика, что tg_signals.model)
# ----------------------------------------------------------------------------------------------------------------
KV0 = math.log((0 + 1e-9) / (1 + 1e-9))                   # признак объёма, когда объёма нет (форекс у Yahoo)


def precompute(C, H, L, V, h):
    """То, что не зависит от начала окна: совпадает побитно с тем, что features() считает внутри окна (t ≥ 50)."""
    N = len(C)
    R = [0.0] * N
    F1, F2, SD, HL = [0.0] * N, [0.0] * N, [0.0] * N, [0.0] * N
    pos = [x > 0 for x in C]                              # окна с close ≤ 0 отбрасываются (features() → None)
    for i in range(1, N):
        if pos[i] and pos[i - 1]:
            R[i] = math.log(C[i] / C[i - 1])
    for t in range(N):
        if not pos[t]:
            continue
        if t >= 3 and pos[t - 3]:
            F1[t] = math.log(C[t] / C[t - 3])
        if t >= 12 and pos[t - 12]:
            F2[t] = math.log(C[t] / C[t - 12])
        HL[t] = (H[t] - L[t]) / C[t]
        if t >= 19:
            m = 0.0
            for i in range(t - 19, t + 1):
                m += R[i]
            m /= 20
            q = 0.0
            for j in range(t - 19, t + 1):
                q += (R[j] - m) * (R[j] - m)
            SD[t] = math.sqrt(q / 19)
    bad = [0] * (N + 1)                                   # префиксные счётчики: close ≤ 0 и нулевой объём
    vz = [0] * (N + 1)
    for i in range(N):
        bad[i + 1] = bad[i] + (0 if C[i] > 0 else 1)
        vz[i + 1] = vz[i] + (1 if V[i] == 0 else 0)
    Ca = np.array(C, dtype=float)
    neq = np.zeros(N, dtype=bool)
    upv = np.zeros(N, dtype=float)
    if N > h:
        neq[:N - h] = Ca[h:] != Ca[:N - h]
        upv[:N - h] = (Ca[h:] > Ca[:N - h]).astype(float)
    return {"C": Ca, "Cl": C, "Vl": V, "R": np.array(R), "F1": np.array(F1), "F2": np.array(F2), "SD": np.array(SD),
            "HL": np.array(HL), "bad": bad, "vz": vz, "neq": neq, "up": upv}


def seq_scaler(X):
    """tg_signals.scaler(): последовательные суммы (np.cumsum — строго по порядку), sd = sqrt(Σ/n) or 1."""
    n = X.shape[0]
    mu = np.cumsum(X, axis=0)[-1] / n
    D = X - mu
    sd = np.sqrt(np.cumsum(D * D, axis=0)[-1] / n)
    sd[sd == 0] = 1.0
    return mu, sd


def fast_model(P, a, W, h, full=False):
    """= tg_signals.model(candles[a:a+W], h). Возвращает (p, acc, base, edge); p = None, если edge ≤ EDGE и not full."""
    b = a + W
    if P["bad"][b] - P["bad"][a] or W - 50 - h <= 0:
        return None
    Cw = P["Cl"][a:b]
    RS, S20, S50 = M.rsi(Cw, 14), M.sma(Cw, 20), M.sma(Cw, 50)
    g = slice(a + 50, b)
    Cg = P["C"][g]
    X = np.empty((W - 50, 9))
    X[:, 0] = P["R"][g]
    X[:, 1] = P["F1"][g]
    X[:, 2] = P["F2"][g]
    X[:, 3] = (np.array(RS[50:], dtype=float) - 50) / 50
    X[:, 4] = Cg / np.array(S20[50:], dtype=float) - 1
    X[:, 5] = Cg / np.array(S50[50:], dtype=float) - 1
    X[:, 6] = P["SD"][g]
    if P["vz"][b] - P["vz"][a] == W:                      # объёма нет во всём окне → VA ≡ 0 → константа
        X[:, 7] = KV0
    else:
        Vw = P["Vl"][a:b]
        VA = M.sma(Vw, 20)
        X[:, 7] = [math.log((Vw[t] + 1e-9) / ((VA[t] or 1) + 1e-9)) for t in range(50, W)]
    X[:, 8] = P["HL"][g]
    last = X[-1]
    ntr = W - 50 - h
    mask = P["neq"][a + 50:a + 50 + ntr]
    Xtr = X[:ntr][mask]
    Ytr = P["up"][a + 50:a + 50 + ntr][mask]
    n = len(Ytr)
    if n < 120:
        return None
    split = int(math.floor(n * 0.7))
    mu1, sd1 = seq_scaler(Xtr[:split])
    m1 = M.train_np((Xtr[:split] - mu1) / sd1, Ytr[:split])
    teX = ((Xtr[split:] - mu1) / sd1).tolist()
    teY = [int(y) for y in Ytr[split:]]
    hit = 0
    for x, y in zip(teX, teY):
        if (1 if M.pred(m1, x) > 0.5 else 0) == y:
            hit += 1
    up = sum(teY) / len(teY)
    acc, base = hit / len(teY), max(up, 1 - up)
    edge = acc - base
    if not full and not edge > EDGE:
        return None, acc, base, edge
    mu2, sd2 = seq_scaler(Xtr)
    m2 = M.train_np((Xtr - mu2) / sd2, Ytr)
    return M.pred(m2, ((last - mu2) / sd2).tolist()), acc, base, edge


def exact_model(rows, a, W, h):
    cs = [{"time": r[0], "open": r[1], "high": r[2], "low": r[3], "close": r[4], "volume": r[5]} for r in rows[a:a + W]]
    ml = M.model(cs, h)
    if not ml:
        return None
    return ml["p"], ml["acc"], ml["base"], ml["acc"] - ml["base"]


# ----------------------------------------------------------------------------------------------------------------
#  Рынок закрыт (как ai-engine.js fxClosed / mktClosed / closedWithin)
# ----------------------------------------------------------------------------------------------------------------
NY = ZoneInfo("America/New_York")
_CLOSED_H = {}


def closed_hour(hh, metal):
    """Закрыт ли рынок в час UTC hh (= ts // 3600): пт 17:00 → вс 17:00 по Нью-Йорку; металлы (XAU/XAG) — ещё каждый день
    17:00–18:00. Смещение Нью-Йорка — целые часы, поэтому внутри часа UTC статус не меняется."""
    k = (hh, metal)
    v = _CLOSED_H.get(k)
    if v is None:
        t = datetime.fromtimestamp(hh * 3600, NY)
        wd, h = t.weekday(), t.hour                       # пн = 0 … пт = 4, сб = 5, вс = 6
        v = (wd == 4 and h >= 17) or wd == 5 or (wd == 6 and h < 17) or (metal and h == 17)
        _CLOSED_H[k] = v
    return v


def closed_within(a, b, metal):
    """= closedWithin(code, from, to) сайта: рынок закрыт хоть в какой-то момент отрезка [a, b] (секунды UTC).
    Сайт проверяет шагом 5 мин и в конце; закрытия ≥ 1 ч и начинаются ровно в час — это то же, что пересечение часов."""
    return any(closed_hour(hh, metal) for hh in range(int(a) // 3600, int(b) // 3600 + 1))


# ----------------------------------------------------------------------------------------------------------------
#  Walk-forward по одной связке
# ----------------------------------------------------------------------------------------------------------------
def signal(p, edge, thr):
    if not edge > EDGE or p is None:
        return 0
    return 1 if p >= thr else -1 if p <= LOWER[thr] else 0


def tally(recs, thr):
    n = w = 0
    for _, out, p, edge in recs:
        d = signal(p, edge, thr)
        if d:
            n += 1
            w += d == out
    return n, w


def wilson_lo(w, n):
    if not n:
        return 0.0
    ph, z2 = w / n, Z * Z
    return (ph + z2 / (2 * n) - Z * math.sqrt(ph * (1 - ph) / n + z2 / (4 * n * n))) / (1 + z2 / n)


def iso(ts):
    return datetime.fromtimestamp(ts, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def day(ts):
    return datetime.fromtimestamp(ts, timezone.utc).strftime("%Y-%m-%d")


def status(n, hit):
    """Решение автора 14.12: прятать только доказанно слабые (n ≥ 10 и ≤ 50%), при малом n — показывать с пометкой."""
    if n < ST_N:
        return "few"
    return "good" if hit > ST_HIT else "weak"


def merge_days(old, new, first_day, until, keep_from):
    """old — сохранённые дни связки {d: [n, w]}, new — дни сегодняшнего OOS. Возвращает (для подсчёта, для сохранения).
    Записанный полный день не меняется. Сохраняются только полные дни: first_day < d < until, где until — день последней
    проверяемой точки (у её исхода есть свеча; позже в этот день — точки без исхода) и не позже сегодняшнего.
    Первый неполный день OOS и дни с until считаются, но не сохраняются (завтра их посчитают уже полностью)."""
    calc = {d: v for d, v in (old or {}).items() if d >= keep_from}
    save = dict(calc)
    for d, v in new.items():
        if d < keep_from or d in calc:
            continue
        calc[d] = v
        if first_day < d < until:
            save[d] = v
    return calc, save


def walk(task):
    """Одна связка. task: kind, code, exp, iv, h, W, rows, points, exact. Возвращает dict (res или err) + диагностику."""
    t_start = time.perf_counter()
    kind, code, exp, iv, h, W, rows = task["kind"], task["code"], task["exp"], task["iv"], task["h"], task["W"], task["rows"]
    out = {"kind": kind, "code": code, "exp": exp}
    try:
        N = len(rows)
        if N < W + h + MIN_POINTS:
            out["err"] = "too little data (%d bars, window %d)" % (N, W)
            return out
        T = [r[0] for r in rows]
        C = [r[4] for r in rows]
        P = precompute(C, [r[2] for r in rows], [r[3] for r in rows], [r[5] for r in rows], h)
        t0, tmax = W - 1, N - 1 - h
        step = max(h, math.ceil((tmax - t0 + 1) / task["points"]))
        ivs = iv * 60
        # Сетка точек привязана к абсолютному времени и каждый день сдвигается на 1 свечу (фаза = номер дня % step):
        # иначе прогон в одно и то же время (01:00 UTC) проверял бы каждый день только 2–4 одних и тех же часа.
        ph = task.get("day", 0) % step
        t_last = tmax
        while t_last > t0 and ((T[t_last] // ivs) - ph) % step:
            t_last -= 1
        pts = list(range(t_last, t0 - 1, -step))[::-1]
        recs, skip = [], {"tie": 0, "gap": 0, "closed": 0, "none": 0}
        metal = kind == "fx" and code[:3] in ("XAU", "XAG")   # как /^X(AU|AG)/ в ai-engine.js mktClosed
        for t in pts:
            if C[t + h] == C[t]:
                skip["tie"] += 1
                continue
            if T[t + h] - T[t] > 2 * h * ivs:
                skip["gap"] += 1
                continue
            # Сайт такой сигнал не даёт («рынок закроется до экспирации»): решение — закрытие свечи t, экспирация — через exp мин
            if kind == "fx" and closed_within(T[t] + ivs, T[t] + ivs + exp * 60, metal):
                skip["closed"] += 1
                continue
            a = t - W + 1
            r = exact_model(rows, a, W, h) if task["exact"] else fast_model(P, a, W, h)
            if r is None:
                skip["none"] += 1
                continue
            recs.append((T[t] + ivs, 1 if C[t + h] > C[t] else -1, r[0], r[3]))
        # сверка с tg_signals.model() «в лоб» на последней точке (и на первой)
        chk = []
        for t in (pts[-1], pts[0]):
            a = t - W + 1
            f, e = fast_model(P, a, W, h, full=True), exact_model(rows, a, W, h)
            if (f is None) != (e is None):
                chk.append(float("inf"))
            elif f is not None:
                chk.append(max(abs(f[0] - e[0]), abs(f[1] - e[1]), abs(f[2] - e[2])))
        out["parity"] = max(chk) if chk else 0.0
        out["skip"] = skip
        out["points"] = len(recs)
        out["step"] = step
        if len(recs) < MIN_POINTS:
            out["err"] = "too few decision points (%d < %d; ties %d, gaps %d, closed %d)" % (len(recs), MIN_POINTS, skip["tie"], skip["gap"], skip["closed"])
            return out
        k = len(recs) * 2 // 3
        sel, oos = recs[:k], recs[k:]
        best = None
        for thr in THRS:                                   # по возрастанию: при равенстве остаётся меньший порог
            n, w = tally(sel, thr)
            if n >= SEL_MIN and (best is None or w / n > best[1]):
                best = (thr, w / n, n)
        thr = best[0] if best else THRS[0]
        n, w = tally(oos, thr)
        hit = w / n if n else 0.0
        days = {}                                          # OOS по дням UTC (для накопления в calib_hist.json)
        for ts, o, p, edge in oos:
            d = signal(p, edge, thr)
            if d:
                v = days.setdefault(day(ts), [0, 0])
                v[0] += 1
                v[1] += d == o
        out["sel"] = {"thr": thr, "n": best[2] if best else 0, "hit": best[1] if best else None, "n55": tally(sel, 0.55)[0]}
        out["run"] = {"n": n, "hit": round(hit, 3)}       # только сегодняшний OOS (диагностика)
        out["res"] = {"n": n, "hit": round(hit, 3), "lo": round(wilson_lo(w, n), 3), "thr": thr,
                      "st": status(n, hit), "ok": status(n, hit) != "weak", "from": iso(oos[0][0]), "to": iso(oos[-1][0])}
        out["days"], out["first_day"] = days, day(oos[0][0])
        out["eval_day"] = day(T[tmax] + ivs)               # день последней точки, у которой уже есть исход
        out["oos_pts"] = len(oos)
    except Exception as e:  # noqa: BLE001 — одна связка не должна ронять всё
        out["err"] = "%s: %s" % (type(e).__name__, e)
    finally:
        out["sec"] = time.perf_counter() - t_start
    return out


# ----------------------------------------------------------------------------------------------------------------
def load_hist(path):
    """calib_hist.json → {"v": 1, "days": {связка: {день: [n, w]}}}. Неизвестный формат/битый JSON → исключение."""
    with open(path, encoding="utf-8") as f:
        h0 = json.load(f)
    if h0.get("v") != 1 or not isinstance(h0.get("days"), dict):
        raise ValueError("unknown format")
    hist = {"v": 1, "days": {}}
    for key, dd in h0["days"].items():                     # только корректные записи {день: [сигналов, верных]}
        if not isinstance(dd, dict):
            continue
        ok = {d: [int(v[0]), int(v[1])] for d, v in dd.items()
              if isinstance(d, str) and len(d) == 10 and isinstance(v, list) and len(v) == 2
              and all(isinstance(x, int) for x in v) and 0 <= v[1] <= v[0]}
        if ok:
            hist["days"][key] = ok
    return hist


# ----------------------------------------------------------------------------------------------------------------
def main():
    ap = argparse.ArgumentParser(description="Walk-forward calibration of site signals → calib.json")
    ap.add_argument("--out", default=OUT)
    ap.add_argument("--only", default="", help="comma list of codes, e.g. EURUSD,XAUUSD,BTC")
    ap.add_argument("--jobs", type=int, default=0, help="processes (default: all CPUs)")
    ap.add_argument("--fetch-workers", type=int, default=2, help="parallel requests per host (Yahoo, Binance)")
    ap.add_argument("--points", type=int, default=POINTS)
    ap.add_argument("--exact", action="store_true", help="use tg_signals.model() at every point (slow, audit)")
    ap.add_argument("--no-write", action="store_true")
    ap.add_argument("--hist", default=HIST_OUT, help="history file (accumulated OOS days)")
    ap.add_argument("--no-hist", action="store_true", help="ignore and do not update the history (today's OOS only)")
    ap.add_argument("--cache", default="", help="folder to save/reuse downloaded candles (local debugging only)")
    args = ap.parse_args()
    t_begin = time.time()

    if np is None:
        print("numpy is required (pip install numpy)")
        return 1
    # История — до расчёта: если файл битый, calib.json НЕ пересчитываем (по одному сегодняшнему дню слабые связки
    # с n < 10 стали бы «few» и снова показались бы на сайте). Старый calib.json остаётся; сайт не верит ему после 8 дней.
    hist = {"v": 1, "days": {}}
    if not args.no_hist and os.path.exists(args.hist):
        try:
            hist = load_hist(args.hist)
        except (OSError, ValueError, TypeError, AttributeError) as e:
            print("ERROR: history %s is unreadable (%s): calib.json NOT updated, the old file is kept. "
                  "Restore the history from git (it is committed daily) and run again; "
                  "--no-hist ignores it (today's OOS only)." % (args.hist, e))
            return 3
    for exp in EXPS:                                       # карта экспираций как на сайте
        assert M.live_interval(exp) == {3: (1, 3), 5: (5, 1), 15: (15, 1), 30: (15, 2), 60: (60, 1), 120: (60, 2), 240: (60, 4)}[exp]

    only = {s.strip().upper() for s in args.only.split(",") if s.strip()}
    pairs = [(c, y) for c, y in fx_pairs() if not only or c in only]
    bxs = [b for b in BX if not only or b in only]
    expected = len(pairs) * len(EXPS) + len(bxs)
    if not expected:
        print("nothing to do")
        return 1
    print("calibrate: %d FX pairs x %d expirations + %d crypto = %d combos; points~%d; %s" %
          (len(pairs), len(EXPS), len(bxs), expected, args.points, "EXACT" if args.exact else "fast"))

    by_iv = {}
    for exp in EXPS:
        iv, h = M.live_interval(exp)
        by_iv.setdefault(iv, []).append((exp, h))

    fails, results = [], []
    jobs = args.jobs or os.cpu_count() or 2
    fw = max(1, args.fetch_workers)
    with Pool(jobs) as pool, ThreadPoolExecutor(fw) as ex_y, ThreadPoolExecutor(fw) as ex_b:
        futs = {}                                          # Yahoo и Binance — разные хосты, качаются параллельно
        for base in bxs:
            futs[ex_b.submit(fetch, "bx", base, 60, args.cache)] = ("bx", base, base, 60)
        for code, ysym in pairs:
            for iv in (1, 5, 15, 60):
                futs[ex_y.submit(fetch, "fx", ysym, iv, args.cache)] = ("fx", code, ysym, iv)
        asyncs = []
        t_fetch = time.time()
        for fu in as_completed(futs):
            kind, code, sym, iv = futs[fu]
            try:
                rows, sec = fu.result()
            except Exception as e:  # noqa: BLE001
                rows, err, sec = None, str(e), 0
            else:
                err = None if rows else "empty"
            print("data %-8s %-3s %s" % (sym, IV_NAME.get(iv, iv), "%5d bars %4.1fs" % (len(rows), sec) if rows else "FAILED " + str(err)), flush=True)
            todo = by_iv[iv] if kind == "fx" else [(60, BX_H)]
            if err:
                for exp, _ in todo:
                    fails.append((kind, code, exp, "fetch %s %s: %s" % (sym, IV_NAME.get(iv, iv), err)))
                continue
            for exp, h in todo:
                W = BX_WIN if kind == "bx" else (WIN_METAL if sym in METALS else WIN_FX)[iv]
                task = {"kind": kind, "code": code, "exp": exp, "iv": iv, "h": h, "W": W, "rows": rows,
                        "points": args.points, "exact": args.exact, "day": int(t_begin // 86400)}
                asyncs.append(pool.apply_async(walk, (task,)))
        print("fetch done in %.0f s (%d datasets)" % (time.time() - t_fetch, len(futs)), flush=True)
        for ar in asyncs:
            results.append(ar.get())

    # --- итог ---
    now = datetime.now(timezone.utc)
    data = {"v": 1, "updated": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "method": "walk-forward, 2/3 select + 1/3 out-of-sample, accumulated %d days" % HIST_DAYS, "fx": {}, "bx": {}}
    today = now.strftime("%Y-%m-%d")
    keep_from = datetime.fromtimestamp(now.timestamp() - (HIST_DAYS - 1) * 86400, timezone.utc).strftime("%Y-%m-%d")
    for key in list(hist["days"]):                         # старше 28 дней — удаляем (и у связок, что сегодня не посчитались)
        hist["days"][key] = {d: v for d, v in hist["days"][key].items() if d >= keep_from}
        if not hist["days"][key]:
            del hist["days"][key]
    got = {}
    cpu, worst = 0.0, 0.0
    for r in results:
        cpu += r.get("sec", 0)
        worst = max(worst, r.get("parity", 0.0))
        if "err" in r:
            fails.append((r["kind"], r["code"], r["exp"], r["err"]))
            continue
        got[(r["kind"], r["code"], r["exp"])] = r
        if args.no_hist:
            continue
        key = "%s:%s:%s" % (r["kind"], r["code"], r["exp"])
        calc, save = merge_days(hist["days"].get(key), r["days"], r["first_day"], min(today, r["eval_day"]), keep_from)
        if save:
            hist["days"][key] = save
        n = sum(v[0] for v in calc.values())
        w = sum(v[1] for v in calc.values())
        hit = w / n if n else 0.0
        q = r["res"]
        q.update({"n": n, "hit": round(hit, 3), "lo": round(wilson_lo(w, n), 3), "st": status(n, hit),
                  "ok": status(n, hit) != "weak", "days": len(calc)})
        if calc:
            q["from"], q["to"] = min(calc), max(calc)
    # Сегодня не посчиталась (Yahoo/Binance не ответил и т.п.) — не теряем её: считаем по накопленным дням истории,
    # порог берём из прошлого calib.json (иначе слабая связка «исчезла» бы и сайт снова показал бы её сигнал).
    old_cal = {}
    try:
        with open(args.out, encoding="utf-8") as f:
            o = json.load(f)
        age = now.timestamp() - datetime.strptime(o.get("updated", ""), "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc).timestamp()
        if o.get("v") == 1 and 0 <= age < 7 * 86400:
            old_cal = o
    except (OSError, ValueError, TypeError):
        pass
    res = {k: r["res"] for k, r in got.items()}
    carried, week_ago = 0, datetime.fromtimestamp(now.timestamp() - 7 * 86400, timezone.utc).strftime("%Y-%m-%d")
    for k in [("fx", c, e) for c, _ in pairs for e in EXPS] + [("bx", b, 60) for b in bxs]:
        if k in res:
            continue
        prev = ((old_cal.get(k[0]) or {}).get(k[1]) or {}).get(str(k[2]))
        days = {} if args.no_hist else hist["days"].get("%s:%s:%s" % k, {})
        since = (prev or {}).get("stale_since") or today
        if days:
            n = sum(v[0] for v in days.values())
            w = sum(v[1] for v in days.values())
            hit = w / n if n else 0.0
            res[k] = {"n": n, "hit": round(hit, 3), "lo": round(wilson_lo(w, n), 3), "thr": (prev or {}).get("thr", THRS[0]),
                      "st": status(n, hit), "ok": status(n, hit) != "weak", "days": len(days), "from": min(days), "to": max(days),
                      "stale": True, "stale_since": since}
        elif prev and since >= week_ago:
            res[k] = dict(prev, stale=True, stale_since=since)   # без истории — не дольше 7 дней подряд
        else:
            continue
        carried += 1
    for code, _ in pairs:                                  # порядок: как в FX_PAIRS, экспирации по возрастанию
        row = {str(e): res[("fx", code, e)] for e in EXPS if ("fx", code, e) in res}
        if row:
            data["fx"][code] = row
    for b in bxs:
        if ("bx", b, 60) in res:
            data["bx"][b] = {"60": res[("bx", b, 60)]}

    for k in sorted(got, key=lambda k: (k[0] != "fx", k[1], k[2])):
        r = got[k]
        s, q, ru = r["sel"], r["res"], r["run"]
        print("%-2s %-7s %3s | pts %3d (step %d, ties %d, gaps %d, closed %d) | sel thr %.2f n %2d hit %s (n@.55 %d) | OOS today n %2d hit %.3f | acc n %3d hit %.3f lo %.3f %-4s | %.1fs" % (
            k[0], k[1], k[2], r["points"], r["step"], r["skip"]["tie"], r["skip"]["gap"], r["skip"]["closed"], s["thr"], s["n"],
            "%.3f" % s["hit"] if s["hit"] is not None else "  -  ", s["n55"], ru["n"], ru["hit"], q["n"], q["hit"], q["lo"], q["st"], r["sec"]))
    for kind, code, exp, why in sorted(fails):
        print("FAILED %s %s %s: %s" % (kind, code, exp, why))

    written = len(got)
    sts = {k: sum(1 for r in got.values() if r["res"]["st"] == k) for k in ("good", "few", "weak")}
    print("combos written %d / %d (+%d carried from history) | good %d, few %d, weak (hidden) %d | parity max |diff| %.2e | CPU %.0f s on %d procs | wall %.0f s" % (
        written, expected, carried, sts["good"], sts["few"], sts["weak"], worst, cpu, jobs, time.time() - t_begin))

    if worst > 1e-9:
        print("ERROR: fast model differs from tg_signals.model() (%.3e), calib.json not written" % worst)
        return 2
    if written < MIN_SHARE * expected:
        print("ERROR: only %d of %d combos, calib.json not written" % (written, expected))
        return 1
    if args.no_write:
        return 0
    # Эки файл тең алгач убактылуу файлга жазылат, андан кийин гана экөө тең алмаштырылат (биринчиси — тарых):
    # жазуу ортодо үзүлсө, эски жуп калат же тарых бир кадам алдыда болот (кийинки прогон аны кайра колдонот, эч нерсе жоголбойт).
    outs = [] if args.no_hist else [(args.hist, dict(hist, updated=data["updated"],
                                                     days={k: dict(sorted(v.items())) for k, v in sorted(hist["days"].items())}))]
    outs.append((args.out, data))
    tmps = []
    try:
        for path, obj in outs:
            os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
            fd, tmp = tempfile.mkstemp(prefix=".calib-", suffix=".json", dir=os.path.dirname(os.path.abspath(path)))
            tmps.append(tmp)
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(obj, f, ensure_ascii=False, separators=(",", ":"))
        for (path, _), tmp in zip(outs, tmps):
            os.replace(tmp, path)
            print("saved %s (%d bytes)" % (path, os.path.getsize(path)))
    finally:
        for tmp in tmps:
            if os.path.exists(tmp):
                os.remove(tmp)
    return 0


if __name__ == "__main__":
    sys.exit(main())

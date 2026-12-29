"""AITRADING.KG — сигнал тобунун («Стан_код мастер групп», kv ch:join) туруктуу посттору (29.12 автор: «топ айына 2000 сом болот:
ишенимдүү сигнал, жакшы анализ, статистика жүрсүн, посттор болсун»).

    09:30  ☀️ Рынок бүгүн: BTC / ETH / алтын — 4h тренд, бот күткөн пробой деңгээлдери, ачык соодалар, статистика
    21:30  🌙 Күндүн жыйынтыгы: бүгүнкү сигналдар жана абалы; сигнал жок болсо — эмне үчүн (ар бир монетанын себеби)
    дүйшөмбү 10:00  📅 Жуманын статистикасы (R менен, комиссия ичинде)
    айдын 1-күнү 10:30  🗓 Айдын статистикасы

Бардык сандар биржанын шамдарынан жана боттун өз соода тарыхынан (kv "fut") — эч нерсе ойлоп табылбайт, киреше убадаланбайт.
Кайталанбайт: ар бир пост ЖӨНӨТҮЛӨРДӨН МУРУН kv'де белгиленет (бот кайра күйсө да экинчи жолу кетпейт).
Өчүрүү: TG_GROUP_POSTS=0 же админ /grp off; үлгүлөр админге: /grp. Убакыттар: TG_GROUP_SLOTS="09:30,21:30".
"""
import html
import os
import threading
import time
from datetime import datetime, timedelta

import tg_futures as FUT
import tg_signals as S

E = html.escape
DAY_MS = 86400000
WINDOW_MS = 3 * 3600 * 1000                                  # 3 сааттан ашык кечиккен пост жөнөтүлбөйт
WATCH = [("BTC", "Bitcoin"), ("ETH", "Ethereum"), ("NCCOGOLD2USD", "Gold")]


def _slots():
    raw = (os.environ.get("TG_GROUP_SLOTS") or "09:30,21:30").split(",")
    out = []
    for x in raw[:2]:
        try:
            h, m = [int(v) for v in x.strip().split(":")]
            if 0 <= h <= 23 and 0 <= m <= 59:
                out.append((h, m))
        except ValueError:
            pass
    return out if len(out) == 2 else [(9, 30), (21, 30)]


T = {
    "ru": {
        "m_head": "☀️ <b>Рынок сегодня · {d}</b>", "e_head": "🌙 <b>Итог дня · {d}</b>",
        "w_head": "📅 <b>Статистика недели · {a} – {b}</b>", "mo_head": "🗓 <b>Статистика за {m}</b>",
        "up": "вверх ▲", "dn": "вниз ▼", "flat": "без тренда",
        "row": "<b>{s}</b> {px} ({ch} за 24ч) · тренд 4ч {t}",
        "lv": "   Бот ждёт: {a}", "lv_up": "пробой выше {hi} и ретест → лонг", "lv_dn": "пробой ниже {lo} и ретест → шорт",
        "lv_none": "тренда 4ч нет — по этой монете входа не будет",
        "plan": "📌 Правило бота: вход только после пробоя 36-часового уровня и ретеста, по тренду 4ч, ADX ≥ 20. Нет условий — нет сигнала.",
        "open": "📂 Открыто: {x}", "open0": "📂 Открытых сделок нет",
        "o_row": "#{n} {s} {sd} · вход {e} · стоп {sl}{st}", "o_tp1": " · TP1 взят, остаток без риска",
        "today": "Сигналы сегодня:", "none": "Сегодня новых сигналов не было.", "st0": "📊 Статистика новой стратегии начнётся с первого сигнала",
        "why": "Сейчас по {k} инструментам: {x}", "near": "Ближе всего к сигналу: {x}",
        "t_row": "#{n} {s} {sd} — {st}", "t_open": "открыт", "t_tp1": "TP1 взят", "t_closed": "закрыт {r:+.2f}R",
        "w_none": "За период закрытых сделок нет.",
        "w_body": "Сделок: <b>{n}</b> · {w}✅ / {l}❌{pc}\nИтог: <b>{r:+.2f}R</b> с комиссией (при риске 1% ≈ {p:+.2f}% депозита)\nЛучшая: {best} · худшая: {worst}",
        "all": "Всего с {d}: сделок {n} · {w}✅ / {l}❌ · <b>{r:+.1f}R</b> · самая длинная серия минусов: {s}",
        "disc": "<i>Прошлые результаты не гарантируют будущих. Риск на сделку — 1–2% депозита, на фьючерсах можно потерять деньги.</i>",
        "long": "ЛОНГ", "short": "ШОРТ",
        "reasons": {"нет пробоя (36 ч)": "нет пробоя", "пробой есть, ждём ретест": "ждём ретест", "пробой не удержался": "пробой не удержался",
                    "тренд 4ч против": "пробой против тренда 4ч", "цена ушла от уровня": "цена ушла от уровня", "маалымат аз": "мало данных"},
        "months": ["январь", "февраль", "март", "апрель", "май", "июнь", "июль", "август", "сентябрь", "октябрь", "ноябрь", "декабрь"],
    },
    "kg": {
        "m_head": "☀️ <b>Бүгүнкү рынок · {d}</b>", "e_head": "🌙 <b>Күндүн жыйынтыгы · {d}</b>",
        "w_head": "📅 <b>Жуманын статистикасы · {a} – {b}</b>", "mo_head": "🗓 <b>{m} айынын статистикасы</b>",
        "up": "өйдө ▲", "dn": "ылдый ▼", "flat": "тренд жок",
        "row": "<b>{s}</b> {px} (24 саатта {ch}) · 4 саат тренди {t}",
        "lv": "   Бот күтөт: {a}", "lv_up": "{hi}'дөн жогору бузулуп, кайра текшерилсе → лонг", "lv_dn": "{lo}'дөн төмөн бузулуп, кайра текшерилсе → шорт",
        "lv_none": "4 саат тренди жок — бул монетада кирүү болбойт",
        "plan": "📌 Боттун эрежеси: 36 сааттык деңгээл бузулуп, кайра текшерилгенде гана, 4 саат тренди боюнча, ADX ≥ 20. Шарт жок — сигнал жок.",
        "open": "📂 Ачык: {x}", "open0": "📂 Ачык соода жок",
        "o_row": "#{n} {s} {sd} · кирүү {e} · стоп {sl}{st}", "o_tp1": " · TP1 алынды, калганы тобокелдиксиз",
        "today": "Бүгүнкү сигналдар:", "none": "Бүгүн жаңы сигнал болгон жок.", "st0": "📊 Жаңы стратегиянын статистикасы биринчи сигналдан башталат",
        "why": "Азыр {k} инструмент боюнча: {x}", "near": "Сигналга эң жакын: {x}",
        "t_row": "#{n} {s} {sd} — {st}", "t_open": "ачык", "t_tp1": "TP1 алынды", "t_closed": "жабылды {r:+.2f}R",
        "w_none": "Бул мезгилде жабылган соода жок.",
        "w_body": "Соода: <b>{n}</b> · {w}✅ / {l}❌{pc}\nЖыйынтык: комиссия менен <b>{r:+.2f}R</b> (1% тобокелдикте ≈ депозиттин {p:+.2f}%)\nЭң жакшысы: {best} · эң жаманы: {worst}",
        "all": "{d} бери бардыгы: {n} соода · {w}✅ / {l}❌ · <b>{r:+.1f}R</b> · минустардын эң узун катары: {s}",
        "disc": "<i>Мурунку жыйынтык келечекти кепилдебейт. Бир соодага депозиттин 1–2%ы, фьючерсте акчаны жоготуп алса болот.</i>",
        "long": "ЛОНГ", "short": "ШОРТ",
        "reasons": {"нет пробоя (36 ч)": "бузулуу жок", "пробой есть, ждём ретест": "кайра текшерүү күтүлүүдө", "пробой не удержался": "бузулуу кармалган жок",
                    "тренд 4ч против": "4 саат трендине каршы", "цена ушла от уровня": "баа деңгээлден алыстап кетти", "маалымат аз": "маалымат аз"},
        "months": ["Январь", "Февраль", "Март", "Апрель", "Май", "Июнь", "Июль", "Август", "Сентябрь", "Октябрь", "Ноябрь", "Декабрь"],
    },
}


def _now():
    return datetime.now(S.BISHKEK)


def _lang():
    lg = os.environ.get("TG_CH_LANG", "ru")
    return lg if lg in T else "ru"


def _side(h, L):
    return ("🟢 " if h["dir"] > 0 else "🔴 ") + L["long" if h["dir"] > 0 else "short"]


def _money(x):
    return S.money(x, False)


def streak(a):
    """Минустардын эң узун катары (жабылуу тартибинде)."""
    best = cur = 0
    for h in sorted(a, key=lambda x: x.get("tClose", 0)):
        cur = cur + 1 if h["res"] == 0 else 0
        best = max(best, cur)
    return best


def period_text(a, L):
    if not a:
        return L["w_none"]
    w = sum(1 for h in a if h["res"] == 1)
    r = sum(h["R"] for h in a)
    pc = " · %d%%" % round(w / len(a) * 100) if len(a) >= 10 else ""
    srt = sorted(a, key=lambda h: h["R"])
    f = lambda h: "#%s %s %+.2fR" % (h.get("n", "?"), E(FUT.label(h["sym"])), h["R"])
    return L["w_body"].format(n=len(a), w=w, l=len(a) - w, pc=pc, r=r, p=r, best=f(srt[-1]), worst=f(srt[0]))


def alltime_text(st, L):
    a = FUT.rule_hist((st or {}).get("hist"))
    if not a:
        return ""
    w = sum(1 for h in a if h["res"] == 1)
    return L["all"].format(d=FUT._bk(a[0]["t0"]), n=len(a), w=w, l=len(a) - w, r=sum(h["R"] for h in a), s=streak(a))


def open_text(st, L):
    op = [t for t in (st or {}).get("open") or [] if t.get("rule") == "breakout"]
    if not op:
        return L["open0"]
    return L["open"].format(x="\n" + "\n".join("   " + L["o_row"].format(
        n=t.get("n", "?"), s=E(FUT.label(t["sym"])), sd=_side(t, L), e=_money(t["entry"]), sl=_money(FUT.live_stop(t)),
        st=L["o_tp1"] if t.get("state") == "tp1" else "") for t in op))


def morning_text(st, lang):
    L = T[lang]
    lines = [L["m_head"].format(d=_now().strftime("%d.%m")), ""]
    cfg = FUT.HZ.get("bo") or FUT.BO
    for sym, name in WATCH:
        try:
            raw = FUT.klines(sym, "1h", 120)
            cs = FUT.done(raw, 3600)
            px = raw[-1]["close"]
            ch = (px - cs[-25]["close"]) / cs[-25]["close"] * 100 if len(cs) > 25 else 0.0
            t4, _c4, _e50, _e200 = FUT.trend4h(sym)
            hi = max(c["high"] for c in cs[-cfg["N"]:])
            lo = min(c["low"] for c in cs[-cfg["N"]:])
        except Exception as e:  # noqa: BLE001 — бир монета жеткиликсиз болсо, калганы чыга берет
            print("! group morning %s: %s" % (sym, e))
            continue
        t = L["up"] if t4 > 0 else L["dn"] if t4 < 0 else L["flat"]
        lines.append(L["row"].format(s=E(FUT.label(sym)), px=_money(px), ch="%+.1f%%" % ch, t=t))
        lines.append(L["lv"].format(a=L["lv_up"].format(hi=_money(hi)) if t4 > 0 else L["lv_dn"].format(lo=_money(lo)) if t4 < 0 else L["lv_none"]))
    if len(lines) == 2:
        return None
    lines += ["", L["plan"], "", open_text(st, L)]
    al = alltime_text(st, L)
    lines += ["", "📊 " + al if al else L["st0"], "", L["disc"]]
    return "\n".join(lines)


def evening_text(st, lang, scan=None):
    L = T[lang]
    now = _now()
    d0 = int(now.replace(hour=0, minute=0, second=0, microsecond=0).timestamp() * 1000)
    st = st or {}
    today = [t for t in (st.get("open") or []) + (st.get("hist") or []) if t.get("rule") == "breakout" and t.get("t0", 0) >= d0]
    lines = [L["e_head"].format(d=now.strftime("%d.%m")), ""]
    if today:
        lines.append(L["today"])
        for t in sorted(today, key=lambda x: x["t0"]):
            stt = L["t_closed"].format(r=t["R"]) if "R" in t else L["t_tp1"] if t.get("state") == "tp1" else L["t_open"]
            lines.append("   " + L["t_row"].format(n=t.get("n", "?"), s=E(FUT.label(t["sym"])), sd=_side(t, L), st=stt))
    else:
        rows = []
        try:
            rows = (scan or FUT.scan)("bo")[1]
        except Exception as e:  # noqa: BLE001
            print("! group evening scan: %s" % e)
        lines.append(L["none"].format(k=len(FUT.BO_UNIVERSE)))
        cnt, near = {}, []
        for r in rows:
            w = r.get("why") or ""
            if not r.get("rule"):                          # биржанын катасы — себеп катары көрсөтпөйбүз
                continue
            w = ("ADX < 20" if lang == "ru" else "ADX 20дан аз") if w.startswith("ADX") else L["reasons"].get(w, w)
            if not w:
                continue
            cnt[w] = cnt.get(w, 0) + 1
            if r.get("why") in ("пробой есть, ждём ретест", "тренд 4ч против", "ADX 1ч < 20"):
                near.append(FUT.label(r["sym"]))
        if cnt:
            lines.append(L["why"].format(k=sum(cnt.values()), x=", ".join("%s — %d" % (E(k), v) for k, v in sorted(cnt.items(), key=lambda kv: -kv[1]))))
        if near:
            lines.append(L["near"].format(x=E(", ".join(near[:5]))))
    day_closed = [h for h in FUT.rule_hist(st.get("hist")) if h.get("tClose", 0) >= d0]
    if day_closed:
        lines += ["", period_text(day_closed, L)]
    lines += ["", open_text(st, L)]
    al = alltime_text(st, L)
    lines += ["", "📊 " + al if al else L["st0"], "", L["disc"]]
    return "\n".join(lines)


def week_text(st, lang, end=None):
    L = T[lang]
    end = end or _now()
    b = end.replace(hour=0, minute=0, second=0, microsecond=0)
    a = b - timedelta(days=7)
    ta, tb = int(a.timestamp() * 1000), int(b.timestamp() * 1000)
    rows = [h for h in FUT.rule_hist((st or {}).get("hist")) if ta <= h.get("tClose", 0) < tb]
    lines = [L["w_head"].format(a=a.strftime("%d.%m"), b=(b - timedelta(days=1)).strftime("%d.%m")), "", period_text(rows, L)]
    al = alltime_text(st, L)
    if al:
        lines += ["", "📊 " + al]
    lines += ["", open_text(st, L), "", L["disc"]]
    return "\n".join(lines)


def month_text(st, lang, end=None):
    L = T[lang]
    end = end or _now()
    b = end.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    a = (b - timedelta(days=1)).replace(day=1)
    ta, tb = int(a.timestamp() * 1000), int(b.timestamp() * 1000)
    rows = [h for h in FUT.rule_hist((st or {}).get("hist")) if ta <= h.get("tClose", 0) < tb]
    lines = [L["mo_head"].format(m=L["months"][a.month - 1] + " %d" % a.year), "", period_text(rows, L)]
    al = alltime_text(st, L)
    if al:
        lines += ["", "📊 " + al]
    lines += ["", L["disc"]]
    return "\n".join(lines)


class GroupDesk:
    """Сигнал тобуна туруктуу посттор. app: tg_bot.App (db.kv/kv_set, send, join.group, admins)."""

    def __init__(self, app, join_on=True):
        self.app, self.join_on = app, join_on
        self.lock = threading.Lock()

    def chat(self):
        if not self.join_on or os.environ.get("TG_JOIN_POST", "1") == "0":
            return None
        return self.app.join.group()

    def due(self, now=None):
        """Азыр жөнөтүлө турган посттордун тизмеси: [(ачкыч, түрү)]. Ачкыч kv'де — бир жолу гана."""
        now = now or _now()
        out = []
        day = now.strftime("%Y-%m-%d")
        st = self.app.db.kv("grp_day") or {}
        done = (st.get("done") or []) if st.get("d") == day else []
        for (h, m), kind in zip(_slots(), ("morning", "evening")):
            t = now.replace(hour=h, minute=m, second=0, microsecond=0)
            if kind not in done and t <= now < t + timedelta(milliseconds=WINDOW_MS):
                out.append(("day:" + kind, kind))
        wk = "%d-W%02d" % now.isocalendar()[:2]
        t = now.replace(hour=10, minute=0, second=0, microsecond=0)
        if now.weekday() == 0 and t <= now < t + timedelta(milliseconds=WINDOW_MS) and self.app.db.kv("grp_week") != wk:
            out.append(("week:" + wk, "week"))
        mo = now.strftime("%Y-%m")
        t = now.replace(hour=10, minute=30, second=0, microsecond=0)
        if now.day == 1 and t <= now < t + timedelta(milliseconds=WINDOW_MS) and self.app.db.kv("grp_month") != mo:
            out.append(("month:" + mo, "month"))
        return out

    def mark(self, key, now=None):
        now = now or _now()
        kind, val = key.split(":", 1)
        if kind == "day":
            day = now.strftime("%Y-%m-%d")
            st = self.app.db.kv("grp_day") or {}
            done = (st.get("done") or []) if st.get("d") == day else []
            self.app.db.kv_set("grp_day", {"d": day, "done": done + [val]})
        elif kind == "week":
            self.app.db.kv_set("grp_week", val)
        elif kind == "month":
            self.app.db.kv_set("grp_month", val)

    def build(self, kind, lang=None):
        lang = lang or _lang()
        st = self.app.db.kv("fut") or {}
        if kind == "morning":
            return morning_text(st, lang)
        if kind == "evening":
            return evening_text(st, lang)
        if kind == "week":
            return week_text(st, lang)
        if kind == "month":
            return month_text(st, lang)
        return None

    def tick(self, now=None):
        if self.app.db.kv("grp_paused") or FUT.FUT_RULE != "breakout":
            return
        chat = self.chat()
        if not chat:
            return
        with self.lock:
            for key, kind in self.due(now):
                text = None
                for _ in range(3):                         # биринчи даярдайбыз (биржа кээде жооп бербейт)
                    try:
                        text = self.build(kind)
                        break
                    except Exception as e:  # noqa: BLE001
                        print("! group %s: %s" % (kind, e))
                        time.sleep(5)
                if not text:                               # Codex 29.12: даярдалбаса белгилебейбиз — кийин кайра аракет (5 жолу), анан админге
                    tries = int(self.app.db.kv("grp_try:" + key) or 0) + 1
                    self.app.db.kv_set("grp_try:" + key, tries)
                    if tries < 5:
                        continue
                    self.mark(key, now)
                    self.app.notify_admins("⚠️ Пост «%s» для группы сигналов не удалось подготовить (биржа не ответила)." % kind)
                    continue
                self.mark(key, now)                        # жөнөтүүдөн МУРУН — кайра күйгөндө кайталанбасын
                self.app.db.kv_set("grp_try:" + key, None)
                if not self.app.send(chat, text):
                    self.app.notify_admins("⚠️ Пост «%s» не дошёл в группу сигналов. Проверьте /kanal." % kind)

    def loop(self):
        time.sleep(30)
        while True:
            try:
                self.tick()
            except Exception as e:  # noqa: BLE001
                print("! group: %s" % e)
            time.sleep(60)

    def preview(self, aid):
        """/grp — 4 посттун үлгүсү админге гана (топко жөнөтүлбөйт, эч нерсе белгиленбейт)."""
        self.app.send(aid, "👥 Посты группы сигналов — образцы (в группу НЕ отправлены). Время: %s утро/вечер, пн 10:00 неделя, 1-е 10:30 месяц." %
                      " / ".join("%02d:%02d" % hm for hm in _slots()))
        for kind in ("morning", "evening", "week", "month"):
            try:
                t = self.build(kind)
                self.app.send(aid, t or "— %s: нет данных" % kind)
            except Exception as e:  # noqa: BLE001
                self.app.send(aid, "! %s: %s" % (kind, E(str(e)[:150])))
        return True

    def status_line(self):
        on = "пауза" if self.app.db.kv("grp_paused") else ("ок" if self.chat() else "группа не подключена")
        return "👥 Группа сигналов: посты %s · %s" % (" ".join("%02d:%02d" % hm for hm in _slots()), on)

# -*- coding: utf-8 -*-
"""Соода сигналдарына кошулуу (25.12, автор): BingX'те биздин шилтеме менен катталуу → өз эсебин кеминде 50 $ толуктоо →
UID → бот BingX API менен өзү текшерет → жабык топко жеке бир жолку шилтеме (1 адам, 24 саат).

Акча бизге төлөнбөйт: 50 $ кардардын өз биржа эсебинде калат. BinoDex менен мурда ачылган доступ өзгөрбөйт.
Топ: kv ch:join (/link же пересылка → «🚀 Соода сигналдары»). Коюлбаса — автор 25.12 берген «Стан_код мастер групп» (kv ch:course).
Абал: kv join:<uid> = {"bx": UID, "bal": сумма, "t": убакыт, "ok": 0/1}; колу менен текшерүү — joinreq:<uid>.
Чек: TG_JOIN_MIN (демейки 50). Өчүрүү: TG_JOIN=0 — баскыч жашырылат.
Сайттагы сигналдар: TG_SITE3D_URL (https) жана SIGNALS_LINK_SECRET (сайттагыдай) коюлса, кол коюлган шилтеме берилет."""

import base64
import hashlib
import hmac
import html
import json
import os
import re
import secrets
import time

import tg_signals as S

E = html.escape
ON = os.environ.get("TG_JOIN", "1") != "0"


def _min():
    try:
        v = float(os.environ.get("TG_JOIN_MIN") or 50)
    except ValueError:
        return 50.0
    return v if 0 < v < 1e6 else 50.0


MIN = _min()
SITE_TTL = 30 * 86400     # сайттагы доступ шилтемеси
CHECK_GAP = 20            # BingX API'ге бир адамдан 20 секундда бир суроо
REQ_TTL = 7 * 86400       # кол менен текшерүү заявкасынын мөөнөтү
MAX_UIDS = 5              # бир күндө бир адамдан ушунча башка-башка UID: бөтөн UID'лерди тандап текшерүүгө жол жок

BTN = {"kg": "🚀 Соода сигналдарына кошулуу", "ru": "🚀 Вступить в торговые сигналы"}

TX = {
    "kg": {
        "head": "🚀 <b>Соода сигналдарына кошулуу</b>\n\nШарттары:\n"
                "1️⃣ BingX биржасында <b>биздин шилтеме менен</b> катталыңыз.\n"
                "2️⃣ Өз эсебиңизди <b>кеминде {m} $</b> ({m} USDT) толуктаңыз.\n"
                "3️⃣ Ботко BingX <b>UID</b>'ңизди жөнөтүңүз. Бот өзү текшерип, жабык топко жеке шилтеме берет.\n\n"
                "💡 {m} $ — бизге төлөм эмес: акча биржадагы өз эсебиңизде калат. Которуунун комиссиясын эске алыңыз: "
                "эсепте {m} USDT'ден кем болбошу керек. Катталганыңыз үчүн биржа бизге өнөктөштүк сыйлык төлөшү мүмкүн.\n"
                "⚠️ Сигнал — ыктымалдык, кепилдик эмес. Акчаңызды жоготуп алышыңыз мүмкүн. Жоготсоңуз болот деген акча менен гана соода кылыңыз. 18+",
        "btn_reg": "1️⃣ BingX'те катталуу",
        "btn_how": "📖 Кантип катталып, толуктайм",
        "btn_uid": "3️⃣ UID жөнөтүү",
        "btn_chk": "🔄 Кайра текшерүү",
        "btn_other": "✏️ Башка UID жөнөтүү",
        "btn_in": "🔐 Сигналдар тобуна кирүү",
        "btn_site": "📊 Сайттагы сигналдар",
        "ask": "BingX <b>UID</b>'ңизди жазыңыз (сандар гана).\n\n🔒 Бот BingX'тен гана текшерет: биздин шилтеме менен катталганыңызды, "
               "толуктоо болгонун жана таза активиңиздин суммасын. Сырсөз же код эч качан сурабайбыз.",
        "bad": "Бул UID'ге окшобойт. BingX UID — 5–15 сан, профилиңизде жазылган.",
        "taken": "Бул UID башка Telegram аккаунтка байланган. Ката болсо — «🤖 Жардам» аркылуу жазыңыз.",
        "wait": "⏳ 20 секунд күтүп, кайра аракет кылыңыз.",
        "stopped": "⛔ Доступуңузду админ токтоткон. Суроо болсо — «🤖 Жардам» аркылуу жазыңыз.",
        "foreign": "❌ Бул UID биздин шилтеме аркылуу катталган эмес (BingX ушинтип жооп берди).\n"
                   "Төмөнкү шилтеме менен жаңы аккаунт ачып, жаңы UID'ни жөнөтүңүз.",
        "low": "✓ Катталуу ырасталды.\n💳 Эсепте азырынча <b>{m} USDT</b>'ден аз же толуктоо боло элек.\n"
               "Толуктагандан кийин «🔄 Кайра текшерүү» баскычын басыңыз.",
        "later": "⏳ BingX азыр жооп бербей жатат. Бир нече мүнөттөн кийин кайра аракет кылыңыз.",
        "manual": "⏳ BingX азыр жооп бербей жатат. Заявка админге жөнөтүлдү — текшерилгенде бот өзү жазат.",
        "no": "❌ Заявка ырасталган жок. Шарттарды кайра карап, UID'ни текшериңиз. Суроо болсо — «🤖 Жардам».",
        "ok": "✅ <b>Шарттар аткарылды.</b>\nШилтемени басып, топко өтүнүч жөнөтүңүз — бот дароо кабыл алат. Шилтеме жеке (24 саат), башка адамды киргизбейт.\n"
              "Сигнал — ыктымалдык, кепилдик эмес.",
        "in_group": "✅ Сиз сигналдар тобундасыз. Жаңы шилтеме керек эмес.",
        "no_group": "✅ Шарттар аткарылды. Жабык топ даярдалып жатат, админге билдирдик. Кийинчерээк ушул баскычты кайра басыңыз.",
        "old": "ℹ️ <b>BinoDex сигналдары токтоду.</b>\nБиз эми биржада гана иштейбиз: крипто, акция, ETF, алтын, күмүш. "
               "Жаңы сигналдарга кошулуу шарттары төмөндө 👇",
        "many": "⏳ Бүгүн өтө көп башка UID жөнөтүлдү. Эртең кайра аракет кылыңыз же «🤖 Жардам» аркылуу жазыңыз.",
        "need": "🔒 Бул топ — сигналдардын катышуучулары үчүн.\nБотто «{btn}» баскычын басыңыз: BingX'те катталуу жана кеминде {m} $ толуктоо керек.",
    },
    "ru": {
        "head": "🚀 <b>Вступить в торговые сигналы</b>\n\nУсловия:\n"
                "1️⃣ Зарегистрируйтесь на бирже BingX <b>по нашей ссылке</b>.\n"
                "2️⃣ Пополните свой счёт <b>минимум на {m} $</b> ({m} USDT).\n"
                "3️⃣ Отправьте боту свой <b>UID</b> BingX. Бот сам проверит и даст личную ссылку в закрытую группу.\n\n"
                "💡 {m} $ — это не оплата нам: деньги остаются на вашем счёте на бирже. Учтите комиссию перевода: "
                "на счёте должно быть не меньше {m} USDT. За вашу регистрацию биржа может платить нам партнёрское вознаграждение.\n"
                "⚠️ Сигнал — вероятность, а не гарантия. Деньги можно потерять. Торгуйте только тем, что готовы потерять. 18+",
        "btn_reg": "1️⃣ Регистрация на BingX",
        "btn_how": "📖 Как зарегистрироваться и пополнить",
        "btn_uid": "3️⃣ Отправить UID",
        "btn_chk": "🔄 Проверить снова",
        "btn_other": "✏️ Отправить другой UID",
        "btn_in": "🔐 Войти в группу сигналов",
        "btn_site": "📊 Сигналы на сайте",
        "ask": "Напишите свой <b>UID</b> BingX (только цифры).\n\n🔒 Бот проверяет только у BingX: что вы зарегистрированы по нашей ссылке, "
               "было ли пополнение и сумму чистых активов. Пароли и коды мы никогда не спрашиваем.",
        "bad": "Это не похоже на UID. UID BingX — 5–15 цифр, он указан в вашем профиле.",
        "taken": "Этот UID уже привязан к другому аккаунту Telegram. Если это ошибка — напишите в «🤖 Помощь».",
        "wait": "⏳ Подождите 20 секунд и попробуйте ещё раз.",
        "stopped": "⛔ Доступ остановлен админом. Если есть вопрос — напишите в «🤖 Помощь».",
        "foreign": "❌ Этот UID зарегистрирован не по нашей ссылке (так ответил BingX).\n"
                   "Откройте новый аккаунт по ссылке ниже и пришлите новый UID.",
        "low": "✓ Регистрация подтверждена.\n💳 На счёте пока меньше <b>{m} USDT</b> или пополнения ещё не было.\n"
               "После пополнения нажмите «🔄 Проверить снова».",
        "later": "⏳ BingX сейчас не отвечает. Попробуйте ещё раз через несколько минут.",
        "manual": "⏳ BingX сейчас не отвечает. Заявка отправлена админу — после проверки бот напишет сам.",
        "no": "❌ Заявка не подтверждена. Проверьте условия и UID. Есть вопросы — «🤖 Помощь».",
        "ok": "✅ <b>Условия выполнены.</b>\nНажмите ссылку и подайте заявку в группу — бот примет её сразу. Ссылка личная (24 часа), другого человека по ней не примут.\n"
              "Сигнал — вероятность, а не гарантия.",
        "in_group": "✅ Вы уже в группе сигналов. Новая ссылка не нужна.",
        "no_group": "✅ Условия выполнены. Закрытая группа ещё готовится, админ уже получил сообщение. Нажмите эту кнопку чуть позже.",
        "old": "ℹ️ <b>Сигналы BinoDex больше не выходят.</b>\nТеперь мы работаем только с биржей: криптовалюты, акции, ETF, золото, серебро. "
               "Условия для новых сигналов ниже 👇",
        "many": "⏳ Сегодня отправлено слишком много разных UID. Попробуйте завтра или напишите в «🤖 Помощь».",
        "need": "🔒 Эта группа — для участников торговых сигналов.\nНажмите в боте «{btn}»: нужна регистрация на BingX и пополнение минимум на {m} $.",
    },
}


def lang(u):
    return "ru" if (u or {}).get("lang") == "ru" else "kg"


def ik(rows):
    kb = []
    for r in rows:
        row = [{"text": t, "url": v} if re.match(r"^(https?|tg)://", v) else {"text": t, "callback_data": v} for t, v in r if v]
        if row:
            kb.append(row)
    return {"inline_keyboard": kb}


def b36(n):
    n, s = int(n), ""
    while True:
        n, r = divmod(n, 36)
        s = "0123456789abcdefghijklmnopqrstuvwxyz"[r] + s
        if not n:
            return s


def site_url(uid):
    """Жаңы сайттагы сигналдарга кол коюлган шилтеме (server/signals-access.mjs ушул эле жол менен текшерет)."""
    base = (os.environ.get("TG_SITE3D_URL") or "").strip().rstrip("/")
    key = (os.environ.get("SIGNALS_LINK_SECRET") or "").strip()
    if not base.startswith("https://") or len(key) < 32:
        return None
    body = "%s.%s" % (b36(uid), b36(int(time.time()) + SITE_TTL))
    sig = hmac.new(key.encode(), ("signals|" + body).encode(), hashlib.sha256).digest()
    return "%s/cabinet.html#join=%s.%s" % (base, body, base64.urlsafe_b64encode(sig).decode().rstrip("="))


class Join:
    def __init__(self, bot):
        self.b = bot
        self.db = bot.db

    def t(self, u, key, **kw):
        return TX[lang(u)][key].format(m="%g" % MIN, btn=BTN[lang(u)], **kw)

    def rec(self, uid):
        return self.db.kv("join:%d" % uid) or {}

    def banned(self, uid):
        """Админ «⛔ Токтотуу» басканда. Аракетсиздиктен токтогондон айырмасы: адам өзү кайра ача албайт."""
        return bool(self.db.kv("ban:%d" % uid))

    def ok(self, uid):
        """Азыр укугу барбы: шарт аткарылган, админ токтоткон эмес жана ботто доступу ачык."""
        if not self.rec(uid).get("ok") or self.banned(uid):
            return False
        u = self.db.user(uid) or {}
        return (u.get("prev_status") if u.get("status") == "blocked" else u.get("status")) == "active"

    def group(self):
        return self.db.kv("ch:join") or self.db.kv("ch:course")

    def ref(self, u):
        return self.b.partners.ref_for(u, "bingx") or self.b.refs.get("bingx")

    # ---------- колдонуучу ----------
    def show(self, u):
        uid = u["id"]
        if self.ok(uid):
            return self.send_invite(u)
        if self.banned(uid):
            return self.b.send(uid, self.t(u, "stopped"))
        r = self.rec(uid)
        rows = [[(self.t(u, "btn_reg"), self.ref(u))], [(self.t(u, "btn_how"), "learn:1")]]
        # BingX менен мурда текшерилген болсо, UID'ни кайра жаздырбайбыз
        if r.get("bx") or (u.get("broker") == "bingx" and u.get("trader_id")):
            rows += [[(self.t(u, "btn_chk"), "join:chk")], [(self.t(u, "btn_other"), "join:uid")]]
        else:
            rows.append([(self.t(u, "btn_uid"), "join:uid")])
        self.b.send(uid, self.t(u, "head"), ik(rows))
        if self.b.is_admin(uid):
            self.stats(uid)
        return True

    def on_cb(self, u, data):
        uid = u["id"]
        if data == "join:uid":
            if self.ok(uid):
                return self.send_invite(u)
            self.db.upd(uid, step="join")
            return self.b.send(uid, self.t(u, "ask"))
        if data == "join:chk":
            if self.ok(uid):
                return self.send_invite(u)
            bx = self.rec(uid).get("bx") or (u.get("trader_id") if u.get("broker") == "bingx" else None)
            return self.check(u, str(bx)) if bx else self.show(u)
        if data == "join:inv":
            return self.send_invite(u) if self.ok(uid) else self.show(u)
        return None

    @staticmethod
    def norm(text):
        """UID бир түрдө гана: ASCII сандар, башында нөл жок («012345678» менен «12345678» — бир эле аккаунт)."""
        x = re.sub(r"\s+", "", text or "")
        return x if re.fullmatch(r"[1-9][0-9]{4,14}", x) else None

    def on_step(self, u, text):
        uid, bx = u["id"], self.norm(text)
        if not bx:
            return self.b.send(uid, self.t(u, "bad"))
        no = self.gate(uid, bx)
        if no != "wait":                                 # «күтүңүз» болсо кадам сакталат: UID'ни кайра жазса болот
            self.db.upd(uid, step=None)
        return self.b.send(uid, self.t(u, no)) if no else self.check(u, bx, gated=True)

    @staticmethod
    def same(a, b):
        """Эски жазууларда UID'нин башында нөл болушу мүмкүн — сан катары салыштырабыз."""
        return str(a or "").isdigit() and str(b or "").isdigit() and int(a) == int(b)

    def owner_of(self, bx, uid):
        """Бир UID — бир Telegram. ТАСТЫКТАЛГАН ээси гана эсептелет: толукталбаган аракет UID'ни ээлебейт."""
        for r in self.db.q("SELECT id, trader_id, status, prev_status FROM users WHERE broker='bingx' AND trader_id IS NOT NULL AND id<>? "
                           "AND status IN ('active','suspended','blocked')", (uid,)):
            st = r["prev_status"] if r["status"] == "blocked" else r["status"]
            if st in ("active", "suspended") and self.same(r["trader_id"], bx):
                return r["id"]
        for r in self.db.q("SELECT k, v FROM kv WHERE k LIKE 'join:%'"):
            v = json.loads(r["v"]) or {}
            if int(r["k"][5:]) != uid and v.get("ok") and self.same(v.get("bx"), bx):
                return int(r["k"][5:])
        return None

    def gate(self, uid, bx):
        """Колдонуучунун ар бир BingX суроосунун алдында (🚀 жана «📝 Катталуу»). None — болот, болбосо тексттин ачкычы."""
        if self.banned(uid):
            return "stopped"
        with self.db.lock:                               # эки жолу басуу / көп суроо
            if time.time() - float(self.db.kv("joint:%d" % uid) or 0) < CHECK_GAP:
                return "wait"
            seen = self.db.kv("joinu:%d" % uid) or {}
            day = int(time.time()) // 86400
            uids = seen.get("u", []) if seen.get("d") == day else []
            if bx not in uids:
                if len(uids) >= MAX_UIDS:
                    return "many"
                self.db.kv_set("joinu:%d" % uid, {"d": day, "u": uids + [bx]})
            self.db.kv_set("joint:%d" % uid, int(time.time()))
        return None

    def taken(self, u, bx):
        """UID башка адамда. Чыныгы ээси ушул болушу мүмкүн — админ бошото алат."""
        uid, o = u["id"], self.owner_of(bx, u["id"])
        key, day = "joindup:%d:%s" % (uid, bx), int(time.time()) // 86400
        if o and self.db.kv(key) != day:                 # админге күнүнө бир жолу
            self.db.kv_set(key, day)
            self.b.notify_admins("⚠️ BingX UID <code>%s</code> экинчи жолу жөнөтүлдү: %s\nАзыркы ээси: %s\nЧыныгы ээси жаңысы болсо — бошотуңуз."
                                 % (E(bx), self.b.user_link(u), self.b.user_link(self.db.user(o) or {"id": o})),
                                 ik([[("🔓 UID'ди бошотуу", "jna:free:%d:%s" % (o, bx))]]))
        return self.b.send(uid, self.t(u, "taken"))

    def claim(self, uid, bx, r=None, **kw):
        """Укукту жана ботто доступту БИР кулпуда жазуу — бардык жолдор ушул жерден өтөт; билдирүүлөр — кийин, accept'те.
        False — UID башкада же адамды админ токтоткон; "new" — доступ азыр ачылды; "had" — мурда эле ачык болчу."""
        with self.db.lock:
            if self.banned(uid) or (bx and self.owner_of(bx, uid)):
                return False
            old, u = self.rec(uid), self.db.user(uid) or {}
            self.db.kv_set("join:%d" % uid, dict({"bx": bx, "bal": float((r or {}).get("balance") or 0), "t": int(time.time()), "ok": 1}, **dict(kw, **({"in": old["in"]} if old.get("in") else {}))))
            self.db.kv_set("joinreq:%d" % uid, None)
            if u.get("status") == "active":              # BinoDex менен ачылган доступко тийбейбиз
                return "had"
            put = dict(broker="bingx", trader_id=bx, check_t=S.now_ms()) if bx else {}
            if r:
                put.update(invited=1, deposit=int(r["deposit"]), kyc=int(r["kyc"]), traded=int(r["traded"]), balance=r["balance"])
            self.b.mark_active(uid, **put)
        return "new"

    def check(self, u, bx, gated=False):
        uid = u["id"]
        no = None if gated else self.gate(uid, bx)
        if no:
            return self.b.send(uid, self.t(u, no))
        if self.owner_of(bx, uid):
            return self.taken(u, bx)
        if not self.b.bingx.ok():
            return self.to_admin(u, bx)
        try:
            r = self.b.bingx.check(bx)
        except S.Fetch as e:
            print("! join: BingX: %s" % e)
            return self.to_admin(u, bx)
        self.db.kv_set("joinreq:%d" % uid, None)          # BingX өзү жооп берди: эски кол менен текшерүү заявкасы жараксыз
        if r is None:
            return self.b.send(uid, self.t(u, "foreign"), ik([[(self.t(u, "btn_reg"), self.ref(u))], [(self.t(u, "btn_other"), "join:uid")]]))
        bal = float(r.get("balance") or 0)
        if not r.get("deposit") or bal < MIN:
            self.db.kv_set("join:%d" % uid, dict(self.rec(uid), bx=bx, bal=bal, t=int(time.time()), ok=0))
            return self.b.send(uid, self.t(u, "low"),
                               ik([[(self.t(u, "btn_chk"), "join:chk")], [(self.t(u, "btn_how"), "learn:1")], [(self.t(u, "btn_other"), "join:uid")]]))
        got = self.claim(uid, bx, r)
        if not got:                                      # API күтүп жатканда башка адам ушул UID'ни ээлеп койбосун
            return self.b.send(uid, self.t(u, "stopped")) if self.banned(uid) else self.taken(u, bx)
        return self.accept(uid, bx, got)

    def accept(self, uid, bx, got, by="BingX API"):
        """claim'ден кийинки билдирүүлөр гана: базага эч нерсе жазбайт."""
        u = self.db.user(uid)
        if got == "new":
            self.b.activate(u, by + " · 🚀", invite=False, marked=True)   # шилтеме бирөө гана: сигналдар тобуна
        else:
            self.b.notify_admins("🚀 <b>Сигналдарга кошулду</b> (%s): %s · BingX <code>%s</code>" % (E(by), self.b.user_link(u), E(bx or "—")))
        return self.send_invite(u)

    def old_member(self, u):
        """BinoDex'теги эски мүчө: ал сигналдар токтоду, жаңы шарттарды көрсөтөбүз."""
        self.b.send(u["id"], self.t(u, "old"))
        return self.show(u)

    def send_invite(self, u):
        uid = u["id"]
        if not self.ok(uid):
            return self.show(u)
        site = [(self.t(u, "btn_site"), site_url(uid))]
        cid = self.group()
        if cid:
            mem = self.b.api("getChatMember", {"chat_id": cid, "user_id": uid}) or {}
            if mem.get("status") in ("member", "administrator", "creator") or (mem.get("status") == "restricted" and mem.get("is_member")):
                return self.b.send(uid, self.t(u, "in_group"), ik([site]))
        link = self.b.personal_link(cid, "sig%d" % uid, "joininv:%d" % uid) if cid else None
        if not link:
            self.b.notify_admins("⚠️ 🚀 Сигналдар: топко шилтеме түзүлгөн жок (%s). Бот топто админби, «пригласительные ссылки» укугу барбы?" % self.b.user_link(u))
            return self.b.send(uid, self.t(u, "no_group"), ik([[(self.t(u, "btn_in"), "join:inv")], site]))
        return self.b.send(uid, self.t(u, "ok"), ik([[(self.t(u, "btn_in"), link)], site]))

    def entered(self, uid, cid):
        """Топко бот кабыл алды. Ушундай адамдарды гана кийин бот чыгара алат (курстун эски окуучуларына тийбейбиз)."""
        with self.db.lock:
            r = self.rec(uid)
            if r:
                self.db.kv_set("join:%d" % uid, dict(r, **{"in": cid}))

    # ---------- админ ----------
    def to_admin(self, u, bx):
        uid = u["id"]
        rq = self.db.kv("joinreq:%d" % uid) or {}
        if rq.get("bx") == bx and time.time() - float(rq.get("t") or 0) < 6 * 3600:   # ошол эле заявка админде турат
            return self.b.send(uid, self.t(u, "manual"))
        rid, sent = secrets.token_hex(4), 0
        self.db.kv_set("joinreq:%d" % uid, {"bx": bx, "t": int(time.time()), "rid": rid})
        for a in self.b.admins:
            sent += 1 if self.b.send(a, "🚀 <b>Сигналдар — кол менен текшерүү</b>\n%s\nBingX UID: <code>%s</code>\n"
                           "BingX API жооп берген жок. Партнёрдук кабинеттен текшериңиз: биздин шилтеме жана кеминде %g USDT." % (self.b.user_link(u), E(bx), MIN),
                        ik([[("✅ Ачуу", "jna:ok:%d:%s" % (uid, rid)), ("❌ Четке кагуу", "jna:no:%d:%s" % (uid, rid))]])) else 0
        if not sent:                                     # эч бир админге жеткен жок: «жөнөтүлдү» дебейбиз, кайра аракет кылса болот
            self.db.kv_set("joinreq:%d" % uid, None)
            return self.b.send(uid, self.t(u, "later"))
        return self.b.send(uid, self.t(u, "manual"))

    def on_admin_cb(self, admin, data):
        m = re.match(r"^jna:free:(\d+):(\d{5,15})$", data)
        if m:
            return self.free(admin, int(m.group(1)), m.group(2))
        m = re.match(r"^jna:(ok|no):(\d+):([0-9a-f]{8})$", data)
        tu = self.db.user(int(m.group(2))) if m else None
        if not tu:
            return None
        uid = tu["id"]
        with self.db.lock:                               # эки админ бир учурда баса албайт; эски баскыч иштебейт
            rq = self.db.kv("joinreq:%d" % uid) or {}
            if rq.get("rid") != m.group(3) or time.time() - float(rq.get("t") or 0) > REQ_TTL:
                return self.b.send(admin["id"], "ℹ️ Бул заявка мурда каралган же эскирген.")
            self.db.kv_set("joinreq:%d" % uid, None)
            got = self.claim(uid, rq["bx"], by=admin["id"]) if m.group(1) == "ok" else None
        if got is False:
            return self.b.send(admin["id"], "⚠️ Ачылган жок: %s" % ("бул адамды админ токтоткон (⛔)." if self.banned(uid) else "бул UID башка Telegram'га байланган."))
        if m.group(1) == "no":
            self.b.send(uid, self.t(tu, "no"))
            return self.b.send(admin["id"], "❌ Четке кагылды: %s" % self.b.user_link(tu))
        return self.accept(uid, rq["bx"], got, by="админ")

    def free(self, admin, oid, bx):
        """UID'ди бошотуу: азыркы ээсинин доступу жабылат, чыныгы ээси өзү кайра текшертет."""
        with self.db.lock:
            o, r = self.db.user(oid) or {}, self.rec(oid)
            mine = str(o.get("trader_id") or "") if o.get("broker") == "bingx" else ""
            if not self.same(r.get("bx"), bx) and not self.same(mine, bx):
                return self.b.send(admin["id"], "ℹ️ Бул UID мурда бошотулган.")
            self.db.kv_set("join:%d" % oid, None)
            if self.same(mine, bx):
                self.db.upd(oid, status="new", trader_id=None)
        if o:
            self.b.kick(o, r)
        return self.b.send(admin["id"], "🔓 UID <code>%s</code> бошотулду. Эми чыныгы ээси «🔄 Кайра текшерүү» бассын." % E(bx))

    def stats(self, aid):
        rows = [json.loads(r["v"]) or {} for r in self.db.q("SELECT v FROM kv WHERE k LIKE 'join:%'")]
        ok = sum(1 for r in rows if r.get("ok"))
        own, cid = self.db.kv("ch:join"), self.group()
        return self.b.send(aid, "🛠 <b>Админге</b>\nКошулгандар: <b>%d</b> · толуктоону күтүүдө: %d · чек: %g $\nТоп: %s\n"
                                "Топту алмаштыруу: ботту жаңы топко админ кылып, ошол топто /link жазыңыз → «🚀 Соода сигналдары»."
                           % (ok, len(rows) - ok, MIN, ("<code>%s</code>%s" % (cid, "" if own else " (курстун тобу)")) if cid else "✗ туташкан жок"))

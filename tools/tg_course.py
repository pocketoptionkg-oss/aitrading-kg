# -*- coding: utf-8 -*-
"""Курс (15.12, автор): тариф 1000 / 2500 / 5000 $ → шарттар менен тобокелге макулдук → төлөм (автордун реквизиттери)
→ чек → админ ✅/❌ → «Стан_код мастер групп» жабык тобуна жеке бир жолку шилтеме (1 адам, 24 саат).

Акча бот аркылуу өтпөйт: окуучу автордун реквизиттерине өзү төлөйт, админ чекти колу менен текшерет.
Топ: бот топто админ (чакыруу укугу) → «🎓 Курс» баскычы (on_channel/ask_channel) → kv ch:course.
Реквизиттер: админ ботко `/kurs_rekv <текст>` жазат (kv course:pay). Абал: `/kurs`.
Өчүрүү: TG_COURSE=0 (меню баскычы жашырылат)."""

import html
import json
import os
import re
import secrets
import time

E = html.escape
ON = os.environ.get("TG_COURSE", "1") != "0"
TIERS = ("1000", "2500", "5000")
AUTO_FROM = 2500          # 2500 $ жана андан жогору: топ + ИИ-автосоода системасы (автор, 15.12)
INVITE_TTL = 86400
REQ_TTL = 7 * 86400       # чек 7 күн ичинде каралбаса — эскирет

TX = {
    "kg": {
        "head": "🎓 <b>TRADER KG курсу</b>\n\nТарифти тандаңыз. Төлөмдөн кийин чекти ушул ботко жөнөтөсүз, админ текшерип, "
                "<b>жабык топко</b> жеке шилтеме келет.",
        "t1000": "💠 <b>1000 $</b> — курс + жабык топ «Стан_код мастер групп»",
        "t2500": "💎 <b>2500 $</b> — курс + жабык топ + ИИ-трейдердин автосоода системасы (адегенде демо-эсепте)",
        "t5000": "👑 <b>5000 $</b> — 2500 $ тарифиндеги бардыгы (кошумча шарттарын админ тактайт)",
        "btn_t": "{p} $",
        "terms": "📄 <b>Шарттар жана тобокел — {p} $</b>\n\n"
                 "• Курс — билим берүү кызматы. Киреше же пайыз <b>убада кылынбайт</b>: соода — тобокел, акчаны жоготуп алышыңыз мүмкүн.\n"
                 "• Жоготсоңуз болот деген акча менен гана соода кылыңыз; бир соодага депозиттин 1–2% гана; мартингейл жок; 18+.\n"
                 "• Автосоода (2500 $ жана 5000 $) — адегенде демо-эсепте. Чыныгы эсепке өзүңүздүн чечимиңиз жана өз ачкычыңыз менен гана "
                 "өтөсүз; ар бир иш-аракетти өзүңүз ырастайсыз. Акчаңыз өз биржа эсебиңизде калат, биз сиздин акчаңызды кармабайбыз.\n"
                 "• Жабык топтун шилтемеси жеке: аны башкага берүүгө болбойт.\n\n"
                 "Макул болсоңуз — төмөнкү баскычты басыңыз.",
        "btn_agree": "✅ Шарттар жана тобокел менен макулмун",
        "btn_back": "↩️ Тарифтер",
        "pay": "💳 <b>Төлөм — {p} $</b>\n\n{req}\n\nТөлөгөндөн кийин «📎 Чек жөнөтүү» баскычын басып, чектин сүрөтүн же файлын жөнөтүңүз.",
        "no_req": "Реквизиттер азырынча коюлган эмес — «🤖 Жардам» → «✉️ Админге жазуу» аркылуу сураңыз.",
        "btn_receipt": "📎 Чек жөнөтүү",
        "ask_receipt": "📎 Чектин <b>сүрөтүн же файлын</b> жөнөтүңүз ({p} $). Жокко чыгаруу — менюдан каалаган баскыч.",
        "need_file": "Сүрөт же файл керек (чек). Кайра жөнөтүңүз же менюдан башка бөлүмдү тандаңыз.",
        "sent": "✅ Чек админге жөнөтүлдү. Текшерилгенден кийин бот жабык топтун шилтемесин жөнөтөт.",
        "pending": "⏳ Сиздин {p} $ чегиңиз текшерилүүдө. Админ караганда бот өзү жазат.",
        "approved": "🎉 <b>Төлөм ырасталды — {p} $.</b>\nЖабык топко кирүү шилтемеси жеке жана бир жолку (24 саат). Аны эч кимге бербеңиз.",
        "auto": "🤖 ИИ-автосоода: админ сиз менен байланышып, адегенде <b>демо-эсепте</b> туташтырат. Чыныгы эсеп — өзүңүздүн чечимиңиз менен гана.",
        "btn_join": "🔐 Жабык топко кирүү",
        "no_group": "Жабык топ азыр даярдалып жатат. Даяр болгондо «🎓 Курс» → «🔐 Жабык топко кирүү» баскычын басыңыз.",
        "in_group": "✅ Сиз жабык топтосуз. Жаңы шилтеме керек эмес.",
        "wait_link": "⏳ Жаңы шилтеме саатына бир жолу берилет — {m} мүнөттөн кийин кайра басыңыз.",
        "rejected": "❌ Чек ырасталган жок. Суроо болсо — «🤖 Жардам» → «✉️ Админге жазуу».",
        "member": "✅ Сиз курска катталгансыз — <b>{p} $</b>. Жабык топко жаңы шилтеме керек болсо, төмөнкү баскычты басыңыз.",
        "join_need": "🔒 Бул топ — курстун катышуучулары үчүн. Ботто «🎓 Курс» бөлүмүнөн тарифти тандап, төлөмдөн кийин кириңиз.",
    },
    "ru": {
        "head": "🎓 <b>Курс TRADER KG</b>\n\nВыберите тариф. После оплаты отправьте чек в этот бот — админ проверит, "
                "и вам придёт личная ссылка в <b>закрытую группу</b>.",
        "t1000": "💠 <b>1000 $</b> — курс + закрытая группа «Стан_код мастер групп»",
        "t2500": "💎 <b>2500 $</b> — курс + закрытая группа + система автоторговли ИИ-трейдера (сначала на демо-счёте)",
        "t5000": "👑 <b>5000 $</b> — всё из тарифа 2500 $ (дополнительные условия уточнит админ)",
        "btn_t": "{p} $",
        "terms": "📄 <b>Условия и риски — {p} $</b>\n\n"
                 "• Курс — образовательная услуга. Доход или проценты <b>не обещаются</b>: торговля — это риск, вы можете потерять деньги.\n"
                 "• Торгуйте только деньгами, которые готовы потерять; на сделку — 1–2% депозита; без мартингейла; 18+.\n"
                 "• Автоторговля (2500 $ и 5000 $) — сначала на демо-счёте. На реальный счёт — только по вашему решению и с вашим "
                 "собственным ключом; каждое действие подтверждаете вы. Деньги остаются на вашем счёте биржи, мы ваши деньги не держим.\n"
                 "• Ссылка в закрытую группу личная: передавать её другим нельзя.\n\n"
                 "Если согласны — нажмите кнопку ниже.",
        "btn_agree": "✅ Согласен с условиями и рисками",
        "btn_back": "↩️ Тарифы",
        "pay": "💳 <b>Оплата — {p} $</b>\n\n{req}\n\nПосле оплаты нажмите «📎 Отправить чек» и пришлите фото или файл чека.",
        "no_req": "Реквизиты пока не указаны — спросите через «🤖 Помощь» → «✉️ Написать админу».",
        "btn_receipt": "📎 Отправить чек",
        "ask_receipt": "📎 Пришлите <b>фото или файл</b> чека ({p} $). Отменить — любая кнопка меню.",
        "need_file": "Нужно фото или файл (чек). Пришлите ещё раз или выберите другой раздел в меню.",
        "sent": "✅ Чек отправлен админу. После проверки бот пришлёт ссылку в закрытую группу.",
        "pending": "⏳ Ваш чек на {p} $ на проверке. Бот напишет, когда админ его рассмотрит.",
        "approved": "🎉 <b>Оплата подтверждена — {p} $.</b>\nСсылка в закрытую группу личная и одноразовая (24 часа). Никому её не передавайте.",
        "auto": "🤖 ИИ-автоторговля: админ свяжется с вами и подключит сначала на <b>демо-счёте</b>. Реальный счёт — только по вашему решению.",
        "btn_join": "🔐 Войти в закрытую группу",
        "no_group": "Закрытая группа ещё готовится. Когда будет готова, нажмите «🎓 Курс» → «🔐 Войти в закрытую группу».",
        "in_group": "✅ Вы уже в закрытой группе. Новая ссылка не нужна.",
        "wait_link": "⏳ Новая ссылка выдаётся раз в час — нажмите снова через {m} мин.",
        "rejected": "❌ Чек не подтверждён. Есть вопросы — «🤖 Помощь» → «✉️ Написать админу».",
        "member": "✅ Вы записаны на курс — <b>{p} $</b>. Если нужна новая ссылка в закрытую группу — нажмите кнопку ниже.",
        "join_need": "🔒 Эта группа — для участников курса. В боте выберите тариф в разделе «🎓 Курс» и войдите после оплаты.",
    },
}


def L(u):
    return TX.get((u or {}).get("lang") or "kg", TX["kg"])


def ik(rows):
    kb = []
    for r in rows:
        row = [{"text": t, "url": v} if re.match(r"^(https?|tg)://", v) else {"text": t, "callback_data": v} for t, v in r if v]
        if row:
            kb.append(row)
    return {"inline_keyboard": kb}


class Course:
    def __init__(self, bot):
        self.b = bot
        self.db = bot.db

    # ---------- колдонуучу ----------
    def paid(self, uid):
        return self.db.kv("crs:%d" % uid)

    def pending(self, uid):
        rq = self.db.kv("crsreq:%d" % uid)
        return rq if rq and time.time() - rq.get("t", 0) < REQ_TTL else None

    def show(self, u):
        uid, t = u["id"], L(u)
        p = self.paid(uid)
        if p:
            return self.b.send(uid, t["member"].format(p=p["tier"]), ik([[(t["btn_join"], "crs:inv")]]))
        rq = self.pending(uid)
        if rq:
            return self.b.send(uid, t["pending"].format(p=rq["tier"]))
        text = t["head"] + "\n\n" + "\n".join(t["t" + x] for x in TIERS)
        return self.b.send(uid, text, ik([[(t["btn_t"].format(p=x), "crs:t:" + x) for x in TIERS]]))

    def on_cb(self, u, data):
        uid, t = u["id"], L(u)
        parts = data.split(":")
        x = parts[2] if len(parts) > 2 else ""
        if parts[1] in ("t", "ok", "pay") and x not in TIERS:
            return None
        if parts[1] in ("t", "ok", "pay") and (self.pending(uid) or self.paid(uid)):   # Codex: каралбаган чек турганда жаңы заявка жок
            return self.show(u)
        if parts[1] == "t":
            self.db.kv_set("crssel:%d" % uid, x)
            return self.b.send(uid, t["terms"].format(p=x), ik([[(t["btn_agree"], "crs:ok:" + x)], [(t["btn_back"], "crs:home")]]))
        if parts[1] == "ok":
            if self.db.kv("crssel:%d" % uid) != x:      # Codex: тариф мурда тандалган болушу керек
                return self.on_cb(u, "crs:t:" + x)
            self.db.kv_set("crsagree:%d" % uid, {"tier": x, "t": int(time.time())})
            req = self.db.kv("course:pay")
            return self.b.send(uid, t["pay"].format(p=x, req=E(req) if req else t["no_req"]),
                               ik([[(t["btn_receipt"], "crs:pay:" + x)], [(t["btn_back"], "crs:home")]]))
        if parts[1] == "pay":
            ag = self.db.kv("crsagree:%d" % uid) or {}
            if ag.get("tier") != x:                      # шарттарга макулдуксуз чек кабыл алынбайт
                return self.on_cb(u, "crs:t:" + x)
            self.db.upd(uid, step="crs:" + x)
            return self.b.send(uid, t["ask_receipt"].format(p=x))
        if parts[1] == "inv":
            return self.send_invite(u)
        if parts[1] == "home":
            return self.show(u)
        return None

    def on_step(self, u, m):
        uid, t = u["id"], L(u)
        x = (u.get("step") or "")[4:]
        if x not in TIERS:
            self.db.upd(uid, step=None)
            return None
        if not (m.get("photo") or m.get("document")):
            return self.b.send(uid, t["need_file"])
        self.db.upd(uid, step=None)
        if self.pending(uid) or self.paid(uid) or (self.db.kv("crsagree:%d" % uid) or {}).get("tier") != x:
            return self.show(u)
        rid = secrets.token_hex(4)                       # Codex: эски баскычтар жаңы заявкага колдонулбасын
        self.db.kv_set("crsreq:%d" % uid, {"tier": x, "t": int(time.time()), "mid": m["message_id"], "rid": rid})
        for a in self.b.admins:
            self.b.send(a, "🎓 <b>Курс — чек</b> · <b>%s $</b>\n%s\nСумма чекте %s $ экенин текшериңиз." % (x, self.b.user_link(u), x),
                        ik([[("✅ Ырастоо / Подтвердить", "cra:ok:%d:%s:%s" % (uid, x, rid)), ("❌ Четке кагуу", "cra:no:%d:%s" % (uid, rid))]]))
            self.b.api("copyMessage", {"chat_id": a, "from_chat_id": uid, "message_id": m["message_id"]})
        return self.b.send(uid, t["sent"], self.b.menu_kb(u))

    def send_invite(self, u):
        uid, t = u["id"], L(u)
        p = self.paid(uid)
        if not p:
            return self.show(u)
        cid = self.db.kv("ch:course")
        if not cid:
            return self.b.send(uid, t["no_group"])
        mem = self.b.api("getChatMember", {"chat_id": cid, "user_id": uid}) or {}
        if mem.get("status") in ("member", "administrator", "creator", "restricted"):
            return self.b.send(uid, t["in_group"])
        last = int(self.db.kv("crsinv:%d" % uid) or 0)   # бир жолку шилтемелерди көп чыгарып, башкаларга таратпасын
        if time.time() - last < 3600:
            return self.b.send(uid, t["wait_link"].format(m=int((3600 - (time.time() - last)) // 60) + 1))
        self.db.kv_set("crsinv:%d" % uid, int(time.time()))
        r = self.b.api("createChatInviteLink", {"chat_id": cid, "name": "crs%d" % uid, "member_limit": 1, "expire_date": int(time.time()) + INVITE_TTL})
        link = (r or {}).get("invite_link")
        if not link:
            self.b.notify_admins("⚠️ Курс: топко шилтеме түзүлгөн жок — бот топто админби, «пригласительные ссылки» укугу барбы? (%s)" % self.b.user_link(u))
            return self.b.send(uid, t["no_group"])
        return self.b.send(uid, t["approved"].format(p=p["tier"]), ik([[(t["btn_join"], link)]]))

    # ---------- админ ----------
    def on_admin_cb(self, admin, data, msg):
        m = re.match(r"^cra:(ok|no):(\d+)(?::(\d+))?:([0-9a-f]{8})$", data)
        if not m:
            return None
        act, uid, x, rid = m.group(1), int(m.group(2)), m.group(3), m.group(4)
        tu = self.db.user(uid)
        if not tu:
            return None
        who = self.b.user_link(admin)
        with self.db.lock:                               # Codex: текшерүү + өчүрүү бир кулпуда — эки админ бир учурда баса албайт
            rq = self.db.kv("crsreq:%d" % uid)
            if not rq or rq.get("rid") != rid:           # башка админ мурда карап койгон же бул эски заявка
                done = self.paid(uid)
                return self.b.send(admin["id"], "ℹ️ Бул чек мурда каралган же эскирген%s." % ((" — ырасталган %s $" % done["tier"]) if done else ""))
            self.db.kv_set("crsreq:%d" % uid, None)
        if act == "no":
            self.b.send(uid, L(tu)["rejected"])
            return self.b.notify_admins("❌ Курс чеги четке кагылды: %s · %s" % (self.b.user_link(tu), who))
        if x not in TIERS or x != rq.get("tier"):
            return self.b.send(admin["id"], "⚠️ Тариф дал келбейт — чек кайра жөнөтүлүшү керек.")
        self.db.kv_set("crs:%d" % uid, {"tier": x, "t": int(time.time()), "by": admin["id"]})
        self.send_invite(tu)
        if int(x) >= AUTO_FROM:
            self.b.send(uid, L(tu)["auto"])
        return self.b.notify_admins("✅ Курс %s $ ырасталды: %s · %s%s" % (x, self.b.user_link(tu), who,
                                    " · 🤖 автосоода: демо-эсепке туташтыруу керек" if int(x) >= AUTO_FROM else ""))

    def on_admin_cmd(self, u, cmd, text):
        uid = u["id"]
        if cmd == "/kurs_rekv":
            v = text.split(" ", 1)[1].strip() if " " in text else ""
            if not v:
                return self.b.send(uid, "Жазыңыз: <code>/kurs_rekv реквизиттер (банк, карта/номер, USDT дареги…)</code>")
            self.db.kv_set("course:pay", v[:1500])
            return self.b.send(uid, "✅ Курстун реквизиттери сакталды:\n\n" + E(v[:1500]))
        rows = self.db.q("SELECT k, v FROM kv WHERE k LIKE 'crs:%'")
        n = {}
        for r in rows:
            try:
                tier = json.loads(r["v"]).get("tier")
            except (ValueError, AttributeError):
                continue
            n[tier] = n.get(tier, 0) + 1
        pend = len(self.db.q("SELECT k FROM kv WHERE k LIKE 'crsreq:%'"))
        cid = self.db.kv("ch:course")
        req = self.db.kv("course:pay")
        return self.b.send(uid, "🎓 <b>Курс</b>\nТоп: %s\nРеквизиттер: %s\nТөлөгөндөр: %s\nКаралбаган чектер: %d\n\n"
                                "Реквизит коюу: <code>/kurs_rekv …</code>\nТопту туташтыруу: ботту топко админ кылып кошуңуз → «🎓 Курс» баскычы."
                           % ("✓ <code>%s</code>" % cid if cid else "✗ туташкан жок", E(req[:200]) if req else "✗ жок",
                              ", ".join("%s $: %d" % (k, v) for k, v in sorted(n.items())) or "0", pend))

    def on_join_request(self, cid, uid, lang):
        """Топко өтүнүч менен кирүү: төлөгөн болсо ырастайт, болбосо — четке кагат + түшүндүрмө."""
        if self.paid(uid) or self.b.is_admin(uid):
            self.b.api("approveChatJoinRequest", {"chat_id": cid, "user_id": uid})
            return True
        self.b.api("declineChatJoinRequest", {"chat_id": cid, "user_id": uid})
        self.b.api("sendMessage", {"chat_id": uid, "text": TX.get(lang, TX["kg"])["join_need"], "parse_mode": "HTML"}, chat=uid)
        return False

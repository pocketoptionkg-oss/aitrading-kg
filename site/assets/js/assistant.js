/* AITRADING.KG — ИИ-жардамчы (бурчтагы чат). Ар бир бетте жана тиркемеде (PWA).
   Сервер: /api/assistant (functions/api/assistant.js → Claude же ChatGPT). Ачкыч браузерде жок.
   10.12: жардамчы — гид: тандоо → катталуу → толуктоо → боттогу текшерүү → сигнал менен соода.
   Сервер жок болсо (локалдык көрүү, ачкыч коюла элек, интернет үзүлдү) — негизги суроолорго даяр жооптор чыгат. */
(function () {
  "use strict";
  if (window.ATAssist || !window.AT) return;

  var API = "api/assistant";
  var STORE = "aitrading-assist-v1", TTL = 24 * 3600 * 1000, KEEP = 20;
  var NUDGE = "aitrading-assist-nudge";

  var TXT = {
    ky: {
      fab: "ИИ-жардамчы",
      title: "ИИ-жардамчы",
      sub: "Трейдинг боюнча гана",
      hello: "Салам! Мен AITRADING'дин ИИ-жардамчысымын. Сизди башынан аягына чейин жетелейм: брокерди тандоо, катталуу, эсепти толуктоо, боттогу текшерүү жана сигнал менен биринчи соода. Азыр кайсы кадамдасыз?",
      ph: "Суроо жазыңыз…",
      send: "Жөнөтүү",
      clear: "Жаңы маек",
      close: "Жабуу",
      foot: "ИИ жаңылышы мүмкүн · Финансылык кеңеш эмес · 18+",
      nudge: "Нөлдөн баштайсызбы? Катталуудан биринчи соодага чейин жетелейм",
      typing: "Жазып жатат…",
      offline: "ИИ азыр туташкан эмес — негизги жоопту көрсөтөм.",
      limit: "Суроолор өтө көп болуп кетти — бир мүнөттөн кийин кайра жазыңыз.",
      busy: "ИИ азыр бош эмес — бир мүнөттөн кийин кайра жазыңыз.",
      chips: ["Нөлдөн баштайм — эмне кылам?", "Кантип катталам?", "Эсепти кантип толуктайм?", "Катталдым — эми эмне?", "Сигнал менен кантип соода кылам?", "BingX же BinoDex — кайсынысы?"],
      b_signals: "ИИ-сигналдар", b_bot: "Telegram-бот", b_register: "Катталуу боюнча сабак", b_learn: "Видео сабактар", b_security: "Коопсуздук", b_tools: "Куралдар"
    },
    ru: {
      fab: "ИИ-помощник",
      title: "ИИ-помощник",
      sub: "Только о трейдинге",
      hello: "Привет! Я ИИ-помощник AITRADING. Проведу вас от начала до конца: выбор брокера, регистрация, пополнение, проверка в боте и первая сделка по сигналу. На каком вы сейчас шаге?",
      ph: "Напишите вопрос…",
      send: "Отправить",
      clear: "Новый чат",
      close: "Закрыть",
      foot: "ИИ может ошибаться · Не финансовый совет · 18+",
      nudge: "Начинаете с нуля? Проведу от регистрации до первой сделки",
      typing: "Печатает…",
      offline: "ИИ сейчас не подключён — показываю основной ответ.",
      limit: "Слишком много вопросов подряд — напишите через минуту.",
      busy: "ИИ сейчас занят — попробуйте через минуту.",
      chips: ["Начинаю с нуля — что делать?", "Как зарегистрироваться?", "Как пополнить счёт?", "Зарегистрировался — что дальше?", "Как торговать по сигналу?", "BingX или BinoDex — что выбрать?"],
      b_signals: "ИИ-сигналы", b_bot: "Telegram-бот", b_register: "Инструкция по регистрации", b_learn: "Видеоуроки", b_security: "Безопасность", b_tools: "Инструменты"
    }
  };

  /* Сервер жок кездеги даяр жооптор — чынчыл, сандар жок, ар биринде кийинки кадам */
  var FAQ = {
    ky: {
      start: "Нөлдөн баштоо — 5 кадам:\n1. **Платформа**: кыска соода (1–15 мүн, «Жогору/Төмөн») — **BinoDex**; крипта жана акция токендери — **BingX**.\n2. **Катталуу** биздин шилтеме менен (BinoDex'те реферал коду **traderkg**).\n3. **Демо** эсепте 10–20 соода жасап көрүңүз.\n4. **Толуктоо**: BinoDex — кеминде 20 доллар; жоготууга даяр сумма гана.\n5. **Ботто текшерүү**: «📝 Катталуу» → BinoDex → «🔐 BinoDex аркылуу текшерүү» — сигналдар ачылат.\nСоода тобокелдиктүү, 18+.\n[[binodex]]\n[[bot]]",
      next: "Катталган болсоңуз, кийинки кадам:\n1. Эсепти толуктаңыз (BinoDex — кеминде 20 доллар).\n2. Telegram-ботто «📝 Катталуу» → платформаны тандаңыз.\n3. BinoDex: «🔐 BinoDex аркылуу текшерүү» (скриншотсуз) же «✅ ID жөнөтүү» + толуктоонун скриншоту. BingX: профилдеги UID'ди «✅ UID жөнөтүү» менен жибериңиз — бот өзү текшерет.\n4. Статус «👤 Профиль» бөлүмүндө көрүнөт; «Активдүү» болгондо сигналдар ушул чатка келет.\n[[bot]]",
      trade: "Сигнал менен соода (BinoDex):\n1. Сигналдагы активди ачыңыз (мисалы EUR/USD).\n2. Ошол эле мөөнөттү коюңуз (экспирация, мүнөт).\n3. Сумма — балансыңыздын 1–2% гана.\n4. Сигналдагыдай «Жогору» же «Төмөн» басыңыз — сигнал келери менен.\n5. Мөөнөт бүткөндө бот натыйжаны ✓/✗ жиберет.\nКатары менен 2–3 минус болсо — тыныгуу. Мартингейл (ставканы эки эселөө) кылбаңыз.\n[[signals]]",
      site: "Сайтта: **ИИ-анализ жана сигналдар**, тренддер, жаңылыктар жана экономикалык календарь, видео сабактар, катталуу боюнча кадамдар, куралдар (коркуу/ач көздүк индекси, ликвиддүүлүк картасы) жана коопсуздук. Ботто: ⭐ Сигналдар, 📝 Катталуу, 📚 Окуу, 👤 Профиль, 💬 Колдоо (ИИ жооп берет).\n[[signals]]\n[[bot]]",
      register: "Катталуу 3 кадам:\n1. Платформаны тандаңыз: крипта жана акция токендери — **BingX**, валюта жуптары боюнча кыска соода — **BinoDex**.\n2. Төмөнкү баскыч менен биздин өнөктөш шилтеме аркылуу катталыңыз. BinoDex'те «реферал коду» талаасына **traderkg** жазыңыз.\n3. Платформадагы ID'ңизди Telegram-ботко жибериңиз — команданын сигналдарына жол ачылат.\nБул өнөктөш шилтеме: сизге кошумча акы жок. Соода тобокелдиктүү, 18+.\n[[register]]\n[[binodex]]",
      deposit: "Эсепти толуктоо:\n1. **BingX**: Активдер → Депозит. USDT жөнөтсөңүз, тармак (TRC20, BEP20 ж.б.) жөнөтүүчү менен бирдей болсун — болбосо акча жоголот. Же P2P аркылуу текшерилген сатуучулардан USDT сатып алыңыз (өлкөдө болсо).\n2. **BinoDex**: платформадагы депозит бөлүмүндө көрсөтүлгөн ыкмалар.\nАлгач демо эсепте машыгып, анан аз сумма менен баштаңыз — жоготууга даяр болбогон акчаны салбаңыз.\n[[learn]]",
      signal: "Сигналдарды ИИ-анализ бетинде көрүңүз: модель жандуу маалымат боюнча «Жогору/Төмөн» ыктымалдыгын эсептейт, ал эми артыкчылык аз болсо — «сигнал жок» дейт. Бул кепилдик эмес, ыктымалдык. Мен бул жерде сигналды ойлоп таппайм.\n[[signals]]",
      stop: "Стоп-лосс эрежелери:\n1. Бир соодада депозиттин 1–2% гана тобокелдикке коюңуз.\n2. Сатып алсаңыз — стопту жакынкы колдоо деңгээлинен бир аз төмөн, сатсаңыз — каршылыктан бир аз жогору.\n3. Тейк-профит стоптон 1.5–2 эсе алыс болсун.\n4. Стопту эч качан алыстатпаңыз.\nBinoDex'те стоп жок — тобокелдик бүт ставка, ошондуктан ставка кичине болсун, мартингейл кылбаңыз.\n[[signals]]",
      which: "**BingX** — крипта биржасы: монета жана акция токендерин сатып алып кармайсыз (спот) же фьючерс. Узак мөөнөткө ылайыктуу.\n**BinoDex** — валюта жуптары жана алтын боюнча 1–15 мүнөттүк кыска соода «Жогору/Төмөн». Демо эсеп бар — машыгуудан баштаңыз.\nЭкөө тең тобокелдиктүү, 18+.\n[[bingx]]\n[[binodex]]",
      security: "Коопсуздук: сырсөздү, seed-фразаны жана 2FA кодун эч кимге бербеңиз — чыныгы колдоо кызматы аларды сурабайт. 2FA, антифишинг кодун жана чыгаруу даректеринин ак тизмесин күйгүзүңүз.\n[[security]]",
      other: "Мен трейдинг боюнча гана жардам берем: катталуу, эсепти толуктоо, соода, стоп-лосс жана сигналдар. Төмөнкү суроолордун бирин тандаңыз же өзүңүздүн трейдинг суроону жазыңыз."
    },
    ru: {
      start: "Старт с нуля — 5 шагов:\n1. **Платформа**: короткие сделки (1–15 мин, «Вверх/Вниз») — **BinoDex**; крипта и токены акций — **BingX**.\n2. **Регистрация** по нашей ссылке (в BinoDex реферальный код **traderkg**).\n3. **Демо**: сделайте 10–20 сделок на демо-счёте.\n4. **Пополнение**: BinoDex — минимум 20 долларов; только сумма, которую не жалко потерять.\n5. **Проверка в боте**: «📝 Регистрация» → BinoDex → «🔐 Проверить через BinoDex» — сигналы откроются.\nТорговля рискованна, 18+.\n[[binodex]]\n[[bot]]",
      next: "Если вы уже зарегистрировались, следующий шаг:\n1. Пополните счёт (BinoDex — минимум 20 долларов).\n2. В Telegram-боте нажмите «📝 Регистрация» → выберите платформу.\n3. BinoDex: «🔐 Проверить через BinoDex» (без скриншота) или «✅ Отправить ID» + скриншот пополнения. BingX: отправьте UID из профиля кнопкой «✅ Отправить UID» — бот проверит сам.\n4. Статус виден в «👤 Профиль»; когда «Активен» — сигналы приходят в чат.\n[[bot]]",
      trade: "Сделка по сигналу (BinoDex):\n1. Откройте актив из сигнала (например EUR/USD).\n2. Поставьте то же время (экспирация, минуты).\n3. Сумма — только 1–2% баланса.\n4. Нажмите «Вверх» или «Вниз», как в сигнале, — сразу после сигнала.\n5. После экспирации бот пришлёт результат ✓/✗.\nПосле 2–3 минусов подряд — перерыв. Без мартингейла (удвоения ставки).\n[[signals]]",
      site: "На сайте: **ИИ-анализ и сигналы**, тренды, новости и экономический календарь, видеоуроки, пошаговая регистрация, инструменты (индекс страха и жадности, карта ликвидности) и безопасность. В боте: ⭐ Сигналы, 📝 Регистрация, 📚 Обучение, 👤 Профиль, 💬 Поддержка (отвечает ИИ).\n[[signals]]\n[[bot]]",
      register: "Регистрация за 3 шага:\n1. Выберите платформу: крипта и токены акций — **BingX**, короткие сделки на валютных парах — **BinoDex**.\n2. Зарегистрируйтесь по нашей партнёрской ссылке кнопкой ниже. В BinoDex в поле «реферальный код» впишите **traderkg**.\n3. Отправьте ID платформы в Telegram-бот — откроется доступ к сигналам команды.\nЭто партнёрская ссылка: для вас без доплат. Торговля рискованна, 18+.\n[[register]]\n[[binodex]]",
      deposit: "Пополнение счёта:\n1. **BingX**: Активы → Депозит. Если отправляете USDT, сеть (TRC20, BEP20 и т.д.) должна совпадать с сетью отправителя — иначе деньги потеряются. Или купите USDT через P2P у проверенных продавцов (если доступно в вашей стране).\n2. **BinoDex**: способы, указанные в разделе пополнения на платформе.\nСначала потренируйтесь на демо-счёте, потом начните с небольшой суммы — не вкладывайте то, что не готовы потерять.\n[[learn]]",
      signal: "Сигналы смотрите на странице ИИ-анализа: модель считает вероятность «Вверх/Вниз» по живым данным, а если преимущество маленькое — пишет «сигнала нет». Это вероятность, не гарантия. Здесь я сигналы не выдумываю.\n[[signals]]",
      stop: "Правила стоп-лосса:\n1. Рискуйте в одной сделке только 1–2% депозита.\n2. Покупка — стоп чуть ниже ближайшей поддержки, продажа — чуть выше сопротивления.\n3. Тейк-профит в 1.5–2 раза дальше стопа.\n4. Никогда не отодвигайте стоп.\nВ BinoDex стопа нет — риск это вся ставка, поэтому ставка должна быть маленькой, без мартингейла.\n[[signals]]",
      which: "**BingX** — криптобиржа: покупаете и держите монеты и токены акций (спот) или торгуете фьючерсами. Подходит на длинную дистанцию.\n**BinoDex** — короткие сделки «Вверх/Вниз» на 1–15 минут по валютным парам и золоту. Есть демо-счёт — начните с тренировки.\nОбе рискованны, 18+.\n[[bingx]]\n[[binodex]]",
      security: "Безопасность: никому не сообщайте пароль, seed-фразу и коды 2FA — настоящая поддержка их не спрашивает. Включите 2FA, антифишинговый код и белый список адресов вывода.\n[[security]]",
      other: "Я помогаю только по трейдингу: регистрация, пополнение, сделки, стоп-лосс и сигналы. Выберите вопрос ниже или напишите свой вопрос о трейдинге."
    }
  };
  var INTENTS = [
    ["start", /нөлдөн|нолдон|с нуля|баштайм|начать|начина|новичок|жаңы баштаган|эмнеден баштайм|с чего/i],
    ["next", /эми эмне|что дальше|кийинки|катталдым|зарегистрировал|текшер|провер|id|uid|статус|профил|доступ/i],
    ["trade", /кантип соода|как торговать|сигнал менен|по сигналу|экспирац|ставк|сделк/i],
    ["site", /сайтта|на сайте|ботто|в боте|бөлүм|раздел|меню/i],
    ["register", /катта|регистр|зарегистр|аккаунт|ачсам|кантип баштайм|как начать|referral|реферал/i],
    ["deposit", /толукта|пополн|депозит|deposit|акча сал|вывод|чыгар|withdraw|p2p|usdt/i],
    ["stop", /стоп|stop|тейк|take|тобокел|риск|risk|лосс|loss/i],
    ["signal", /сигнал|signal|прогноз|азыр кайсы|что купить|эмне сатып|кайсы жуп/i],
    ["which", /bingx|бингх|бинг|binodex|бинодекс|кайсынысы|что выбрать|айырма|разниц/i],
    ["security", /коопсуз|безопас|seed|сид|2fa|алдамчы|мошен|scam|взлом/i]
  ];

  function L() { return AT.lang() === "ru" ? "ru" : "ky"; }
  function tx(k) { return (TXT[L()] && TXT[L()][k]) || TXT.ky[k] || k; }
  function esc(s) {
    return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
    });
  }
  function load() {
    try {
      var d = JSON.parse(localStorage.getItem(STORE) || "null");
      if (d && Date.now() - d.t < TTL && Array.isArray(d.msgs)) return d.msgs;
    } catch (e) { /* */ }
    return [];
  }
  function save() {
    try { localStorage.setItem(STORE, JSON.stringify({ t: Date.now(), msgs: msgs.slice(-KEEP) })); } catch (e) { /* */ }
  }

  /* ---------- Беттин абалы: ИИ-анализатор ачык болсо — анын сигналы жана ⭐ тизмеси ---------- */
  function pageCtx() {
    var c = { page: (document.body && document.body.getAttribute("data-page")) || "" };
    var el = document.querySelector("[data-ai-analyst]"), a = el && el._aia;
    if (!a) return c;
    try {
      var R = a.res, ml = R && R.ml, cs = a.cs, dir = null;
      if (ml) { var edge = ml.acc - ml.base; dir = edge > 0.01 ? (ml.p >= 0.55 ? 1 : ml.p <= 0.45 ? -1 : 0) : 0; }
      c.analyst = {
        name: a.nameOf ? a.nameOf(a.base) : a.base, mkt: a.mkt, tf: a.tf,
        price: cs && cs.length ? cs[cs.length - 1].close : null,
        ml: ml ? { p: ml.p, acc: ml.acc, base: ml.base } : null, dir: R ? dir : null,
        exp: a.mkt === "binodex" ? a.exp : null,
        support: R && R.levels && R.levels.support ? R.levels.support.price : null,
        resistance: R && R.levels && R.levels.resistance ? R.levels.resistance.price : null
      };
      if (a.best && a.best.top) {
        c.best = {
          mkt: a.best.mkt, exp: a.best.exp, ageMin: Math.round((Date.now() - a.best.t) / 60000),
          top: a.best.top.map(function (x) { return { name: x.name, dir: x.dir, p: x.p }; })
        };
      }
    } catch (e) { /* */ }
    return c;
  }

  /* ---------- Жооп: жөнөкөй markdown + баскычтар ---------- */
  var MARK = /\[\[(bingx|binodex|signals|bot|register|learn|security|tools)\]\]/gi;
  function splitMarks(text) {
    var marks = [];
    var clean = String(text || "").replace(MARK, function (_, k) {
      k = k.toLowerCase();
      if (marks.indexOf(k) < 0) marks.push(k);
      return "";
    }).replace(/\[\[[a-z]*\]?$/i, "").replace(/\n{3,}/g, "\n\n").trim();
    return { text: clean, marks: marks.slice(0, 3) };
  }
  function inline(s) {
    return esc(s).replace(/\*\*([^*]+)\*\*/g, "<b>$1</b>");
  }
  function md(text) {
    var out = [], list = null;
    String(text).split("\n").forEach(function (line) {
      var t = line.trim(), m;
      if ((m = /^(\d+)[.)]\s+(.*)$/.exec(t)) || (m = /^[-•*]\s+(.*)$/.exec(t))) {
        var ordered = m.length === 3, item = ordered ? m[2] : m[1];
        var tag = ordered ? "ol" : "ul";
        if (!list || list.tag !== tag) { list = { tag: tag, items: [] }; out.push(list); }
        list.items.push(item);
        return;
      }
      list = null;
      if (t) out.push("<p>" + inline(t) + "</p>");
    });
    return out.map(function (x) {
      return typeof x === "string" ? x : "<" + x.tag + ">" + x.items.map(function (i) { return "<li>" + inline(i) + "</li>"; }).join("") + "</" + x.tag + ">";
    }).join("");
  }
  function btnHtml(k) {
    switch (k) {
      case "bingx": return AT.refUrl("bingx") ? '<a class="btn btn-blue btn-sm" data-ref="bingx" href="#">' + esc(AT.t("cta.reg_bingx")) + "</a>" : "";
      case "binodex": return AT.refUrl("binodex") ? '<a class="btn btn-mint btn-sm" data-ref="binodex" href="#">' + esc(AT.t("cta.reg_binodex")) + "</a>" : "";
      case "bot": return AT.botUrl("assistant") ? '<a class="btn btn-ghost btn-sm" data-bot="assistant" href="#">' + esc(tx("b_bot")) + "</a>" : "";
      case "signals": return '<a class="btn btn-ghost btn-sm" href="forecast.html?s=FX_EURUSD&amp;exp=1">' + esc(tx("b_signals")) + " →</a>";
      case "register": return '<a class="btn btn-ghost btn-sm" href="register.html">' + esc(tx("b_register")) + " →</a>";
      case "learn": return '<a class="btn btn-ghost btn-sm" href="learn.html">' + esc(tx("b_learn")) + " →</a>";
      case "security": return '<a class="btn btn-ghost btn-sm" href="security.html">' + esc(tx("b_security")) + " →</a>";
      case "tools": return '<a class="btn btn-ghost btn-sm" href="tools.html">' + esc(tx("b_tools")) + " →</a>";
    }
    return "";
  }

  /* ---------- Терезе ---------- */
  var root, fab, panel, list, form, input, sendBtn, msgs = load(), busy = false, nudgeEl = null;
  var cssReady = new Promise(function (res) {
    var l = document.createElement("link");
    l.rel = "stylesheet";
    l.href = (window.AT && AT.vq ? AT.vq("assets/css/assistant.css") : "assets/css/assistant.css");
    l.onload = res; l.onerror = res;
    document.head.appendChild(l);
    setTimeout(res, 2000);
  });

  var ICON = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 2.5l1.6 4.1 4.1 1.6-4.1 1.6L12 14l-1.6-4.2-4.1-1.6 4.1-1.6z" fill="currentColor"/><path d="M18.5 13l.9 2.3 2.3.9-2.3.9-.9 2.3-.9-2.3-2.3-.9 2.3-.9zM6 15.5l.7 1.8 1.8.7-1.8.7L6 20.5l-.7-1.8-1.8-.7 1.8-.7z" fill="currentColor" opacity=".75"/></svg>';

  function build() {
    root = document.createElement("div");
    root.className = "aib";
    root.innerHTML =
      '<button type="button" class="aib-fab" aria-expanded="false" aria-controls="aib-panel">' + ICON + '<span class="aib-fab-l"></span></button>' +
      '<section class="aib-panel" id="aib-panel" role="dialog" aria-modal="false" aria-labelledby="aib-title" hidden>' +
      '<header class="aib-head"><span class="aib-ava">' + ICON + '</span><div class="aib-ttl"><b id="aib-title"></b><small><i class="aib-dot"></i><span class="aib-sub"></span></small></div>' +
      '<button type="button" class="aib-ic aib-clear"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 12a8 8 0 1 0 2.4-5.7M4 4v4h4" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/></svg></button>' +
      '<button type="button" class="aib-ic aib-snd" aria-pressed="false">🔇</button>' +
      '<button type="button" class="aib-ic aib-x">×</button></header>' +
      '<div class="aib-list" role="log" aria-live="polite"></div>' +
      '<form class="aib-form"><textarea rows="1" maxlength="1500" required></textarea><button type="button" class="aib-mic" hidden aria-label="mic">🎤</button><button type="submit" class="aib-send"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 12l16-8-6 16-2.5-6.5z" fill="currentColor"/></svg></button></form>' +
      '<p class="aib-foot"></p>' +
      "</section>";
    document.body.appendChild(root);
    fab = root.querySelector(".aib-fab");
    panel = root.querySelector(".aib-panel");
    list = root.querySelector(".aib-list");
    form = root.querySelector(".aib-form");
    input = form.querySelector("textarea");
    sendBtn = form.querySelector(".aib-send");

    fab.addEventListener("click", function () { toggle(panel.hidden); });
    root.querySelector(".aib-x").addEventListener("click", function () { toggle(false); });
    root.querySelector(".aib-clear").addEventListener("click", function () {
      if (busy) return;
      msgs = []; save(); render();
      AT.track("assist_clear", {});
    });
    form.addEventListener("submit", function (e) { e.preventDefault(); ask(input.value); });
    initVoice();
    input.addEventListener("keydown", function (e) {
      if (e.key === "Enter" && !e.shiftKey && !e.isComposing) { e.preventDefault(); ask(input.value); }
    });
    input.addEventListener("input", grow);
    list.addEventListener("click", function (e) {
      var chip = e.target.closest("[data-chip]");
      if (chip) { ask(chip.textContent); return; }
      var a = e.target.closest("a");
      if (a) AT.track("assist_cta", { href: a.getAttribute("data-ref") || a.getAttribute("data-bot") || a.getAttribute("href") });
    });
    document.addEventListener("keydown", function (e) { if (e.key === "Escape" && !panel.hidden) toggle(false); });
    AT.onLang(function () { labels(); render(); });
    labels();
    render();
    maybeNudge();
  }

  function labels() {
    fab.querySelector(".aib-fab-l").textContent = tx("fab");
    fab.setAttribute("aria-label", tx("fab"));
    root.querySelector("#aib-title").textContent = tx("title");
    root.querySelector(".aib-sub").textContent = tx("sub");
    root.querySelector(".aib-x").setAttribute("aria-label", tx("close"));
    root.querySelector(".aib-x").title = tx("close");
    root.querySelector(".aib-clear").setAttribute("aria-label", tx("clear"));
    root.querySelector(".aib-clear").title = tx("clear");
    input.placeholder = tx("ph");
    sendBtn.setAttribute("aria-label", tx("send"));
    root.querySelector(".aib-foot").textContent = tx("foot");
  }

  function grow() {
    input.style.height = "auto";
    input.style.height = Math.min(input.scrollHeight, 120) + "px";
  }

  function toggle(open) {
    panel.hidden = !open;
    fab.setAttribute("aria-expanded", String(open));
    document.documentElement.classList.toggle("aib-open", open);
    if (open) {
      hideNudge(true);
      AT.track("assist_open", { page: (document.body && document.body.getAttribute("data-page")) || "" });
      list.scrollTop = list.scrollHeight;
      if (window.matchMedia && matchMedia("(pointer: fine)").matches) setTimeout(function () { input.focus(); }, 50);
    } else {
      fab.focus({ preventScroll: true });
    }
  }

  function bubble(role, html) {
    var d = document.createElement("div");
    d.className = "aib-msg aib-" + role;
    d.innerHTML = '<div class="aib-bub">' + html + "</div>";
    list.appendChild(d);
    return d;
  }

  function botHtml(raw, note) {
    var s = splitMarks(raw), btns = s.marks.map(btnHtml).filter(Boolean).join("");
    return (note ? '<p class="aib-note">' + esc(note) + "</p>" : "") + md(s.text) + (btns ? '<div class="aib-act">' + btns + "</div>" : "");
  }

  function render() {
    list.innerHTML = "";
    bubble("bot", "<p>" + esc(tx("hello")) + "</p>");
    msgs.forEach(function (m) {
      if (m.role === "user") bubble("user", "<p>" + esc(m.content) + "</p>");
      else bubble("bot", botHtml(m.content, m.note ? tx(m.note) : ""));
    });
    if (!busy) chips();
    AT.applyRefLinks();
    list.scrollTop = list.scrollHeight;
  }

  function chips() {
    var used = msgs.filter(function (m) { return m.role === "user"; }).map(function (m) { return m.content; });
    var c = tx("chips").filter(function (x) { return used.indexOf(x) < 0; });
    if (msgs.length > 6) c = c.slice(0, 3);
    if (!c.length) return;
    var d = document.createElement("div");
    d.className = "aib-chips";
    d.innerHTML = c.map(function (x) { return '<button type="button" data-chip>' + esc(x) + "</button>"; }).join("");
    list.appendChild(d);
  }

  function offlineAnswer(q) {
    var f = FAQ[L()], hit = INTENTS.filter(function (i) { return i[1].test(q); })[0];
    return f[hit ? hit[0] : "other"];
  }

  /* SSE агымын окуу: data:{"t":"…"} / {"done":true} / {"error":"…"} */
  function readStream(res, onText) {
    var reader = res.body.getReader(), dec = new TextDecoder(), buf = "", text = "", err = null, stop = null;
    function pump() {
      return reader.read().then(function (r) {
        if (r.done) return;
        buf += dec.decode(r.value, { stream: true });
        var parts = buf.split("\n\n");
        buf = parts.pop();
        parts.forEach(function (p) {
          var line = p.split("\n").filter(function (l) { return l.indexOf("data: ") === 0; })[0];
          if (!line) return;
          try {
            var d = JSON.parse(line.slice(6));
            if (d.t) { text += d.t; onText(text); }
            if (d.error) err = d.error;
            if (d.done) stop = d.stop;
          } catch (e) { /* */ }
        });
        return pump();
      });
    }
    return pump().then(function () { return { text: text, error: err, stop: stop }; });
  }

  /* ---------- Үн: жоопту автордун үнү менен окуу (🔊) + үн менен суроо (🎤) ---------- */
  var VK = "aib-voice", voiceOn = false;
  try { voiceOn = localStorage.getItem(VK) === "1"; } catch (e) { /* */ }
  function initVoice() {
    var snd = root.querySelector(".aib-snd"), mic = form.querySelector(".aib-mic");
    function paint() { snd.textContent = voiceOn ? "🔊" : "🔇"; snd.setAttribute("aria-pressed", String(voiceOn)); snd.classList.toggle("on", voiceOn); }
    if (!window.AIVOICE || !AIVOICE.say) snd.hidden = true;
    paint();
    snd.addEventListener("click", function () {
      voiceOn = !voiceOn;
      try { localStorage.setItem(VK, voiceOn ? "1" : "0"); } catch (e) { /* */ }
      if (!voiceOn && window.AIVOICE) AIVOICE.stop();
      paint();
      AT.track("assist_voice", { on: voiceOn });
    });
    var SR = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!SR) return;
    mic.hidden = false;
    var rec = null;
    mic.addEventListener("click", function () {
      if (rec) { rec.stop(); return; }
      rec = new SR();
      rec.lang = AT.lang() === "ru" ? "ru-RU" : "ky-KG";
      rec.interimResults = true;
      rec.maxAlternatives = 1;
      mic.classList.add("rec");
      var heard = "";
      rec.onresult = function (e) {
        heard = Array.prototype.map.call(e.results, function (r) { return r[0].transcript; }).join(" ");
        input.value = heard; grow();
      };
      rec.onerror = function () { /* микрофонго уруксат жок же тил жок */ };
      rec.onend = function () {
        mic.classList.remove("rec"); rec = null;
        if (heard.trim()) {
          if (!voiceOn) { voiceOn = true; try { localStorage.setItem(VK, "1"); } catch (e) { /* */ } paint(); }   // үн менен сураса — үн менен жооп
          ask(heard);
        }
      };
      try { rec.start(); } catch (e) { mic.classList.remove("rec"); rec = null; }
    });
  }
  function speakAnswer(text) {
    if (voiceOn && window.AIVOICE && AIVOICE.say) AIVOICE.say(splitMarks(text).text, 60000, true);
  }

  function ask(q) {
    q = String(q || "").trim();
    if (!q || busy) return;
    busy = true;
    input.value = ""; grow();
    sendBtn.disabled = true;
    var oldChips = list.querySelector(".aib-chips");
    if (oldChips) oldChips.remove();
    msgs.push({ role: "user", content: q.slice(0, 1500) });
    bubble("user", "<p>" + esc(q) + "</p>");
    var b = bubble("bot", '<p class="aib-typing"><i></i><i></i><i></i><span>' + esc(tx("typing")) + "</span></p>");
    b.classList.add("is-wait");
    list.scrollTop = list.scrollHeight;
    AT.track("assist_send", { len: q.length });

    var history = msgs.map(function (m) { return { role: m.role, content: m.content }; });
    var bub = b.querySelector(".aib-bub");

    function finish(text, note) {
      b.classList.remove("is-wait");
      msgs.push(note ? { role: "assistant", content: text, note: note } : { role: "assistant", content: text });
      save();
      bub.innerHTML = botHtml(text, note ? tx(note) : "");
      speakAnswer(text);
      busy = false;
      sendBtn.disabled = false;
      chips();
      AT.applyRefLinks();
      list.scrollTop = list.scrollHeight;
    }
    function fallback(code) {
      if (code === "limit" || code === "busy") {
        msgs.pop();   // суроо жоопсуз калбасын — кайра жазса болот
        b.classList.remove("is-wait");
        bub.innerHTML = '<p class="aib-note">' + esc(tx(code)) + "</p>";
        busy = false; sendBtn.disabled = false; save();
        return;
      }
      finish(offlineAnswer(q), "offline");
      setStatus(false);
    }

    fetch(API, {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify({ messages: history, lang: L(), ctx: pageCtx(), stream: true })
    }).then(function (res) {
      var ct = res.headers.get("content-type") || "";
      if (!res.ok || ct.indexOf("text/event-stream") < 0) {
        return res.json().catch(function () { return {}; }).then(function (j) { fallback(j.error || "offline"); });
      }
      setStatus(true);
      var started = false;
      return readStream(res, function (text) {
        if (!started) { started = true; b.classList.remove("is-wait"); }
        bub.innerHTML = "<p>" + esc(splitMarks(text).text).replace(/\n/g, "<br>") + "</p>";
        list.scrollTop = list.scrollHeight;
      }).then(function (r) {
        if (r.text && r.stop !== "refusal") finish(r.text);
        else fallback(r.error || "offline");
      });
    }).catch(function () { fallback("offline"); });
  }

  function setStatus(on) { root.classList.toggle("is-off", !on); }

  /* Бир күндө бир жолу — кичинекей чакыруу (8 секунддан кийин, баракты окуп жатканда) */
  function maybeNudge() {
    var last = 0;
    try { last = +localStorage.getItem(NUDGE) || 0; } catch (e) { /* */ }
    if (Date.now() - last < 24 * 3600 * 1000 || msgs.length) return;
    setTimeout(function () {
      if (!panel.hidden || document.hidden || document.documentElement.classList.contains("no-scroll")) return;
      nudgeEl = document.createElement("button");
      nudgeEl.type = "button";
      nudgeEl.className = "aib-nudge";
      nudgeEl.textContent = tx("nudge");
      nudgeEl.addEventListener("click", function () { toggle(true); });
      root.appendChild(nudgeEl);
      setTimeout(function () { hideNudge(true); }, 12000);
    }, 8000);
  }
  function hideNudge(mark) {
    if (nudgeEl) { nudgeEl.remove(); nudgeEl = null; }
    if (mark) { try { localStorage.setItem(NUDGE, String(Date.now())); } catch (e) { /* */ } }
  }

  cssReady.then(build);
  window.ATAssist = { open: function () { if (panel) toggle(true); }, ask: function (q) { if (panel) { toggle(true); ask(q); } } };
})();

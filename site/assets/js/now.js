/* МАКЕТ (06.12): «Азыр рынокто» — башкы беттин биринчи экраны.
   Үч карточка мурунтан бар маалыматтан: өсүп жаткан актив (bingx.json), жакынкы маанилүү окуя (calendar.json),
   башкы жаңылык (news.json). Ар биринде жаңыртылган убакыт. Убада жок — сандар гана. */
(function () {
  "use strict";
  var D = window.AITRADING_I18N || (window.AITRADING_I18N = { ky: {}, ru: {} });
  Object.assign(D.ky, {
    "now.kicker": "Азыр рынокто",
    "now.title": "Рынок азыр — <span class=\"hl\">бир караганда</span>",
    "now.grow": "⭐ Өсүп жатат",
    "now.grow_sub": "{d}/7 күн өсүү · 7 күндө",
    "now.grow_go": "Эмне үчүн өсүп жатат →",
    "now.event": "📅 Жакынкы маанилүү окуя",
    "now.event_in": "{t} кийин",
    "now.event_go": "Календарь →",
    "now.news": "📰 Башкы жаңылык",
    "now.news_go": "Бардык жаңылыктар →",
    "now.upd": "Жаңыланды",
    "now.loading": "Жүктөп жатам…",
    "now.none_ev": "Жуманын окуялары бүттү",
    "now.none_ev_sub": "Кийинки жуманын календары дүйшөмбүдө чыгат",
    "now.bot": "Сигналдар Telegram'да",
    "now.bot_what": "Бот жөнөтөт: маанилүү жаңылыктар, окуя алдында эскертүү, күндүн жыйынтыгы. Сигналдар — катталгандан кийин.",
    "now.ai": "ИИ-анализ",
    "now.risk": "<b>Соода тобокелдиктүү.</b> Прогноз — ыктымалдык, кепилдик эмес.",
    "now.h": "с", "now.m": "мүн", "now.d": "күн",
    "now.ago_m": "{n} мүн мурун", "now.ago_h": "{n} саат мурун"
  });
  Object.assign(D.ru, {
    "now.kicker": "Сейчас на рынке",
    "now.title": "Рынок сейчас — <span class=\"hl\">одним взглядом</span>",
    "now.grow": "⭐ Растёт",
    "now.grow_sub": "{d}/7 дней роста · за 7 дней",
    "now.grow_go": "Почему растёт →",
    "now.event": "📅 Ближайшее важное событие",
    "now.event_in": "через {t}",
    "now.event_go": "Календарь →",
    "now.news": "📰 Главная новость",
    "now.news_go": "Все новости →",
    "now.upd": "Обновлено",
    "now.loading": "Загружаю…",
    "now.none_ev": "События недели прошли",
    "now.none_ev_sub": "Календарь следующей недели — в понедельник",
    "now.bot": "Сигналы в Telegram",
    "now.bot_what": "Бот присылает: важные новости, напоминание перед событием, итоги дня. Сигналы — после регистрации.",
    "now.ai": "ИИ-анализ",
    "now.risk": "<b>Торговля рискованна.</b> Прогноз — вероятность, а не гарантия.",
    "now.h": "ч", "now.m": "мин", "now.d": "д",
    "now.ago_m": "{n} мин назад", "now.ago_h": "{n} ч назад"
  });

  var data = null;
  function T(k, o) { var s = window.AT ? AT.t(k) : k; for (var x in o || {}) s = s.replace("{" + x + "}", o[x]); return s; }
  function esc(s) { return String(s == null ? "" : s).replace(/[&<>"]/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]; }); }
  function lang() { return window.AT ? AT.lang() : "ky"; }
  function hm(ms) {
    var m = Math.max(1, Math.round(ms / 6e4)), d = Math.floor(m / 1440), h = Math.floor((m % 1440) / 60);
    if (d) return d + " " + T("now.d") + " " + h + " " + T("now.h");
    return h ? h + " " + T("now.h") + " " + (m % 60) + " " + T("now.m") : m + " " + T("now.m");
  }
  function ago(t) { var m = Math.round((Date.now() - t) / 6e4); return m < 60 ? T("now.ago_m", { n: Math.max(1, m) }) : T("now.ago_h", { n: Math.round(m / 60) }); }
  function clock(iso) { var d = new Date(iso); return d.toLocaleTimeString(lang() === "ru" ? "ru-RU" : "ky-KG", { hour: "2-digit", minute: "2-digit" }); }
  function price(v) { return v >= 100 ? v.toLocaleString("ru-RU", { maximumFractionDigits: 2 }) : v >= 1 ? v.toFixed(3) : v.toPrecision(4); }

  function card(cls, head, body, foot, href) {
    return '<a class="now-card ' + cls + '" href="' + href + '"><span class="now-h">' + head + "</span>" + body + '<span class="now-f">' + foot + "</span></a>";
  }

  function render() {
    var box = document.querySelector("[data-now]");
    if (!box) return;
    if (!data) { box.innerHTML = [1, 2, 3].map(function () { return '<div class="now-card sk"><span class="now-h">' + T("now.loading") + '</span><span class="sk-l"></span><span class="sk-l s"></span></div>'; }).join(""); return; }
    // ар бир файл өзүнчө: бирөө жүктөлбөсө, калган карточкалар баары бир көрүнөт (Codex'тин эскертүүсү)
    var b = data.b || {}, c = data.c, n = data.n || {}, out = [];
    // 1) өсүп жаткан актив — BingX'те 7 күндө текшерилгендерден биринчиси
    var g = (b.growing || [])[0];
    if (g) out.push(card("grow", T("now.grow"),
      '<span class="now-big">' + esc(g.name && g.name !== g.base ? g.name : g.base) + ' <b class="up">+' + g.chg7.toFixed(1) + '%</b></span><span class="now-sub tab">' + esc(g.base) + " · " + price(g.last) + " · " + T("now.grow_sub", { d: g.up }) + "</span>",
      T("now.upd") + " " + clock(b.updated) + " · BingX", "#trends"));
    // 2) жакынкы маанилүү окуя (imp 3)
    var now = Date.now(), ev = ((c && c.events) || []).filter(function (e) { return e.imp === 3 && e.t > now; }).sort(function (a, z) { return a.t - z.t; })[0];
    if (c) out.push(card("event", T("now.event"),
      ev ? '<span class="now-big">' + esc(ev[lang()] || ev.ru || ev.en) + '</span><span class="now-sub"><b class="cur">' + esc(ev.cur) + "</b> " + T("now.event_in", { t: '<b class="tab" data-cd="' + ev.t + '">' + hm(ev.t - now) + "</b>" }) + (ev.fc ? " · " + (lang() === "ru" ? "прогноз " : "болжол ") + esc(ev.fc) : "") + "</span>"
         : '<span class="now-big">' + T("now.none_ev") + '</span><span class="now-sub">' + T("now.none_ev_sub") + "</span>",
      T("now.event_go"), "news.html#calendar"));
    // 3) башкы жаңылык — акыркы 24 саатта эң көп булак жазганы
    var day = now - 864e5, top = (n.main || []).filter(function (x) { return x.t > day; })
      .sort(function (a, z) { return ((z.n || 1) - (a.n || 1)) || (z.t - a.t); })[0];
    if (top) out.push(card("news", T("now.news"),
      '<span class="now-big now-clamp">' + esc(top[lang()] || top.ru || top.orig) + '</span><span class="now-sub">' + esc(top.src) + " · " + ago(top.t) + "</span>",
      T("now.news_go"), "news.html"));
    box.innerHTML = out.join("");
    box.hidden = !out.length;                              // маалымат такыр жок — блок жашырылат
  }

  function tick() {
    document.querySelectorAll("[data-cd]").forEach(function (el) { el.textContent = hm(+el.getAttribute("data-cd") - Date.now()); });
  }

  function load() {
    var get = function (u) {
      return fetch(u, { cache: "no-cache" }).then(function (r) { return r.ok ? r.json() : null; }).catch(function () { return null; });
    };
    Promise.all([get("assets/data/bingx.json"), get("assets/data/calendar.json"), get("assets/data/news.json")])
      .then(function (r) { data = { b: r[0], c: r[1], n: r[2] }; render(); });
  }

  document.addEventListener("DOMContentLoaded", function () {
    render(); load();
    if (window.AT) AT.onLang(render);
    setInterval(tick, 30000);
  });
})();

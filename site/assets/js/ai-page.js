/* ИИ-анализ бети: «ИИ-аналитик» / «TradingView Pro» табдары.
   Pro ошол эле активди TradingView графигинде көрсөтөт; 06.12: Pro'до өзүнчө актив тандоо (валюта, крипта, акциялар,
   металл/индекстер) + TradingView'дун өз издөөсү. Ылдыйкы «Катталуу» блогу тандалган брокерге жараша (BingX / Forex). */
(function () {
  "use strict";
  if (!window.AT) return;

  var D = window.AITRADING_I18N || { ky: {}, ru: {} };
  Object.assign(D.ky, {
    "pro.fx": "Валюта", "pro.crypto": "Крипта", "pro.stocks": "Акциялар", "pro.macro": "Металл · индекс",
    "pro.search": "Башка актив — TradingView'дун издөөсү графиктин өзүндө (актив атын басыңыз)",
    "fc.cta_t": "Талдоону демо же кичине сумма менен текшериңиз",
    "fc.cta_p": "Анализаторго көрүнгөн бардык активдер BingX'те бар. Шашпаңыз: адегенде үйрөнүү, андан кийин реалдуу акча.",
    "fc.cta_t_bdx": "Forex: адегенде демо-эсепте машыгыңыз",
    "fc.cta_p_bdx": "Валюта жуптары (Forex) боюнча сигналдар — ыктымалдык, кепилдик эмес. Адегенде демодо машыгып, андан кийин гана реалдуу акча."
  });
  Object.assign(D.ru, {
    "pro.fx": "Валюты", "pro.crypto": "Крипта", "pro.stocks": "Акции", "pro.macro": "Металлы · индексы",
    "pro.search": "Другой актив — поиск TradingView прямо в графике (нажмите на название актива)",
    "fc.cta_t_bdx": "Forex: сначала потренируйтесь на демо-счёте",
    "fc.cta_p_bdx": "Сигналы по валютным парам (Forex) — вероятность, а не гарантия. Сначала тренировка на демо, потом реальные деньги."
  });

  var base = "BTC", proOpen = false, bx = null, proSym = null, proCat = null;
  var PRO_KEY = "aitrading-pro-sym";
  var aiEl = document.querySelector("[data-ai-analyst]");
  if (aiEl) base = (aiEl.getAttribute("data-symbol") || "BTC").toUpperCase();
  var qs = new URLSearchParams(location.search);
  if (qs.get("s")) base = qs.get("s").toUpperCase();
  else if (qs.get("m") === "binodex" || qs.get("m") === "forex") base = "FX_EURUSD";
  var bxP = fetch("assets/data/bingx.json", { cache: "no-cache" }).then(function (r) { return r.json(); }).then(function (j) { bx = window.AIENG && AIENG.withFxX ? AIENG.withFxX(j) : j; return bx; }).catch(function () { return null; });

  /* ---------- Ылдыйкы «Катталуу» блогу: брокер активге жараша ---------- */
  var ORIG = {};   // HTML'деги кыргызча баштапкы тексттер (ky сөздүгүндө жок ачкычтар үчүн)
  function put(el, key) {
    var cur = el.getAttribute("data-i18n");
    if (cur && !(cur in ORIG)) ORIG[cur] = el.textContent;
    el.setAttribute("data-i18n", key);
    var v = AT.t(key);
    el.textContent = v === key && key in ORIG ? ORIG[key] : v;
  }
  function syncBroker() {
    var fx = base.indexOf("FX_") === 0, box = document.querySelector(".final-cta");
    if (!box) return;
    var a = box.querySelector("a[data-ref]"), h = box.querySelector("h2"), p = box.querySelector("p[data-i18n^='fc.cta_p']"), how = box.querySelector('a[href^="learn.html"]');
    if (a && fx) { a.hidden = true; }   // 11.12: Forex үчүн брокер шилтемеси жок
    else if (a) {
      a.hidden = false;
      a.setAttribute("data-ref", "bingx");
      a.classList.toggle("btn-mint", fx); a.classList.toggle("btn-blue", !fx);
      put(a.querySelector("span"), fx ? "cta.reg_binodex" : "cta.reg_bingx");
    }
    if (h) put(h, fx ? "fc.cta_t_bdx" : "fc.cta_t");
    if (p) put(p, fx ? "fc.cta_p_bdx" : "fc.cta_p");
    if (how) how.setAttribute("href", fx ? "learn.html#rules" : "learn.html#bingx");
    AT.applyRefLinks();
  }

  /* ---------- TradingView Pro ---------- */
  var MACRO = [   // [символ, KG, RU]
    ["OANDA:XAUUSD", "Алтын · XAU/USD", "Золото · XAU/USD"], ["OANDA:XAGUSD", "Күмүш · XAG/USD", "Серебро · XAG/USD"],
    ["TVC:USOIL", "Мунай · WTI", "Нефть · WTI"], ["FOREXCOM:SPXUSD", "S&P 500", "S&P 500"],
    ["FOREXCOM:NSXUSD", "Nasdaq 100", "Nasdaq 100"], ["TVC:DXY", "Доллар индекси · DXY", "Индекс доллара · DXY"]
  ];
  var CRYPTO = ["BTC", "ETH", "SOL", "XRP", "BNB", "DOGE", "ADA", "TON", "AVAX", "LINK", "SUI", "LTC"];

  function tvSymbol(b) {
    var fx = bx && (bx.forex || []).filter(function (f) { return "FX_" + f.code === b; })[0];
    if (fx) return fx.tv;
    var s = bx && (bx.stocks || []).filter(function (x) { return x.base === b; })[0];
    if (s && s.listed && Date.now() - s.listed < 10 * 864e5 && s.under) return s.under;   // жаңы токен — TradingView'до али жок
    return "BINGX:" + b + "USDT";
  }
  function lists() {
    var fx = ((bx && bx.forex) || []).map(function (f) { return [f.tv, f.name]; });
    var st = ((bx && bx.stocks) || []).filter(function (s) { return s.under; }).slice(0, 16).map(function (s) { return [s.under, s.name || s.base]; });
    return {
      fx: fx.length ? fx : [["FX:EURUSD", "EUR/USD"], ["FX:GBPUSD", "GBP/USD"], ["FX:USDJPY", "USD/JPY"]],
      crypto: CRYPTO.map(function (c) { return ["BINGX:" + c + "USDT", c + "/USDT"]; }),
      stocks: st,
      macro: MACRO.map(function (m) { return [m[0], AT.lang() === "ru" ? m[2] : m[1]]; })
    };
  }
  function catOf(sym) {
    var L = lists();
    for (var k in L) if (L[k].some(function (x) { return x[0] === sym; })) return k;
    return /^FX:|^OANDA:[A-Z]{6}$/.test(sym) ? "fx" : /^BINGX:/.test(sym) ? "crypto" : "macro";
  }
  function label(sym) {
    var L = lists();
    for (var k in L) { var f = L[k].filter(function (x) { return x[0] === sym; })[0]; if (f) return f[1]; }
    return sym.split(":").pop();
  }
  function escH(s) {
    return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]; });
  }
  function renderPicker() {
    var box = document.querySelector("[data-pro-pick]");
    if (!box) return;
    var L = lists(), cat = proCat || catOf(proSym);
    var tabs = ["fx", "crypto", "stocks", "macro"].filter(function (k) { return L[k].length; });
    box.innerHTML =
      '<div class="pro-cats" role="tablist">' + tabs.map(function (k) {
        return '<button type="button" role="tab" data-cat="' + k + '" aria-selected="' + (k === cat) + '">' + AT.t("pro." + k) + "</button>";
      }).join("") + "</div>" +
      '<div class="pro-syms">' + L[cat].map(function (x) {
        return '<button type="button" data-sym="' + escH(x[0]) + '" aria-pressed="' + (x[0] === proSym) + '">' + escH(x[1]) + "</button>";
      }).join("") + "</div>" +
      '<p class="pro-hint">🔎 ' + AT.t("pro.search") + "</p>";
  }
  function mountPro() {
    var sym = proSym || tvSymbol(base);
    proSym = sym;
    document.querySelector("[data-pro-label]").textContent = label(sym);
    renderPicker();
    AT.mountTV(document.querySelector("[data-pro-chart]"), "advanced-chart", {
      autosize: true, symbol: sym, interval: "60", timezone: "Asia/Bishkek", theme: "dark", style: "1", locale: "ru",
      allow_symbol_change: true, hide_side_toolbar: window.innerWidth < 640, hide_volume: true, support_host: "https://www.tradingview.com"
    }, { fallbackUrl: "https://ru.tradingview.com/symbols/" + sym.replace(":", "-") + "/" });
    AT.mountTV(document.querySelector("[data-pro-ta]"), "technical-analysis", {
      interval: "1h", width: "100%", height: "100%", isTransparent: true, symbol: sym, showIntervalTabs: true, displayMode: "single", locale: "ru", colorTheme: "dark"
    });
  }

  document.addEventListener("click", function (e) {
    var c = e.target.closest && e.target.closest("[data-pro-pick] [data-cat]");
    if (c) { proCat = c.getAttribute("data-cat"); renderPicker(); return; }
    var s = e.target.closest && e.target.closest("[data-pro-pick] [data-sym]");
    if (!s) return;
    proSym = s.getAttribute("data-sym"); proCat = null;
    AT.store(PRO_KEY, proSym);
    AT.track("pro_symbol", { sym: proSym });
    mountPro();
  });

  document.querySelectorAll("[data-tab]").forEach(function (b) {
    b.addEventListener("click", function () {
      var tab = b.getAttribute("data-tab");
      document.querySelectorAll("[data-tab]").forEach(function (x) { x.setAttribute("aria-pressed", String(x === b)); });
      document.querySelectorAll("[data-panel]").forEach(function (p) { p.hidden = p.getAttribute("data-panel") !== tab; });
      proOpen = tab === "pro";
      if (proOpen) bxP.then(function () { if (!proSym) proSym = AT.store(PRO_KEY) || null; mountPro(); });
      AT.track("ai_tab", { tab: tab });
    });
  });
  document.addEventListener("aia:symbol", function (e) {
    base = e.detail.base;
    syncBroker();
    proSym = null; proCat = null;                     // аналитикте актив алмашса — Pro да ошого өтөт
    if (proOpen) mountPro();
  });
  AT.onLang(function () { syncBroker(); if (proOpen) renderPicker(); });
  document.addEventListener("DOMContentLoaded", syncBroker);
  if (document.readyState !== "loading") syncBroker();
})();

/* 08.12 ылдамдык: баштагы сүрөттөгү SVG-анимация (<animateMotion>) экрандан тышта да ар бир кадрда
   бүт баракты кайра тарттырчу. Телефондо — өчүк; компьютерде — сүрөт көрүнгөндө гана жүрөт. */
(function () {
  var mq = function (q) { try { return window.matchMedia(q).matches; } catch (e) { return false; } };
  var lite = mq("(pointer: coarse)") || mq("(max-width: 767.98px)") || mq("(prefers-reduced-motion: reduce)");
  function init() {
    [].forEach.call(document.querySelectorAll(".art svg"), function (svg) {
      if (!svg.querySelector("animateMotion, animate, animateTransform") || !svg.pauseAnimations) return;
      if (lite || !("IntersectionObserver" in window)) { if (lite) svg.pauseAnimations(); return; }
      new IntersectionObserver(function (e) { if (e[0].isIntersecting) svg.unpauseAnimations(); else svg.pauseAnimations(); }).observe(svg);
    });
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init); else init();
})();

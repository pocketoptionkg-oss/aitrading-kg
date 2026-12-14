/* Жаңылыктар:
   - башкы лента, пикирлер, теханализ — assets/data/news.json (tools/news_feed.py, RSS-булактар, ар 2 саатта);
   - твиттер — /api/live (Telegram-бот алгач каналга жарыялайт, анан бул жерге);
   - рынок пульсу жана билдирмелер — assets/js/alerts.js (window.ATAlerts);
   - TradingView: техникалык анализ виджети, жандуу лента жана экономикалык календарь. */
(function () {
  "use strict";
  if (!window.AT) return;
  var CFG = window.AITRADING_CONFIG || {};
  var FEED_KEY = "aitrading-news-feed2", TA_KEY = "aitrading-news-ta", TOPIC_KEY = "aitrading-news-topic", PAGE = 12;
  var CAL_KEY = "aitrading-cal-tab", CAL_IMP_KEY = "aitrading-cal-imp";
  var feed = AT.store(FEED_KEY) || "all", topic = AT.store(TOPIC_KEY) || "all", shown = PAGE, data = null, failed = false;
  var fresh = [];   // /api/live → fresh: бот RSS'тен ар 10 мүнөттө алган жаңы жаңылыктар (news.json ар 2 саатта)
  var NEW_MS = 60 * 60000;

  function L() { return AT.lang() === "ru" ? "ru" : "ky"; }
  function esc(s) { return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]; }); }
  function tt(key, vars) { return String(AT.t(key)).replace(/\{(\w+)\}/g, function (m, k) { return vars && k in vars ? vars[k] : m; }); }
  function safeUrl(u) { return /^https:\/\/[^\s"<>]+$/i.test(String(u || "")) ? u : "#"; }
  function ago(t) {
    var m = Math.max(0, Math.round((Date.now() - t) / 60000));
    if (m < 2) return AT.t("nf.now");
    if (m < 60) return tt("nf.ago_m", { n: m });
    if (m < 48 * 60) return tt("nf.ago_h", { n: Math.round(m / 60) });
    return tt("nf.ago_d", { n: Math.round(m / 1440) });
  }
  function fullDate(t) {
    try { return new Date(t).toLocaleString(L() === "ru" ? "ru-RU" : "ky-KG", { day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" }); } catch (e) { return ""; }
  }
  /* Аталыш: KG режиминде котормо, жок болсо орусча түп нуска «RU» белгиси менен */
  function head(x) {
    if (L() === "ru") return { text: x.ru || x.orig, ruOnly: false };
    return x.ky ? { text: x.ky, ruOnly: false } : { text: x.ru || x.orig, ruOnly: true };
  }
  function body(x) {
    if (L() === "ru") return x.desc_ru || x.desc || "";
    if (x.desc_ky) return x.desc_ky;
    return x.ky ? "" : x.desc_ru || x.desc || "";   // аталыш кыргызча болсо — орусча сыпаттаманы аралаштырбайбыз
  }
  var AVATAR = '<img class="nf-ava" src="assets/img/author-avatar.webp" width="20" height="20" alt="" loading="lazy">';

  /* ---------- Активдер: news.json → main[].as (tools/news_pics.py ASSETS менен бирдей id'лер) ----------
     l — белги, g — топ, n — аты [KY, RU], b — крипто базасы, fx — bingx.json forex[].code,
     u — bingx.json stocks[].under (индекстер — ETF токени), tv — TradingView символу (AT.openChart), ai — forecast.html'де бар. */
  var ASSET = {
    btc: { l: "BTC/USDT", g: "crypto", b: "BTC", n: ["Биткоин", "Биткоин"] },
    eth: { l: "ETH/USDT", g: "crypto", b: "ETH", n: ["Эфириум", "Эфириум"] },
    sol: { l: "SOL/USDT", g: "crypto", b: "SOL", n: ["Solana", "Solana"] },
    xrp: { l: "XRP/USDT", g: "crypto", b: "XRP", n: ["XRP", "XRP"] },
    bnb: { l: "BNB/USDT", g: "crypto", b: "BNB", n: ["BNB", "BNB"] },
    doge: { l: "DOGE/USDT", g: "crypto", b: "DOGE", n: ["Dogecoin", "Dogecoin"] },
    ton: { l: "TON/USDT", g: "crypto", b: "TON", n: ["Toncoin", "Toncoin"] },
    ada: { l: "ADA/USDT", g: "crypto", b: "ADA", n: ["Cardano", "Cardano"] },
    link: { l: "LINK/USDT", g: "crypto", b: "LINK", n: ["Chainlink", "Chainlink"] },
    avax: { l: "AVAX/USDT", g: "crypto", b: "AVAX", n: ["Avalanche", "Avalanche"] },
    trx: { l: "TRX/USDT", g: "crypto", b: "TRX", n: ["TRON", "TRON"] },
    gold: { l: "XAU/USD", g: "metal", fx: "XAUUSD", ai: 1, tv: "OANDA:XAUUSD", n: ["Алтын", "Золото"] },
    silver: { l: "XAG/USD", g: "metal", fx: "XAGUSD", ai: 1, tv: "OANDA:XAGUSD", n: ["Күмүш", "Серебро"] },
    oil: { l: ["Мунай", "Нефть"], g: "other", tv: "TVC:UKOIL", n: ["Мунай (Brent/WTI)", "Нефть (Brent/WTI)"] },
    dxy: { l: "DXY", g: "other", tv: "TVC:DXY", n: ["Доллар индекси", "Индекс доллара"] },
    eurusd: { l: "EUR/USD", g: "fx", fx: "EURUSD", ai: 1, tv: "FX:EURUSD", n: ["Евро / доллар", "Евро / доллар"] },
    usdjpy: { l: "USD/JPY", g: "fx", fx: "USDJPY", ai: 1, tv: "FX:USDJPY", n: ["Доллар / иена", "Доллар / иена"] },
    gbpusd: { l: "GBP/USD", g: "fx", fx: "GBPUSD", ai: 1, tv: "FX:GBPUSD", n: ["Фунт / доллар", "Фунт / доллар"] },
    usdcny: { l: "USD/CNY", g: "fx", tv: "FX_IDC:USDCNY", n: ["Доллар / юань", "Доллар / юань"] },
    usdrub: { l: "USD/RUB", g: "fx", tv: "FX_IDC:USDRUB", n: ["Доллар / рубль", "Доллар / рубль"] },
    sp500: { l: "S&P 500", g: "idx", u: "AMEX:SPY", tv: "FOREXCOM:SPXUSD", n: ["S&P 500", "S&P 500"] },
    nasdaq: { l: "Nasdaq", g: "idx", u: "NASDAQ:QQQ", tv: "FOREXCOM:NSXUSD", n: ["Nasdaq", "Nasdaq"] },
    tsla: { l: "TSLA", g: "stock", u: "NASDAQ:TSLA", n: ["Tesla", "Tesla"] },
    nvda: { l: "NVDA", g: "stock", u: "NASDAQ:NVDA", n: ["Nvidia", "Nvidia"] },
    aapl: { l: "AAPL", g: "stock", u: "NASDAQ:AAPL", n: ["Apple", "Apple"] },
    msft: { l: "MSFT", g: "stock", u: "NASDAQ:MSFT", n: ["Microsoft", "Microsoft"] },
    amzn: { l: "AMZN", g: "stock", u: "NASDAQ:AMZN", n: ["Amazon", "Amazon"] },
    meta: { l: "META", g: "stock", u: "NASDAQ:META", n: ["Meta", "Meta"] },
    googl: { l: "GOOGL", g: "stock", u: "NASDAQ:GOOGL", n: ["Alphabet (Google)", "Alphabet (Google)"] },
    mstr: { l: "MSTR", g: "stock", u: "NASDAQ:MSTR", n: ["Strategy", "Strategy"] },
    coin: { l: "COIN", g: "stock", u: "NASDAQ:COIN", n: ["Coinbase", "Coinbase"] }
  };
  function lab(a) { return Array.isArray(a.l) ? a.l[L() === "ru" ? 1 : 0] : a.l; }   // белги: бир же [KY, RU]
  function tvOf(a) { return a.tv || (a.g === "crypto" ? "BINANCE:" + a.b + "USDT" : a.u); }
  function fin(v) { return typeof v === "number" && isFinite(v); }

  /* Элементтин активдери: белгилүү id'лер гана, кайталанбай, ≤ 3 (эски элементтерде «as» жок — чип да жок) */
  function asOf(x) {
    var out = [];
    (Array.isArray(x && x.as) ? x.as : []).forEach(function (id) {
      if (typeof id === "string" && Object.prototype.hasOwnProperty.call(ASSET, id) && out.indexOf(id) < 0 && out.length < 3) out.push(id);
    });
    return out;
  }
  /* ИИ-кыскача: учурдагы тилде; KG режиминде кыргызчасы жок болсо — орусчасы «RU» белгиси менен */
  function aiText(x) {
    var a = x && x.ai;
    if (!a || typeof a !== "object") return null;
    function s(v) { return typeof v === "string" && v.trim() ? v.trim().slice(0, 420) : ""; }
    if (L() === "ru") return s(a.ru) ? { text: s(a.ru), ruOnly: false } : null;
    if (s(a.ky)) return { text: s(a.ky), ruOnly: false };
    return s(a.ru) ? { text: s(a.ru), ruOnly: true } : null;
  }
  /* Таасир: ИИ'нин баасы, жок болсо «Шашылыш» → 3, «Маанилүү» → 2, болбосо көрсөтүлбөйт */
  function lvlOf(x) {
    var v = x && x.ai && x.ai.lvl;
    if (v === 1 || v === 2 || v === 3) return v;
    return x.imp === "hot" ? 3 : x.imp === "top" ? 2 : 0;
  }
  function toneOf(x) {
    var v = x && x.ai && x.ai.tone;
    return (v === "up" || v === "flat" || v === "down") && asOf(x).length ? v : null;
  }

  /* ---------- Жандуу %: крипто — ATAlerts пульсу, жетпегени — Binance (бир пакет), запасы — bingx.json top[];
     FX жана металлдар — bingx.json forex[].chg; акциялар жана индекстер — bingx.json stocks[] (under боюнча) ---------- */
  var bx = null;                                 // assets/data/bingx.json (BingX'те барбы + запас %)
  var PX = {}, pxAt = 0, pxBusy = false, noAlerts = false;
  var BIN = ["https://api.binance.com", "https://data-api.binance.vision"];
  function getJSON(url, ms) {
    var ctl = window.AbortController ? new AbortController() : null;
    var timer = setTimeout(function () { if (ctl) ctl.abort(); }, ms || 8000);
    return fetch(url, { cache: "no-store", signal: ctl ? ctl.signal : undefined }).then(function (r) {
      clearTimeout(timer);
      if (!r.ok) throw new Error(r.status);
      return r.json();
    }, function (e) { clearTimeout(timer); throw e; });
  }
  function binance24(bases, i) {
    var syms = encodeURIComponent(JSON.stringify(bases.map(function (b) { return b + "USDT"; })));
    return getJSON(BIN[i] + "/api/v3/ticker/24hr?type=MINI&symbols=" + syms, 8000).then(function (list) {
      var m = {};
      (Array.isArray(list) ? list : []).forEach(function (r) {
        var o = +r.openPrice, c = +r.lastPrice;
        if (o > 0 && c > 0) m[String(r.symbol).replace(/USDT$/, "")] = (c / o - 1) * 100;
      });
      return m;
    }).catch(function (e) { if (i + 1 < BIN.length) return binance24(bases, i + 1); throw e; });
  }
  function pulse() { var s = window.ATAlerts && ATAlerts.state(); return s && s.pulse ? s.pulse : null; }
  function stockTok(u) { return bx ? (bx.stocks || []).filter(function (s) { return s.under === u; })[0] : null; }   // тизме көлөм боюнча — биринчиси эң активдүү
  function pctOf(id) {
    var a = ASSET[id], p;
    if (!a) return null;
    if (a.g === "crypto") {
      var pl = pulse(), r = pl && pl.rows && pl.rows[a.b];
      if (r && fin(r.c24)) return { v: r.c24, src: pl.src || "Binance" };
      if (PX[a.b] && fin(PX[a.b])) return { v: PX[a.b], src: "Binance" };
      p = bx && (bx.top || []).filter(function (t) { return t.base === a.b; })[0];
      return p && fin(p.chg) ? { v: p.chg, src: "BingX" } : null;
    }
    if (!bx) return null;
    if (a.fx) {
      p = (bx.forex || []).filter(function (f) { return f.code === a.fx; })[0];
      return p && fin(p.chg) ? { v: p.chg, src: "BingX" } : null;
    }
    if (a.u) {
      p = stockTok(a.u);
      return p && fin(p.chg) ? { v: p.chg, src: "BingX · " + p.base } : null;
    }
    return null;
  }
  function fmtPct(v) {
    var s = Math.abs(v).toFixed(2);
    if (+s === 0) return { t: "0.00%", c: "", a: "" };
    return v > 0 ? { t: "+" + s + "%", c: "is-up", a: "▲" } : { t: "−" + s + "%", c: "is-dn", a: "▼" };
  }
  function pctInner(f) { return f ? (f.a ? '<i aria-hidden="true">' + f.a + "</i>" : "") + esc(f.t) : ""; }
  function chipTitle(id, p) {
    var a = ASSET[id], name = a.n[L() === "ru" ? 1 : 0];
    return p ? tt("nf.pct_t", { a: name, src: p.src }) : tt("nf.nopct_t", { a: name });
  }
  /* Чип: басканда — өз график терезебиз (chartbox.js); % ордунда жаңырат ([data-as]) */
  function chip(id) {
    var a = ASSET[id], p = pctOf(id), f = p ? fmtPct(p.v) : null;
    return '<button type="button" class="nf-as" data-as="' + esc(id) + '" data-nf-chart="' + esc(id) + '" title="' + esc(chipTitle(id, p)) + '">' +
      "<b>" + esc(lab(a)) + '</b><span class="nf-pct ' + (f ? f.c : "") + '" data-v="' + esc(f ? f.t : "") + '">' + pctInner(f) + "</span></button>";
  }
  function paintPx() {
    document.querySelectorAll("[data-as]").forEach(function (el) {
      var id = el.getAttribute("data-as"), s = el.querySelector(".nf-pct");
      if (!s || !ASSET[id]) return;
      var p = pctOf(id), f = p ? fmtPct(p.v) : null, v = f ? f.t : "", old = s.getAttribute("data-v");
      el.title = chipTitle(id, p);
      if (old === v) return;
      s.setAttribute("data-v", v);
      s.className = "nf-pct " + (f ? f.c : "");
      s.innerHTML = pctInner(f);
      if (old && f && f.c) {                     // баа жаңырды — 0.6 с жарык (DESIGN.md § 6)
        el.classList.remove("fl-up", "fl-dn");
        void el.offsetWidth;
        el.classList.add(f.c === "is-up" ? "fl-up" : "fl-dn");
      }
    });
    needPx();
  }
  /* Себетте (alerts.js) жок монеталар — Binance'тен бир пакет менен; 2 мүнөттө бир жолудан көп эмес, өтмөк көрүнүп турганда гана */
  function needPx() {
    if (pxBusy || document.hidden || Date.now() - pxAt < 120000) return;
    var st = window.ATAlerts && ATAlerts.state(), pl = pulse();
    var basket = (window.ATAlerts && ATAlerts.rule && ATAlerts.rule.basket) || [];
    var down = noAlerts || !!(st && st.err && !st.pulse), need = [];
    document.querySelectorAll("[data-as]").forEach(function (el) {
      var a = ASSET[el.getAttribute("data-as")];
      if (!a || a.g !== "crypto" || need.indexOf(a.b) >= 0) return;
      if (pl && pl.rows && pl.rows[a.b] && fin(pl.rows[a.b].c24)) return;
      if (!down && basket.indexOf(a.b) >= 0) return;    // пульс өзү алып келет
      need.push(a.b);
    });
    if (!need.length) return;
    pxBusy = true;
    pxAt = Date.now();
    binance24(need, 0).then(function (m) {
      need.forEach(function (b) { if (fin(m[b])) PX[b] = m[b]; });
    }, function () { /* запас — bingx.json top[] (pctOf) */ }).then(function () { pxBusy = false; paintPx(); });
  }

  /* BingX'те соодалоого болобу (партнёрдук шилтеме config.js'те болсо гана). Форекс, мунай, DXY — баскыч жок (11.12) */
  function tradeOf(id) {
    var a = ASSET[id];
    if (!a || !bx || !AT.refUrl("bingx")) return null;
    if (a.g === "crypto") return (bx.spot || []).indexOf(a.b) >= 0 ? { p: a.b + "/USDT", id: id } : null;
    if (id === "gold") {
      var g = ["XAUT", "PAXG"].filter(function (b) { return (bx.spot || []).indexOf(b) >= 0 || (bx.stocks || []).some(function (s) { return s.base === b; }); })[0];
      return g ? { p: g + "/USDT", tok: true, id: id } : null;
    }
    if (a.u) { var s = stockTok(a.u); return s ? { p: s.base + "/USDT", tok: true, id: id } : null; }
    return null;
  }
  /* forecast.html: крипто — анализатордо маалыматы бар монета (bingx.json binance/kfiles), FX жана металлдар — FX_<код>; акциялар — жок */
  function anOf(id) {
    var a = ASSET[id];
    if (!a || !bx) return null;
    if (a.g === "crypto") return (bx.binance || []).indexOf(a.b) >= 0 || (bx.kfiles || []).indexOf(a.b) >= 0 ? { s: a.b, l: a.b } : null;
    if (a.ai && (bx.forex || []).some(function (f) { return f.code === a.fx; })) return { s: "FX_" + a.fx, l: lab(a) };
    return null;
  }
  function firstOf(ids, fn) { for (var i = 0; i < ids.length; i++) { var r = fn(ids[i]); if (r) return r; } return null; }
  /* «Соода» — БИРИНЧИ (негизги) актив боюнча гана: форекс/DXY/мунай жаңылыгында үчүнчү актив (мис. алтын, BTC) аркылуу
     BingX баскычы чыкпайт (11.12: форекс — баскычсыз); баскыч өз жубун атайт */
  function tradeMain(ids) { return ids.length ? tradeOf(ids[0]) : null; }

  function dots() { return '<span class="nf-dots" aria-hidden="true"><i></i><i></i><i></i></span>'; }
  /* Посттун дареги — ушул эле бет + ?n=<id> (id URL'га коддолот, HTML'ге esc() менен) */
  function postHref(x) { return "news.html?n=" + encodeURIComponent(x.id); }
  function tradeLink(tr, cls, text) {
    var u = AT.refUrl("bingx");
    if (!u) return "";
    /* data-ref: main.js өзү register_click санайт (page: news); data-rc — тизменин ичине реферал-код кутусу кошулбасын */
    return '<a class="' + cls + '" href="' + esc(safeUrl(u)) + '" data-ref="bingx" data-rc target="_blank" rel="sponsored noopener" title="' +
      esc(tt("nf.trade_t", { p: tr.p })) + '">' + esc(text) + "</a>";
  }
  /* Лентадагы карточканын «акылдуу» бөлүгү: ИИ-кыскача + таасир, активдер, тон, «Соода» */
  function smart(x) {
    var ai = aiText(x), ids = asOf(x), lvl = lvlOf(x), tone = toneOf(x), tr = tradeMain(ids), out = "";
    if (ai) {
      out += '<div class="nf-ai" data-nf-open="' + esc(x.id) + '"><span class="nf-ai-k">' + esc(AT.t("nf.ai_k")) +
        (ai.ruOnly ? ' <abbr class="nf-ru" title="' + esc(AT.t("nf.ru_only_t")) + '">RU</abbr>' : "") + "</span><p>" + esc(ai.text) + "</p></div>";
    }
    var row = (lvl ? '<span class="nf-lvl lvl' + lvl + '" title="' + esc(AT.t("nf.lvl_h") + ": " + AT.t("nf.lvl" + lvl)) + '">' + dots(lvl) + esc(AT.t("nf.lvl_s" + lvl)) + "</span>" : "") +
      ids.slice(0, 2).map(chip).join("") +
      (tone ? '<span class="nf-tone tone-' + tone + '" title="' + esc(tt("nf.tone_t", { a: lab(ASSET[ids[0]]) })) + '">' + esc(AT.t("nf.tone_s_" + tone)) + "</span>" : "");
    var trade = tr ? tradeLink(tr, "nf-trade", tt("nf.trade", { p: tr.p })) : "";
    if (row || trade) {
      /* «Соода» баскычынын жанында ар дайым көрүнгөн эскертүү: кеңеш/сигнал эмес, тобокел, 18+, өнөктөштүк шилтеме (title — сенсордо көрүнбөйт) */
      out += '<div class="nf-ins" aria-live="off">' + row +
        (trade ? '<span class="nf-tr"><small>' + esc(AT.t("nf.disc_s")) + "</small>" + trade + "</span>" : "") + "</div>";
    }
    return out;
  }

  function card(x, kind) {
    var h = head(x), d = kind === "main" ? "" : body(x);
    var who = kind === "opinions" && x.who_ky ? '<span class="nf-who">' + esc(L() === "ru" ? x.who_ru : x.who_ky) + "</span>" : "";
    var sym = kind === "ta" && x.sym ? '<span class="nf-sym">' + esc(x.sym.replace(/^[A-Z_]+:/, "")) + "</span>" : "";
    var flags = (x.imp ? '<span class="nf-imp imp-' + esc(x.imp) + '" title="' + esc(AT.t("nf.imp_" + x.imp + "_t")) + '">' + esc(AT.t("nf.imp_" + x.imp)) + "</span>" : "") +
      (Date.now() - x.t < NEW_MS ? '<span class="nf-new">' + esc(AT.t("nf.new")) + "</span>" : "");
    var meta =
      '<div class="nf-meta">' + flags + who + sym +
      '<span class="nf-src">' + esc(x.src) + "</span>" +
      (x.cat ? '<span class="nf-cat cat-' + esc(x.cat) + '">' + esc(AT.t("nf.cat_" + x.cat)) + "</span>" : "") +
      '<time datetime="' + new Date(x.t).toISOString() + '" title="' + esc(fullDate(x.t)) + '">' + esc(ago(x.t)) + "</time>" +
      (x.n > 1 ? '<span class="nf-n">' + esc(tt("nf.n_src", { n: x.n })) + "</span>" : "") +
      "</div>";
    var img = kind === "ta" && x.img ? '<a class="nf-img" href="' + esc(safeUrl(x.url)) + '" target="_blank" rel="noopener nofollow"><img src="' + esc(x.img) + '" alt="" loading="lazy" referrerpolicy="no-referrer"></a>' : "";
    var by = kind === "ta" && x.author
      ? '<span class="nf-auth">' + esc(AT.t("nf.author")) + ": <b>" + esc(x.author) + "</b></span>"
      : '<span class="nf-tag" title="' + esc(AT.t("nf.by_t")) + '">' + AVATAR + "<b>" + esc(AT.t("nf.by")) + "</b></span>";
    var also = (x.also || []).map(function (a) { return '<a href="' + esc(safeUrl(a.url)) + '" target="_blank" rel="noopener nofollow">' + esc(a.src) + "</a>"; }).join(", ");
    /* Башкы лента: аталыш — биздин сайттагы пост (news.html?n=…, лист-терезе), «Булак ↗» — түп нускасы */
    var link = kind === "main"
      ? '<a href="' + esc(postHref(x)) + '" data-nf-open="' + esc(x.id) + '" title="' + esc(AT.t("nf.open_t")) + '">'
      : '<a href="' + esc(safeUrl(x.url)) + '" target="_blank" rel="noopener nofollow">';
    return '<article class="nf-item' + (img ? " has-img" : "") + '">' + img + '<div class="nf-main">' + meta +
      '<h3 class="nf-h">' + link + esc(h.text) + "</a>" +
      (h.ruOnly ? ' <abbr class="nf-ru" title="' + esc(AT.t("nf.ru_only_t")) + '">' + esc(AT.t("nf.ru_only")) + "</abbr>" : "") + "</h3>" +
      (kind === "main" ? smart(x) : "") +
      (d ? '<p class="nf-d">' + esc(d) + "</p>" : "") +
      '<div class="nf-by">' + by +
      '<a class="nf-go" href="' + esc(safeUrl(x.url)) + '" target="_blank" rel="noopener nofollow">' + esc(AT.t("nf.src")) + ": " + esc(x.src) + " ↗</a>" +
      (also ? '<span class="nf-also">' + esc(AT.t("nf.also")) + " " + also + "</span>" : "") +
      "</div></div></article>";
  }

  function renderList(kind) {
    var box = document.querySelector('[data-nf="' + kind + '"]');
    if (!box) return;
    if (failed) { box.innerHTML = '<p class="nf-empty">' + esc(AT.t("nf.err")) + "</p>"; return; }
    if (!data) return;
    var list = listOf(kind);
    if (kind === "main" && feed !== "all") list = list.filter(function (x) { return x.cat === feed; });
    if (kind === "main" && topic !== "all") list = list.filter(function (x) { return (x.tp || []).indexOf(topic) >= 0; });
    var more = document.querySelector("[data-nf-more]");
    if (kind === "main") {
      if (more) more.hidden = list.length <= shown;
      list = list.slice(0, shown);
    } else if (kind === "ta") list = list.slice(0, 8);
    box.innerHTML = list.length ? list.map(function (x) { return card(x, kind); }).join("") : '<p class="nf-empty">' + esc(AT.t("nf.empty")) + "</p>";
    if (kind === "main") needPx();
  }

  /* news.json + боттон келген жаңылары (ошол эле шилтеме эки жолу чыкпайт) */
  function listOf(kind) {
    var base = (data && data[kind]) || [];
    if (!fresh.length) return base;
    var seen = {};
    base.forEach(function (x) { seen[x.id] = seen[x.url] = 1; (x.also || []).forEach(function (a) { seen[a.url] = 1; }); });
    var add = fresh.filter(function (x) { return x.kind === kind && !seen[x.id] && !seen[x.url]; });
    return add.length ? add.concat(base).sort(function (a, b) { return b.t - a.t; }) : base;
  }

  /* ---------- Күндүн негизги фактылары ---------- */
  function keyScore(x) { return (x.imp === "hot" ? 30 : x.imp === "top" ? 20 : 0) + Math.min(x.n || 1, 6) * 3; }
  function renderKey() {
    var box = document.querySelector("[data-nkey]");
    if (!box) return;
    if (failed) { box.innerHTML = '<li class="nf-empty">' + esc(AT.t("nf.err")) + "</li>"; return; }
    if (!data) return;
    var day = Date.now() - 24 * 3600000;
    var list = listOf("main").filter(function (x) { return x.t > day && (x.imp || (x.n || 1) > 1); })
      .sort(function (a, b) { return keyScore(b) - keyScore(a) || b.t - a.t; }).slice(0, 6);
    if (list.length < 3) list = list.concat(listOf("main").filter(function (x) { return list.indexOf(x) < 0; }).slice(0, 3 - list.length));
    box.innerHTML = list.map(function (x) {
      var h = head(x);
      return '<li><a href="' + esc(postHref(x)) + '" data-nf-open="' + esc(x.id) + '" title="' + esc(AT.t("nf.open_t")) + '">' + esc(h.text) + "</a>" +
        (h.ruOnly ? ' <abbr class="nf-ru" title="' + esc(AT.t("nf.ru_only_t")) + '">RU</abbr>' : "") +
        '<small>' + (x.imp ? '<span class="nf-imp imp-' + esc(x.imp) + '">' + esc(AT.t("nf.imp_" + x.imp)) + "</span> " : "") +
        esc(x.src) + ((x.n || 1) > 1 ? " · " + esc(tt("nf.n_src", { n: x.n })) : "") + " · " + esc(ago(x.t)) + "</small></li>";
    }).join("") || '<li class="nf-empty">' + esc(AT.t("nf.empty")) + "</li>";
    var c = document.querySelector("[data-nkey-cal]");
    if (c && cal) {
      var now = Date.now(), end = dayStart(1);
      var today = (cal.events || []).filter(function (e) { return e.imp === 3 && e.t >= now - 3600000 && e.t < end; });
      c.hidden = !today.length;
      if (today.length) {
        var e0 = today[0];
        c.innerHTML = "📅 " + esc(tt("n.key_cal", { n: today.length })) + " <b>" + esc(hm(e0.t)) + " " + esc(e0.cur) + " — " + esc(evTitle(e0).text) + "</b>";
      }
    }
  }

  /* ---------- Дүйнөлүк экономикалык анонстор (assets/data/calendar.json — Forex Factory) ---------- */
  var cal = null, calTab = AT.store(CAL_KEY) || "today", calImp = AT.store(CAL_IMP_KEY) !== "0";
  var CUR = { USD: ["АКШ", "США"], EUR: ["Евроаймак", "Еврозона"], GBP: ["Улуу Британия", "Великобритания"], JPY: ["Япония", "Япония"],
    CNY: ["Кытай", "Китай"], CHF: ["Швейцария", "Швейцария"], CAD: ["Канада", "Канада"], AUD: ["Австралия", "Австралия"], NZD: ["Жаңы Зеландия", "Новая Зеландия"] };
  function dayStart(off) { var d = new Date(); d.setHours(0, 0, 0, 0); d.setDate(d.getDate() + off); return d.getTime(); }
  function hm(t) { var d = new Date(t); return ("0" + d.getHours()).slice(-2) + ":" + ("0" + d.getMinutes()).slice(-2); }
  /* Күндүн аты — өзүбүз: браузерлердин баарында эле кыргызча (ky) даталар жок, орусчага түшүп калат */
  var WD = { ky: ["Жекшемби", "Дүйшөмбү", "Шейшемби", "Шаршемби", "Бейшемби", "Жума", "Ишемби"],
             ru: ["Воскресенье", "Понедельник", "Вторник", "Среда", "Четверг", "Пятница", "Суббота"] };
  var MO = { ky: ["январь", "февраль", "март", "апрель", "май", "июнь", "июль", "август", "сентябрь", "октябрь", "ноябрь", "декабрь"],
             ru: ["января", "февраля", "марта", "апреля", "мая", "июня", "июля", "августа", "сентября", "октября", "ноября", "декабря"] };
  function dayName(t) {
    var d = new Date(t), l = L();
    return l === "ru" ? WD.ru[d.getDay()] + ", " + d.getDate() + " " + MO.ru[d.getMonth()] : WD.ky[d.getDay()] + ", " + d.getDate() + "-" + MO.ky[d.getMonth()];
  }
  function evTitle(e) { var v = L() === "ru" ? e.ru : e.ky; return v ? { text: v, en: false } : { text: e.en, en: true }; }
  function inLeft(t) {
    var m = Math.round((t - Date.now()) / 60000);
    if (m < 60) return tt("cal.in_m", { m: Math.max(1, m) });
    return tt("cal.in_h", { h: Math.floor(m / 60), m: m % 60 });
  }
  function calRow(e, nextId) {
    var ti = evTitle(e), now = Date.now(), past = e.t < now - 60000, cn = CUR[e.cur];
    var vals = [];
    if (e.fc) vals.push(esc(AT.t("cal.fc")) + ": <b>" + esc(e.fc) + "</b>");
    if (e.pv) vals.push(esc(AT.t("cal.pv")) + ": " + esc(e.pv));
    return '<div class="cal-row imp' + e.imp + (past ? " past" : "") + (e.id === nextId ? " next" : "") + '">' +
      '<time class="cal-t" datetime="' + new Date(e.t).toISOString() + '">' + esc(e.imp === 0 ? AT.t("cal.allday") : hm(e.t)) + "</time>" +
      '<span class="cal-cur" title="' + esc(cn ? cn[L() === "ru" ? 1 : 0] : e.cur) + '">' + esc(e.cur) + "</span>" +
      '<span class="cal-dots" title="' + esc(AT.t("cal.imp" + e.imp)) + '" aria-label="' + esc(AT.t("cal.imp" + e.imp)) + '">' + (e.imp === 0 ? "🏖" : "<i></i><i></i><i></i>") + "</span>" +
      '<div class="cal-ev"><b>' + esc(ti.text) + "</b>" + (ti.en ? ' <abbr class="nf-ru" title="' + esc(AT.t("cal.en_t")) + '">EN</abbr>' : "") +
      (e.id === nextId ? ' <span class="cal-in">⏰ ' + esc(inLeft(e.t)) + "</span>" : "") +
      (vals.length ? "<small>" + vals.join(" · ") + "</small>" : "") + "</div></div>";
  }
  function renderCal() {
    var box = document.querySelector("[data-cal]");
    document.querySelectorAll("[data-cal-tabs] button").forEach(function (b) { b.setAttribute("aria-pressed", String(b.getAttribute("data-cal-tab") === calTab)); });
    var chk = document.querySelector("[data-cal-imp]");
    if (chk) chk.checked = calImp;
    if (!box || !cal) return;
    var ev = cal.events || [], a = 0, b = Infinity, now = Date.now();
    if (calTab === "today") { a = dayStart(0); b = dayStart(1); } else if (calTab === "tomorrow") { a = dayStart(1); b = dayStart(2); }
    var list = ev.filter(function (e) { return e.t >= a && e.t < b && (calImp ? e.imp === 3 || e.imp === 0 : true); });
    var next = ev.filter(function (e) { return e.imp >= 2 && e.t > now; })[0];
    var nextId = next && next.t - now < 24 * 3600000 ? next.id : null;
    if (!list.length) {
      box.innerHTML = '<p class="nf-empty">' + esc(AT.t(ev.length ? (calTab === "week" ? "cal.none_w" : "cal.none") : "cal.err")) + "</p>";
    } else if (calTab === "week") {
      var html = "", day = null;
      list.forEach(function (e) {
        var d = new Date(e.t); d.setHours(0, 0, 0, 0);
        if (d.getTime() !== day) { day = d.getTime(); html += '<h4 class="cal-day' + (day === dayStart(0) ? " today" : "") + '">' + esc(dayName(e.t)) + "</h4>"; }
        html += calRow(e, nextId);
      });
      box.innerHTML = html;
    } else box.innerHTML = list.map(function (e) { return calRow(e, nextId); }).join("");
    var f = document.querySelector("[data-cal-foot]");
    if (f) f.innerHTML = esc(tt("cal.foot", { d: cal.updated ? fullDate(Date.parse(cal.updated)) : "—" })) +
      ' <a href="' + esc(safeUrl(cal.source_url || "https://www.forexfactory.com/calendar")) + '" target="_blank" rel="noopener nofollow">Forex Factory ↗</a> · ' +
      '<a href="' + esc(safeUrl(cal.verify || "https://ru.tradingview.com/economic-calendar/")) + '" target="_blank" rel="noopener nofollow">' + esc(AT.t("cal.verify")) + " ↗</a>";
  }
  document.querySelectorAll("[data-cal-tabs] button").forEach(function (b) {
    b.addEventListener("click", function () { calTab = b.getAttribute("data-cal-tab"); AT.store(CAL_KEY, calTab); renderCal(); AT.track("cal_tab", { t: calTab }); });
  });
  var calChk = document.querySelector("[data-cal-imp]");
  if (calChk) calChk.addEventListener("change", function () { calImp = calChk.checked; AT.store(CAL_IMP_KEY, calImp ? "1" : "0"); renderCal(); });
  fetch("assets/data/calendar.json", { cache: "no-cache" }).then(function (r) { if (!r.ok) throw new Error(r.status); return r.json(); })
    .then(function (j) { cal = j; }, function () { cal = { events: [] }; }).then(function () { renderCal(); renderKey(); });

  function renderFoot() {
    var f = document.querySelector("[data-nf-foot]");
    if (!f || !data) return;
    var all = (data.main || []).concat(data.opinions || [], data.ta || []);
    var hasKy = all.some(function (x) { return x.ky; });
    var names = [];
    (data.sources || []).forEach(function (s) { if (names.indexOf(s.name) < 0) names.push(s.name); });
    var smartOn = (data.main || []).some(function (x) { return x.ai || asOf(x).length; });
    f.innerHTML = esc(tt("nf.upd", { d: fullDate(Date.parse(data.updated)) })) + " · " + esc(tt("nf.sources", { s: names.join(", ") })) + " " +
      esc(AT.t(hasKy ? "nf.tr_ai" : "nf.tr_none")) +
      (smartOn ? '<span class="nf-disc">' + esc(AT.t("nf.foot_disc")) + "</span>" : "");
  }

  function renderAll() {
    ["main", "opinions", "ta"].forEach(renderList);
    renderKey();
    renderFoot();
    document.querySelectorAll("[data-news-tabs] button").forEach(function (b) { b.setAttribute("aria-pressed", String(b.getAttribute("data-feed") === feed)); });
    document.querySelectorAll("[data-nf-topics] button").forEach(function (b) { b.setAttribute("aria-pressed", String(b.getAttribute("data-tp") === topic)); });
  }
  document.querySelectorAll("[data-nf-topics] button").forEach(function (b) {
    b.addEventListener("click", function () {
      topic = b.getAttribute("data-tp");
      shown = PAGE;
      AT.store(TOPIC_KEY, topic);
      renderAll();
      AT.track("news_topic", { t: topic });
    });
  });
  function setFresh(live) {
    var f = (live && live.fresh) || [];
    var sig = f.map(function (x) { return x.id; }).join(",");
    liveSeen = true;
    if (sig === setFresh.sig) { tryPending(); return; }
    setFresh.sig = sig;
    fresh = f;
    if (data) renderAll();
    tryPending();
  }

  document.querySelectorAll("[data-news-tabs] button").forEach(function (b) {
    b.addEventListener("click", function () {
      feed = b.getAttribute("data-feed");
      shown = PAGE;
      AT.store(FEED_KEY, feed);
      renderAll();
      AT.track("news_tab", { f: feed });
    });
  });
  var moreBtn = document.querySelector("[data-nf-more]");
  if (moreBtn) moreBtn.addEventListener("click", function () { shown += PAGE; renderList("main"); });

  /* ---------- Пост-барак: жаңылык биздин сайтта (news.html?n=<id>) ----------
     Бир гана элемент, тизмелерден тышта — ар мүнөттөгү кайра чийүү аны бузбайт. ПКда — ортодо терезе,
     телефондо — ылдыйдан толук экранга. Esc / × / фонду басуу жабат; фокус ичинде калат жана кайра кайтат.
     Дарек history.replaceState менен гана өзгөрөт (бет кайра жүктөлбөйт, «Артка» тарыхы толбойт). */
  var post = null, sheet = null, lastFocus = null, lastFrom = null, liveSeen = false;
  var pendId = null;
  try { pendId = new URLSearchParams(location.search).get("n"); } catch (e) { pendId = null; }
  if (pendId !== null && !/^[A-Za-z0-9_-]{1,64}$/.test(pendId)) { pendId = null; setUrl(null); }   // URL'дагы id эч качан HTML'ге түз коюлбайт

  /* id боюнча; жок болсо — окуянын башка нускасынын id'си (also[].id): dedupe жаңы өкүлдү тандаса да эски ?n= шилтемеси ачылат */
  function findMain(id) {
    var list = listOf("main");
    return list.filter(function (x) { return x.id === id; })[0] ||
      list.filter(function (x) { return (x.also || []).some(function (a) { return a && a.id === id; }); })[0] || null;
  }
  function setUrl(id) {
    try {
      var u = new URL(location.href);
      if (id) u.searchParams.set("n", id); else u.searchParams.delete("n");
      if (u.href !== location.href) history.replaceState(history.state, "", u.pathname + u.search + u.hash);
    } catch (e) { /* эски браузер — дарек өзгөрбөйт */ }
  }
  function shareUrl(x) { return location.origin + location.pathname + "?n=" + encodeURIComponent(x.id); }
  /* ?n=<id>: news.json'до же боттун жаңыларында (fresh) болсо — ачабыз; /api/live келгенден кийин да жок болсо — эскирген */
  function tryPending() {
    if (!pendId || !data) return;
    var x = findMain(pendId);
    if (x) { pendId = null; openPost(x, "link"); return; }
    if (liveSeen) { pendId = null; setUrl(null); AT.toast(AT.t("nf.gone")); }
  }

  function ensureSheet() {
    if (sheet) return sheet;
    sheet = document.createElement("div");
    sheet.className = "nps";
    sheet.hidden = true;
    sheet.setAttribute("role", "dialog");
    sheet.setAttribute("aria-modal", "true");
    sheet.setAttribute("aria-labelledby", "nps-h");
    sheet.innerHTML = '<div class="nps-back" data-nps-close></div><article class="nps-win"></article>';
    document.body.appendChild(sheet);
    sheet.addEventListener("click", function (e) {
      var t = e.target;
      if (!t.closest) return;
      if (t.closest("[data-nps-close]")) { closePost(); return; }
      var sh = t.closest("[data-nps-share]");
      if (sh) { sharePost(sh); return; }
      var cp = t.closest("[data-nps-copy]");
      if (cp && post) { copyLink(shareUrl(post), cp); AT.track("news_share", { m: "copy" }); return; }
      if (t.closest("[data-nps-tg]")) { AT.track("news_share", { m: "tg" }); return; }
      var an = t.closest("[data-nps-ai]");
      if (an) AT.track("news_ai", { s: an.getAttribute("data-nps-ai") });
    });
    /* Tab терезенин ичинде айланат. document'те (барактын өзүндө эмес): фокус body'ге түшүп калса да (мис. график терезеси
       кайра чийилген баскычка кайтара албаса) Tab кайра баракка кирет, артындагы бетке өтпөйт */
    document.addEventListener("keydown", function (e) {
      if (e.key !== "Tab" || sheet.hidden) return;
      if (window.ATChart && ATChart.isOpen && ATChart.isOpen()) return;   // үстүндөгү график терезеси өзү башкарат
      var f = Array.prototype.filter.call(sheet.querySelectorAll("a[href], button:not([disabled])"), function (el) { return el.offsetParent !== null; });
      if (!f.length) return;
      var first = f[0], last = f[f.length - 1], a = document.activeElement;
      // фокус башка ачык терезеде (мис. ИИ-жардамчы панели) — анын Tab'ын тартып албайбыз; body'ге түшсө гана кайра баракка
      if (a && a !== document.body && a !== document.documentElement && !sheet.contains(a)) return;
      if (e.shiftKey && (a === first || f.indexOf(a) < 0)) { e.preventDefault(); last.focus(); }
      else if (!e.shiftKey && (a === last || f.indexOf(a) < 0)) { e.preventDefault(); first.focus(); }
    });
    return sheet;
  }

  function renderPost() {
    if (!sheet || sheet.hidden || !post) return;
    var x = post, h = head(x), ids = asOf(x), ai = aiText(x), lvl = lvlOf(x), tone = toneOf(x);
    var tr = tradeMain(ids), an = firstOf(ids, anOf), a0 = ids.length ? ASSET[ids[0]] : null;
    var RU = function (on) { return on ? ' <abbr class="nf-ru" title="' + esc(AT.t("nf.ru_only_t")) + '">RU</abbr>' : ""; };
    var also = (x.also || []).map(function (a) { return '<a href="' + esc(safeUrl(a.url)) + '" target="_blank" rel="noopener nofollow">' + esc(a.src) + "</a>"; }).join(", ");
    var meta = '<div class="nps-meta">' +
      (x.imp ? '<span class="nf-imp imp-' + esc(x.imp) + '" title="' + esc(AT.t("nf.imp_" + x.imp + "_t")) + '">' + esc(AT.t("nf.imp_" + x.imp)) + "</span>" : "") +
      '<span class="nf-src">' + esc(x.src) + "</span>" +
      '<time data-nps-ago datetime="' + new Date(x.t).toISOString() + '" title="' + esc(fullDate(x.t)) + '">' + esc(ago(x.t)) + "</time>" +
      (x.n > 1 ? '<span class="nf-n">' + esc(tt("nf.n_src", { n: x.n })) + "</span>" : "") + "</div>";
    /* 4 плашка: маалыматы жоктору чыкпайт, тор өзү ыңгайлашат. Телефондо (≤ 560) «Тийген активдер» — толук туурасы
       (чиптер сыйбай калбасын); калгандары эки-экиден, так саны болсо акыркысы толук туурасы (nps-wide) */
    var tiles = [];
    if (lvl) tiles.push(['<div class="nps-tile', '"><span class="nps-k">' + esc(AT.t("nf.lvl_h")) + '</span><b class="nps-v nf-lvl lvl' + lvl + '">' + dots() + esc(AT.t("nf.lvl" + lvl)) + "</b></div>"]);
    if (ids.length) tiles.push(['<div class="nps-tile nps-tile-as', '"><span class="nps-k">' + esc(AT.t("nf.as_h")) + '</span><div class="nps-chips">' + ids.map(chip).join("") + "</div></div>", 1]);
    if (tone) tiles.push(['<div class="nps-tile', '" title="' + esc(tt("nf.tone_t", { a: lab(a0) })) + '"><span class="nps-k">' + esc(AT.t("nf.tone_h") + " · " + lab(a0)) + "</span>" +
      '<b class="nps-v nf-tone tone-' + tone + '">' + esc(AT.t("nf.tone_" + tone)) + "</b></div>"]);
    if (tr) tiles.push(['<div class="nps-tile nps-trade', '"><span class="nps-k">' + esc(AT.t("nf.trade_h")) + "</span>" + tradeLink(tr, "btn btn-blue btn-sm", AT.t("nf.trade_bx")) +
      "<small>" + esc(tr.p + (tr.tok ? " · " + AT.t("nf.tok") : "")) + "</small></div>"]);
    var rest = tiles.filter(function (t) { return !t[2]; });
    if (rest.length % 2) rest[rest.length - 1][0] += " nps-wide";
    tiles = tiles.map(function (t) { return t[0] + t[1]; });
    var acts = (an ? '<a class="btn btn-ghost btn-sm" href="' + esc("forecast.html?s=" + encodeURIComponent(an.s)) + '" data-nps-ai="' + esc(an.s) + '">' + esc(tt("nf.ai_an", { a: an.l })) + "</a>" : "") +
      (a0 ? '<button type="button" class="btn btn-ghost btn-sm" data-nf-chart="' + esc(ids[0]) + '">' + esc(AT.t("nf.chart")) + "</button>" : "") +
      '<button type="button" class="btn btn-ghost btn-sm" data-nps-share aria-expanded="false">' + esc(AT.t("nf.share")) + "</button>" +
      '<a class="btn btn-ghost btn-sm" href="' + esc(safeUrl(x.url)) + '" target="_blank" rel="noopener nofollow" data-nps-src>' + esc(AT.t("nf.read")) + "</a>";
    var tg = "https://t.me/share/url?url=" + encodeURIComponent(shareUrl(x)) + "&text=" + encodeURIComponent(h.text);
    var share = '<div class="nps-share" data-nps-sharebox hidden>' +
      '<a class="btn btn-ghost btn-sm" href="' + esc(tg) + '" target="_blank" rel="noopener" data-nps-tg><svg aria-hidden="true"><use href="#i-tg"/></svg><span>' + esc(AT.t("nf.share_tg")) + "</span></a>" +
      '<button type="button" class="btn btn-ghost btn-sm" data-nps-copy>' + esc(AT.t("nf.copy")) + "</button></div>";
    /* Тобокелдик «Соода» баскычынын жанында — ар дайым (ИИ-кыскача / тон / шилтеме болгондо — тиешелүү сүйлөмдөр кошулат) */
    var disc = [AT.t(ai ? "nf.disc_ai" : "nf.disc_info")];
    if (tone) disc.push(AT.t("nf.disc_tone"));
    disc.push(AT.t("nf.disc_risk"));
    if (tr) disc.push(AT.t("nf.disc_ref"));
    sheet.querySelector(".nps-win").innerHTML =
      '<header class="nps-top">' + meta +
      '<button type="button" class="nps-x" data-nps-close aria-label="' + esc(AT.t("nf.close")) + '" title="' + esc(AT.t("nf.close")) + '">×</button></header>' +
      '<div class="nps-body">' +
      '<h2 class="nps-h" id="nps-h">' + esc(h.text) + RU(h.ruOnly) + "</h2>" +
      (also ? '<p class="nps-also">' + esc(AT.t("nf.also")) + " " + also + "</p>" : "") +
      (ai ? '<section class="nps-ai"><h3>' + esc(AT.t("nf.ai_h")) + RU(ai.ruOnly) + "</h3><p>" + esc(ai.text) + "</p></section>" : "") +
      (tiles.length ? '<div class="nps-tiles" aria-live="off">' + tiles.join("") + "</div>" : "") +
      '<div class="nps-acts">' + acts + "</div>" + share +
      '<p class="nps-note"><svg aria-hidden="true"><use href="#i-warn"/></svg><span>' + esc(disc.join(" ")) + "</span></p>" +
      "</div>";
    needPx();
  }

  /* Ачык барак кайра чийилгенде (bingx.json кечигип келди, тил алмашты) — фокус, прокрутка жана «Бөлүшүү» кутусу сакталат.
     Фокустагы элемент туруктуу белгиси боюнча кайра табылат (тег + биринчи класс + data-атрибут же href) */
  var FKEYS = ["data-nps-close", "data-nps-share", "data-nps-copy", "data-nps-tg", "data-nps-ai", "data-nps-src", "data-nf-chart", "data-ref", "href"];
  function focusKey(el) {
    for (var i = 0; el && el.hasAttribute && i < FKEYS.length; i++) {
      if (el.hasAttribute(FKEYS[i])) return { tag: el.tagName, c: el.classList[0] || "", k: FKEYS[i], v: el.getAttribute(FKEYS[i]) };
    }
    return null;
  }
  function byKey(key) {
    if (!key) return null;
    return Array.prototype.filter.call(sheet.querySelectorAll(".nps-win a, .nps-win button"), function (el) {
      return el.tagName === key.tag && (el.classList[0] || "") === key.c && el.getAttribute(key.k) === key.v;
    })[0] || null;
  }
  function rerenderPost() {
    if (!sheet || sheet.hidden || !post) return;
    var a = document.activeElement, inside = a && a !== sheet && sheet.contains(a), key = inside ? focusKey(a) : null;
    var b = sheet.querySelector(".nps-body"), top = b ? b.scrollTop : 0;
    var box = sheet.querySelector("[data-nps-sharebox]"), shareOpen = !!(box && !box.hidden);
    renderPost();
    if (shareOpen) {
      box = sheet.querySelector("[data-nps-sharebox]");
      var sb = sheet.querySelector("[data-nps-share]");
      if (box) box.hidden = false;
      if (sb) sb.setAttribute("aria-expanded", "true");
    }
    b = sheet.querySelector(".nps-body");
    if (b) b.scrollTop = top;
    if (inside) {
      var el = byKey(key) || sheet.querySelector(".nps-x");
      try { el.focus({ preventScroll: true }); } catch (e) { /* */ }
    }
  }

  function openPost(x, from) {
    ensureSheet();
    if (sheet.hidden) { lastFocus = document.activeElement; lastFrom = from || "feed"; }
    post = x;
    sheet.hidden = false;
    document.documentElement.classList.add("nps-open");
    renderPost();
    var b = sheet.querySelector(".nps-body");
    if (b) b.scrollTop = 0;
    setUrl(x.id);
    try { sheet.querySelector(".nps-x").focus({ preventScroll: true }); } catch (e) { /* */ }
    AT.track("news_post", { id: x.id, from: from || "feed" });
  }
  function closePost() {
    if (!sheet || sheet.hidden) return;
    var id = post && post.id;
    sheet.hidden = true;
    document.documentElement.classList.remove("nps-open");
    post = null;
    setUrl(null);
    /* Фокус кайра аталышка: лента ар мүнөттө кайра чийилет — эски элемент жок болсо, ошол id'дегисин АЧЫЛГАН жеринен
       (лента же «Күндүн негизги фактылары») табабыз; ал жерде жок болсо — каалаган жеринен */
    var back = lastFocus && lastFocus !== document.body && document.contains(lastFocus) ? lastFocus : null;
    if (!back && id && lastFrom !== "link") {          // ?n= шилтемеден ачылса — кайтара турган жер жок, бет жылбайт
      var linkIn = function (box) {
        return box ? Array.prototype.filter.call(box.querySelectorAll("a[data-nf-open]"), function (a) { return a.getAttribute("data-nf-open") === id; })[0] : null;
      };
      back = linkIn(document.querySelector(lastFrom === "key" ? "[data-nkey]" : '[data-nf="main"]')) || linkIn(document);
    }
    if (back && back.focus) { try { back.focus({ preventScroll: !!(lastFocus && back === lastFocus) }); } catch (e) { /* */ } }
    lastFocus = null;
    lastFrom = null;
  }
  function sharePost(btn) {
    if (!post) return;
    var h = head(post), u = shareUrl(post);
    /* Телефондо — системанын «Бөлүшүү» менюсу; ПКда — Telegram жана «көчүрүү» (Windows'тун терезеси ыңгайсыз) */
    var touch = !!(window.matchMedia && matchMedia("(pointer: coarse)").matches);
    if (navigator.share && touch) {
      navigator.share({ title: h.text, text: h.text, url: u }).then(function () { AT.track("news_share", { m: "native" }); }, function () { /* жокко чыгарды */ });
      return;
    }
    var box = sheet.querySelector("[data-nps-sharebox]");
    if (!box) return;
    box.hidden = !box.hidden;
    btn.setAttribute("aria-expanded", String(!box.hidden));
    if (!box.hidden) { var f = box.querySelector("a, button"); if (f) f.focus(); }
  }
  function copyLink(u, btn) {
    function done(ok) {
      AT.toast(AT.t(ok ? "nf.copied" : "nf.copy_fail"));
      if (btn && document.contains(btn)) { try { btn.focus({ preventScroll: true }); } catch (e) { /* */ } }
    }
    function legacy() {
      var ta = document.createElement("textarea");
      ta.value = u; ta.setAttribute("readonly", ""); ta.style.cssText = "position:fixed;left:-9999px;opacity:0";
      (sheet || document.body).appendChild(ta);   // терезенин ичинде — фокус диалогдон чыкпайт
      ta.select();
      var ok = false;
      try { ok = document.execCommand("copy"); } catch (e) { ok = false; }
      ta.remove();
      return ok;
    }
    if (navigator.clipboard && window.isSecureContext) navigator.clipboard.writeText(u).then(function () { done(true); }, function () { done(legacy()); });
    else done(legacy());
  }
  /* Esc — бир басуу = бир катмар. Капчурада (main.js'тин document'теги Esc'инен мурун) жана токтотулат: барак (же анын
     үстүндөгү график) гана жабылат, кең экрандагы капталдагы панель (sp-dock) ачык калат */
  document.addEventListener("keydown", function (e) {
    if (e.key !== "Escape" || !sheet || sheet.hidden) return;
    e.stopPropagation();
    if (window.ATChart && ATChart.isOpen && ATChart.isOpen()) { ATChart.close(); return; }   // алгач үстүндөгү график терезеси
    closePost();
  }, true);
  /* Аталыш / ИИ-кыскача → пост-барак (Ctrl/Cmd/Shift/ортоңку баскыч — браузердин өз жолу: жаңы өтмөк);
     актив чиби / «График» → өз график терезебиз */
  document.addEventListener("click", function (e) {
    if (!e.target.closest) return;
    var ch = e.target.closest("[data-nf-chart]");
    if (ch) {
      var cid = ch.getAttribute("data-nf-chart"), a = Object.prototype.hasOwnProperty.call(ASSET, cid) ? ASSET[cid] : null;
      if (a) { e.preventDefault(); AT.openChart(tvOf(a), { title: lab(a) }); AT.track("news_chart", { a: cid }); }
      return;
    }
    var op = e.target.closest("[data-nf-open]");
    if (!op || e.defaultPrevented || e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;
    if (op.tagName !== "A" && (e.target.closest("a, button") || String(window.getSelection ? window.getSelection() : "").length)) return;
    var x = findMain(op.getAttribute("data-nf-open"));
    if (!x) return;                                // табылбаса — кадимки шилтеме (бет ?n= менен ачылат)
    e.preventDefault();
    openPost(x, op.tagName !== "A" ? "summary" : op.closest("[data-nkey]") ? "key" : "title");
  });

  /* BingX'те барбы + FX/акциялардын % (assets/data/bingx.json, ар 2 саатта) */
  fetch("assets/data/bingx.json", { cache: "no-cache" }).then(function (r) { if (!r.ok) throw new Error(r.status); return r.json(); })
    .then(function (j) { bx = j && typeof j === "object" ? j : null; }, function () { /* жок — чиптер % жок, «Соода» жок */ })
    .then(function () { if (data) renderList("main"); rerenderPost(); paintPx(); });
  document.addEventListener("visibilitychange", function () { if (!document.hidden) paintPx(); });

  fetch("assets/data/news.json", { cache: "no-cache" }).then(function (r) {
    if (!r.ok) throw new Error(r.status);
    return r.json();
  }).then(function (j) { data = j; }, function () { failed = true; }).then(function () {
    renderAll();
    tryPending();
    setTimeout(function () { liveSeen = true; tryPending(); }, 10000);   // /api/live келбесе да 10 с кийин чечебиз
  });

  /* ---------- Твиттер (/api/live) ---------- */
  function renderAccounts() {
    var box = document.querySelector("[data-tw-acc]");
    if (!box) return;
    box.innerHTML = (CFG.FAMOUS_X || []).map(function (a) {
      return '<a class="tw-chip" href="https://x.com/' + encodeURIComponent(a.handle) + '" target="_blank" rel="noopener nofollow"><b>' + esc(a.name) + "</b> @" + esc(a.handle) + "</a>";
    }).join("");
  }
  function tgChannel() {
    var u = String((CFG.SOCIAL || {}).telegram || "").trim();
    return /^https:\/\/t\.me\/[A-Za-z0-9_]{4,}\/?$/i.test(u) ? u : null;
  }
  function renderTweets(live) {
    var box = document.querySelector("[data-tweets]");
    if (!box) return;
    var list = (live && live.tweets) || [];
    if (!list.length) {
      var ch = tgChannel();
      box.innerHTML = '<div class="tw-empty"><p>' + esc(AT.t("tw.empty")) + "</p>" +
        (ch ? '<a class="btn btn-ghost btn-sm" href="' + esc(ch) + '" target="_blank" rel="noopener"><svg aria-hidden="true"><use href="#i-tg"/></svg><span>' + esc(AT.t("tw.channel")) + "</span></a>" : "") + "</div>";
      return;
    }
    box.innerHTML = list.slice(0, 10).map(function (w) {
      var l = L(), text = w[l] || "", orig = w.text || "";
      return '<article class="nf-item tw">' +
        '<div class="nf-meta"><span class="nf-who">' + esc(w.name || "@" + w.handle) + "</span><span class=\"nf-src\">@" + esc(w.handle) + "</span>" +
        "<time>" + esc(w.date || ago(w.t)) + "</time></div>" +
        (text ? '<p class="tw-text">' + esc(text) + "</p><details class=\"tw-orig\"><summary>" + esc(AT.t("tw.orig")) + "</summary><p>" + esc(orig) + "</p></details>"
              : '<p class="tw-text">' + esc(orig) + "</p>") +
        '<div class="nf-by"><span class="nf-tag" title="' + esc(AT.t("tw.first")) + '">' + AVATAR + "<b>" + esc(AT.t("nf.by")) + "</b></span>" +
        '<a class="nf-go" href="' + esc(safeUrl(w.url)) + '" target="_blank" rel="noopener nofollow">' + esc(AT.t("tw.x")) + " ↗</a>" +
        (w.tg_url ? '<a class="nf-go" href="' + esc(safeUrl(w.tg_url)) + '" target="_blank" rel="noopener">' + esc(AT.t("tw.tg")) + " ↗</a>" : "") +
        "</div></article>";
    }).join("");
  }

  /* ---------- Рынок пульсу (alerts.js) ---------- */
  function renderPulse(st) {
    var p = st && st.pulse, fmt = window.ATAlerts ? ATAlerts.fmt : function (v) { return v.toFixed(1) + "%"; };
    function set(sel, html, cls) { var el = document.querySelector(sel); if (el) { el.innerHTML = html; if (cls != null) el.className = cls; } }
    if (!p) {
      if (st && st.err) set("[data-pulse-upd]", esc(AT.t("pl.err")));
      return;
    }
    var r = ATAlerts.rule;
    set("[data-p24]", esc(fmt(p.m24)), Math.abs(p.m24) >= r.move24 ? (p.m24 > 0 ? "is-up hot" : "is-dn hot") : p.m24 > 0 ? "is-up" : p.m24 < 0 ? "is-dn" : "");
    set("[data-p1h]", p.m1h == null ? AT.t("pl.no1h") : esc(fmt(p.m1h)), p.m1h == null ? "" : Math.abs(p.m1h) >= r.move1h ? (p.m1h > 0 ? "is-up hot" : "is-dn hot") : p.m1h > 0 ? "is-up" : p.m1h < 0 ? "is-dn" : "");
    set("[data-p24th]", esc(tt("pl.th", { v: r.move24 })));
    set("[data-p1hth]", esc(tt("pl.th", { v: r.move1h })));
    set("[data-pbr]", p.up + " / " + p.dn);
    var src = p.stale ? tt("pl.stale", { d: fullDate(Date.parse(p.stale)) }) : p.src;
    set("[data-psrc]", esc(src));
    set("[data-pulse-upd]", esc(tt("pl.upd", { t: fullDate(p.t), src: src })) + (p.demo ? " · ТЕСТ" : ""));
    set("[data-pcoins]", r.basket.map(function (b) {
      var v = p.rows[b];
      if (!v || !isFinite(v.c24)) return "";
      return '<span class="pcoin ' + (v.c24 > 0 ? "is-up" : v.c24 < 0 ? "is-dn" : "") + '"><b>' + esc(b) + "</b>" + esc(fmt(v.c24)) + "</span>";
    }).join(""));
  }

  /* ---------- Билдирмелер: сайт / тиркеме (Web Push) ---------- */
  function ntfRender() {
    var lab = document.querySelector("[data-ntf-label]"), st = document.querySelector("[data-ntf-st]");
    var on = AT.notifyOn();
    if (lab) lab.textContent = AT.t(on ? "ntf.off2" : "ntf.on2");
    if (!st) return;
    if (!on) { st.textContent = AT.t("ntf.st_off"); return; }
    if (!window.ATAlerts) { st.textContent = AT.t("ntf.st_on_page"); return; }
    ATAlerts.pushState().then(function (s) { st.textContent = AT.t(s.on ? "ntf.st_on_push" : "ntf.st_on_page"); });
  }
  var nb = document.querySelector("[data-ntf-toggle]");
  if (nb) nb.addEventListener("click", function () {
    nb.disabled = true;
    var job = AT.notifyOn()
      ? AT.setNotify(false).then(function () { return window.ATAlerts && ATAlerts.unsubscribePush(); })
      : AT.setNotify(true).then(function (ok) { return ok && window.ATAlerts ? ATAlerts.subscribePush() : ok; });
    job.catch(function () {}).then(function () { nb.disabled = false; ntfRender(); AT.track("urgent_ntf", { on: AT.notifyOn() }); });
  });

  /* alerts.js'ти main.js кийин жүктөйт — даяр болгончо күтөбүз */
  var tries = 0;
  (function wait() {
    if (window.ATAlerts) {
      ATAlerts.onUpdate(function (st, live) { renderPulse(st); renderTweets(live); setFresh(live); paintPx(); });
      ntfRender();
      return;
    }
    if (++tries < 60) setTimeout(wait, 200);
    else { renderTweets(null); noAlerts = true; liveSeen = true; tryPending(); paintPx(); }
  })();

  /* ---------- Техникалык анализ (TradingView виджети) ---------- */
  var taSym = AT.store(TA_KEY) || "BINANCE:BTCUSDT";
  function mountTA() {
    var el = document.querySelector("[data-ta-widget]");
    if (!el) return;
    AT.mountTV(el, "technical-analysis", {
      interval: /BINANCE/.test(taSym) ? "1h" : "4h", width: "100%", height: "100%", isTransparent: true, symbol: taSym,
      showIntervalTabs: true, displayMode: "single", locale: "ru", colorTheme: "dark"
    }, { fallbackUrl: "https://ru.tradingview.com/symbols/" + taSym.replace(":", "-") + "/technicals/" });
    document.querySelectorAll("[data-ta-tabs] button").forEach(function (b) { b.setAttribute("aria-pressed", String(b.getAttribute("data-ta") === taSym)); });
  }
  document.querySelectorAll("[data-ta-tabs] button").forEach(function (b) {
    b.addEventListener("click", function () { taSym = b.getAttribute("data-ta"); AT.store(TA_KEY, taSym); mountTA(); });
  });
  var taEl = document.querySelector("[data-ta-widget]");
  if (taEl) AT.lazy(taEl, mountTA);

  /* ---------- TradingView: жандуу лента (орусча) жана календарь ---------- */
  var tv = document.querySelector("[data-tv-news]");
  if (tv) AT.lazy(tv, function () {
    AT.mountTV(tv, "timeline", { displayMode: "regular", feedMode: "all_symbols", colorTheme: "dark", isTransparent: true, locale: "ru", width: "100%", height: "100%" },
      { fallbackUrl: "https://ru.tradingview.com/news/" });
  });
  var ev = document.querySelector("[data-tv-events]");
  if (ev) AT.lazy(ev, function () {
    AT.mountTV(ev, "events", {
      colorTheme: "dark", isTransparent: true, width: "100%", height: "100%", locale: "ru",
      importanceFilter: "0,1", countryFilter: "us,eu,gb,jp,cn,ru"
    }, { fallbackUrl: "https://ru.tradingview.com/economic-calendar/" });
  });

  renderAccounts();
  AT.onLang(function () {
    renderAll();
    renderCal();
    ntfRender();
    if (window.ATAlerts) { renderPulse(ATAlerts.state()); renderTweets(ATAlerts.live()); }
    rerenderPost();
  });
  // «Х мүн мурун» жана «⏰ … кийин» эскирбесин (ачык пост-барак тизмеден тышта — анын убактысы гана жаңырат)
  setInterval(function () {
    if (document.hidden) return;
    ["main", "opinions", "ta"].forEach(renderList);
    renderKey();
    renderCal();
    var pa = sheet && !sheet.hidden && post && sheet.querySelector("[data-nps-ago]");
    if (pa) pa.textContent = ago(post.t);
  }, 60000);
})();

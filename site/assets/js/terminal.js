/* AITRADING.KG — машыгуу терминалы: жандуу график, буйрутмалар китеби жана тренажёр. Китепканасыз.
   Боттун тиркемесинен көчүрүлдү (AITRADING_Bot_BingX/app/terminal.js), эрежелер ошол эле:
   рычаг ≤ 3× (5×–100× жабык), бир соодага тобокел ≤ 1%, стоп милдеттүү, ≤ 2 позиция, бир активге бирөө, комиссия 0,05%,
   баа эскиргенде ачуу/жабуу жок. Позициянын жыйынтыгы −маржадан төмөн түшпөйт (ликвидация), баланс 0дөн төмөн түшпөйт.
   Стоп графиктин убакыт аралыгынан көз карандысыз, дайыма 1m шамдары боюнча текшерилет (биржанын убактысы менен):
   кирген мүнөттүн шамынан ачылгандан кийинки бөлүгү гана (ачкандагы high/low'дон ары чыккан баа), кийинки шамдар толук
   (көлөкөсү стопко тийсе — стоп баасы, шам стоптон ары ачылса — шамдын ачылыш баасы). Акыркы текшерилген убакыт (p.ck)
   сакталат: барак жабылып/тыныгуудан/байланыш үзүлгөндөн кийин 1m тарыхы ошол жерден баштап барак-барак текшерилет
   (өтө эски бөлүгү гана 1h менен). Эскирген снимок (stale) p.ck'ни анын акыркы шамынан ары жылдырбайт; жаңы жооп акыркы
   шамдан бери шам жок экенин көрсөтсө (соода жүрбөй жатат) — p.ck ошол жооптун убактысына чейин жылат.
   Позиция ачылганда кирген мүнөттүн шамы жаңыдан алынат (снимок ≤3 с) — ачууга чейинки кыймыл стопту иштетпесин.
   Маалымат: Binance USDT-M Futures — браузерден түз (ар ким өз IP'си менен, сайтка акысыз);
   BingX — /api/market аркылуу (BingX'те гана бар активдер жана Binance жооп бербегенде запас). /api/market акылуу Cloudflare
   Functions квотасын коргоо үчүн сейрек суралат: шамдар ≥5 с, стакан ≥8 с (көрүнүп турганда гана), башка активдер ≥10 с,
   жалпысынан бир өтмөктөн ≥2 с аралык менен; Retry-After жана stale:true келсе — күтүү узарат.
   Виртуалдык эсеп ушул браузерде (localStorage). Заявкалар биржага ЖӨНӨТҮЛБӨЙТ, API ачкыч суралбайт. */
(function () {
  "use strict";
  const root = document.querySelector("[data-terminal]");
  if (!root) return;

  const IVS = ["1m", "5m", "15m", "1h", "4h", "1d"];
  const M1 = 60000, H1 = 3600000;
  const IV_MS = { "1m": M1, "5m": 5 * M1, "15m": 15 * M1, "1h": H1, "4h": 4 * H1, "1d": 24 * H1 };
  const START_BAL = 10000, FEE = 0.0005, MAX_POS = 2, MAX_RISK = 0.01, FIT_RISK = 0.009, DEF_STOP = 0.015;   // подбор с запасом: цена двигается
  const LEVS = [1, 2, 3], LOCKED = [5, 10, 20, 50, 100];
  const POLL_MS = 2000, FRESH_MS = 15000, IDLE_MS = 10 * 60 * 1000, PRIMARY_RETRY_MS = 60000;
  /* /api/market (BingX → Cloudflare Functions, акысыз квота): өтмөк ичинде суроолордун ортосу ≥ MKT_GAP, ар бир түрү өз ыргагы менен */
  const MKT_GAP = 2000, MKT_LOAD_GAP = 1000, MKT_EVERY = { chart: 5000, book: 8000, stops: 10000 }, MKT_BACKOFF_MAX = 60000, MKT_RA_MAX = 120000;
  const BOOK_OLD_MS = 25000, ANIM_MS = 320, HOVER_TOUCH_MS = 1500;
  /* Стоп тарыхы: акыркы COVER_1M 1m менен (кирген сааттын калганы дайыма 1m менен), андан эскиси — 1h */
  const COVER_1M = { binance: 72 * H1, bingx: 24 * H1 };
  /* /api/market терезелери: сервер 7 күн / 120 күндөн эскисин кабыл албайт; терезенин башы тордо ылдый тегеректелет
     (1m: 5 саат, 1h: 12,5 күн), ошондуктан чек = сервердин чеги − терезе − запас (1m: 6,5 күн + 5 саат < 7; 1h: 105 + 12,5 < 120) */
  const BX_WIN = 300, BX_AGE = { "1m": 6.5 * 24 * H1, "1h": 105 * 24 * H1 };
  /* QUIET_MS — биржадагы шам кечигиши мүмкүн болгон запас;
     CLOSED_MS — жаңы жоопто акыркы шамдан бери мындан көп убакыт шам жок → соода жүрбөй жатат (биржада тыныгуу) */
  const QUIET_MS = 5000, CLOSED_MS = 3 * M1, PROXY_AGE_MS = 6000;
  const LS = "aitrading-practice", LS_SYM = "aitrading-term-sym", LS_IV = "aitrading-term-iv";
  const BN = "https://fapi.binance.com/fapi/v1/";
  /* bn — Binance USDT-M символу (негизги булак), bx — BingX символу (/api/market аркылуу).
     Алтын/күмүш: BingX'теги NCCOGOLD2USD / NCCOXAG2USD — Binance XAUUSDT / XAGUSDT менен бир эле баа (XAUT токени ≈0,7% арзаныраак — запас катары жарабайт). */
  const ASSETS = [
    { id: "BTC", bn: "BTCUSDT", bx: "BTC-USDT", ky: "Биткоин", ru: "Биткоин" },
    { id: "ETH", bn: "ETHUSDT", bx: "ETH-USDT", ky: "Эфириум", ru: "Эфириум" },
    { id: "SOL", bn: "SOLUSDT", bx: "SOL-USDT", ky: "Solana", ru: "Solana" },
    { id: "XRP", bn: "XRPUSDT", bx: "XRP-USDT", ky: "XRP", ru: "XRP" },
    { id: "BNB", bn: "BNBUSDT", bx: "BNB-USDT", ky: "BNB", ru: "BNB" },
    { id: "DOGE", bn: "DOGEUSDT", bx: "DOGE-USDT", ky: "Dogecoin", ru: "Dogecoin" },
    { id: "XAU", bn: "XAUUSDT", bx: "NCCOGOLD2USD-USDT", ky: "Алтын", ru: "Золото" },
    { id: "XAG", bn: "XAGUSDT", bx: "NCCOXAG2USD-USDT", ky: "Күмүш", ru: "Серебро" },
    { id: "ANTHROPIC", bn: null, bx: "NCSKANTHROPIC2USD-USDT", ky: "Anthropic (токен)", ru: "Anthropic (токен)" }
  ];
  const reduce = !!(window.matchMedia && matchMedia("(prefers-reduced-motion: reduce)").matches);
  const $ = (s) => root.querySelector(s);
  const lsGet = (k) => { try { return localStorage.getItem(k); } catch (e) { return null; } };
  const lsSet = (k, v) => { try { localStorage.setItem(k, v); return true; } catch (e) { return false; } };   // жеке режим же орун жок → false
  function lsProbe() {
    try { const k = "aitrading-ls-probe"; localStorage.setItem(k, "1"); localStorage.removeItem(k); return true; } catch (e) { return false; }
  }
  const assetOf = (id) => ASSETS.find((a) => a.id === id) || null;
  const okNum = (x) => typeof x === "number" && isFinite(x);

  const TS = {
    sym: lsGet(LS_SYM) || "BTC",
    iv: lsGet(LS_IV) || "1m",
    candles: [], book: null, bookAt: 0, bookOldShown: false, side: 1, lev: 3, qty: "", stop: "", touched: false,
    disp: null, target: null, prevTarget: null, dir: 0, anim: null,
    on: false, built: false, err: false, stale: false, idle: false, hover: null, hoverTm: 0, layout: null,
    src: "", prices: {}, pt: {}, m1: {}, reqAt: 0, gen: 0, loadingGen: 0, timer: 0, raf: 0, colors: null, accSig: "", stSig: "",
    prov: {}, provAt: {}, bxOff: {}, bookOpen: null, bookSeen: true, inView: true, dirty: true, lastW: 0, lastH: 0,
    syncing: {}, stopWait: {}, stopFail: {}, draws: 0,
    needFull: false, dataAt: null, opening: false                               // needFull — тарыхты кайра жүктөө керек (тешик/булак алмашты)
  };
  if (!assetOf(TS.sym)) TS.sym = "BTC";
  if (IVS.indexOf(TS.iv) < 0) TS.iv = "1m";

  /* Биржанын убактысы: жергиликтүү саат жылып кетсе да стоп кирүүгө чейинки шамдарды эсептебесин.
     skew — Binance /time боюнча (так), ар бир жооптогу акыркы шамдын убактысы — чек (төмөнкү/жогорку). */
  const CLK = { skew: 0, at: 0, auth: 0 };
  const exNow = () => Date.now() + CLK.skew;
  const clkAuth = () => !!CLK.auth && Date.now() - CLK.auth < 15 * M1;             // Binance /time жакында так берди
  const clkLow = (b, tl) => { if (okNum(b) && tl + CLK.skew < b) CLK.skew = b - tl; };            // биржада азыр ≥ b
  const clkHigh = (u, tl) => { if (okNum(u) && tl + CLK.skew >= u) CLK.skew = u - 1 - tl; };      // биржада азыр < u

  // ------------------------------------------------------------------ сайттын көпүрөсү: тил, тексттер, тост
  const lang = () => (window.AT && AT.lang ? AT.lang() : document.documentElement.lang) === "ru" ? "ru" : "ky";
  function T(k, v) {
    const D = window.AITRADING_I18N || {}, L = D[lang()] || {};
    let s = Object.prototype.hasOwnProperty.call(L, k) ? L[k] : (D.ky && D.ky[k]) || k;
    if (v) s = String(s).replace(/\{(\w+)\}/g, (m, n) => (Object.prototype.hasOwnProperty.call(v, n) ? v[n] : m));
    return s;
  }
  const esc = (s) => String(s == null ? "" : s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  let toastEl = null, toastTm = 0;
  function toast(msg) {
    if (window.AT && AT.toast) { AT.toast(msg); return; }
    if (!toastEl) { toastEl = document.createElement("div"); toastEl.className = "toast"; toastEl.setAttribute("role", "status"); document.body.appendChild(toastEl); }
    toastEl.textContent = msg; toastEl.classList.add("show");
    clearTimeout(toastTm); toastTm = setTimeout(() => toastEl.classList.remove("show"), 3000);
  }
  const MINUS = "−";
  function fmtNum(x, d) {
    if (x == null || isNaN(x)) return "—";
    const ad = d != null ? d : 2;
    return Number(x).toLocaleString("ru-RU", { minimumFractionDigits: ad, maximumFractionDigits: ad }).replace("-", MINUS);
  }

  // ------------------------------------------------------------------ счёт тренажёра
  const validPos = (p) => !!p && typeof p.sym === "string" && !!assetOf(p.sym) && (p.side === 1 || p.side === -1) && LEVS.indexOf(p.lev) >= 0 &&
    [p.id, p.entry, p.qty, p.stop, p.margin, p.fee, p.t].every(okNum) && p.entry > 0 && p.qty > 0 && p.stop > 0 && p.margin > 0 && p.fee >= 0;
  const validHist = (h) => !!h && typeof h.sym === "string" && (h.side === 1 || h.side === -1) && [h.entry, h.exit, h.qty, h.pnl, h.t].every(okNum);
  /* k — кирген мүнөттүн башы, ck — ушул убакытка чейинки шамдар текшерилген (экөө тең биржанын убактысы), eh/el — кирген мүнөттүн ачкандагы high/low'у */
  function normPos(p) {
    if (!okNum(p.k)) p.k = Math.floor(p.t / M1) * M1;
    if (!okNum(p.ck) || p.ck < p.k) p.ck = p.k;
    if (!okNum(p.eh) || !okNum(p.el)) { p.eh = null; p.el = null; }
    return p;
  }
  const fresh = () => ({ balance: START_BAL, pos: [], hist: [], n: 0, wins: 0, v: 0 });
  /** Счёт из строки localStorage. Старые или испорченные записи отбрасываются, чтобы расчёт маржи не стал NaN. null — записи нет/испорчена. */
  function parseAcc(raw) {
    if (raw == null) return null;
    try {
      const a = JSON.parse(raw);
      if (a && okNum(a.balance) && Array.isArray(a.pos) && Array.isArray(a.hist)) {
        const seen = {};
        a.balance = Math.max(0, a.balance);
        a.pos = a.pos.filter(validPos).filter((p) => !seen[p.sym] && (seen[p.sym] = true)).map(normPos).slice(0, MAX_POS);
        a.pos.forEach((p, i) => { while (a.pos.some((q, j) => j < i && q.id === p.id)) p.id += 1; });   // id уникалдуу (стоп/жабуу id боюнча)
        a.hist = a.hist.filter(validHist).slice(0, 30);
        if (!okNum(a.n)) a.n = a.hist.length;
        if (!okNum(a.wins)) a.wins = a.hist.filter((h) => h.pnl > 0).length;
        if (!okNum(a.v)) a.v = 0;
        return a;
      }
    } catch (e) { /* испорчено */ }
    return null;
  }
  /* storeOk — localStorage иштейт жана акыркы жазуу ийгиликтүү болду. Болбосо эс тутумдагы эсеп негизги (сакталбайт деп эскертебиз). */
  let storeOk = lsProbe();
  let acc = parseAcc(lsGet(LS)) || fresh();
  function saveAcc() {
    acc.v = (acc.v || 0) + 1;
    const ok = lsSet(LS, JSON.stringify(acc));
    if (ok !== storeOk) { storeOk = ok; if (TS.built) renderAcc(true); }
  }
  /** Перед изменением: подтянуть счёт, если другая вкладка сохранила более новую версию. Хранилище недоступно — верим памяти. */
  function syncAcc() {
    if (!storeOk) return;
    const s = parseAcc(lsGet(LS));
    if (s && s.v >= (acc.v || 0)) acc = s;
  }
  const locked = () => acc.pos.reduce((s, p) => s + p.margin, 0);
  const freeBal = () => acc.balance - locked();
  const posOf = (sym) => acc.pos.find((p) => p.sym === sym) || null;

  // ------------------------------------------------------------------ формат
  const num = (s) => parseFloat(String(s == null ? "" : s).replace(/\s/g, "").replace(",", "."));
  const pDec = (p) => (p >= 10000 ? 1 : p >= 10 ? 2 : p >= 1 ? 3 : 5);
  const qDec = (p) => (p >= 10000 ? 4 : p >= 1000 ? 3 : p >= 10 ? 2 : 1);
  const fP = (p) => (p == null || !isFinite(p) ? "—" : fmtNum(p, pDec(Math.abs(p))));
  const fU = (x, d) => (x == null || !isFinite(x) ? "—" : fmtNum(x, d == null ? 2 : d));
  const fK = (x) => (x >= 1e6 ? (x / 1e6).toFixed(2) + "M" : x >= 1e3 ? (x / 1e3).toFixed(1) + "K" : x.toFixed(0));
  const signed = (x) => (Math.abs(x) < 0.005 ? "" : x > 0 ? "+" : MINUS) + fU(Math.abs(x));   // ±0,00 белгисиз
  const dirCls = (x) => (x > 0.004 ? "tm-up" : x < -0.004 ? "tm-down" : "tm-flat");
  const nameOf = (id) => { const a = assetOf(id); return a ? a[lang()] : id; };
  const baseOf = (id) => id;

  // ------------------------------------------------------------------ данные: Binance напрямую, BingX через /api/market
  function getJSON(url, ms, meta, cache) {
    const ctl = typeof AbortController === "function" ? new AbortController() : null;
    const tm = ctl ? setTimeout(() => ctl.abort(), ms || 8000) : 0;
    const init = {};
    if (ctl) init.signal = ctl.signal;
    if (cache) init.cache = cache;                                               // ачуудагы снимок: браузердин HTTP кэшинен эмес
    return fetch(url, init).then((r) => {
      const ra = parseInt((r.headers && r.headers.get("retry-after")) || "", 10) || 0;
      if (meta) meta.ra = ra;
      if (!r.ok) { const e = new Error("HTTP " + r.status); e.status = r.status; e.ra = ra; throw e; }
      return r.json();
    }).finally(() => clearTimeout(tm));
  }

  /* /api/market: бир өтмөктөн сейрек жана ыргактуу. slot: chart | book | stops:<актив> | hist | load (тарых, графиктин ордуна) | open (ачуудагы снимок) */
  const MKT = { last: 0, next: {}, block: 0, fails: 0, n: 0, want: {}, seen: {} };
  function mktCan(slot) {
    const now = Date.now(), prio = slot === "load" || slot === "open";
    if (slot === "book" && !TS.bookSeen) return false;                           // стакан экранда көрүнбөйт
    if (now < (MKT.next[slot] || 0)) return false;                               // бул слоттун кезеги келе элек
    for (const s in MKT.want) if (now - (MKT.seen[s] || 0) >= 5000) delete MKT.want[s];   // ташталган кезек (актив алмашты, позиция жабылды…) башкаларды кармабасын
    const w = MKT.want[slot] || (MKT.want[slot] = now);                          // качандан бери күтүп турат
    MKT.seen[slot] = now;
    if (now < MKT.block) return false;                                           // Retry-After / stale / ката → күтөбүз
    if (now - MKT.last < (prio ? MKT_LOAD_GAP : MKT_GAP)) return false;
    if (!prio) {                                                                 // эң көп күткөн слот биринчи (стакан графиктин артында калбасын)
      for (const s in MKT.want) if (s !== slot && MKT.want[s] < w && now - (MKT.seen[s] || 0) < 5000) return false;
    }
    delete MKT.want[slot];
    return true;
  }
  function mkt(url, slot) {
    const now = Date.now(), base = String(slot).split(":")[0];
    MKT.last = now; MKT.n++;
    if (MKT_EVERY[base]) MKT.next[slot] = now + MKT_EVERY[base];
    const meta = {};
    return getJSON(url, 8000, meta, slot === "open" ? "no-store" : null).then((j) => { mktDone(!(j && j.stale), meta.ra); return j; },
      (e) => { if (!e || e.status !== 400) mktDone(false, e && e.ra); throw e; });
  }
  function mktDone(ok, ra) {
    if (ok) { MKT.fails = 0; return; }
    const now = Date.now();
    MKT.fails = Math.min(MKT.fails + 1, 8);
    let until = now + Math.min(MKT_BACKOFF_MAX, 4000 * Math.pow(2, MKT.fails - 1));
    if (ra > 0) until = Math.max(until, now + Math.min(ra * 1000, MKT_RA_MAX));
    MKT.block = Math.max(MKT.block, until);
  }

  const okRow = (k) => k.every(okNum) && k[1] > 0 && k[4] > 0 && k[2] >= k[3];
  const bookSide = (rows, desc) => (Array.isArray(rows) ? rows : [])
    .map((x) => [Number(x && x[0]), Number(x && x[1])]).filter((x) => x[0] > 0 && x[1] > 0 && isFinite(x[0] + x[1]))
    .sort((a, b) => (desc ? b[0] - a[0] : a[0] - b[0])).slice(0, 20);
  const enc = encodeURIComponent;
  /** BingX тарых терезеси (300 шамдык тор): start'ты камтыган терезе; өтө эски болсо — BX_AGE чегин камтыганы.
      Дайыма ≥ now − BX_AGE − терезе, б.а. сервердин чегинен (7 күн / 120 күн) жаш — 400 болбойт. */
  function bxFrom(iv, start, now) {
    const W = BX_WIN * IV_MS[iv];
    return Math.floor(Math.max(start, now - BX_AGE[iv]) / W) * W;
  }
  /* Шамдар ичинде: [t, o, h, l, c, v] эскиден жаңыга (боттогудай). start берилсе — тарых барагы: {from, end} — каралган аралык.
     at — маалыматтын убактысы (биржанын убактысы): Binance — суроо башталган учур, BingX — прокси BingX'тен алган учур (j.t). */
  const PROV = {
    binance: {
      name: "Binance Futures", short: "Binance", max: 1000, every: 2,
      candles: (a, iv, limit, start) => {
        const t0 = Date.now(), at = t0 + CLK.skew;
        let url = BN + "klines?symbol=" + a.bn + "&interval=" + iv + "&limit=" + limit;
        if (start != null) url += "&startTime=" + start + "&endTime=" + (start + limit * IV_MS[iv] - 1);
        return getJSON(url).then((j) => {
          if (!Array.isArray(j)) throw new Error("bad");
          const rows = j.map((k) => [Number(k[0]), Number(k[1]), Number(k[2]), Number(k[3]), Number(k[4]), Number(k[5])]).filter(okRow);
          if (start == null) {
            if (!rows.length) throw new Error("empty");
            const L = rows[rows.length - 1][0];
            clkLow(L, Date.now());
            if (iv === "1m" && !clkAuth()) clkHigh(L + M1, t0);                  // /time жок болсо гана: соода токтосо акыркы шам эски — саатты артка тартпасын
          }
          return { rows: rows, stale: false, from: start, end: start != null ? start + limit * IV_MS[iv] : null, at: at };
        });
      },
      book: (a) => getJSON(BN + "depth?symbol=" + a.bn + "&limit=20").then((j) => ({ bids: bookSide(j.bids, true), asks: bookSide(j.asks, false), stale: false }))
    },
    bingx: {
      name: "BingX", short: "BingX", max: 300, every: 5,
      candles: (a, iv, limit, start, slot) => {
        const t0 = Date.now();
        let url = "/api/market?type=candles&symbol=" + enc(a.bx) + "&interval=" + iv, from = null, end = null;
        const W = BX_WIN * IV_MS[iv];
        if (start != null) {
          // тарых: 300 шамдык тордогу терезе (сервердин ачкычтары чектелүү). Өтө эски болсо — эң эски уруксат берилгени.
          from = bxFrom(iv, start, exNow());
          end = from + W;
          url += "&start=" + from;
        } else url += "&limit=" + limit;
        return mkt(url, slot || "chart").then((j) => {
          const rows = (j && Array.isArray(j.candles) ? j.candles : [])
            .map((k) => [Number(k.t), Number(k.o), Number(k.h), Number(k.l), Number(k.c), Number(k.v)]).filter(okRow).sort((x, y) => x[0] - y[0]);
          if (start == null && !rows.length) throw new Error("empty");
          const t1 = Date.now(), jt = j && okNum(Number(j.t)) ? Number(j.t) : null;
          if (start != null && j && okNum(j.start) && j.start !== from) { from = j.start; end = from + W; }   // сервер терезени кыскартты — чыныгы аралык
          if (j && !j.stale && jt != null) {
            clkLow(jt, t1);
            if (start == null) clkHigh(jt + PROXY_AGE_MS, t0);                    // жаңы жооп ≤3 с кэште + ≤2 с HTTP кэш: биржада азыр < j.t + 6 с
          }
          if (start == null && !j.stale) clkLow(rows[rows.length - 1][0], t1);
          return { rows: rows, stale: !!j.stale, from: from, end: end, at: jt };
        });
      },
      book: (a) => mkt("/api/market?type=book&symbol=" + enc(a.bx) + "&limit=20", "book").then((j) => {
        const b = (j && j.book) || j || {};
        if (j && !j.stale) clkLow(Number(j.t), Date.now());
        return { bids: bookSide(b.bids, true), asks: bookSide(b.asks, false), stale: !!(j && j.stale) };
      })
    }
  };
  const provs = (a) => { const l = []; if (a && a.bn) l.push("binance"); if (a && a.bx && !TS.bxOff[a.bx]) l.push("bingx"); return l; };
  const curProv = (a) => { const l = provs(a); return l[Math.min(TS.prov[a.id] || 0, Math.max(0, l.length - 1))] || "bingx"; };
  const srcSym = (a, src) => (src === "binance" ? a.bn : a.bx);
  /** Запрос через рабочий источник. Binance упал — сразу BingX; раз в минуту снова пробуем основной.
      BingX сейчас нельзя (интервал / Retry-After) — {skip:true}: ничего не меняем, спросим на следующем тике. */
  async function via(a, kind, iv, limit, opt) {
    const o = opt || {};
    const list = provs(a);
    if (!list.length) throw new Error("none");
    let cur = Math.min(TS.prov[a.id] || 0, list.length - 1);
    if (cur > 0 && Date.now() - (TS.provAt[a.id] || 0) > PRIMARY_RETRY_MS) cur = 0;
    const order = [cur].concat(list.map((x, i) => i).filter((i) => i !== cur));
    let err = null;
    for (let n = 0; n < order.length; n++) {
      const i = order[n], src = list[i];
      if (src === "bingx" && !mktCan(kind === "book" ? "book" : o.slot || "chart")) return { skip: true, src: src };
      try {
        const r = kind === "book" ? await PROV[src].book(a)
          : await PROV[src].candles(a, iv, Math.min(limit || 20, PROV[src].max), o.start == null ? null : o.start, o.slot);
        if (i > 0 && (n > 0 || TS.prov[a.id] !== i)) TS.provAt[a.id] = Date.now();   // запас — следующий опрос основного через минуту
        TS.prov[a.id] = i;
        r.src = src;
        return r;
      } catch (e) {
        err = e;
        if (src === "bingx" && e && e.status === 400 && o.start == null) TS.bxOff[a.bx] = true;      // /api/market не знает символ — больше не спрашиваем
      }
    }
    throw err;
  }

  /** Точное время биржи (Binance /time) раз в 10 минут; без него хватает границ по времени свечей. */
  function syncClock() {
    if (Date.now() - CLK.at < 10 * M1) return;
    CLK.at = Date.now();
    const t0 = Date.now();
    getJSON(BN + "time", 5000).then((j) => {
      const t1 = Date.now();
      if (j && okNum(j.serverTime) && t1 - t0 < 3000) { CLK.skew = j.serverTime - (t0 + t1) / 2; CLK.auth = t1; }
    }).catch(() => { /* Binance жеткиликсиз — шамдардын убактысы жетишет */ });
  }

  async function loadFull() {
    const g = ++TS.gen, a = assetOf(TS.sym), t0 = Date.now();
    TS.loadingGen = g;
    try {
      const r = await via(a, "candles", TS.iv, 200, { slot: "load" });
      if (g !== TS.gen || r.skip) return;                                        // BingX'ке кезек келе элек — TS.needFull/бош тарых: кийинки тикте кайра
      const c = TS.candles;
      if (r.stale && c.length && r.rows[r.rows.length - 1][0] < c[c.length - 1][0]) {
        TS.src = r.src; TS.stale = true; TS.err = false;                         // эски снимок жаңыраак тарыхтын ордуна келбейт (needFull калат — кайра аракет)
      } else {
        TS.candles = r.rows.slice(-400);
        TS.src = r.src; TS.needFull = false;
        TS.stale = !!r.stale; TS.err = false; TS.reqAt = t0; TS.dataAt = r.at;
        onPrice(true);
      }
      invalidate();
    } catch (e) {
      if (g === TS.gen) TS.err = true;
    } finally {
      if (TS.loadingGen === g) TS.loadingGen = 0;
    }
    renderStatus(); updateCalc();
  }

  /* Тарых керек болсо (бош, шам өткөрүлдү, булак алмашты) — графиктин кезектеги суроосунун ордуна жүктөлөт; BingX'те кезеги
     келбей калса (≥1 с аралык, Retry-After) TS.needFull сакталат жана кийинки тикте кайра аракет кылынат — график катып калбайт. */
  async function pollCandles() {
    if (!TS.candles.length || TS.needFull) return TS.loadingGen ? undefined : loadFull();   // история уже грузится — не дублируем
    const g = TS.gen, a = assetOf(TS.sym), t0 = Date.now();
    try {
      const r = await via(a, "candles", TS.iv, 2, { slot: "chart" });
      if (g !== TS.gen || r.skip) return;
      if (r.src !== TS.src) { TS.needFull = true; return; }                    // источник сменился — история из нового (следующий тик)
      const c = TS.candles;
      if (r.stale && r.rows[r.rows.length - 1][0] < c[c.length - 1][0]) { TS.stale = true; TS.err = false; renderStatus(); return; }
      TS.stale = !!r.stale; TS.err = false; TS.reqAt = t0;
      const ch = merge(r.rows);
      if (ch >= 0) { TS.dataAt = r.at; onPrice(false, ch > 0); }               // свежесть и стопы — всегда, перерисовка — только при изменении
    } catch (e) {
      if (g === TS.gen) TS.err = true;
    }
    renderStatus();
  }

  /** Склейка последних свечей с историей. −1 = была дыра (TS.needFull: история перезагрузится на следующем тике), 0 = ничего не изменилось, 1 = изменилось. */
  const sameRow = (a, b) => !!a && !!b && a.length === b.length && a.every((x, i) => x === b[i]);
  function merge(rows) {
    const c = TS.candles, last = c[c.length - 1];
    if (rows.length && last && rows[0][0] > last[0]) { TS.needFull = true; return -1; }   // пропустили свечу — перезагрузить историю
    let ch = 0;
    rows.forEach((k) => {
      const l = c[c.length - 1];
      if (!l || k[0] > l[0]) { c.push(k); if (c.length > 400) c.shift(); ch = 1; }
      else if (k[0] === l[0]) { if (!sameRow(l, k)) { c[c.length - 1] = k; ch = 1; } }
      else { const i = c.findIndex((x) => x[0] === k[0]); if (i >= 0 && !sameRow(c[i], k)) { c[i] = k; ch = 1; } }
    });
    if (ch) invalidate();
    return ch;
  }

  async function pollBook() {
    if (TS.bookOpen === false) return;                                         // стакан свёрнут (телефон) — не тратим трафик
    const sym = TS.sym;
    try {
      const b = await via(assetOf(sym), "book");
      if (b.skip) return;
      if (sym === TS.sym) { TS.book = b; TS.bookAt = Date.now(); renderBook(); }
    } catch (e) { /* стакан подождёт: устаревание покажет renderBook */ }
  }

  // ------------------------------------------------------------------ стоп: 1m шамдары, биржанын убактысы
  /** Бир шам стопко тийдиби? → {px, t} же null. ms — шамдын узундугу. live — азыр түзүлүп жаткан шамды жандуу көрдүк (убакыт = азыр). */
  function hitOf(p, k, ms, live) {
    const at = (t) => Math.max(p.t, k[0], live ? Math.min(live, k[0] + ms - 1) : t);
    if (k[0] + ms <= p.k) return null;                                         // кирүүгө чейин
    if (k[0] <= p.k) {                                                         // кирген шам
      if (ms !== M1) return null;                                              // ири шамда кирүүгө чейинки бөлүгүн ажыратууга болбойт
      if (p.el == null) { p.eh = Math.max(k[2], p.entry); p.el = Math.min(k[3], p.entry); return null; }   // кеч көрдүк: ушул абал — чек
      if (p.side > 0 ? k[3] < p.el && k[3] <= p.stop : k[2] > p.eh && k[2] >= p.stop) return { px: p.stop, t: at(p.t) };
      return null;
    }
    if (p.side > 0) { if (k[1] <= p.stop) return { px: k[1], t: k[0] }; if (k[3] <= p.stop) return { px: p.stop, t: at(k[0]) }; }
    else { if (k[1] >= p.stop) return { px: k[1], t: k[0] }; if (k[2] >= p.stop) return { px: p.stop, t: at(k[0]) }; }
    return null;
  }
  /** Шамдарды p.ck'ден баштап текшерет. o: {latest} — акыркы шамдар (p.ck'ге жетиши керек), {from, end} — тарых барагы, {until} — чек,
      {stale} — эскирген снимок, {at} — маалыматтын убактысы (биржанын убактысы).
      → {fill} | {ck} | null (тешик — тарых керек). Жабылбаган шам кийинки жолу кайра текшерилет. */
  function scanRows(p, rows, iv, o) {
    const ms = IV_MS[iv], now = exNow(), n = rows.length;
    const at = okNum(o.at) ? Math.min(o.at, now) : now;                         // маалымат ушул учурдагы абалды көрсөтөт
    let ck = p.ck;
    if (o.from != null && o.from > ck) ck = o.from;                            // өтө эски бөлүгү жеткиликсиз — өткөрүлөт (1h, BX_AGE'ден эски)
    if (o.latest && (!n || rows[0][0] > ck)) return null;
    for (let i = 0; i < n; i++) {
      const k = rows[i];
      if (k[0] < ck) {
        // 1h барагы, ck сааттын ортосунда (кирген саат эмес): ck'ге чейинки бөлүгү 1m менен текшерилген жана тийген жок —
        // шам стопко жетсе, тийүү ck'ден кийин болгон. Ачылышы ck'ге чейин — стоп баасы менен.
        if (o.mid && k[0] > p.k && k[0] + ms > ck && (o.until == null || k[0] + ms <= o.until) && (p.side > 0 ? k[3] <= p.stop : k[2] >= p.stop))
          return { fill: { px: p.stop, t: Math.max(p.t, ck) } };
        continue;
      }
      if (o.until != null && k[0] + ms > o.until) break;
      const f = hitOf(p, k, ms, o.latest && i === n - 1 ? at : 0);             // тарыхтан — шамдын убактысы, жандуу — маалыматтын убактысы
      if (f) return { fill: f };
      if (i < n - 1 || (!o.stale && k[0] + ms <= at - M1)) ck = k[0] + ms;
      else { ck = k[0]; break; }                                               // түзүлүп жаткан шам (эскирген снимокто — анын уландысы белгисиз)
    }
    if (o.stale) return { ck: ck };                                            // эскирген снимок: «башка шам жок» деп айта албайбыз
    let cov = null;
    if (o.end != null) {                                                       // барак толук өткөн убакытты камтыйт — анын баары текшерилди
      const lim = o.until != null ? Math.min(o.end, o.until) : o.end;
      if (lim <= now - M1) cov = lim;
    }
    if (cov == null && iv === "1m" && okNum(o.at) && o.until == null && (o.end == null || o.end > at - QUIET_MS)) {
      // жаңы жооп азыркыга чейинки шамдарды камтыйт: акыркы шамдан кийин шам жок → ал мүнөттөрдө соода болгон жок (биржада тыныгуу)
      cov = Math.floor((at - QUIET_MS) / M1) * M1;
    }
    if (cov != null && cov > ck) ck = cov;
    return { ck: ck };
  }
  /** Позицияны (id боюнча, акыркы эсептен) шамдар менен текшерүү, p.ck сакталат. → "ok" | "gap" | "closed" | "gone" */
  function runRows(id, rows, iv, o) {
    syncAcc();
    const p = acc.pos.find((x) => x.id === id);
    if (!p) return "gone";
    const ck0 = p.ck, el0 = p.el, eh0 = p.eh;
    const r = scanRows(p, rows, iv, o);
    if (r && r.fill) { stopOut(p, r.fill); return "closed"; }
    if (r && r.ck > p.ck) p.ck = r.ck;
    if (p.ck !== ck0 || p.el !== el0 || p.eh !== eh0) saveAcc();
    return r ? "ok" : "gap";
  }
  function stopOut(p, f) {
    const h = closePos(p.id, f.px, "stop", f.t);
    if (h) { toast(T("tm.closed_stop", { sym: baseOf(h.sym), pnl: signed(h.pnl) + " USDT" })); renderAcc(true); updateCalc(); }
  }
  const behindOf = (p) => Math.floor(exNow() / M1) * M1 - p.ck;

  /** Стоп бир позиция үчүн: текшерилген жерден азыркыга чейин. Тарых барак-барак (Binance — дароо, BingX — ыргак менен). */
  async function syncStops(id) {
    if (TS.syncing[id] || Date.now() < (TS.stopWait[id] || 0)) return;
    TS.syncing[id] = true;
    let forceHist = false, force1h = false;
    try {
      for (let n = 0; n < 8; n++) {
        const p = acc.pos.find((x) => x.id === id);
        if (!p) return;
        const a = assetOf(p.sym), now = exNow(), behind = behindOf(p), ck0 = p.ck, prov = curProv(a);
        const cover = COVER_1M[prov] || COVER_1M.bingx;
        let iv = "1m", o;
        if (behind <= M1 && !forceHist) {
          if (p.sym === TS.sym && TS.iv === "1m" && TS.candles.length && !TS.err) return;   // 1m графиктин өзү текшерет
          o = { slot: "stops:" + p.sym, latest: true, limit: 2 };
        } else {
          o = { slot: "hist", start: p.ck };
          if (prov === "bingx" && p.ck < now - BX_AGE["1m"]) force1h = true;     // BingX'те мынчалык эски 1m жок — кирген сааттын калганы да 1h менен (кирген шам 1h'де текшерилбейт)
          if (behind > cover + H1 && (force1h || (p.ck % H1 === 0 && p.ck > p.k))) {
            iv = "1h"; o.until = Math.floor((now - cover) / H1) * H1; o.limit = Math.max(1, Math.min(1000, Math.round((o.until - p.ck) / H1)));
          } else if (behind > cover + H1) {
            o.limit = Math.max(1, Math.round((Math.floor(p.ck / H1) * H1 + H1 - p.ck) / M1));   // кирген сааттын калганы — 1m менен
          } else o.limit = Math.min(1000, Math.ceil(behind / M1) + 2);
        }
        const r = await via(a, "candles", iv, o.limit, { slot: o.slot, start: o.start });
        if (r.skip) return;
        TS.stopFail[id] = 0;
        if (iv === "1m" && o.start != null && r.from != null && r.from > p.ck) {   // 1m барагы p.ck'ге жетпейт (запас булак BingX, эски тарых) — өткөрүп жибербейбиз
          if (behind > cover + H1 && !force1h) { force1h = true; forceHist = true; continue; }
          throw new Error("1m history unavailable");
        }
        const k = r.rows[r.rows.length - 1];
        if (k && iv === "1m" && (o.latest || r.end == null || r.end > exNow() - M1)) {   // жооп азыркыга чейин: акыркы шам — бар болгон эң жаңысы
          if (p.sym !== TS.sym || !TS.candles.length) { TS.prices[p.sym] = k[4]; if (!r.stale) TS.pt[p.sym] = Date.now(); }
          if (!r.stale) TS.m1[p.sym] = { row: k.slice(), at: Date.now(), dt: r.at };
        }
        const res = runRows(id, r.rows, iv, { latest: !!o.latest, from: r.from, end: r.end, until: o.until, stale: !!r.stale, at: r.at, mid: iv === "1h" });
        if (res === "gap") { forceHist = true; continue; }                        // акыркы шамдар текшерилген жерге жетпейт — тарыхтан
        if (res !== "ok" || o.latest) return;
        const q = acc.pos.find((x) => x.id === id);
        if (!q || q.ck <= ck0) return;                                             // алдыга жылган жок — кийинки тикте
        forceHist = false;
      }
    } catch (e) {
      TS.stopFail[id] = (TS.stopFail[id] || 0) + 1;
      TS.stopWait[id] = Date.now() + Math.min(30000, 1000 * Math.pow(2, TS.stopFail[id]));
    } finally {
      TS.syncing[id] = false;
    }
  }
  async function pollStops() {
    await Promise.all(acc.pos.map((p) => syncStops(p.id)));
  }
  /** 1m графиктин акыркы шамдары — ушул активдин стобу үчүн (кошумча суроо керек эмес). */
  function stopsFromChart() {
    const p = posOf(TS.sym), c = TS.candles;
    if (!p || TS.iv !== "1m" || c.length < 2 || behindOf(p) > M1) return;
    runRows(p.id, c.slice(-3), "1m", { latest: true, stale: TS.stale, at: TS.dataAt });
  }
  /** Баа гана (шамсыз): кирген мүнөттүн ичинде гана керек — ал жерде мурунку бөлүгү белгисиз, ошондуктан стоп баасы менен.
      Эскирген/запастагы маалымат, позиция ачылганга чейин башталган суроо же 1m тарыхы текшериле элек болсо — иштебейт. */
  function checkLive(sym, price) {
    const p = posOf(sym);
    if (!p || TS.stale || TS.err || !(price > 0) || TS.reqAt < p.id) return;
    if (Math.floor(exNow() / M1) * M1 !== p.k || p.ck !== p.k) return;
    if (p.side > 0 ? price > p.stop : price < p.stop) return;
    stopOut(p, { px: p.stop, t: Math.max(p.t, exNow()) });
  }

  function onPrice(reset, changed) {
    const k = TS.candles[TS.candles.length - 1];
    if (!k) return;
    TS.prevTarget = TS.target;
    TS.target = k[4];
    if (reset || TS.disp == null || reduce) { TS.disp = TS.target; TS.anim = null; }
    else if (TS.target !== TS.prevTarget) TS.anim = { from: TS.disp, to: TS.target, t0: performance.now() };
    if (TS.prevTarget != null && TS.target !== TS.prevTarget) TS.dir = TS.target > TS.prevTarget ? 1 : -1;
    TS.prices[TS.sym] = TS.target;
    if (!TS.stale) {
      TS.pt[TS.sym] = Date.now();
      if (TS.iv === "1m") TS.m1[TS.sym] = { row: k.slice(), at: Date.now(), dt: TS.dataAt };
    }
    if (reset || changed) invalidate();
    stopsFromChart();
    checkLive(TS.sym, TS.target);
    if (!TS.touched) {
      const st = num(TS.stop);
      if (!st || (TS.side > 0 ? st >= TS.target : st <= TS.target)) prefill();   // баа (гэп) өзү койгон стоптон ары өттү — стоп кайра коюлат
      else { TS.qty = fitQty(TS.target, num(TS.stop)); syncInputs(); }   // пока человек не правил — объём следует за ценой
    }
    updateCalc();
    renderAcc(false);
    renderOhlc(TS.hover ? hoverIdx() : TS.candles.length - 1);              // OHLC жандуу: курсор акыркы шамда болсо да жаңырат
  }

  let lastAct = Date.now();
  async function tick() {
    TS.timer = 0;
    if (!TS.on || TS.idle) return;
    if (Date.now() - lastAct > IDLE_MS) { goIdle(); return; }
    syncClock();
    // кезек: график → стоптор → стакан (/api/market'ке ушул тартипте уруксат берилет); стоп тарыхы тикти кармабайт
    const pc = pollCandles();
    pollStops();
    const pb = pollBook();
    await Promise.all([pc, pb]);
    updateCalc(); renderStatus();                                              // баа убакыт өтүп эскирсе да статус «жандуу» деп калбасын
    if (TS.book && bookOld() !== TS.bookOldShown) renderBook();
    if (TS.on && !TS.idle && !document.hidden && !TS.timer) TS.timer = setTimeout(tick, POLL_MS);
  }

  // ------------------------------------------------------------------ тренажёр: расчёт (как у бота)
  function prefill() {
    const px = TS.target;
    if (!px) return;
    TS.stop = (px * (1 - TS.side * DEF_STOP)).toFixed(pDec(px));
    TS.qty = fitQty(px, num(TS.stop));
    syncInputs();
  }

  function fitQty(px, st) {
    if (!(px > 0) || !(st > 0)) return "";
    const perUnit = Math.abs(px - st) + FEE * (px + st);                         // кирүү + чыгуу (стоп баасынан) комиссиясы
    let q = FIT_RISK * acc.balance / perUnit;
    q = Math.min(q, Math.max(0, freeBal()) / (px * (1 / TS.lev + FEE)) * 0.999);   // маржа + ачуу комиссиясы бош каражатка батат
    const d = qDec(px), m = Math.pow(10, d);
    q = Math.floor(q * m) / m;
    return q > 0 ? q.toFixed(d) : "";
  }

  const isFresh = (sym) => !!TS.pt[sym] && Date.now() - TS.pt[sym] < FRESH_MS;
  /** Графиктин баасы эскирди: stale снимок же акыркы жаңы баадан бери FRESH_MS өттү (жооп келбей жатат/кезек келбейт). */
  const chartOld = () => TS.stale || (TS.candles.length > 0 && !isFresh(TS.sym));
  /** Соода жүрбөй жатат (биржада тыныгуу/рынок жабык): жаңы жоопто акыркы шамдан бери CLOSED_MS'тен көп шам жок. */
  function closedOf(sym) {
    const m = TS.m1[sym];
    if (m && okNum(m.dt) && Date.now() - m.at < FRESH_MS && m.dt - (m.row[0] + M1) > CLOSED_MS) return true;
    if (sym !== TS.sym || TS.stale || !okNum(TS.dataAt) || !isFresh(sym)) return false;
    const k = TS.candles[TS.candles.length - 1];
    return !!k && TS.dataAt - (k[0] + IV_MS[TS.iv]) > CLOSED_MS;
  }

  /** pxIn — ачуу учурунда жаңыдан алынган баа (жок болсо графиктин баасы). */
  function calc(pxIn) {
    const px = pxIn > 0 ? pxIn : TS.target, q = num(TS.qty), st = num(TS.stop), r = { px: px, q: q, st: st };
    if (!px) return r;
    const free = freeBal();
    if (q > 0) {
      r.notional = q * px;
      r.margin = r.notional / TS.lev;
      r.fees = r.notional * FEE * 2;
    }
    r.liq = TS.side > 0 ? px * (1 - 1 / TS.lev + 0.005) : px * (1 + 1 / TS.lev - 0.005);
    if (q > 0 && st > 0) { r.risk = Math.abs(px - st) * q + q * FEE * (px + st); r.riskPct = r.risk / acc.balance; }   // чыгуу комиссиясы — стоп баасынан
    if (TS.idle) r.err = "tm.err_paused";
    else if (TS.err || TS.stale || !isFresh(TS.sym)) r.err = "tm.err_stale";
    else if (closedOf(TS.sym)) r.err = "tm.err_closed";
    else if (!(q > 0)) r.err = "tm.err_qty";
    else if (!(st > 0)) r.err = "tm.err_stop_need";
    else if (TS.side > 0 && st >= px) r.err = "tm.err_stop_long";
    else if (TS.side < 0 && st <= px) r.err = "tm.err_stop_short";
    else if (TS.side > 0 ? st <= r.liq : st >= r.liq) r.err = "tm.err_liq";
    else if (r.riskPct > MAX_RISK + 1e-9) r.err = "tm.err_risk";
    else if (acc.pos.some((p) => p.sym === TS.sym)) r.err = "tm.err_same";
    else if (acc.pos.length >= MAX_POS) r.err = "tm.err_max";
    else if (!isFinite(free) || r.margin + r.notional * FEE > free + 1e-9) r.err = "tm.err_margin";   // ачуу комиссиясы да бош каражаттан
    return r;
  }

  /** Ачуу үчүн кирген мүнөттүн жаңы 1m шамы (BingX'те кезек ≤ ~3 с күтүлөт). → {row, at, dt} | null (алынбады же эскирген снимок). */
  async function freshM1(sym) {
    const a = assetOf(sym);
    for (let n = 0; n < 10; n++) {
      const r = await via(a, "candles", "1m", 2, { slot: "open" });
      if (!r.skip) {
        const k = r.rows[r.rows.length - 1];
        if (r.stale || !k || !okNum(r.at)) return null;
        return (TS.m1[sym] = { row: k.slice(), at: Date.now(), dt: r.at });
      }
      if (Date.now() < MKT.block) return null;                                 // BingX тыныгууда (Retry-After) — жаңы снимок жок
      await new Promise((res) => setTimeout(res, 300));
    }
    return null;
  }

  /* Кирген мүнөттүн снимогу (eh/el) ачуу учурундагы абал болушу керек: эски снимоктон кийин баа стоптон ары барып кайтса, ал
     «ачылгандан кийинки» жаңы экстремум болуп эсептелип, позиция дароо стоп менен жабылмак. Ошондуктан басылгандан кийин
     1m шамы дайыма кайра алынат жана баа ошондон (Binance — түз, кечигүүсүз). BingX'те прокси кэши ≤3 с — калган терезе ушунча. */
  async function openPos() {
    if (TS.opening) return;
    syncAcc();                                         // другая вкладка могла изменить счёт
    let r = calc();
    if (r.err || !r.px) { toast(T(r.err || "tm.offline")); return; }
    const sym = TS.sym;
    let m = TS.m1[sym];
    {                                                                            // дайыма: басылгандан кийин алынган снимок
      TS.opening = true; updateCalc();
      try { m = await freshM1(sym); } catch (e) { m = null; }
      TS.opening = false;
      if (sym !== TS.sym) { updateCalc(); return; }                            // актив алмашты — ачылбайт
      if (!m) { updateCalc(); toast(T("tm.err_stale")); return; }
      syncAcc();
      r = calc(m.row[4]);
      if (r.err || !r.px) { updateCalc(); toast(T(r.err || "tm.offline")); return; }
    }
    // кирүү убактысы — биржанын убактысы; 1m шамы биздин сааттан алдыда болсо — ошол шамдын ичинде
    let t = exNow();
    if (m.row[0] > t) t = m.row[0];
    const k = Math.floor(t / M1) * M1, snap = m.row[0] === k;
    const fee = r.notional * FEE;
    acc.pos.push({ id: Date.now(), sym: TS.sym, side: TS.side, entry: r.px, qty: r.q, stop: r.st, lev: TS.lev,
      margin: r.margin, fee: fee, t: t, k: k, ck: k,
      eh: snap ? Math.max(m.row[2], r.px) : null, el: snap ? Math.min(m.row[3], r.px) : null });
    acc.balance -= fee;
    saveAcc();
    toast(T("tm.opened") + " " + T("tm.fee_paid", { v: fU(fee) + " USDT" }));
    updateCalc(); renderAcc(true); invalidate();
  }

  /** Закрытие. t — время биржи (для стопа из истории — время свечи). Итог позиции не хуже −маржа (ликвидация), баланс не ниже 0. */
  function closePos(id, price, reason, t) {
    syncAcc();
    const i = acc.pos.findIndex((p) => p.id === id);
    if (i < 0 || !(price > 0)) return null;
    const p = acc.pos[i];
    const gross = (price - p.entry) * p.qty * p.side, exitFee = price * p.qty * FEE;
    const net = Math.max(gross - p.fee - exitFee, -p.margin);                  // изолированная маржа: теряется маржа, не больше
    acc.balance = Math.max(0, acc.balance + p.fee + net);                      // комиссия входа уже списана при открытии
    acc.pos.splice(i, 1);
    const h = { sym: p.sym, side: p.side, entry: p.entry, exit: price, qty: p.qty, pnl: net, reason: reason, t: okNum(t) ? t : exNow() };
    acc.hist.push(h);
    acc.hist.sort((x, y) => y.t - x.t);
    acc.hist = acc.hist.slice(0, 30);
    acc.n = (acc.n || 0) + 1;
    if (h.pnl > 0) acc.wins = (acc.wins || 0) + 1;
    saveAcc();
    invalidate();
    return h;
  }

  // ------------------------------------------------------------------ разметка
  const isPhone = () => !!(window.matchMedia && matchMedia("(max-width: 560px)").matches);
  /* Фокус: кайра тартылган баскычтын «ордун» эстеп, жаңысына кайтаруу (клавиатура жана экран окугуч үчүн) */
  const FOCUS_KEYS = ["tside", "tlev", "tlock", "tiv", "tact", "tclose"];
  function focusKey(scope) {
    const a = document.activeElement;
    if (!a || a === document.body || !scope.contains(a)) return null;
    if (a.id) return { sel: "#" + a.id };
    for (let i = 0; i < FOCUS_KEYS.length; i++) {
      const n = FOCUS_KEYS[i];
      if (a.dataset && a.dataset[n] != null) {
        const all = Array.prototype.slice.call(scope.querySelectorAll("[data-" + n + "]"));
        return { sel: "[data-" + n + '="' + String(a.dataset[n]).replace(/["\\]/g, "") + '"]', attr: n, idx: all.indexOf(a) };
      }
    }
    return null;
  }
  function restoreFocus(scope, fk) {
    if (!fk) return;
    let el = scope.querySelector(fk.sel);
    if (!el && fk.attr === "tclose") {                                          // жабылган позициянын баскычы жок — кийинкиси же аталыш
      const all = scope.querySelectorAll("[data-tclose]");
      el = all[Math.min(fk.idx, all.length - 1)] || scope.querySelector("#tAccH");
    }
    if (el && el !== document.activeElement) { try { el.focus({ preventScroll: true }); } catch (e) { el.focus(); } }
  }

  function build() {
    const fk = focusKey(root);
    const opts = ASSETS.map((a) => '<option value="' + esc(a.id) + '"' + (a.id === TS.sym ? " selected" : "") + ">" +
      esc(nameOf(a.id)) + " · " + esc(a.bn ? a.id : "BingX") + "</option>").join("");
    const tfs = IVS.map((iv) => '<button type="button" data-tiv="' + iv + '" aria-pressed="' + (iv === TS.iv) + '">' + esc(T("tm.tf_" + iv)) + "</button>").join("");
    if (TS.bookOpen == null) TS.bookOpen = !isPhone();
    root.innerHTML =
      '<div class="tm-grid">' +
        '<div class="tm-col tm-col-a">' +
          '<section class="panel tm-chart">' +
            '<div class="tm-bar">' +
              '<label class="tm-vh" for="tSym">' + esc(T("tm.asset")) + "</label>" +
              '<select id="tSym" class="tm-sym">' + opts + "</select>" +
              '<span class="tm-perp">PERP</span>' +
              '<span class="tm-px"><span class="tm-live" id="tLive" aria-hidden="true"></span><span id="tPxBig">—</span></span>' +
              '<div class="tm-tf" role="group" aria-label="' + esc(T("tm.tf")) + '">' + tfs + "</div>" +
            "</div>" +
            '<div class="tm-canvas"><canvas id="tCanvas" role="img" aria-label="' + esc(T("tm.chart_aria", { sym: baseOf(TS.sym) })) + '"></canvas>' +
              '<span class="tm-pulse" id="tPulse" aria-hidden="true" hidden></span>' +
              '<div class="tm-ohlc" id="tOhlc"></div><div class="tm-msg" id="tMsg"></div>' +
              '<div class="tm-pause" id="tPause" hidden><div><p><b>' + esc(T("tm.paused")) + "</b></p><p class=\"tm-dim\">" + esc(T("tm.paused_note")) + "</p>" +
                '<button type="button" class="btn btn-mint btn-sm" data-tact="resume">' + esc(T("tm.resume")) + "</button></div></div>" +
            "</div>" +
            '<div class="tm-foot"><span id="tStatus"></span><span class="tm-src" id="tSrc"></span>' +
              '<span class="tm-lg"><i class="tm-lg-entry"></i>' + esc(T("tm.my_entry")) + "</span>" +
              '<span class="tm-lg"><i class="tm-lg-stop"></i>' + esc(T("tm.my_stop")) + "</span></div>" +
          "</section>" +
          '<section class="panel tm-card tm-acc" id="tAcc" aria-live="off"></section>' +
        "</div>" +
        '<div class="tm-col tm-col-b">' +
          '<section class="panel tm-card tm-ord" id="tOrd"></section>' +
          '<details class="panel tm-card tm-book" id="tBookBox"' + (TS.bookOpen ? " open" : "") + '><summary><h2>' + esc(T("tm.book")) + '</h2></summary><div class="tm-ob" id="tBook"></div></details>' +
        "</div>" +
      "</div>";
    TS.built = true;
    TS.colors = null; TS.accSig = "";
    observe();
    renderOrder(); renderBook(); renderAcc(true); renderStatus();
    invalidate();
    restoreFocus(root, fk);
  }

  function renderOrder() {
    const el = $("#tOrd");
    if (!el) return;
    const base = baseOf(TS.sym);
    const levs = LEVS.map((l) => '<button type="button" data-tlev="' + l + '" aria-pressed="' + (l === TS.lev) + '">' + l + "×</button>").join("") +
      LOCKED.map((l) => '<button type="button" class="tm-lock" data-tlock="' + l + '" aria-disabled="true" title="' + esc(T("tm.lev_locked", { lev: l + "×" })) + '"><span aria-hidden="true">🔒</span> ' + l + "×</button>").join("");
    el.innerHTML =
      '<div class="tm-ord-head"><b>' + esc(base) + '/USDT <span class="tm-dim">PERP</span></b><span class="tm-ord-lev">' + TS.lev + "×</span></div>" +
      '<div class="tm-sides" role="group" aria-label="LONG / SHORT">' +
        '<button type="button" data-tside="1" aria-pressed="' + (TS.side > 0) + '">Long ▲</button>' +
        '<button type="button" data-tside="-1" aria-pressed="' + (TS.side < 0) + '">Short ▼</button></div>' +
      '<label class="tm-fld"><span class="tm-label">' + esc(T("tm.price")) + '</span><input id="tPx" readonly tabindex="-1" value="' + esc(fP(TS.target)) + '"></label>' +
      '<label class="tm-fld"><span class="tm-label">' + esc(T("tm.qty", { c: base })) + '</span><input id="tQty" inputmode="decimal" autocomplete="off" spellcheck="false" value="' + esc(TS.qty) + '"></label>' +
      '<label class="tm-fld"><span class="tm-label">' + esc(T("tm.stop")) + '</span><input id="tStop" inputmode="decimal" autocomplete="off" spellcheck="false" aria-required="true" value="' + esc(TS.stop) + '"></label>' +
      '<div><div class="tm-label" id="tLevL">' + esc(T("tm.lev")) + '</div><div class="tm-levs" role="group" aria-labelledby="tLevL">' + levs + "</div></div>" +
      '<p class="tm-warn">' + esc(T("tm.lev_note")) + "</p>" +
      '<dl class="tm-calc" id="tCalc"></dl>' +
      '<p class="tm-err" id="tErr" role="status" aria-live="polite"></p>' +
      '<button type="button" class="btn btn-ghost btn-sm tm-fit" data-tact="fit">' + esc(T("tm.fit")) + "</button>" +
      '<button type="button" class="btn tm-go" id="tGo" data-tact="open"></button>' +
      '<p class="tm-note">' + esc(T("tm.practice_note")) + "</p>";
    updateCalc();
  }
  /** Long/Short жана рычаг: панелди кайра тартпай, ордунда жаңыртуу — баскычтагы фокус сакталат. */
  function refreshOrder() {
    const el = $("#tOrd");
    if (!el) return;
    el.querySelectorAll("[data-tside]").forEach((b) => b.setAttribute("aria-pressed", String(Number(b.dataset.tside) === TS.side)));
    el.querySelectorAll("[data-tlev]").forEach((b) => b.setAttribute("aria-pressed", String(Number(b.dataset.tlev) === TS.lev)));
    const lv = el.querySelector(".tm-ord-lev");
    if (lv) lv.textContent = TS.lev + "×";
    syncInputs();
    updateCalc();
  }

  function syncInputs() {
    const q = $("#tQty"), s = $("#tStop");
    if (q && document.activeElement !== q) q.value = TS.qty;
    if (s && document.activeElement !== s) s.value = TS.stop;
  }

  function updateCalc() {
    const px = $("#tPx");
    if (px) px.value = fP(TS.target);
    const big = $("#tPxBig");
    if (big) { big.textContent = fP(TS.target); big.className = dirCls(TS.dir); }
    const box = $("#tCalc");
    if (!box) return;
    const r = calc();
    const row = (k, v, cls) => "<dt>" + esc(T(k)) + '</dt><dd class="' + (cls || "") + '">' + v + "</dd>";
    box.innerHTML =
      row("tm.cost", r.notional ? esc(fU(r.notional)) + " USDT" : "—") +
      row("tm.margin", r.margin ? esc(fU(r.margin)) + " USDT" : "—") +
      row("tm.fee", r.fees ? "≈ " + esc(fU(r.fees)) + " USDT · " + esc(T("tm.fee_note", { p: fmtNum(FEE * 100, 2) + "%" })) : "—") +
      row("tm.risk", r.risk ? esc(fU(r.risk)) + " USDT · " + esc(T("tm.of_acc", { p: fmtNum(r.riskPct * 100, 2) + "%" })) : "—", r.riskPct > MAX_RISK + 1e-9 ? "tm-down" : "") +
      row("tm.liq", r.px ? esc(fP(r.liq)) : "—") +
      row("tm.free", esc(fU(freeBal())) + " USDT");
    const err = $("#tErr"), go = $("#tGo");
    const m = r.px && r.err ? T(r.err) : "";
    if (err && err.textContent !== m) err.textContent = m;     // не повторять одно и то же для экранного диктора
    if (go) {
      const txt = T("tm.open", { side: TS.side > 0 ? "LONG" : "SHORT" });
      if (go.textContent !== txt) go.textContent = txt;
      go.className = "btn tm-go " + (TS.side > 0 ? "tm-go--long" : "tm-go--short");
      go.disabled = !r.px || !!r.err || TS.opening;
    }
  }

  /** Стакан эскирди: эски снимок (stale), тыныгуу же акыркы ийгиликтүү жооптон бери көп убакыт өттү. */
  const bookOld = () => { const b = TS.book; return !b || !!b.stale || TS.idle || Date.now() - TS.bookAt > BOOK_OLD_MS; };
  function renderBook() {
    const el = $("#tBook");
    if (!el || TS.bookOpen === false) return;
    const b = TS.book;
    if (!b || !b.asks || !b.asks.length || !b.bids || !b.bids.length) {
      TS.bookOldShown = false; el.classList.remove("tm-ob--old");
      el.innerHTML = '<p class="tm-empty">' + esc(T("tm.wait")) + "</p>"; return;
    }
    const old = bookOld();
    TS.bookOldShown = old;
    el.classList.toggle("tm-ob--old", old);
    const n = window.innerWidth < 768 ? 6 : 8;
    const asks = b.asks.slice(0, n), bids = b.bids.slice(0, n);
    let ca = 0, cb = 0;
    const aC = asks.map((a) => (ca += a[1])), bC = bids.map((x) => (cb += x[1]));
    const mx = Math.max(ca, cb) || 1;
    const row = (lvl, cum, cls) => '<div class="tm-ob-row tm-ob-' + cls + '" style="--w:' + (cum / mx * 100).toFixed(1) + '%"><span>' + esc(fP(lvl[0])) +
      "</span><span>" + esc(fmtNum(lvl[1], lvl[1] >= 100 ? 1 : lvl[1] >= 1 ? 3 : 4)) + "</span><span>" + esc(fK(lvl[0] * lvl[1])) + "</span></div>";
    let html = old ? '<p class="tm-ob-old">' + esc(T("tm.book_stale")) + "</p>" : "";
    html += '<div class="tm-ob-hd"><span>' + esc(T("tm.bp")) + "</span><span>" + esc(T("tm.bq")) + "</span><span>" + esc(T("tm.bs")) + "</span></div>";
    for (let i = asks.length - 1; i >= 0; i--) html += row(asks[i], aC[i], "ask");
    const mid = (asks[0][0] + bids[0][0]) / 2;
    html += '<div class="tm-ob-mid ' + (old ? "tm-flat" : dirCls(TS.dir)) + '">' + esc(fP(mid)) + ' <span class="tm-dim">' + esc(T("tm.spread")) + " " + esc(fmtNum(asks[0][0] - bids[0][0], pDec(mid))) + "</span></div>";
    bids.forEach((x, i) => { html += row(x, bC[i], "bid"); });
    el.innerHTML = html;
  }

  /* Ачык позициянын таза жыйынтыгы (эки комиссия менен), −маржадан төмөн эмес — жабылгандагыдай */
  const unrealOf = (p) => { const px = TS.prices[p.sym]; return px ? Math.max((px - p.entry) * p.qty * p.side - p.fee - px * p.qty * FEE, -p.margin) : null; };
  const totalPnl = () => acc.balance - START_BAL + acc.pos.reduce((s, p) => s + p.fee, 0);

  /** Числа счёта обновляются на месте каждые 2 с; таблица пересобирается только при открытии/закрытии/сбросе,
      чтобы не сбивать фокус и клики по кнопкам. При пересборке фокус возвращается на ту же/следующую кнопку. */
  function renderAcc(force) {
    const el = $("#tAcc");
    if (!el) return;
    const sig = lang() + "|" + storeOk + "|" + acc.pos.map((p) => p.id).join(",") + "|" + acc.n + "|" + acc.hist.length;
    if (!force && sig === TS.accSig && el.firstChild) { updateAccNums(); return; }
    TS.accSig = sig;
    const fk = focusKey(el);
    let unreal = 0;
    const rows = acc.pos.map((p) => {
      const px = TS.prices[p.sym];
      const pnl = unrealOf(p);
      if (pnl != null) unreal += pnl;
      return "<tr><td><b>" + esc(baseOf(p.sym)) + '</b></td><td class="' + (p.side > 0 ? "tm-up" : "tm-down") + '">' + (p.side > 0 ? "▲ LONG" : "▼ SHORT") + " " + esc(p.lev) + "×</td><td>" +
        esc(fP(p.entry)) + "</td><td>" + esc(fmtNum(p.qty, qDec(p.entry))) + "</td><td>" + esc(fP(p.stop)) + '</td><td data-now="' + esc(p.id) + '">' + esc(fP(px)) + '</td><td data-pnl="' + esc(p.id) + '" class="' + dirCls(pnl) + '">' +
        (pnl == null ? "—" : esc(signed(pnl))) + '</td><td><button type="button" class="btn btn-ghost btn-sm" data-tclose="' + esc(p.id) + '">' + esc(T("tm.close")) + "</button></td></tr>";
    }).join("");
    const hist = acc.hist.slice(0, 10).map((h) => "<tr><td>" + esc(new Date(h.t).toLocaleString("ru-RU", { day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" })) +
      "</td><td><b>" + esc(baseOf(h.sym)) + '</b></td><td class="' + (h.side > 0 ? "tm-up" : "tm-down") + '">' + (h.side > 0 ? "LONG" : "SHORT") + "</td><td>" + esc(fP(h.entry)) + "</td><td>" + esc(fP(h.exit)) +
      '</td><td class="' + dirCls(h.pnl) + '">' + esc(signed(h.pnl)) + "</td><td>" + esc(T(h.reason === "stop" ? "tm.reason_stop" : "tm.reason_manual")) + "</td></tr>").join("");
    const wins = acc.wins || 0, total = totalPnl();
    const th = (ks) => "<tr><th>" + ks.map((k) => (k === "tm.action" ? '<span class="tm-vh">' + esc(T(k)) + "</span>" : esc(T(k)))).join("</th><th>") + "</th></tr>";
    el.innerHTML =
      '<div class="tm-acc-head"><h2 id="tAccH" tabindex="-1">' + esc(T("tm.acc")) + '</h2><button type="button" class="btn btn-ghost btn-sm" data-tact="reset">' + esc(T("tm.reset")) + "</button></div>" +
      (storeOk ? "" : '<p class="tm-warn tm-nostore" role="note">' + esc(T("tm.no_store")) + "</p>") +
      '<div class="tm-kpis">' +
        cell("tm.balance", '<span id="tAccBal">' + esc(fU(acc.balance)) + '</span> <span class="tm-dim">USDT</span>') +
        cell("tm.unreal", '<span id="tAccUnr" class="' + dirCls(unreal) + '">' + esc(signed(unreal)) + "</span>") +
        cell("tm.hist", esc(acc.n || 0) + ' <span class="tm-dim">(' + wins + " / " + ((acc.n || 0) - wins) + ")</span>") +
        cell("tm.total", '<span class="' + dirCls(total) + '">' + esc(signed(total)) + "</span>") +
      "</div>" +
      (acc.pos.length ? '<div class="tm-tbl"><table class="tm-pos"><thead>' + th(["tm.th_asset", "tm.th_side", "tm.th_entry", "tm.th_qty", "tm.th_stop", "tm.now", "tm.th_pnl", "tm.action"]) + "</thead><tbody>" + rows + "</tbody></table></div>"
        : '<p class="tm-empty">' + esc(T("tm.no_pos")) + "</p>") +
      (hist ? '<h2 class="tm-h-hist">' + esc(T("tm.hist")) + '</h2><div class="tm-tbl"><table><thead>' + th(["tm.th_time", "tm.th_asset", "tm.th_side", "tm.th_entry", "tm.exit", "tm.th_pnl", "tm.th_note"]) + "</thead><tbody>" + hist + "</tbody></table></div>" : "");
    restoreFocus(el, fk);
    markScroll();
  }
  /** Позициялар таблицасы капталга сүрүлсө гана «Жабуу» мамычасы оң жакта кадалып турат (телефон). */
  function markScroll() {
    const t = document.querySelector(".tm-pos"), w = t && t.parentNode;
    if (w) w.classList.toggle("is-scroll", w.scrollWidth > w.clientWidth + 1);
  }
  function updateAccNums() {
    let unreal = 0;
    acc.pos.forEach((p) => {
      const pnl = unrealOf(p), id = String(p.id);
      if (pnl != null) unreal += pnl;
      const now = root.querySelector('[data-now="' + id + '"]'), pc = root.querySelector('[data-pnl="' + id + '"]');
      if (now) now.textContent = fP(TS.prices[p.sym]);
      if (pc) { pc.textContent = pnl == null ? "—" : signed(pnl); pc.className = dirCls(pnl); }
    });
    const u = $("#tAccUnr"), b = $("#tAccBal");
    if (u) { u.textContent = signed(unreal); u.className = dirCls(unreal); }
    if (b) b.textContent = fU(acc.balance);
    if (acc.pos.length) markScroll();                              // баалар келгенде таблица кеңейиши мүмкүн
  }
  function cell(k, v) { return '<div><div class="tm-label">' + esc(T(k)) + '</div><div class="tm-kv">' + v + "</div></div>"; }

  function renderStatus() {
    const live = $("#tLive"), st = $("#tStatus"), msg = $("#tMsg"), src = $("#tSrc"), pz = $("#tPause");
    const a = assetOf(TS.sym), none = !provs(a).length, P = PROV[TS.src];
    // баа эскирсе (stale же жаңы жооп FRESH_MS келбеди) же соода жүрбөсө — «жандуу» деп жазбайбыз
    const old = !TS.idle && !TS.err && chartOld(), closed = !TS.idle && !TS.err && !old && closedOf(TS.sym);
    if (live) live.className = "tm-live" + (TS.idle || TS.err || none ? " tm-live--off" : old || closed ? " tm-live--stale" : "");
    if (st) st.textContent = TS.idle ? T("tm.status_paused") : none ? T("tm.src_none") : TS.err ? T("tm.offline") : old ? T("tm.stale") : closed ? T("tm.mkt_closed") : P ? T("tm.legend", { p: P.short, n: P.every }) : T("tm.wait");
    if (src) {
      const backup = P && TS.src === "bingx" && !!a.bn;
      src.textContent = P && !TS.err && !none ? T("tm.src", { p: P.name, s: srcSym(a, TS.src) }) + (backup ? " · " + T("tm.src_backup") : "") + (TS.idle ? "" : " · " + T(old || closed ? "tm.src_stale" : "tm.src_live")) : "";   // паузада «жандуу» деп жазбайбыз
    }
    if (msg) msg.textContent = TS.candles.length ? "" : none ? T("tm.src_none") : TS.err ? T("tm.offline") : T("tm.wait");
    if (pz) pz.hidden = !TS.idle;
    const sig = TS.idle + "|" + TS.err + "|" + old + "|" + closed;            // «пульс» абалы өзгөрдү — кайра тартуу
    if (sig !== TS.stSig) { TS.stSig = sig; invalidate(); }
  }

  function renderOhlc(i) {
    const el = $("#tOhlc"), k = TS.candles[i];
    if (!el || !k) return;
    const t = new Date(k[0]);
    const ts = TS.iv === "1d" ? t.toLocaleDateString("ru-RU") : t.toLocaleString("ru-RU", { day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" });
    const ch = k[1] ? (k[4] - k[1]) / k[1] * 100 : 0;
    el.innerHTML = esc(ts) + " &nbsp;O <b>" + esc(fP(k[1])) + "</b> H <b>" + esc(fP(k[2])) + "</b> L <b>" + esc(fP(k[3])) + "</b> C <b class=\"" + dirCls(ch) + "\">" + esc(fP(k[4])) +
      '</b> <span class="' + dirCls(ch) + '">' + (ch >= 0 ? "+" : MINUS) + fmtNum(Math.abs(ch), 2) + "%</span>";
  }

  // ------------------------------------------------------------------ график (canvas)
  function colors() {
    if (TS.colors) return TS.colors;
    const cs = getComputedStyle(root), v = (n, d) => (cs.getPropertyValue(n) || "").trim() || d;
    TS.colors = { up: v("--tm-up", "#5ce8aa"), down: v("--tm-down", "#ff6b78"), dim: v("--dim", "#7d8aa0"),
      line: "rgba(255,255,255,.06)", info: v("--tm-info", "#6ea8ff"), risk: v("--risk", "#ff8a3d"), ink: v("--tm-ink", "#04170f") };
    return TS.colors;
  }
  function niceStep(r, k) {
    const raw = r / k, p = Math.pow(10, Math.floor(Math.log10(raw))), m = raw / p;
    return (m < 1.5 ? 1 : m < 3 ? 2 : m < 7 ? 5 : 10) * p;
  }

  function draw() {
    const cv = $("#tCanvas"), pulse = $("#tPulse");
    if (!cv) return;
    const box = cv.parentElement, W = box.clientWidth, H = box.clientHeight;
    if (!W || !H) return;
    TS.lastW = W; TS.lastH = H; TS.draws++;
    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    if (cv.width !== Math.round(W * dpr) || cv.height !== Math.round(H * dpr)) { cv.width = Math.round(W * dpr); cv.height = Math.round(H * dpr); }
    const g = cv.getContext("2d"), C = colors();
    g.setTransform(dpr, 0, 0, dpr, 0, 0);
    g.clearRect(0, 0, W, H);
    const all = TS.candles;
    if (!all.length) { TS.layout = null; if (pulse) pulse.hidden = true; return; }
    const AX = W < 420 ? 64 : 74, TOP = 34, BOT = 24, pw = W - AX, ph = H - TOP - BOT;
    const slot = W < 600 ? 7 : 9, slots = Math.max(12, Math.floor(pw / slot)), cnt = Math.min(all.length, slots - 4);
    const start = all.length - cnt, vis = all.slice(start), xw = pw / slots;
    const li = vis.length - 1, lc = vis[li].slice();
    if (TS.disp != null) { lc[4] = TS.disp; lc[2] = Math.max(lc[2], TS.disp); lc[3] = Math.min(lc[3], TS.disp); }
    vis[li] = lc;
    let lo = Infinity, hi = -Infinity;
    vis.forEach((c) => { if (c[3] < lo) lo = c[3]; if (c[2] > hi) hi = c[2]; });
    const pad = (hi - lo) * 0.08 || hi * 0.002;
    lo -= pad; hi += pad;
    const y = (p) => TOP + (hi - p) / (hi - lo) * ph, x = (i) => (i + 0.5) * xw;
    TS.layout = { start: start, cnt: cnt, xw: xw, pw: pw, ph: ph, TOP: TOP, lo: lo, hi: hi, W: W, H: H };

    // сетка и шкала цены
    g.font = "11px Inter, Segoe UI, sans-serif";
    g.textBaseline = "middle";
    const st = niceStep(hi - lo, Math.max(3, Math.floor(ph / 60)));
    g.strokeStyle = C.line; g.lineWidth = 1; g.fillStyle = C.dim; g.textAlign = "left";
    for (let p = Math.ceil(lo / st) * st; p <= hi; p += st) {
      const yy = Math.round(y(p)) + 0.5;
      g.beginPath(); g.moveTo(0, yy); g.lineTo(pw, yy); g.stroke();
      g.fillText(fP(p), pw + 8, yy);
    }
    // время
    g.textAlign = "center"; g.textBaseline = "alphabetic";
    const every = Math.max(1, Math.round(110 / xw));
    for (let i = 0; i < vis.length; i += every) {
      const xx = Math.round(x(i)) + 0.5, t = new Date(vis[i][0]);
      g.beginPath(); g.moveTo(xx, TOP); g.lineTo(xx, TOP + ph); g.stroke();
      const lab = TS.iv === "1d" ? t.toLocaleDateString("ru-RU", { day: "2-digit", month: "2-digit" })
        : TS.iv === "4h" || TS.iv === "1h" ? t.toLocaleString("ru-RU", { day: "2-digit", hour: "2-digit", minute: "2-digit" })
          : t.toLocaleTimeString("ru-RU", { hour: "2-digit", minute: "2-digit" });
      g.fillText(lab, xx, H - 7);
    }
    // свечи
    const bw = Math.max(1, Math.min(xw * 0.64, 14));
    vis.forEach((c, i) => {
      const up = c[4] >= c[1], col = up ? C.up : C.down, xx = Math.round(x(i));
      g.strokeStyle = col; g.fillStyle = col;
      g.beginPath(); g.moveTo(xx + 0.5, y(c[2])); g.lineTo(xx + 0.5, y(c[3])); g.stroke();
      const yo = y(c[1]), yc = y(c[4]), top = Math.min(yo, yc), h = Math.max(1, Math.abs(yc - yo));
      g.fillRect(Math.round(xx - bw / 2) + 0.5, top, Math.round(bw), h);
    });

    // линии позиций тренажёра: синий вход / оранжевый стоп
    const lines = [];
    acc.pos.filter((p) => p.sym === TS.sym).forEach((p) => {
      lines.push([p.entry, C.info, false, T("tm.my_entry") + " " + (p.side > 0 ? "LONG" : "SHORT")]);
      lines.push([p.stop, C.risk, true, T("tm.my_stop")]);
    });
    g.textBaseline = "middle"; g.textAlign = "left";
    lines.forEach((ln) => {
      const p = ln[0];
      let yy, lab = ln[3] + " " + fP(p);
      if (p > hi) { yy = TOP + 9; lab = "↑ " + lab; } else if (p < lo) { yy = TOP + ph - 9; lab = "↓ " + lab; }
      else {
        yy = Math.round(y(p)) + 0.5;
        g.strokeStyle = ln[1]; g.lineWidth = 1.2; g.setLineDash(ln[2] ? [6, 4] : []);
        g.beginPath(); g.moveTo(0, yy); g.lineTo(pw, yy); g.stroke(); g.setLineDash([]); g.lineWidth = 1;
      }
      const tw = g.measureText(lab).width + 10;
      g.fillStyle = "rgba(7,11,18,.82)"; g.fillRect(8, yy - 9, tw, 18);
      g.fillStyle = ln[1]; g.fillText(lab, 13, yy);
    });

    // текущая цена: пунктир, точка и метка на шкале; «пульс» — CSS-анимация DOM-точки (canvas не перерисовывается ради него)
    if (TS.disp != null) {
      const yy = Math.round(y(TS.disp)) + 0.5, col = TS.dir < 0 ? C.down : C.up, xx = x(li);
      g.strokeStyle = col; g.globalAlpha = 0.7; g.setLineDash([3, 3]);
      g.beginPath(); g.moveTo(0, yy); g.lineTo(pw, yy); g.stroke(); g.setLineDash([]); g.globalAlpha = 1;
      g.beginPath(); g.arc(xx, yy, 3, 0, Math.PI * 2); g.fillStyle = col; g.fill();
      g.fillStyle = col; g.fillRect(pw + 2, yy - 10, AX - 4, 20);
      g.fillStyle = TS.dir < 0 ? "#1f0307" : C.ink; g.font = "600 11px Inter, Segoe UI, sans-serif"; g.textAlign = "left";
      g.fillText(fP(TS.disp), pw + 7, yy);
      if (pulse) {
        const show = !reduce && !TS.idle && !TS.err && !chartOld() && !closedOf(TS.sym);   // офлайн/эски/тыныгуу/соода жок — «жандуу» пульс жок
        pulse.hidden = !show;
        if (show) { pulse.style.left = Math.round(xx) + "px"; pulse.style.top = Math.round(yy) + "px"; pulse.classList.toggle("tm-pulse--dn", TS.dir < 0); }
      }
    } else if (pulse) pulse.hidden = true;

    // перекрестие
    const hv = TS.hover;
    if (hv && hv.x < pw && hv.y > TOP && hv.y < TOP + ph) {
      const i = Math.min(vis.length - 1, Math.max(0, Math.floor(hv.x / xw)));
      const xx = Math.round(x(i)) + 0.5, yy = Math.round(hv.y) + 0.5, p = hi - (hv.y - TOP) / ph * (hi - lo);
      g.strokeStyle = "rgba(255,255,255,.28)"; g.setLineDash([4, 4]);
      g.beginPath(); g.moveTo(xx, TOP); g.lineTo(xx, TOP + ph); g.moveTo(0, yy); g.lineTo(pw, yy); g.stroke(); g.setLineDash([]);
      g.fillStyle = "#26324a"; g.fillRect(pw + 2, yy - 10, AX - 4, 20);
      g.fillStyle = "#e9eef6"; g.font = "11px Inter, Segoe UI, sans-serif"; g.fillText(fP(p), pw + 7, yy);
    }
  }

  /** Кадр тартуу талап боюнча гана: бир нерсе өзгөргөндө (dirty), баа жылып жатканда же өлчөм өзгөргөндө. Калган убакта rAF жок. */
  function invalidate() {
    TS.dirty = true;
    if (!TS.raf && TS.on && !TS.idle && !document.hidden && TS.inView) TS.raf = requestAnimationFrame(frame);
  }
  function frame(now) {
    TS.raf = 0;
    if (!TS.on || TS.idle || document.hidden) return;
    if (!TS.inView) { if (TS.anim) { TS.disp = TS.anim.to; TS.anim = null; } return; }
    let moving = false;
    if (TS.anim) {                                                             // плавное движение цены (≈0,3 с)
      const a = TS.anim, q = Math.min(1, (now - a.t0) / ANIM_MS);
      if (q >= 1) { TS.disp = a.to; TS.anim = null; } else { TS.disp = a.from + (a.to - a.from) * (1 - Math.pow(1 - q, 3)); moving = true; }
    }
    const box = root.querySelector(".tm-canvas");
    const resized = !!box && (box.clientWidth !== TS.lastW || box.clientHeight !== TS.lastH);
    if (moving || TS.dirty || resized) { TS.dirty = false; draw(); }
    if (moving) TS.raf = requestAnimationFrame(frame);
  }

  let io = null, ro = null;
  function observe() {
    if (io) io.disconnect();
    if (ro) ro.disconnect();
    const el = root.querySelector(".tm-canvas"), bk = root.querySelector("#tBookBox");
    if ("IntersectionObserver" in window) {
      io = new IntersectionObserver((es) => es.forEach((e) => {
        if (e.target === el) { TS.inView = e.isIntersecting; if (TS.inView) invalidate(); }
        else if (e.target === bk) TS.bookSeen = e.isIntersecting;
      }));
      if (el) io.observe(el);
      if (bk) io.observe(bk);
    }
    if ("ResizeObserver" in window && el) { ro = new ResizeObserver(() => invalidate()); ro.observe(el); }
  }

  // ------------------------------------------------------------------ события
  function onClick(ev) {
    const t = ev.target.closest("button");
    if (!t || !root.contains(t)) return;
    const d = t.dataset;
    if (TS.idle && d.tact !== "reset") wake();         // любое действие в терминале снимает паузу
    if (d.tiv) { setIv(d.tiv); return; }
    if (d.tside) { TS.side = Number(d.tside); TS.touched = false; prefill(); refreshOrder(); return; }
    if (d.tlev) { TS.lev = Number(d.tlev); if (!TS.touched) TS.qty = fitQty(TS.target, num(TS.stop)); refreshOrder(); return; }
    if (d.tlock) { toast(T("tm.lev_locked", { lev: d.tlock + "×" })); return; }
    if (d.tclose) {
      syncAcc();
      const id = Number(d.tclose), p = acc.pos.find((x) => x.id === id);
      if (!p) { renderAcc(true); return; }                                    // башка өтмөктө жабылган
      const px = TS.prices[p.sym];
      // жабылбайт: тыныгуу / баа белгисиз / соода жүрбөй жатат / баа эскирди / стоп мурунку шамдар боюнча али текшерилүүдө
      const why = TS.idle ? "tm.err_paused" : !px ? "tm.err_noprice" : closedOf(p.sym) ? "tm.err_closed" : !isFresh(p.sym) ? "tm.err_stale"
        : behindOf(p) > 2 * M1 ? "tm.err_sync" : "";
      if (why) { toast(T(why)); if (why === "tm.err_sync") syncStops(id); return; }
      const h = closePos(id, px, "manual");
      if (h) toast(T("tm.closed", { sym: baseOf(h.sym), pnl: signed(h.pnl) + " USDT" }));
      updateCalc(); renderAcc(true); return;
    }
    if (d.tact === "fit") { TS.qty = fitQty(TS.target, num(TS.stop)); TS.touched = true; syncInputs(); if (!TS.qty) toast(T("tm.err_stop_need")); updateCalc(); return; }
    if (d.tact === "open") { openPos(); return; }
    if (d.tact === "resume") { wake(); return; }
    if (d.tact === "reset") {
      if (!window.confirm(T("tm.reset_q"))) return;
      const v = acc.v || 0;
      acc = fresh(); acc.v = v; saveAcc(); TS.touched = false; prefill(); updateCalc(); renderAcc(true); invalidate();
      toast(T("tm.reset_done"));
    }
  }
  function onInput(ev) {
    if (ev.target.id === "tQty") { TS.qty = ev.target.value; TS.touched = true; updateCalc(); }
    if (ev.target.id === "tStop") { TS.stop = ev.target.value; TS.touched = true; updateCalc(); }
  }
  function onChange(ev) {
    if (ev.target.id === "tSym" && assetOf(ev.target.value)) setSym(ev.target.value);
  }
  function setSym(s) {
    TS.sym = s; lsSet(LS_SYM, s);
    reload(); renderOrder();
  }
  function setIv(iv) {
    if (IVS.indexOf(iv) < 0) return;
    TS.iv = iv; lsSet(LS_IV, iv);
    root.querySelectorAll("[data-tiv]").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.tiv === iv)));
    reload();
  }
  function reload() {
    TS.gen++;                                          // старые ответы больше не применяются
    clearTimeout(TS.hoverTm);
    TS.candles = []; TS.book = null; TS.bookAt = 0; TS.target = TS.disp = TS.prevTarget = null; TS.anim = null; TS.dir = 0; TS.hover = null; TS.touched = false;
    TS.qty = ""; TS.stop = ""; TS.src = ""; TS.stale = false; TS.err = false; TS.reqAt = 0; TS.needFull = false; TS.dataAt = null;
    const cv = $("#tCanvas");
    if (cv) cv.setAttribute("aria-label", T("tm.chart_aria", { sym: baseOf(TS.sym) }));
    const ohlc = $("#tOhlc");
    if (ohlc) ohlc.textContent = "";
    renderBook(); renderStatus(); updateCalc(); invalidate();
    if (TS.idle) { wake(); return; }                   // wake() сам загрузит историю
    loadFull(); pollBook();
  }
  const hoverIdx = () => {
    const L = TS.layout, n = TS.candles.length - 1;
    return L && TS.hover && TS.hover.x < L.pw ? Math.max(0, Math.min(n, L.start + Math.floor(TS.hover.x / L.xw))) : n;
  };
  function setHover(ev) {
    const cv = ev.target, r = cv.getBoundingClientRect();
    clearTimeout(TS.hoverTm);
    TS.hover = { x: ev.clientX - r.left, y: ev.clientY - r.top };
    invalidate();
    renderOhlc(hoverIdx());
  }
  function clearHover() {
    clearTimeout(TS.hoverTm);
    if (!TS.hover) return;
    TS.hover = null; invalidate(); renderOhlc(TS.candles.length - 1);
  }
  function onMove(ev) { if (ev.target.id === "tCanvas") setHover(ev); }
  function onLeave(ev) { if (ev.target.id === "tCanvas" && ev.pointerType === "mouse") clearHover(); }
  function onDown(ev) {
    if (ev.target.id === "tCanvas") setHover(ev);       // телефон: тийгенде — перекрестие жана OHLC
    else if (TS.hover) clearHover();                    // графиктен тышкары кайсы жерге болсо да басса — тазалайбыз
  }
  function onUp(ev) {                                   // манжа көтөрүлдү: перекрестие бир аздан кийин кетет, OHLC кайра жандуу
    if (!TS.hover || ev.pointerType === "mouse") return;
    clearTimeout(TS.hoverTm);
    if (ev.type === "pointercancel") clearHover(); else TS.hoverTm = setTimeout(clearHover, HOVER_TOUCH_MS);
  }

  /* Ишмердүүлүк: 10 мүнөт аракет жок → жаңыртуу тындырылат («Улантуу» баскычы) */
  function touch() { lastAct = Date.now(); }
  function goIdle() {
    TS.idle = true;
    pause();
    draw();
    renderStatus(); updateCalc(); renderBook();
  }
  function wake() {
    touch();
    if (!TS.idle) return;
    TS.idle = false;
    renderStatus(); updateCalc(); renderBook();
    if (!TS.candles.length) loadFull();
    if (!document.hidden) resume();
  }

  function pause() { clearTimeout(TS.timer); TS.timer = 0; if (TS.raf) cancelAnimationFrame(TS.raf); TS.raf = 0; }
  function resume() {
    if (!TS.timer) TS.timer = setTimeout(tick, 50);      // стоптор p.ck'ден баштап тарых боюнча өзү текшерилет
    invalidate();
  }

  function wire() {
    root.addEventListener("click", onClick);
    root.addEventListener("input", onInput);
    root.addEventListener("change", onChange);
    root.addEventListener("pointermove", onMove);
    root.addEventListener("pointerleave", onLeave, true);
    root.addEventListener("toggle", (e) => {           // стакан свернули/развернули
      if (e.target.id !== "tBookBox") return;
      TS.bookOpen = e.target.open;
      if (TS.bookOpen) { renderBook(); if (TS.on && !TS.idle) pollBook(); }
    }, true);
    document.addEventListener("pointerdown", onDown, true);
    document.addEventListener("pointerup", onUp, true);
    document.addEventListener("pointercancel", onUp, true);
    ["pointerdown", "pointermove", "keydown", "wheel", "touchstart", "scroll"].forEach((n) => window.addEventListener(n, touch, { passive: true, capture: true }));
    window.addEventListener("storage", (e) => {           // счёт изменили в другой вкладке
      if (e.key !== LS) return;
      const s = parseAcc(e.newValue);
      if (!s || s.v < (acc.v || 0)) return;
      acc = s;
      if (TS.built) { updateCalc(); renderAcc(false); invalidate(); }
    });
    document.addEventListener("visibilitychange", () => {
      if (!TS.on) return;
      if (document.hidden) pause();
      else if (!TS.idle) { touch(); resume(); }
    });
    window.addEventListener("resize", invalidate);
    window.addEventListener("resize", markScroll);
    if (window.AT && AT.onLang) AT.onLang(() => { if (TS.built) { build(); renderOhlc(TS.hover ? hoverIdx() : TS.candles.length - 1); } });
  }

  /* «BingX'те чыныгы соода» блогу: партнёрдук шилтеме config.js'те гана (AT.refUrl) — жок болсо блок көрсөтүлбөйт */
  function cta() {
    const box = document.querySelector("[data-tm-cta]");
    if (box && !(window.AT && AT.refUrl && AT.refUrl("bingx"))) box.hidden = true;
  }

  function start() {
    wire();
    cta();
    build();
    TS.on = true;
    loadFull(); pollBook();
    if (!document.hidden) resume();
  }

  // Текшерүү үчүн ички функциялар — жергиликтүү серверде гана (иштеп жаткан сайтта көрүнбөйт)
  if (/^(localhost|127\.0\.0\.1|\[::1\])$/.test(location.hostname)) window.AT_TERMINAL = { _test: { calc: calc, fitQty: fitQty, merge: merge, closePos: closePos, hitOf: hitOf, scanRows: scanRows, runRows: runRows,
    syncStops: syncStops, pollStops: pollStops, checkLive: checkLive, TS: TS, CLK: CLK, MKT: MKT, exNow: exNow, acc: () => acc,
    storeOk: () => storeOk, goIdle: goIdle, via: via, bxFrom: bxFrom, closedOf: closedOf, freshM1: freshM1, BX_AGE: BX_AGE } };
  start();
})();

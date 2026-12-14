/* AITRADING.KG — терминал-демо үчүн BingX фьючерс маалыматы: шамдар жана стакан (буйрутмалар китеби). Cloudflare Pages Function: /api/market
   Эмне үчүн: браузерден BingX'ке түз суроо 403 менен жабылат (Origin), серверден иштейт. Binance'та бар символдорду браузер
   өзү Binance'тан алат (ар ким өз IP'си менен, сайтка акысыз) — бул жерге BingX'те гана барлары (Anthropic токени) жана Binance иштебей калганда запас (алтын/күмүш — NCCOGOLD2USD/NCCOXAG2USD) жана
   Binance жооп бербей калганда запас катары келет. Ачкычсыз ачык маалымат гана: буйрутма жөнөтпөйт, ачкыч сурабайт.
     GET /api/market?type=candles&symbol=BTC-USDT&interval=1m&limit=200
     GET /api/market?type=candles&symbol=BTC-USDT&interval=1m&start=<мс>      — тарых терезеси (стопту текшерүү үчүн)
     GET /api/market?type=book&symbol=BTC-USDT&limit=20
   Чектөөлөр (ачык прокси эмес): symbol — SYMBOLS тизмесинен гана; interval — 1m 5m 15m 1h 4h 1d (жок болсо 1m);
   limit — бүтүн сан, шамдар 1..300 (жок болсо 200), стакан 5..50 (жок болсо 20), чектен чыкса чекке жеткирилет;
   start — шамдар үчүн гана, interval 1m же 1h, 300 шамдык торго дал келиши керек (1m: 5 саат, 1h: 300 саат),
   келечекте эмес; өтө эскиси (1m: 7 күн, 1h: 120 күн) эң эски уруксат берилген терезеге кыскартылат — жооп: ошол терезенин
   300 шамы жана анын башы start (кардар каралган аралыкты ушундан билет). Ачкычтар саны чектелүү.
   башкасы → 400, GET'тен башка ыкма → 405. TON-USDT BingX фьючерсинде жок (code 109425) — ошондуктан тизмеде жок.
   Жооп (Cache-Control: public, max-age=2); t — маалымат BingX'тен алынган убакыт (мс):
     {provider:"BingX", symbol, interval, candles:[{t,o,h,l,c,v}], stale, t[, start]} — эскиден жаңыга, акыркысы азыр түзүлүп жаткан шам
     {provider:"BingX", symbol, book:{bids:[[баа,көлөм]…], asks:[[баа,көлөм]…]}, stale, t} — bids кымбаттан, asks арзандан
   Кэш (caches.default + изолят эси): шамдар 3 с, стакан 2 с, жабылган тарых терезеси 1 саат. Ачкыч limit'ти топко бөлөт
   (шамдар 2/200/300, стакан 20/50): BingX'тен топтун көлөмү алынат, ар бир келүүчүгө керектүүсү кесилип берилет — баары бир жоопту бөлүшөт.
   Бир учурда келген бирдей суроолор (кэште жок) BingX'ке бир гана суроо жиберет (изолят ичиндеги single-flight);
   жүктөө башталаардан мурун кэш кайра текшерилет — башка суроо жаңы эле жүктөп бүтсө, BingX'ке экинчи жолу барбайт.
   BingX лимити (code 100410, HTTP 429/418): тыным 10 → 30 → 60 с (BingX Retry-After айтса — ≤120 с) кэште эстелет, ошол
   убакта BingX'ке суроо кетпейт (бардык символдор үчүн — лимит IP боюнча). Акыркы жакшы жооп (10 мүн сакталат) stale:true
   менен берилет, жок болсо 503 {error:"busy"} + Retry-After. Башка ката же 6 с ичинде жооп жок → акыркы жакшы жооп
   stale:true, жок болсо 502 {error:"upstream"}. Ар бир stale:true жоопто Retry-After бар (тыныгуунун калганы, жок дегенде
   ушул жооптун кэштеги мөөнөтү). */
import { json } from "../../server/sign.js";

const API = "https://open-api.bingx.com";
const UA = "Mozilla/5.0 (aitrading.kg)";
const SYMBOLS = ["BTC-USDT", "ETH-USDT", "SOL-USDT", "XRP-USDT", "BNB-USDT", "DOGE-USDT", "XAUT-USDT", "NCSKANTHROPIC2USD-USDT",
  "NCCOGOLD2USD-USDT", "NCCOXAG2USD-USDT"];   // алтын/күмүш: Binance XAUUSDT/XAGUSDT'тин запасы (баасы дал келет)
const INTERVALS = ["1m", "5m", "15m", "1h", "4h", "1d"];
const FRESH = { candles: 3, book: 2 };   // с — жаңы жооп кэште
const WIN = 300;                         // тарых терезесиндеги шамдар
const WIN_IV = { "1m": { ms: 60000, age: 7 * 86400000 }, "1h": { ms: 3600000, age: 120 * 86400000 } };
const WIN_DONE_TTL = 3600;               // с — жабылган (өзгөрбөй турган) тарых терезеси
const LAST_TTL = 600;                    // с — акыркы жакшы жооп (stale үчүн)
const PAUSES = [10, 30, 60];             // с — лимиттен кийинки тыным, кайталанган сайын узарат
const PAUSE_KEEP = 120;                  // с — тыным бүткөндөн кийин деңгээли ушунча эсте турат
const TIMEOUT_MS = 6000;
const MEM_MAX = 300;                     // изолят эсиндеги жазуулардын чеги

/* Изолят эси: caches.default иштебеген жерде да (мис. *.pages.dev, локалдык) тыным жана акыркы жооп сакталат */
const mem = new Map();
/* Single-flight: ачкыч → BingX'тен жүктөп жаткан Promise. Бүткөндө өчүрүлөт. */
const inflight = new Map();

export async function onRequest(context) {
  const { request } = context;
  if (request.method !== "GET") return json({ error: "method" }, 405);
  const q = parse(new URL(request.url));
  if (!q) return json({ error: "bad" }, 400);
  const st = store(context);
  const key = q.type === "book" ? "b/" + q.symbol + "/" + q.bucket
    : "c/" + q.symbol + "/" + q.interval + "/" + (q.start != null ? "w" + q.start : q.bucket);

  const hit = await st.get("f/" + key);
  if (hit) return reply(q, hit, 0);

  let job = inflight.get(key);
  if (!job) {
    job = load(q, st, key).catch(() => ({})).finally(() => inflight.delete(key));
    inflight.set(key, job);
  }
  const out = await job;
  if (out.e) return reply(q, out.e, out.ra || 0);
  if (out.busy) {
    const r = json({ error: "busy" }, 503);
    r.headers.set("retry-after", String(out.busy));
    return r;
  }
  return json({ error: "upstream" }, 502);
}

/* Бир ачкыч үчүн бир гана жолу аткарылат (жалпы Promise). → {e, ra} | {busy: с} | {} */
async function load(q, st, key) {
  // кэшти кайра текшеребиз: бул суроо f/'ти окуп жатканда башка суроонун жүктөөсү бүтүп калышы мүмкүн (ал учурда inflight бош)
  const hit = await st.get("f/" + key);
  if (hit) return { e: hit };
  const now = Date.now();
  const pause = await st.get("pause");
  if (pause && pause.until > now) return fallback(q, st, key, Math.ceil((pause.until - now) / 1000), pause.until);

  const up = await upstream(q);
  if (up.data) {
    const e = { t: Date.now(), stale: false, data: up.data };
    const done = q.start != null && q.start + WIN * WIN_IV[q.interval].ms + 60000 <= e.t;   // терезе толук өтүп кеткен — өзгөрбөйт
    st.put("f/" + key, e, done ? WIN_DONE_TTL : FRESH[q.type]);
    st.put("l/" + key, e, LAST_TTL);
    if (pause) st.del("pause");
    return { e };
  }
  if (up.busy) {
    const level = Math.min((pause && pause.level || 0) + 1, PAUSES.length);
    const secs = Math.max(PAUSES[level - 1], Math.min(up.ra, 120)), until = Date.now() + secs * 1000;
    st.put("pause", { until, level }, secs + PAUSE_KEEP);
    return fallback(q, st, key, secs, until);
  }
  return fallback(q, st, key, 0);
}

function parse(u) {
  const p = u.searchParams;
  const type = p.get("type");
  if (type !== "candles" && type !== "book") return null;
  const symbol = (p.get("symbol") || "").toUpperCase();
  if (SYMBOLS.indexOf(symbol) < 0) return null;
  const interval = p.get("interval") || "1m";
  if (INTERVALS.indexOf(interval) < 0) return null;
  const ls = p.get("limit");
  let limit = type === "book" ? 20 : 200;
  if (ls) {
    if (!/^\d{1,9}$/.test(ls)) return null;
    limit = +ls;
  }
  const ss = p.get("start");
  if (ss != null) {
    // тарых терезеси: 300 шамдык торго дал келген, келечекте эмес, өтө эски эмес — ачкычтар саны чектелүү
    const w = WIN_IV[interval];
    if (type !== "candles" || !w || !/^\d{1,15}$/.test(ss)) return null;
    const s0 = +ss, size = WIN * w.ms, now = Date.now();
    if (s0 % size || s0 > now) return null;
    const start = Math.max(s0, Math.ceil((now - w.age) / size) * size);   // өтө эски → эң эски уруксат берилгени (400 эмес — кардар кайра-кайра сурабасын)
    return { type, symbol, interval, limit: WIN, bucket: WIN, start };
  }
  if (type === "book") {
    limit = Math.min(50, Math.max(5, limit));
    return { type, symbol, limit, bucket: limit <= 20 ? 20 : 50 };       // BingX depth: 5/10/20/50/100…
  }
  limit = Math.min(300, Math.max(1, limit));
  return { type, symbol, interval, limit, bucket: limit <= 2 ? 2 : limit <= 200 ? 200 : 300 };
}

/* ra — тыным убагындагы stale жооп: кардар канча секунд күтүшү керек (Retry-After). stale жоопто дайыма бар:
   ra берилбесе — жазуудагы until (тыныгуунун аягы же ушул stale жазуунун кэштеги мөөнөтү), жок дегенде 1 с. */
function reply(q, e, ra) {
  const out = { provider: "BingX", symbol: q.symbol };
  if (q.type === "candles") {
    out.interval = q.interval;
    out.candles = e.data.slice(-q.limit);
    if (q.start != null) out.start = q.start;                             // терезенин башы (кыскартылган болушу мүмкүн)
  } else {
    out.book = { bids: e.data.bids.slice(0, q.limit), asks: e.data.asks.slice(0, q.limit) };
  }
  out.stale = !!e.stale;
  out.t = e.t;
  const headers = { "content-type": "application/json; charset=utf-8", "cache-control": "public, max-age=2" };
  if (e.stale) ra = Math.max(ra || 0, e.until ? Math.ceil((e.until - Date.now()) / 1000) : 0, 1);
  if (ra > 0) headers["retry-after"] = String(ra);
  return new Response(JSON.stringify(out), { headers });
}

/* BingX'тен алынбай калды: акыркы жакшы жооп (stale), болбосо busy/ката. busy — тынымдын калган секунддары, pauseEnd — анын аягы (мс). */
async function fallback(q, st, key, busy, pauseEnd) {
  const last = await st.get("l/" + key);
  if (last) {
    const e = { t: last.t, stale: true, data: last.data, until: Math.max(pauseEnd || 0, Date.now() + FRESH[q.type] * 1000) };
    st.put("f/" + key, e, FRESH[q.type]);   // кийинки суроолор BingX'ке барбай ушуну алат (Retry-After — until'ге чейин)
    return { e, ra: busy };
  }
  if (busy) return { busy };
  return {};
}

/* → {data} | {busy:true, ra} | {} (башка ката) */
async function upstream(q) {
  let url;
  if (q.type === "book") url = API + "/openApi/swap/v2/quote/depth?symbol=" + q.symbol + "&limit=" + q.bucket;
  else if (q.start != null) {
    const end = q.start + WIN * WIN_IV[q.interval].ms - 1;
    url = API + "/openApi/swap/v3/quote/klines?symbol=" + q.symbol + "&interval=" + q.interval + "&startTime=" + q.start + "&endTime=" + end + "&limit=" + WIN;
  } else url = API + "/openApi/swap/v3/quote/klines?symbol=" + q.symbol + "&interval=" + q.interval + "&limit=" + q.bucket;
  let j;
  try {
    const r = await fetch(url, { headers: { "user-agent": UA, accept: "application/json" }, signal: deadline(TIMEOUT_MS) });
    if (r.status === 429 || r.status === 418) {
      drain(r);
      const ra = parseInt(r.headers.get("retry-after") || "", 10);
      return { busy: true, ra: ra > 0 ? ra : 0 };
    }
    if (!r.ok) { drain(r); return {}; }
    j = await r.json();
  } catch (e) {
    return {};
  }
  if (!j || typeof j !== "object") return {};
  if (Number(j.code) === 100410) return { busy: true, ra: 0 };
  if (j.code !== 0) return {};
  const data = q.type === "candles" ? candles(j.data) : book(j.data);
  return data ? { data } : {};
}

function num(x) {
  return (typeof x === "number" || (typeof x === "string" && x !== "")) ? Number(x) : NaN;
}

/* BingX: [{open,close,high,low,volume:"…", time:ms}] жаңыдан эскиге → [{t,o,h,l,c,v}] эскиден жаңыга, бузук саптар ташталат */
function candles(rows) {
  if (!Array.isArray(rows)) return null;
  const seen = new Set(), out = [];
  for (const r of rows) {
    if (!r || typeof r !== "object") continue;
    const t = num(r.time), o = num(r.open), h = num(r.high), l = num(r.low), c = num(r.close), v = num(r.volume);
    if (!Number.isSafeInteger(t) || t <= 0 || seen.has(t)) continue;
    if (!(o > 0 && h > 0 && l > 0 && c > 0 && v >= 0) || !isFinite(o + h + l + c + v) || h < l) continue;
    seen.add(t);
    out.push({ t, o, h, l, c, v });
  }
  out.sort((a, b) => a.t - b.t);
  return out.length ? out : null;
}

/* BingX: {bids:[["баа","көлөм"]…], asks:[…]} → сандар; bids кымбаттан, asks арзандан */
function book(d) {
  if (!d || typeof d !== "object") return null;
  const side = (rows, desc) => {
    const out = [];
    if (!Array.isArray(rows)) return out;
    for (const r of rows) {
      if (!Array.isArray(r)) continue;
      const p = num(r[0]), s = num(r[1]);
      if (p > 0 && s > 0 && isFinite(p) && isFinite(s)) out.push([p, s]);
    }
    return out.sort(desc ? (a, b) => b[0] - a[0] : (a, b) => a[0] - b[0]);
  };
  const bids = side(d.bids, true), asks = side(d.asks, false);
  return bids.length || asks.length ? { bids, asks } : null;
}

function deadline(ms) {
  if (typeof AbortSignal.timeout === "function") return AbortSignal.timeout(ms);
  const c = new AbortController();
  setTimeout(() => c.abort(), ms);
  return c.signal;
}

function drain(r) {
  try { if (r.body) r.body.cancel().catch(() => {}); } catch (e) { /* — */ }
}

/* Эки кабат: изолят эси → caches.default. Жазуу {exp, v}; мөөнөтү өткөнү окулбайт. */
function store(context) {
  const base = context.request.url;
  const req = (k) => new Request(new URL("/api/market-cache/v1/" + k, base).toString());
  const bg = (fn) => {
    try {
      const p = fn();
      if (p && p.catch) context.waitUntil(p.catch(() => {}));
    } catch (e) { /* кэш жок — изолят эси жетишет */ }
  };
  return {
    async get(k) {
      const now = Date.now();
      let e = mem.get(k);
      if (e && e.exp > now) return e.v;
      if (e) mem.delete(k);
      try {
        const r = await caches.default.match(req(k));
        e = r ? await r.json() : null;
      } catch (err) {
        e = null;
      }
      if (!e || !(e.exp > now)) return null;
      remember(k, e);
      return e.v;
    },
    put(k, v, ttl) {
      const e = { exp: Date.now() + ttl * 1000, v };
      remember(k, e);
      bg(() => caches.default.put(req(k), new Response(JSON.stringify(e), {
        headers: { "content-type": "application/json", "cache-control": "public, max-age=" + ttl }
      })));
    },
    del(k) {
      mem.delete(k);
      bg(() => caches.default.delete(req(k)));
    }
  };
}

function remember(k, e) {
  mem.delete(k);
  mem.set(k, e);
  if (mem.size > MEM_MAX) mem.delete(mem.keys().next().value);
}

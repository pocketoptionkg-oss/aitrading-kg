/* AITRADING.KG — ИИ-жардамчы (гид). Cloudflare Pages Function: POST /api/assistant
   Сайттын бурчундагы чат (assets/js/assistant.js) ушул жерге кайрылат. API ачкычы браузерге ЭЧ КАЧАН жетпейт.

   10.12: npm-китепкана жок (сайт сборкасыз жүктөлөт) — Claude жана OpenAI түз HTTP менен.
   Провайдер: ANTHROPIC_API_KEY бар болсо — Claude, жок болсо — OPENAI_API_KEY (ChatGPT). Экөө тең жок — {error:"config"},
   сайт ошондо даяр жоопторду көрсөтөт.

   Cloudflare → Pages → aitrading-kg → Settings → Variables and Secrets:
     OPENAI_API_KEY       (Secret) — platform.openai.com → API keys. Айлык лимит коюңуз (Limits)!
     ANTHROPIC_API_KEY    (Secret, каалоо боюнча) — коюлса, Claude негизги болот
     ASSISTANT_MODEL      (каалоо боюнча) — Claude модели, демейки claude-sonnet-5-5
     ASSISTANT_OPENAI_MODEL (каалоо боюнча) — демейки gpt-6.1-terra
     ASSISTANT_BOT_KEY    (каалоо боюнча) — башка серверден кайрылуу үчүн сыр (X-Assistant-Key башы)
     ASSISTANT_KV         (каалоо боюнча, KV binding) — IP боюнча күндүк лимит так эсептелет

   Суроо:  { messages: [{role:"user"|"assistant", content:"…"}], lang: "ky"|"ru", ctx: {…беттин абалы…}, stream: true }
   Жооп:   stream — text/event-stream: data:{"t":"…"} … data:{"done":true,"stop":"…"}
           stream:false — JSON {text, stop}
   Ката:   JSON {error:"config"|"busy"|"limit"|"bad"|"forbidden"|"api"} — сайт ошондо офлайн жоопторго өтөт.

   ЧЫГЫМДАН КОРГОО (Codex 10.12): Origin текшерүүсүн браузерден тышкары айланып өтсө болот, мүнөттүк лимит ар бир
   изолятта өзүнчө. Ошондуктан ачкычты коюудан МУРУН: (1) сайт үчүн ӨЗҮНЧӨ OpenAI ачкычы + айлык чек (Limits),
   (2) Cloudflare → Security → WAF → Rate limiting: /api/assistant, IP'ден 10 суроо/мүн. */
import { SYSTEM_PROMPT, contextLine } from "../../assistant/prompt.js";

const CLAUDE_MODEL = "claude-sonnet-5-5";
const OPENAI_MODEL = "gpt-6.1-terra";
const MAX_OUT = 1000;
const MAX_TURNS = 12;          // акыркы 12 билдирүү гана жиберилет
const MAX_CHARS = 1500;        // бир билдирүү
const MAX_TOTAL = 12000;       // бардыгы
const PER_MIN = 8;             // IP'ден мүнөтүнө (ушул серверде)
const PER_DAY = 60;            // IP'ден күнүнө (ASSISTANT_KV болсо)

const hits = new Map();        // IP → убакыттар (бир изолят ичинде гана — болжолдуу коргоо)

function json(obj, status) {
  return new Response(JSON.stringify(obj), {
    status: status || 200,
    headers: { "content-type": "application/json; charset=utf-8", "cache-control": "no-store" }
  });
}

function allowedOrigin(request) {
  const origin = request.headers.get("origin");
  if (!origin) return false;
  try {
    const o = new URL(origin), self = new URL(request.url);
    if (o.host === self.host) return true;
    return /^(localhost|127\.0\.0\.1)$/.test(o.hostname);
  } catch (e) {
    return false;
  }
}

function burst(ip) {
  const now = Date.now(), arr = (hits.get(ip) || []).filter((t) => now - t < 60000);
  arr.push(now);
  hits.set(ip, arr);
  if (hits.size > 5000) {                       // эски жазууларды гана тазалоо (баарын өчүрсө, лимит нөлдөнүп калат — Codex)
    for (const [k, v] of hits) if (!v.length || now - v[v.length - 1] > 60000) hits.delete(k);
  }
  return arr.length > PER_MIN;
}

async function daily(env, ip) {
  if (!env.ASSISTANT_KV) return false;
  const key = "a:" + new Date().toISOString().slice(0, 10) + ":" + ip;
  const n = +(await env.ASSISTANT_KV.get(key)) || 0;
  if (n >= PER_DAY) return true;
  await env.ASSISTANT_KV.put(key, String(n + 1), { expirationTtl: 60 * 60 * 26 });
  return false;
}

/* Колдонуучудан келген тарыхты тазалоо: роль, узундук, тартип */
function cleanMessages(raw) {
  if (!Array.isArray(raw)) return null;
  let msgs = raw
    .filter((m) => m && (m.role === "user" || m.role === "assistant") && typeof m.content === "string")
    .map((m) => ({ role: m.role, content: m.content.trim().slice(0, MAX_CHARS) }))
    .filter((m) => m.content)
    .slice(-MAX_TURNS);
  while (msgs.length && msgs[0].role !== "user") msgs.shift();
  let total = msgs.reduce((n, m) => n + m.content.length, 0);
  while (msgs.length > 1 && total > MAX_TOTAL) { total -= msgs.shift().content.length; }
  while (msgs.length && msgs[0].role !== "user") msgs.shift();
  if (!msgs.length || msgs[msgs.length - 1].role !== "user") return null;
  return msgs;
}

function statusCode(status) {
  if (status === 401 || status === 403) return "config";
  if (status === 429 || status === 503 || status === 529) return "busy";
  return "api";
}

/* Провайдерге суроо: агым (SSE) ачылат. Кайтарат: {res} же {error} */
async function callProvider(env, msgs, signal) {
  if (env.ANTHROPIC_API_KEY) {
    const res = await fetch("https://api.anthropic.com/v1/messages", {
      method: "POST",
      signal,
      headers: { "content-type": "application/json", "x-api-key": env.ANTHROPIC_API_KEY, "anthropic-version": "2023-06-01" },
      body: JSON.stringify({
        model: env.ASSISTANT_MODEL || CLAUDE_MODEL,
        max_tokens: MAX_OUT,
        stream: true,
        output_config: { effort: "low" },   // чат үчүн: тез жана арзан
        system: [{ type: "text", text: SYSTEM_PROMPT, cache_control: { type: "ephemeral" } }],
        messages: msgs
      })
    });
    return { kind: "claude", res };
  }
  if (env.OPENAI_API_KEY) {
    const res = await fetch("https://api.openai.com/v1/responses", {
      method: "POST",
      signal,
      headers: { "content-type": "application/json", authorization: "Bearer " + env.OPENAI_API_KEY },
      body: JSON.stringify({
        model: env.ASSISTANT_OPENAI_MODEL || OPENAI_MODEL,
        instructions: SYSTEM_PROMPT,
        input: msgs.map((m) => ({ role: m.role, content: m.content })),
        max_output_tokens: MAX_OUT,
        store: false,
        stream: true
      })
    });
    return { kind: "openai", res };
  }
  return null;
}

/* SSE агымын окуу: ар бир "data:" JSON → onEvent(obj, eventName) */
async function readSSE(body, onEvent) {
  const reader = body.getReader(), dec = new TextDecoder();
  let buf = "";
  for (;;) {
    const { value, done } = await reader.read();
    if (done) break;
    buf += dec.decode(value, { stream: true });
    let i;
    while ((i = buf.indexOf("\n\n")) >= 0) {
      const block = buf.slice(0, i);
      buf = buf.slice(i + 2);
      let ev = "", data = "";
      for (const line of block.split("\n")) {
        if (line.startsWith("event:")) ev = line.slice(6).trim();
        else if (line.startsWith("data:")) data += line.slice(5).trim();
      }
      if (!data || data === "[DONE]") continue;
      let obj;
      try { obj = JSON.parse(data); } catch (e) { continue; }
      onEvent(obj, ev || obj.type || "");
    }
  }
}

/* Провайдердин окуяларын бирдей түргө келтирүү: {t} — текст бөлүгү, {stop}, {error} */
function normalize(kind, obj, type) {
  if (kind === "claude") {
    if (type === "content_block_delta" && obj.delta && obj.delta.type === "text_delta") return { t: obj.delta.text };
    if (type === "message_delta" && obj.delta && obj.delta.stop_reason) return { stop: obj.delta.stop_reason };
    if (type === "error") return { error: obj.error && obj.error.type === "overloaded_error" ? "busy" : "api" };
    return null;
  }
  if (type === "response.output_text.delta" && typeof obj.delta === "string") return { t: obj.delta };
  if (type === "response.completed") return { stop: "end_turn" };
  if (type === "response.incomplete") return { stop: "max_tokens" };
  if (type === "response.failed" || type === "error") return { error: "api" };
  return null;
}

export async function onRequest(context) {
  const { request, env } = context;
  if (request.method !== "POST") return json({ error: "method" }, 405);
  const botKey = env.ASSISTANT_BOT_KEY && request.headers.get("x-assistant-key") === env.ASSISTANT_BOT_KEY;
  if (!botKey && !allowedOrigin(request)) return json({ error: "forbidden" }, 403);
  if (!env.ANTHROPIC_API_KEY && !env.OPENAI_API_KEY) return json({ error: "config" }, 503);

  const ip = request.headers.get("cf-connecting-ip") || "local";
  if (!botKey && (burst(ip) || (await daily(env, ip)))) return json({ error: "limit" }, 429);

  let body;
  try { body = await request.json(); } catch (e) { return json({ error: "bad" }, 400); }
  const msgs = cleanMessages(body && body.messages);
  if (!msgs) return json({ error: "bad" }, 400);
  const lang = body.lang === "ru" ? "ru" : "ky";

  // Беттин абалы акыркы билдирүүнүн алдына кошулат — system prompt өзгөрбөйт, кэш иштей берет
  const last = msgs[msgs.length - 1];
  last.content = contextLine(body.ctx, lang) + "\n\n" + last.content;

  const ctrl = new AbortController();
  let up;
  try {
    up = await callProvider(env, msgs, ctrl.signal);
  } catch (e) {
    return json({ error: "api" }, 502);
  }
  if (!up.res.ok || !up.res.body) {
    try { await up.res.body?.cancel(); } catch (e) { /* — */ }
    return json({ error: statusCode(up.res.status) }, 502);
  }

  // Башка сервер (бот ж.б.) үчүн: агымсыз JSON
  if (body.stream === false) {
    let text = "", stop = null, err = null;
    try {
      await readSSE(up.res.body, (obj, type) => {
        const n = normalize(up.kind, obj, type);
        if (!n) return;
        if (n.t) text += n.t;
        if (n.stop) stop = n.stop;
        if (n.error) err = n.error;
      });
    } catch (e) {
      err = "api";
    }
    if (err && !text) return json({ error: err }, 502);
    return json({ text, stop: stop || "end_turn" });
  }

  const enc = new TextEncoder();
  const out = new ReadableStream({
    async start(c) {
      const send = (o) => c.enqueue(enc.encode("data: " + JSON.stringify(o) + "\n\n"));
      let stop = null, sentErr = false;
      try {
        await readSSE(up.res.body, (obj, type) => {
          const n = normalize(up.kind, obj, type);
          if (!n) return;
          if (n.t) send({ t: n.t });
          if (n.stop) stop = n.stop;
          if (n.error && !sentErr) { sentErr = true; send({ error: n.error }); }
        });
        if (!sentErr) send({ done: true, stop: stop || "end_turn" });
      } catch (e) {
        if (!sentErr) send({ error: "api" });
      }
      c.close();
    },
    cancel() {
      ctrl.abort();
    }
  });
  return new Response(out, {
    headers: { "content-type": "text/event-stream; charset=utf-8", "cache-control": "no-store", "x-accel-buffering": "no" }
  });
}

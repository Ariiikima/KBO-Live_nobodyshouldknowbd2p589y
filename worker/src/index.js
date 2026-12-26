/**
 * KBO 라이브 알림 서버 (Cloudflare Worker)
 *
 * - 앱에서 '알림 켜기'를 누른 휴대폰의 구독 정보를 저장 (KV: SUBS)
 * - 5분마다 사이트의 data/push-events.json을 확인해서, 새 알림이 있으면 구독한 휴대폰으로 보냄
 * - 알림 서명용 키(VAPID)는 처음 실행 때 서버가 직접 만들어 KV에 보관 (밖으로 나가지 않음)
 */
const SITE = "https://ariiikima.github.io/KBO-Live_nobodyshouldknowbd2p589y/";
const ORIGIN = "https://ariiikima.github.io";
const MAX_AGE_H = 3; // 이보다 오래된 알림은 보내지 않음

const enc = new TextEncoder();
const b64u = (buf) => btoa(String.fromCharCode(...new Uint8Array(buf))).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
const unb64u = (s) => {
  s = s.replace(/-/g, "+").replace(/_/g, "/");
  while (s.length % 4) s += "=";
  return Uint8Array.from(atob(s), (c) => c.charCodeAt(0));
};
const concat = (...arrs) => {
  const out = new Uint8Array(arrs.reduce((n, a) => n + a.length, 0));
  let o = 0;
  for (const a of arrs) { out.set(a, o); o += a.length; }
  return out;
};
async function hmac(key, data) {
  const k = await crypto.subtle.importKey("raw", key, { name: "HMAC", hash: "SHA-256" }, false, ["sign"]);
  return new Uint8Array(await crypto.subtle.sign("HMAC", k, data));
}

/* ---------- VAPID 키 ---------- */
export async function vapidKeys(kv) {
  let v = await kv.get("vapid", "json");
  if (!v) {
    const kp = await crypto.subtle.generateKey({ name: "ECDSA", namedCurve: "P-256" }, true, ["sign", "verify"]);
    v = {
      priv: await crypto.subtle.exportKey("jwk", kp.privateKey),
      pub: b64u(await crypto.subtle.exportKey("raw", kp.publicKey)),
    };
    await kv.put("vapid", JSON.stringify(v));
  }
  return v;
}

async function vapidAuth(endpoint, v) {
  const aud = new URL(endpoint).origin;
  const head = b64u(enc.encode(JSON.stringify({ typ: "JWT", alg: "ES256" })));
  const body = b64u(enc.encode(JSON.stringify({ aud, exp: Math.floor(Date.now() / 1000) + 12 * 3600, sub: ORIGIN })));
  const key = await crypto.subtle.importKey("jwk", v.priv, { name: "ECDSA", namedCurve: "P-256" }, false, ["sign"]);
  const sig = await crypto.subtle.sign({ name: "ECDSA", hash: "SHA-256" }, key, enc.encode(`${head}.${body}`));
  return `vapid t=${head}.${body}.${b64u(sig)}, k=${v.pub}`;
}

/* ---------- 알림 내용 암호화 (RFC 8291, aes128gcm) ---------- */
export async function encryptPayload(sub, text) {
  const uaPub = unb64u(sub.keys.p256dh);
  const auth = unb64u(sub.keys.auth);
  const local = await crypto.subtle.generateKey({ name: "ECDH", namedCurve: "P-256" }, true, ["deriveBits"]);
  const asPub = new Uint8Array(await crypto.subtle.exportKey("raw", local.publicKey));
  const uaKey = await crypto.subtle.importKey("raw", uaPub, { name: "ECDH", namedCurve: "P-256" }, false, []);
  const shared = new Uint8Array(await crypto.subtle.deriveBits({ name: "ECDH", public: uaKey }, local.privateKey, 256));

  const prkKey = await hmac(auth, shared);
  const ikm = await hmac(prkKey, concat(enc.encode("WebPush: info\0"), uaPub, asPub, new Uint8Array([1])));
  const salt = crypto.getRandomValues(new Uint8Array(16));
  const prk = await hmac(salt, ikm);
  const cek = (await hmac(prk, concat(enc.encode("Content-Encoding: aes128gcm\0"), new Uint8Array([1])))).slice(0, 16);
  const nonce = (await hmac(prk, concat(enc.encode("Content-Encoding: nonce\0"), new Uint8Array([1])))).slice(0, 12);

  const aes = await crypto.subtle.importKey("raw", cek, "AES-GCM", false, ["encrypt"]);
  const ct = new Uint8Array(await crypto.subtle.encrypt({ name: "AES-GCM", iv: nonce }, aes, concat(enc.encode(text), new Uint8Array([2]))));
  const rs = new Uint8Array([0, 0, 16, 0]); // 4096
  return concat(salt, rs, new Uint8Array([asPub.length]), asPub, ct);
}

async function push(sub, data, v) {
  const body = await encryptPayload(sub, JSON.stringify(data));
  return fetch(sub.endpoint, {
    method: "POST",
    headers: {
      Authorization: await vapidAuth(sub.endpoint, v),
      "Content-Encoding": "aes128gcm",
      "Content-Type": "application/octet-stream",
      TTL: "43200",
      Urgency: "normal",
    },
    body,
  });
}

/* ---------- 구독 저장 ---------- */
const subKey = async (endpoint) => "s:" + b64u(await crypto.subtle.digest("SHA-256", enc.encode(endpoint))).slice(0, 32);
const cors = (req) => {
  const o = req.headers.get("Origin") || "";
  return {
    "Access-Control-Allow-Origin": o === ORIGIN || o.startsWith("http://localhost") ? o : ORIGIN,
    "Access-Control-Allow-Methods": "GET,POST,OPTIONS",
    "Access-Control-Allow-Headers": "Content-Type",
    "Content-Type": "application/json",
  };
};
const TOPIC = /^[a-z]{2,4}$/;

async function handle(req, env) {
  const url = new URL(req.url);
  const h = cors(req);
  if (req.method === "OPTIONS") return new Response(null, { headers: h });
  const json = (o, s = 200) => new Response(JSON.stringify(o), { status: s, headers: h });

  if (url.pathname === "/vapid") return json({ key: (await vapidKeys(env.SUBS)).pub });

  if (req.method === "POST" && (url.pathname === "/subscribe" || url.pathname === "/unsubscribe")) {
    let b;
    try { b = await req.json(); } catch { return json({ ok: false }, 400); }
    const sub = b && b.sub;
    if (!sub || typeof sub.endpoint !== "string" || !/^https:\/\//.test(sub.endpoint) || sub.endpoint.length > 1000) return json({ ok: false }, 400);
    const key = await subKey(sub.endpoint);
    if (url.pathname === "/unsubscribe") {
      await env.SUBS.delete(key);
      return json({ ok: true });
    }
    if (!sub.keys || !sub.keys.p256dh || !sub.keys.auth) return json({ ok: false }, 400);
    const topics = [...new Set((b.topics || []).filter((t) => typeof t === "string" && TOPIC.test(t)))].slice(0, 12);
    await env.SUBS.put(key, JSON.stringify({ sub: { endpoint: sub.endpoint, keys: { p256dh: sub.keys.p256dh, auth: sub.keys.auth } }, topics, t: Date.now() }));
    let hello = null;
    if (b.hello) {
      const v = await vapidKeys(env.SUBS);
      const r = await push(sub, { title: "KBO 라이브 알림이 켜졌어요", body: "새 소식과 팔로잉한 팀 경기 소식을 알려드릴게요 ⚾", url: SITE }, v).catch(() => null);
      hello = r ? r.status : 0; // 201·200이면 휴대폰 알림 서버(애플·구글)가 받아 줬다는 뜻
    }
    return json({ ok: true, topics, hello });
  }
  if (url.pathname === "/") return json({ ok: true, name: "KBO 라이브 알림 서버" });
  return json({ ok: false }, 404);
}

/* ---------- 5분마다: 새 알림 보내기 ---------- */
async function tick(env) {
  const r = await fetch(SITE + "data/push-events.json?t=" + Date.now(), { cf: { cacheTtl: 0 } });
  if (!r.ok) return;
  const events = ((await r.json()) || {}).events || [];
  const seen = (await env.SUBS.get("seen", "json")) || []; // 오래된 알림은 MAX_AGE_H로 걸러짐
  const now = Date.now();
  const fresh = events.filter((e) => !seen.includes(e.id) && now - Date.parse(e.t) < MAX_AGE_H * 3600e3);
  if (!fresh.length) return;
  await env.SUBS.put("seen", JSON.stringify([...seen, ...fresh.map((e) => e.id)].slice(-400)));

  const v = await vapidKeys(env.SUBS);
  const subs = [];
  let cursor;
  do {
    const l = await env.SUBS.list({ prefix: "s:", cursor });
    for (const k of l.keys) {
      const s = await env.SUBS.get(k.name, "json");
      if (s) subs.push([k.name, s]);
    }
    cursor = l.list_complete ? null : l.cursor;
  } while (cursor);

  for (const e of fresh.slice(-5)) {
    for (const [k, s] of subs) {
      if (!e.topics.some((t) => s.topics.includes(t))) continue;
      const res = await push(s.sub, { title: e.title, body: e.body, url: e.url || SITE }, v).catch(() => null);
      if (res && (res.status === 404 || res.status === 410)) await env.SUBS.delete(k); // 앱을 지웠거나 알림을 끈 휴대폰
    }
  }
}

export default {
  fetch: (req, env) => handle(req, env),
  scheduled: (_ev, env, ctx) => ctx.waitUntil(tick(env)),
};

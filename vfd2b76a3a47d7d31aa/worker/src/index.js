/**
 * LCK 라이브 알림 서버 (Cloudflare Worker)
 *
 * - 앱에서 '알림 켜기'를 누른 휴대폰의 구독 정보를 저장 (KV: SUBS)
 * - /live : LoL Esports에서 지금 경기 점수를 바로 받아 앱에 전달 (앱이 20초마다 확인)
 * - 2분마다 경기 시작·종료를 직접 확인하고, 사이트의 data/push-events.json을 확인해서, 새 알림이 있으면 구독한 휴대폰으로 보냄
 * - 알림 서명용 키(VAPID)는 처음 실행 때 서버가 직접 만들어 KV에 보관 (밖으로 나가지 않음)
 */
const SITE = "__SITE__";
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
const TOPIC = /^[a-z0-9]{2,4}$/;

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
    if (b.hello) {
      const v = await vapidKeys(env.SUBS);
      await push(sub, { title: "LCK 라이브 알림이 켜졌어요", body: "새 소식과 팔로잉한 팀 경기 소식을 알려드릴게요 🎮", url: SITE }, v).catch(() => {});
    }
    return json({ ok: true, topics });
  }
  if (url.pathname === "/log") return json({ ok: true, events: (await env.SUBS.get("log", "json")) || [] });
  if (url.pathname === "/live") {
    try { return new Response(JSON.stringify(await liveGames()), { headers: { ...h, "Cache-Control": "no-store" } }); }
    catch (e) { return json({ ok: false, error: String(e && e.message).slice(0, 80) }, 502); }
  }
  if (url.pathname === "/") return json({ ok: true, name: "LCK 라이브 알림 서버", last: await env.SUBS.get("last", "json") });
  return json({ ok: false }, 404);
}

/* ---------- 실시간 점수 (scripts/fetch_lol.py와 같은 규칙) ---------- */
const LOL = "https://esports-api.lolesports.com/persisted/gw/getSchedule?hl=ko-KR&leagueId=";
const LOL_KEY = "0TvQnueqKa5mxJntVWt0w4LpLfEkrV1Ta8rQBb9Z"; // lolesports.com 화면이 쓰는 공개 키
const LEAGUES = { "98767991310872058": "lck", "98767991325878492": "msi", "98767975604431411": "wor", "113464388705111224": "fst", "116838530616006090": "ewc", "116929044967296666": "kespa" };
const SLUGS = { lck: "lck", msi: "msi", worlds: "wor", first_stand: "fst", ewc_lol: "ewc", kespa_cup: "kespa" };
const COMPS = { cup: "LCK컵", msi: "MSI", wor: "롤드컵", fst: "퍼스트 스탠드", ewc: "EWC", kespa: "KeSPA컵" };
const TEAMS = { gen: "젠지", hle: "한화생명", t1: "T1", dk: "디플러스", kt: "kt", bro: "브리온", ns: "농심", bfx: "피어엑스", krx: "DRX", dns: "DN" };
const CODES = { GEN: "gen", HLE: "hle", T1: "t1", DK: "dk", KT: "kt", BRO: "bro", HJB: "bro", HBRO: "bro", NS: "ns", BFX: "bfx", FOX: "bfx", KRX: "krx", DRX: "krx", DNS: "dns", DNF: "dns" };
const NAMES = [["gen.g", "gen"], ["hanwha", "hle"], ["dplus", "dk"], ["rolster", "kt"], ["brion", "bro"], ["nongshim", "ns"], ["fearx", "bfx"], ["drx", "krx"], ["soopers", "dns"], ["dn ", "dns"]];
const FOREIGN = { FURIA: "fur", LLL: "loud", TLAW: "tl" };
const BLOCK = { Finals: "결승", Playoffs: "플레이오프", "Play-In": "플레이-인", "Play-Ins": "플레이-인" };
const STATE = { unstarted: "예정", inProgress: "진행", completed: "종료" };

function teamKey(t, names) {
  const c = (t.code || "").toUpperCase(), n = (t.name || "").toLowerCase();
  if (CODES[c]) return CODES[c];
  const m = NAMES.find(([k]) => n.includes(k));
  if (m) return m[1];
  if (!c || c === "TBD") return "";
  const k = FOREIGN[c] || c.toLowerCase().replace(/[^a-z0-9]/g, "");
  if (k) names[k] = { n: t.name || c, s: c };
  return k;
}

/** 앞뒤 하루 반 사이의 경기만 골라 앱이 쓰는 모양으로 바꿈 */
export function parseGames(events, now) {
  const teams = {}, games = [];
  const k0 = new Date(now + 9 * 3600e3), m0 = k0.getUTCMonth();
  const season = k0.getUTCFullYear() + (m0 === 11 || (m0 === 10 && k0.getUTCDate() >= 20) ? 1 : 0);
  for (const e of events || []) {
    const m = e.match, t = Date.parse(e.startTime);
    if (e.type !== "match" || !m || !(Math.abs(t - now) < 36 * 3600e3) || (m.teams || []).length !== 2) continue;
    const k = new Date(t + 9 * 3600e3).toISOString(), date = k.slice(0, 10);
    if (+date.slice(0, 4) !== season) continue;
    let comp = SLUGS[(e.league || {}).slug];
    if (!comp) continue;
    if (comp === "lck" && date.slice(5) < "03-15") comp = "cup";
    const names = {}, away = teamKey(m.teams[0], names), home = teamKey(m.teams[1], names);
    if (!away || !home) continue;
    Object.assign(teams, names);
    const w = m.teams.map((x) => (x.result && x.result.gameWins) || 0), state = STATE[e.state] || "예정";
    const g = { id: m.id, comp, date, time: k.slice(11, 16), away, home, state, as: w[0], hs: w[1], bo: (m.strategy && m.strategy.count) || 0, block: BLOCK[e.blockName] || e.blockName || "", start: t };
    if (state === "진행") g.inning = `${w[0] + w[1] + 1}세트`;
    games.push(g);
  }
  return { season, teams, games: games.sort((a, b) => a.start - b.start) };
}

let memo = null; // 같은 서버에서 15초 안에 또 물으면 다시 받지 않음
async function liveGames() {
  if (memo && Date.now() - memo.at < 15e3) return memo.data;
  const r = await fetch(LOL + Object.keys(LEAGUES).join("%2C"), {
    headers: { "x-api-key": LOL_KEY, "User-Agent": "Mozilla/5.0 (LCK Live personal fan page)" },
    cf: { cacheTtl: 15, cacheEverything: true },
  });
  if (!r.ok) throw new Error("lolesports " + r.status);
  const s = (((await r.json()) || {}).data || {}).schedule;
  if (!s || !Array.isArray(s.events)) throw new Error("lolesports 형식");
  const data = { ok: true, t: new Date(Date.now() + 9 * 3600e3).toISOString().slice(0, 19) + "+09:00", seen: s.events.length, ...parseGames(s.events, Date.now()) };
  memo = { at: Date.now(), data };
  return data;
}

/** 경기 시작·종료 알림 (scripts/notify.py와 같은 번호를 써서 두 번 가지 않음) */
export function gameEvents(live, seen, now) {
  const out = [];
  const nm = (k) => TEAMS[k] || (live.teams[k] || {}).s || k;
  for (const g of live.games) {
    const topics = [g.away, g.home].filter((k) => TEAMS[k]);
    if (!topics.length) continue;
    const a = nm(g.away), h = nm(g.home), add = (kind, title, body) => {
      if (!seen.includes(`${g.id}:${kind}`)) out.push({ id: `${g.id}:${kind}`, topics, title, body, url: SITE });
    };
    if (g.state === "진행" && now - g.start < 6 * 3600e3) add("start", `경기 시작 · ${a} vs ${h}`, `${COMPS[g.comp] || "LCK"} 경기가 시작됐어요.`);
    if (g.state === "종료" && now - g.start < 12 * 3600e3) add("end", `경기 종료 · ${a} ${g.as} : ${g.hs} ${h}`, g.as === g.hs ? "무승부" : `${g.as > g.hs ? a : h} 승리`);
  }
  return out;
}

/* ---------- 2분마다: 새 알림 보내기 ---------- */
async function tick(env) {
  const now = Date.now();
  const [events, live] = await Promise.all([
    fetch(SITE + "data/push-events.json?t=" + now, { cf: { cacheTtl: 0 } }).then(async (r) => (r.ok && (await r.json()).events) || []).catch(() => []),
    liveGames().catch(() => null),
  ]);
  const seen = (await env.SUBS.get("seen", "json")) || []; // 오래된 알림은 MAX_AGE_H로 걸러짐
  const games = live ? gameEvents(live, seen, now) : [];
  const fresh = [
    ...events.filter((e) => !seen.includes(e.id) && now - Date.parse(e.t) < MAX_AGE_H * 3600e3 && !games.some((g) => g.id === e.id)
      // 이미 끝난 경기의 늦은 '시작' 알림은 보내지 않음
      && !(e.id.endsWith(":start") && [...seen, ...games.map((g) => g.id)].includes(e.id.replace(":start", ":end")))),
    ...games,
  ];
  if (!fresh.length) return;
  await env.SUBS.put("seen", JSON.stringify([...seen, ...fresh.map((e) => e.id)].slice(-400)));

  if (games.length) { // 앱의 '받은 알림'에서 바로 볼 수 있게 경기 알림을 남김
    const t = new Date(now + 9 * 3600e3).toISOString().slice(0, 19) + "+09:00";
    const log = (await env.SUBS.get("log", "json")) || [];
    await env.SUBS.put("log", JSON.stringify([...log, ...games.map((g) => ({ ...g, t }))].slice(-60)));
  }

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

  let sent = 0;
  for (const e of fresh.slice(-8)) {
    for (const [k, s] of subs) {
      if (!e.topics.some((t) => s.topics.includes(t))) continue;
      const res = await push(s.sub, { title: e.title, body: e.body, url: e.url || SITE }, v).catch(() => null);
      if (res && res.ok) sent++;
      if (res && (res.status === 404 || res.status === 410)) await env.SUBS.delete(k); // 앱을 지웠거나 알림을 끈 휴대폰
    }
  }
  await env.SUBS.put("last", JSON.stringify({ t: new Date(now).toISOString(), events: fresh.length, phones: subs.length, sent }));
}

export default {
  fetch: (req, env) => handle(req, env),
  scheduled: (_ev, env, ctx) => ctx.waitUntil(tick(env)),
};

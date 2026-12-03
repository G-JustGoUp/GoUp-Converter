// GoUp Converter data collection (Cloudflare Worker + D1).
// Accepts anonymised JustGoUp session data that users choose to share from
// GoUp Converter, and stores it for improving the landing detection.
// Stored: the shared JSON and the day it arrived. Not stored: IP address,
// time of day, or anything else about the sender. Nobody can read data back
// through this Worker: only the owner, in the Cloudflare dashboard.
const MAX_BYTES = 65536;

export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    if (url.pathname !== "/share") {
      return new Response("GoUp Converter data collection\n", { status: 404 });
    }
    if (request.method !== "POST") {
      return new Response("POST only\n", { status: 405 });
    }
    const declared = Number(request.headers.get("content-length") || 0);
    if (declared > MAX_BYTES) {
      return new Response("too large\n", { status: 413 });
    }
    const text = await request.text();
    if (text.length > MAX_BYTES) {
      return new Response("too large\n", { status: 413 });
    }
    let data;
    try {
      data = JSON.parse(text);
    } catch {
      return new Response("not JSON\n", { status: 400 });
    }
    if (!valid(data)) {
      return new Response("not GoUp share data\n", { status: 422 });
    }
    await env.DB.prepare(
      "INSERT INTO shares (received, app, watch, sessions, body) VALUES (?1, ?2, ?3, ?4, ?5)"
    ).bind(new Date().toISOString().slice(0, 10), data.app, data.watch, data.sessions.length, text).run();
    return new Response("thank you\n", { status: 201 });
  },
};

// The shape GoUp Converter sends: {"format": "goup-share-1", "app": "1.0.4",
// "watch": "fenix7pro", "sessions": [{"attempts": [...], "events": [...]}, ...]}
function valid(d) {
  return d !== null && typeof d === "object"
    && d.format === "goup-share-1"
    && typeof d.app === "string" && d.app.length <= 16
    && typeof d.watch === "string" && d.watch.length <= 40
    && Array.isArray(d.sessions) && d.sessions.length > 0 && d.sessions.length <= 30
    && d.sessions.every((s) => s !== null && typeof s === "object"
      && Array.isArray(s.attempts) && Array.isArray(s.events));
}

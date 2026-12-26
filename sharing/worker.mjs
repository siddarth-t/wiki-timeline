// Optional Cloudflare Worker. The build is the only reader.
export default {
  async fetch(request, env) {
    const path = new URL(request.url).pathname;
    if (path === "/pending" && request.method === "GET") {
      if (!env.TIMELINE_QUEUE_TOKEN || request.headers.get("Authorization") !== "Bearer " + env.TIMELINE_QUEUE_TOKEN) {
        return new Response(null, { status: 403 });
      }
      const { results } = await env.DB.prepare(
        "SELECT id FROM suggestions WHERE updated >= unixepoch()-2592000 ORDER BY hits DESC, updated DESC, id LIMIT 100"
      ).all();
      return Response.json(results.map(r => r.id), { headers: { "Cache-Control": "no-store" } });
    }
    if (path !== "/suggest" || request.method !== "POST") return new Response(null, { status: 404 });
    if (!env.SITE_ORIGIN || request.headers.get("Origin") !== env.SITE_ORIGIN) return new Response(null, { status: 403 });
    const headers = { "Access-Control-Allow-Origin": env.SITE_ORIGIN, Vary: "Origin" };
    const size = Number(request.headers.get("Content-Length"));
    if (!Number.isInteger(size) || size < 2 || size > 13) return new Response(null, { status: 400, headers });
    const id = await request.text();
    if (!/^Q[1-9]\d{0,11}$/.test(id)) return new Response(null, { status: 400, headers });
    if (env.LIMITER && !(await env.LIMITER.limit({ key: request.headers.get("CF-Connecting-IP") || "unknown" })).success) {
      return new Response(null, { status: 429, headers });
    }
    await env.DB.batch([
      env.DB.prepare("DELETE FROM suggestions WHERE updated < unixepoch()-2592000"),
      env.DB.prepare("INSERT INTO suggestions VALUES (?,unixepoch(),1) ON CONFLICT(id) DO UPDATE SET updated=unixepoch(),hits=min(hits+1,1000)").bind(id),
      env.DB.prepare("DELETE FROM suggestions WHERE id IN (SELECT id FROM suggestions ORDER BY updated DESC,id LIMIT -1 OFFSET 1000)")
    ]);
    return new Response(null, { status: 204, headers });
  }
};

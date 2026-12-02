import links from "./links.json";

// /go/<slug>  -> 쿠팡 링크로 302 리다이렉트, 클릭 수를 KV에 집계
// /stats      -> ?key=<STATS_KEY> 로 슬러그별 클릭 수 조회
export default {
  async fetch(req, env, ctx) {
    const url = new URL(req.url);
    const m = url.pathname.match(/^\/go\/([\w-]+)\/?$/);
    if (m) {
      const target = links[m[1]];
      if (!target) return new Response("Not found", { status: 404 });
      if (env.CLICKS) {
        ctx.waitUntil((async () => {
          const k = `clicks:${m[1]}`;
          const n = parseInt((await env.CLICKS.get(k)) || "0", 10);
          await env.CLICKS.put(k, String(n + 1));
        })());
      }
      return Response.redirect(target, 302);
    }
    if (url.pathname === "/stats" && env.STATS_KEY && url.searchParams.get("key") === env.STATS_KEY && env.CLICKS) {
      const out = {};
      for (const slug of Object.keys(links)) out[slug] = parseInt((await env.CLICKS.get(`clicks:${slug}`)) || "0", 10);
      return Response.json(out);
    }
    return new Response("ok");
  },
};

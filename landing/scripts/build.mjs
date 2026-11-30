// episodes.json -> site/index.html, site/e/<slug>/index.html, worker/src/links.json
import { readFileSync, writeFileSync, mkdirSync } from "node:fs";
const d = JSON.parse(readFileSync("episodes.json", "utf8"));
const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
const css = `body{font-family:system-ui,sans-serif;max-width:560px;margin:0 auto;padding:24px 16px;line-height:1.6;color:#222}
a.btn{display:block;text-align:center;background:#e44d26;color:#fff;padding:14px;border-radius:10px;text-decoration:none;font-weight:700;margin:16px 0}
li{margin:12px 0}small{color:#666}`;
const page = (title, body) => `<!doctype html><html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>${esc(title)}</title><style>${css}</style></head><body>${body}<hr><small>${esc(d.disclosure)}</small></body></html>`;
const go = (s) => `${d.workerBase}/go/${encodeURIComponent(s)}`;

mkdirSync("site", { recursive: true });
writeFileSync("site/index.html", page(d.siteName, `<h1>${esc(d.siteName)}</h1><ul>${d.episodes.map((e) => `<li><a href="/e/${e.slug}/">${esc(e.title)}</a></li>`).join("")}</ul>`));
for (const e of d.episodes) {
  mkdirSync(`site/e/${e.slug}`, { recursive: true });
  writeFileSync(`site/e/${e.slug}/index.html`, page(e.title, `<h1>${esc(e.title)}</h1><p>${esc(e.summary)}</p><a class="btn" rel="sponsored nofollow" href="${go(e.slug)}">관련 제품 보러가기</a>`));
}
writeFileSync("worker/src/links.json", JSON.stringify(Object.fromEntries(d.episodes.map((e) => [e.slug, e.coupang])), null, 2));
console.log(`built ${d.episodes.length} episode(s)`);

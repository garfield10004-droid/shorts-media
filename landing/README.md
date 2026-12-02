# shorts-media
쇼츠 에피소드 → 랜딩 페이지(Cloudflare Pages) → 쿠팡 파트너스 링크(Cloudflare Workers, 클릭 집계)

## 사용법
1. `episodes.json`에 에피소드(slug, title, summary, 쿠팡 파트너스 링크)를 추가
2. `npm run build` — `site/`와 `worker/src/links.json` 생성
3. 최초 1회: `npx wrangler login`, `npx wrangler kv namespace create CLICKS` → id를 `worker/wrangler.toml`에 입력
4. `npm run deploy:worker` → 출력된 주소를 `episodes.json`의 `workerBase`에 입력 후 다시 build
5. `npm run deploy:pages`
6. 클릭 통계: `npx wrangler secret put STATS_KEY -c worker/wrangler.toml` 후 `<workerBase>/stats?key=...`

쿠팡 파트너스 고지 문구는 모든 페이지 하단에 자동 삽입됩니다.

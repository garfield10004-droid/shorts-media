# 상품 사진 슬라이드 쇼츠

`products/<상품ID>/` 폴더에 사진(png/jpg/jpeg/webp, 최대 6장, 이름순)과 `info.json`을 넣는다.

```json
{"name": "상품명", "price": 12900, "link": "https://link.coupang.com/a/..."}
```

- `price`, `link`는 생략 가능(`link`가 없으면 설명란에 링크 줄이 빠지니 파트너스 단축 링크를 넣을 것).
- 실행: `python run.py --product <상품ID> [--dry] [--no-upload]`
- 쿠팡 페이지에는 접속하지 않는다. 사진은 직접 저장해 올린 것만 쓴다(판매자 영상 사용 안 함).

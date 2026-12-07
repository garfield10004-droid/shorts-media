# 상품 사진 슬라이드 쇼츠

`products/<상품ID>/` 폴더에 사진(png/jpg/jpeg/webp, 최대 6장, 이름순)과 `info.json`을 넣는다.

```json
{"name": "상품명", "price": 12900, "link": "https://link.coupang.com/a/..."}
```

- `price`, `link`는 생략 가능(`link`가 없으면 설명란에 링크 줄이 빠지니 파트너스 단축 링크를 넣을 것).
- 실행: `python run.py --product <상품ID> [--dry] [--no-upload]`
- 쿠팡 페이지에는 접속하지 않는다. 사진은 직접 저장해 올린 것만 쓴다(판매자 영상 사용 안 함).

## 배경 지우기(선택)
`info.json` 에 `"cutout": true` 를 넣으면 사진 배경을 지우고 밝은 그라데이션 위에 얹는다.
PC에서 한 번만 `pip install "rembg[cpu]"` 설치(첫 실행 때 모델 파일 약 수백 MB~1GB를 내려받음). 모델은 기본 `isnet-general-use`(`info.json` 의 `cutout_model` 로 변경). rembg 기본 모델(bria)은 비상업용 라이선스라 쓰지 않는다. 결과는 `_cutout/<모델>/` 에 저장돼 재사용된다.
배경을 지워도 판매자 사진의 저작권, 상품 자체의 상표·로고 문제는 그대로다.

## 깃에 올리지 않는 것
사진(`png/jpg/jpeg/webp/jfif/avif`)과 `_cutout/`, `_excluded/` 는 `.gitignore` 로 제외된다(판매자 저작물).

## 사진 자동 저장
상품 페이지에서 읽은 사진 주소로 받는다(쿠팡 이미지 서버 `https://*.coupangcdn.com` 만 허용):
`python tools/download_images.py <상품번호> <사진주소> [<사진주소> ...]` → `products/<상품번호>/01.jpg ...` (최대 6장).

# 해외 리셀 통합 프로그램 (큐텐 재팬·쇼피·아마존 미국)

쿠팡·네이버 상품을 큐텐 재팬, 쇼피(한국 셀러 KRSC), 아마존 미국에 올리고, 주문이 들어오면 국내에서 사서 보내는 일을
**한 프로그램**에서 세 흐름으로 처리합니다.

| 메뉴 | 한 번에 하는 일 |
|---|---|
| 1) 상품 수집 + 등록 | 쿠팡·네이버 링크(또는 쿠팡 검색어) → 상품명·가격·사진·옵션 읽기 → 등록가 계산 → 큐텐·쇼피·아마존 등록 |
| 2) 주문 수집 + 국내 주문 | 큐텐·쇼피·아마존 새 주문 → `주문관리.xlsx` 에 추가 → 쿠팡·네이버 **장바구니에 담고 장바구니를 열어 둠**. 결제는 지니 님이 직접 |
| 3) 도착 → 발송 처리 + 구매확정 | 표의 `도착` 칸에 O 를 적은 주문 → 큐텐·쇼피·아마존 발송 처리(쇼피는 송장 PDF 저장) → 산 곳에서 구매확정 |

`--live` 를 붙이지 않으면(메뉴에서 "실제로 할까요?"에 그냥 Enter) **시험**만 합니다. 마켓·쇼핑몰에 아무것도 보내지
않고 할 일만 보여 줘요.

## 처음 한 번 (지니 님 PC)

```bash
pip install -r resale/requirements.txt
playwright install chrome
python resale/run.py collect 상품목록.xlsx https://www.coupang.com/vp/products/...   # 크롬이 열리면 쿠팡·네이버에 로그인
```

로그인은 `resale/state/chrome-profile` 에 남아서 다음부터는 다시 안 해도 돼요. 쿠팡·네이버는 클라우드 접속을
막기 때문에 수집·장바구니·구매확정은 PC 에서 돌립니다.

## 실행

```bash
python resale/run.py            # 메뉴
python resale/run.py register 링크1 링크2 [--file links.txt] [--search 검색어] [--translate] [--live]
python resale/run.py orders [--live]                        # 마켓 키가 있으면 실제 주문을 읽음
python resale/run.py orders --sample resale/sample_orders.json  # 키 없이 시험 (out/시험_주문관리.xlsx)
python resale/run.py ship [--live]
python resale/run.py price 상품목록.xlsx                     # 등록가·이익 표
python resale/run.py amazon-find [--sku K001] [--save]      # 아마존 상품 번호(ASIN) 찾기
```

기본 파일은 `resale/상품목록.xlsx`, `resale/주문관리.xlsx` 이고 `settings.json` 의 `files` 에서 바꿀 수 있어요.
지니 님의 `해외리셀_등록가격표.xlsx` 를 그대로 상품목록으로 써도 됩니다(`설정`·`가격표`·`상품목록` 시트를 읽음).

## 가격

엑셀 `설정` 시트와 같은 식이에요(시트 값이 있으면 시트를 따름).

- 원가 = 국내가 + 국내 배송비(스위치가 1일 때만, 기본 0) + 포장·집하지 발송비 + 마켓 배송비(무게별) + 건당 고정비
- 등록가 = 원가 × (1 + 마진 30%) ÷ (1 − 수수료) ÷ 환율 → 올림 단위로 올림
- 경쟁가에 맞추지 않고 이 가격으로 등록해 두고 기다리는 방식

## 주문관리표에서 지니 님이 적는 칸 (노란색)

- `도착`: 물건이 오면 O. 한 주문의 상품이 모두 O 여야 발송 처리해요(구매확정은 도착한 상품마다 바로).
- `송장번호`: 큐텐은 QSM 에서 Qxpress 라벨을 출력한 뒤, 아마존은 우체국 등으로 보낸 뒤 번호를 적어 주세요
  (쇼피는 프로그램이 받아 와서 PDF 로 저장).
- `국내 주문번호`: 적어 두면 구매확정 때 그 주문을 정확히 찾아요. 비어 있으면 상품명으로 찾습니다.

발송 흐름: 주문마다 마켓 라벨(쇼피 송장 / 큐텐 바코드 라벨)을 붙여 따로 포장 → 박스에 모아 집하지(쇼피 집하지,
큐텐 인천 Qxpress 센터)로 보냄.

## 키 넣는 곳

`resale/settings.example.json` 을 `resale/settings.json` 으로 복사해 PC 에서만 채워요(저장소에는 안 올라감).
환경변수로도 됩니다: `QOO10_API_KEY`, `QOO10_USER_ID`, `QOO10_PASSWORD`, `SHOPEE_PARTNER_ID`, `SHOPEE_PARTNER_KEY` 등.

- 큐텐: QSM 에서 API 키 신청 → settings 에 api_key·아이디·비밀번호 → `python resale/run.py qoo10-key` → `qoo10-lookup`
- 쇼피: 오픈 플랫폼 앱 → partner_id·key → `shopee-auth-url` 로 승인 → `shopee-token CODE` → `shopee-lookup`
- 아마존: 셀러센트럴 → 앱 및 서비스 → 앱 개발(SP-API 개발자 등록) → 앱의 client_id·client_secret, 셀러
  인증으로 받은 refresh_token, 셀러 ID(merchant token)를 settings 의 `amazon` 에 넣기. 역할은 상품 등록,
  재고·주문 추적이 필요해요.
- 번역(선택): `ant auth login` 또는 `ANTHROPIC_API_KEY`. 없으면 제목을 비워 두고 엑셀에서 직접 적으면 돼요.

## 아마존 미국

- 새 상품 페이지를 만들지 않고, 이미 아마존에 있는 같은 상품(ASIN)에 판매자로 붙는 방식이에요. 상품목록의
  `아마존 ASIN` 칸을 채워야 올라가요(`amazon-find --save` 가 첫 후보를 적어 주니 용량·구성만 확인).
- 가격은 `설정` 시트의 `아마존 미국` 칸(수수료 15%, 건당 4,650원, 무게별 배송비)을 그대로 써요.
- 등록 제한: 화장품(Beauty)·식품(Grocery)은 카테고리 승인이 필요할 수 있고, 일부 브랜드는 제조사·총판 세금계산서를
  요구해요(쿠팡 영수증은 안 받음). 식품은 FDA 시설 등록과 사전 통지, 화장품은 MoCRA 규정 대상입니다.

## 나중에 바꿔 끼우기 (중국·미국 → 한국 구매대행)

`autolist/registry.py` 의 `SOURCES`(사는 곳)와 `MARKETS`(파는 곳)만 늘리면 같은 세 흐름이 돌아가게 짜 두었어요.
타오바오·1688·아마존을 소싱처로, 쿠팡 윙·스마트스토어를 판매처로 넣는 식이고, 원화가 아닌 가격은
`settings.json` 의 `source_rates`(예: `{"CNY": 190, "USD": 1330}`)로 바꿔 계산합니다.

## 주의

- 사진은 가능하면 브랜드 공식 이미지를 쓰세요(쇼핑몰 사진은 판매자 저작물일 수 있음).
- 결제는 프로그램이 하지 않습니다. 장바구니까지만 담아요.
- 아직 실제 마켓에서 확인하지 못한 부분: 큐텐 상품 등록·주문 조회 칸 이름, 쇼피 글로벌 상품 가격 통화와 카테고리 속성,
  배송 방식 번호, 아마존 운송사 코드(Other)와 등록 응답, 쿠팡·네이버 버튼 위치. 셀러 가입 후 첫 상품 1개로 시험하고 고칩니다.

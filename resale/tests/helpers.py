import json

import openpyxl


def make_price_book(path, products=()):
    """지니 님 '해외리셀_등록가격표.xlsx' 의 설정 시트와 같은 모양."""
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "설정"
    rows = [
        ("설정", None, None, None), ("항목", "큐텐 재팬", "쇼피 싱가포르", "아마존 미국"),
        ("통화", "JPY", "SGD", "USD"), ("환율 (현지 1단위 = 원)", 8.2222, 1026.44, 1327.7),
        ("판매 수수료율", 0.12, 0.15, 0.15), ("건당 고정비 (원)", 0, 0, 4650),
        ("배송비 500g 이하 (원)", 6002.206, 3000, 3000), ("배송비 500g~1kg (원)", 7687.757, 4500, 5000),
        ("배송비 1kg 초과 (원)", 8304.422, 6500, 8000), ("등록가 올림 단위", 10, 0.1, 0.1), (None,),
        ("주문당 포장·집하지 발송비 (원, 15~17행으로 계산)", 1800), ("기본 마진율 (원가에 붙이는 %)", 0.3),
        ("국내 배송비 반영 (0=안 넣음, 1=넣음)", 0),
    ]
    for r in rows:
        ws.append(list(r))
    lst = wb.create_sheet("상품목록")
    lst.append(["sku", "상품명(한국어)", "등록 제목(영어)", "등록 제목(일본어)", "분류", "국내 구매 링크", "국내가(원)",
                "무게(g)", "대표 사진 링크", "큐텐 올리기(Y/N)", "쇼피 올리기(Y/N)"])
    for p in products:
        lst.append(p)
    wb.save(path)
    return path


class Resp:
    def __init__(self, data=None, content=b"", ctype="application/json", status=200):
        self.data, self.content, self.status_code = data, content, status
        self.headers = {"Content-Type": ctype}
        self.text = json.dumps(data) if data is not None else ""

    def json(self):
        if self.data is None:
            raise ValueError
        return self.data

    def raise_for_status(self):
        pass


class FakeSession:
    """경로별 응답을 차례로 돌려주고 요청을 기록한다."""

    def __init__(self, routes):
        self.routes = {k: list(v) if isinstance(v, list) else [v] for k, v in routes.items()}
        self.calls = []

    def _pick(self, url):
        for k, v in self.routes.items():
            if k in url:
                return v.pop(0) if len(v) > 1 else v[0]
        raise AssertionError(f"예상 못 한 요청 {url}")

    def get(self, url, params=None, headers=None, timeout=None):
        self.calls.append(("GET", url, params, headers))
        return self._pick(url)

    def request(self, method, url, params=None, data=None, headers=None, timeout=None):
        self.calls.append((method, url, params, data, headers))
        return self._pick(url)

    def post(self, url, data=None, headers=None, timeout=None):
        self.calls.append(("POST", url, data, headers))
        return self._pick(url)

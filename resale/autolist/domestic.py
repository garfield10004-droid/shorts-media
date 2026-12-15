"""지니 님 PC 의 크롬으로 쿠팡·네이버에서 하는 일.

- 장바구니 담기: 상품 페이지에서 옵션·수량을 고르고 '장바구니'를 누른다. 결제는 하지 않는다.
  다 담고 나면 장바구니 화면을 열어 두고, 지니 님이 확인한 뒤 직접 결제한다.
- 구매확정: 주문 목록에서 해당 주문을 찾아 '구매확정'을 누른다. 못 찾으면 화면을 열어 둔 채 '직접 확인'으로 남긴다.

크롬 프로필(state/chrome-profile)에 쿠팡·네이버 로그인을 한 번 해 두면 다음부터 그대로 쓴다.
사이트 화면이 바뀌면 버튼을 못 찾을 수 있다. 그때는 결과 칸에 '직접 …'으로 남기고 넘어간다.
"""
from __future__ import annotations

from .orders import site_of
from .registry import SOURCES

CART = {k: v["cart"] for k, v in SOURCES.items()}
ORDER_LIST = {k: v["orders"] for k, v in SOURCES.items()}


class Buyer:
    """Playwright 로 크롬을 띄운다(지니 님 PC 에서만)."""

    def __init__(self, profile_dir: str, headless: bool = False):
        from playwright.sync_api import sync_playwright
        self._pw = sync_playwright().start()
        self.ctx = self._pw.chromium.launch_persistent_context(profile_dir, channel="chrome", headless=headless,
                                                               locale="ko-KR")
        self.page = self.ctx.pages[0] if self.ctx.pages else self.ctx.new_page()

    def close(self, keep_open: bool = False):
        if keep_open:
            input("크롬에서 확인·결제를 마치면 여기서 Enter 를 눌러 주세요…")
        self.ctx.close()
        self._pw.stop()

    # ------------------------------------------------------------ 공통
    def _click_text(self, *texts, timeout=4000) -> bool:
        for t in texts:
            loc = self.page.get_by_role("button", name=t)
            if loc.count() == 0:
                loc = self.page.get_by_text(t, exact=True)
            if loc.count():
                try:
                    loc.first.click(timeout=timeout)
                    return True
                except Exception:
                    continue
        return False

    def _choose_option(self, option: str) -> bool:
        if not option:
            return True
        for sel in self.page.locator("select").all():
            for o in sel.locator("option").all():
                if option in (o.inner_text() or ""):
                    sel.select_option(label=o.inner_text())
                    return True
        self._click_text("옵션 선택", "선택하세요")
        loc = self.page.get_by_text(option)
        if loc.count():
            loc.first.click()
            return True
        return False

    def _set_qty(self, qty: int):
        if qty <= 1:
            return
        for css in ("input.prod-quantity__input", "input[name='quantity']", "input[title*='수량']",
                    "input[aria-label*='수량']"):
            loc = self.page.locator(css)
            if loc.count():
                loc.first.fill(str(qty))
                return
        for _ in range(qty - 1):
            if not self._click_text("수량 증가", "+", timeout=1500):
                break

    # ------------------------------------------------------------ 장바구니
    def add_to_cart(self, url: str, qty: int = 1, option: str = "") -> str:
        self.page.goto(url, wait_until="domcontentloaded")
        self.page.wait_for_timeout(1500)
        if not self._choose_option(option):
            return f"직접 담기 필요: 옵션 '{option}' 을 못 찾음"
        self._set_qty(int(qty or 1))
        if not self._click_text("장바구니 담기", "장바구니"):
            return "직접 담기 필요: 장바구니 버튼을 못 찾음(로그인·품절 확인)"
        self.page.wait_for_timeout(1200)
        self._click_text("계속 쇼핑하기", "쇼핑 계속하기", "닫기", timeout=1500)
        return "장바구니 담음"

    def open_cart(self, site: str):
        if site in CART:
            self.page = self.ctx.new_page()
            self.page.goto(CART[site], wait_until="domcontentloaded")

    # ------------------------------------------------------------ 구매확정
    def confirm_purchase(self, site: str, find_text: str) -> str:
        if site not in ORDER_LIST:
            return "직접 확인 필요: 등록된 소싱처가 아님"
        self.page.goto(ORDER_LIST[site], wait_until="domcontentloaded")
        self.page.wait_for_timeout(2000)
        box = self.page.locator("li, tr, div").filter(has_text=find_text).filter(has_text="구매확정")
        if box.count() == 0:
            return f"직접 확인 필요: 주문 목록에서 '{find_text[:20]}' 를 못 찾음"
        self.page.once("dialog", lambda d: d.accept())
        target = box.last.get_by_text("구매확정", exact=True)
        try:
            target.first.click(timeout=4000)
            self.page.wait_for_timeout(800)
            self._click_text("구매확정", "확인", timeout=2500)  # 확인 창
            return "구매확정 완료"
        except Exception as e:
            return f"직접 확인 필요: 구매확정 버튼 오류({e.__class__.__name__})"


class FakeBuyer:
    """시험용: 실제로 아무것도 누르지 않고 할 일만 기록한다."""

    def __init__(self, *a, **k):
        self.log = []

    def add_to_cart(self, url, qty=1, option=""):
        self.log.append(("cart", url, qty, option))
        return "시험: 장바구니에 담을 예정"

    def open_cart(self, site):
        self.log.append(("open_cart", site))

    def confirm_purchase(self, site, find_text):
        self.log.append(("confirm", site, find_text))
        return "시험: 구매확정 예정"

    def close(self, keep_open=False):
        pass


__all__ = ["Buyer", "FakeBuyer", "site_of"]

"""実質価格・利益・送料無料になる個数の計算。

判断の流れ（2026-12-27 井上さん確認）
  1. ECのポイント差引後の実質価格。確認済み（confirmed）のポイントだけを引く
  2. 買取価格との差額
  3. 着払い・送料無料の条件を満たす店と個数
  4. 1個500円以上かつ利益率3%以上なら利益商品

利益率の分母は、クーポン後の仕入商品代金（2026-12-15 統合指示）。
わからない費用は0円にせず「未確認」として残す。
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from decimal import Decimal, ROUND_FLOOR

MIN_PROFIT = 500
MIN_RATE = Decimal("0.03")
SEARCH_MAX = 200  # 個数を探す上限


def _floor(x) -> int:
    return int(Decimal(x).to_integral_value(rounding=ROUND_FLOOR))


@dataclass
class Point:
    """ポイント1種類。cap は付与上限、used は同じ上限をすでに使った分。

    cap=None は「上限なしと確認済み」ではなく「上限不明」。cap_known=True で上限なしを明示する。
    """
    name: str
    rate: Decimal = Decimal(0)      # 0.05 = 5%
    base: str = "税込"               # 税込 / 税抜（楽天は税抜が基準）
    tax: Decimal = Decimal("0.10")
    per_unit: int | None = None     # 固定額（Qoo10などの実ポイント）。rate より優先
    cap: int | None = None
    used: int = 0
    cap_known: bool = False
    confirmed: bool = False         # 本人の画面などで付与条件を確認済みか

    def amount(self, unit_price: int, qty: int) -> int:
        if self.per_unit is not None:
            pt = self.per_unit * qty
        else:
            total = Decimal(unit_price * qty)
            if self.base == "税抜":
                total = Decimal(_floor(total / (1 + self.tax)))
            pt = _floor(total * self.rate)
        if self.cap is not None:
            pt = min(pt, max(0, self.cap - self.used))
        return pt


# 上限の初期値。キャンペーンは変わるため、日ごとに画面で確認した値で上書きする
def yahoo_sunday(rate="0.05", **kw) -> Point:
    return Point("Yahoo!日曜特典", Decimal(rate), cap=3000, **kw)


def yahoo_lyp(rate="0.02", cap=None, **kw) -> Point:
    return Point("LYPプレミアム特典", Decimal(rate), cap=cap, **kw)


def rakuten(multiplier=5, cap=None, **kw) -> Point:
    return Point(f"楽天{multiplier}倍", Decimal(multiplier) / 100, base="税抜", cap=cap, **kw)


def qoo10(points: int, **kw) -> Point:
    return Point("Qoo10実ポイント", per_unit=points, cap_known=True, **kw)


@dataclass
class Shop:
    """買取店の送料無料（着払い）条件。None は条件不明。"""
    name: str
    min_items: int | None = None
    min_total: int | None = None
    max_size: int | None = None
    notes: str = ""

    def free_qty(self, buy_price: int) -> int | None:
        if self.min_items is None and self.min_total is None:
            return None
        return max(self.min_items or 1, math.ceil((self.min_total or 0) / buy_price))


SHOPS = {
    "買取商店": Shop("買取商店", 5, 100_000, 160, "ヤマト/佐川の着払い・承認当日発送"),
}


@dataclass
class Deal:
    name: str
    jan: str
    price: int                       # 税込・クーポン前
    buy_price: int
    shop: str | None = None
    coupon: int = 0                  # 1個あたり
    inbound: int | None = None       # 仕入送料（1注文あたり）。None=未確認
    outbound: int | None = None      # 送料無料にならないときの発送費（1回あたり）。None=未確認
    points: list[Point] = field(default_factory=list)
    max_qty: int | None = None       # 購入上限と買取受付数の小さい方。None=未確認

    @property
    def unit_cost(self) -> int:
        return self.price - self.coupon


def split(d: Deal, qty: int) -> dict:
    """qty個のときの内訳。発送費は含めない。"""
    pts = {p.name: p.amount(d.unit_cost, qty) for p in d.points if p.confirmed}
    skipped = {p.name: p.amount(d.unit_cost, qty) for p in d.points if not p.confirmed}
    goods = d.unit_cost * qty
    pt = sum(pts.values())
    gross = d.buy_price * qty - goods - (d.inbound or 0) + pt
    return {"qty": qty, "goods": goods, "points": pts, "unconfirmed_points": skipped,
            "effective_unit": Decimal(goods - pt) / qty, "profit": gross,
            "unit_profit": Decimal(gross) / qty, "rate": Decimal(gross) / goods if goods else Decimal(0)}


def passes(r: dict) -> bool:
    return r["unit_profit"] >= MIN_PROFIT and r["rate"] >= MIN_RATE


def evaluate(d: Deal, shops: dict[str, Shop] = SHOPS) -> dict:
    """1個の損益、送料無料になる個数での損益、判定、未確認事項を返す。"""
    one = split(d, 1)
    unknown = []
    if d.inbound is None:
        unknown.append("仕入送料")
    if d.max_qty is None:
        unknown.append("購入上限・買取受付数")
    for p in d.points:
        if not p.confirmed:
            unknown.append(f"{p.name}の付与条件（未加算）")
        elif p.cap is None and not p.cap_known:
            unknown.append(f"{p.name}の付与上限")

    shop = shops.get(d.shop or "")
    if shop is None:
        unknown.append("買取店名" if not d.shop else f"{d.shop}の送料無料条件")
    elif shop.max_size:
        unknown.append(f"梱包サイズ（{shop.max_size}以内か）")

    free = shop.free_qty(d.buy_price) if shop else None
    at_free = split(d, free) if free else None
    # 発送費を自己負担する場合の1個での手残り
    solo = None if d.outbound is None else one["profit"] - d.outbound
    if d.outbound is None:
        unknown.append("発送費（送料無料にならない場合）")

    limit = min(d.max_qty or SEARCH_MAX, SEARCH_MAX)
    # ポイントが上限に達すると1個あたりの利益は下がる。基準を保てる最大個数を出す
    keep = 0
    for n in range(1, limit + 1):
        if passes(split(d, n)):
            keep = n
    if not passes(one):
        verdict = "対象外"
    elif free and d.max_qty is not None and free > d.max_qty:
        verdict = "送料無料に届かない"
    elif at_free and not passes(at_free):
        verdict = "個数を増やすと基準割れ"
    elif at_free:
        verdict = "利益商品"
    else:
        verdict = "利益商品（送料条件は未確認）"
    return {"deal": d, "one": one, "free_qty": free, "at_free": at_free, "solo_after_shipping": solo,
            "max_pass_qty": keep, "max_pass_is_limit": keep == limit, "verdict": verdict, "unknown": unknown}

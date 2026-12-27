import unittest
from decimal import Decimal

from arbitrage import kaitorix_api
from arbitrage.match import CHECK, NG, OK, compare, valid_jan
from arbitrage.profit import Deal, Point, evaluate, qoo10, rakuten, split, yahoo_lyp, yahoo_sunday
from arbitrage.run import parse_points, process, to_markdown

C = dict(confirmed=True)


class Points(unittest.TestCase):
    def test_rakuten_uses_price_without_tax(self):
        self.assertEqual(rakuten(5, **C).amount(4488, 1), 204)   # 4,080円×5%

    def test_yahoo_sunday_cap(self):
        p = yahoo_sunday(**C)
        self.assertEqual(p.amount(50000, 1), 2500)
        self.assertEqual(p.amount(50000, 2), 3000)

    def test_used_cap_is_subtracted(self):
        self.assertEqual(yahoo_sunday(used=2800, **C).amount(50000, 1), 200)
        self.assertEqual(yahoo_sunday(used=9999, **C).amount(50000, 1), 0)

    def test_lyp_is_capped_separately(self):
        d = Deal("x", "", 100000, 110000, points=[yahoo_sunday(**C), yahoo_lyp(cap=1500, **C)])
        self.assertEqual(split(d, 1)["points"], {"Yahoo!日曜特典": 3000, "LYPプレミアム特典": 1500})

    def test_qoo10_actual_points(self):
        self.assertEqual(qoo10(350, **C).amount(9999, 3), 1050)

    def test_unconfirmed_points_are_not_added(self):
        d = Deal("x", "", 10000, 10400, points=[rakuten(5)])
        r = evaluate(d)
        self.assertEqual(r["one"]["profit"], 400)
        self.assertEqual(r["verdict"], "対象外")
        self.assertIn("楽天5倍の付与条件（未加算）", r["unknown"])


class Judge(unittest.TestCase):
    def test_thresholds(self):
        ok = lambda s, b: evaluate(Deal("x", "", s, b))["verdict"].startswith("利益商品")
        self.assertTrue(ok(10000, 10500))
        self.assertFalse(ok(10000, 10499))
        self.assertTrue(ok(100000, 103000))
        self.assertFalse(ok(100000, 102999))

    def test_free_shipping_quantity(self):
        q = lambda b: evaluate(Deal("x", "", 1, b, shop="買取商店"))["free_qty"]
        self.assertEqual(q(4800), 21)     # 100,800円
        self.assertEqual(q(15000), 7)     # 105,000円
        self.assertEqual(q(50000), 5)     # 金額は2個で届くが5点必要
        self.assertEqual(q(20000), 5)     # ちょうど10万円

    def test_muse_splatoon(self):
        d = Deal("スプラトゥーン レイダース", "4902370554359", 4488, 4800, "買取商店", outbound=600, points=[rakuten(5, **C)])
        r = evaluate(d)
        self.assertEqual((r["one"]["profit"], r["free_qty"], r["at_free"]["profit"]), (516, 21, 10836))
        self.assertEqual(r["solo_after_shipping"], -84)
        self.assertEqual(r["verdict"], "利益商品")

    def test_quantity_limit_blocks_free_shipping(self):
        r = evaluate(Deal("x", "", 4488, 5500, "買取商店", max_qty=10))
        self.assertEqual(r["verdict"], "送料無料に届かない")

    def test_point_cap_breaks_profit_at_quantity(self):
        # 1個目は基準を満たすが、上限3,000ptに達するため5個では割れる
        r = evaluate(Deal("x", "", 50000, 49500, "買取商店", points=[yahoo_sunday(**C)]))
        self.assertEqual(r["one"]["profit"], 2000)
        self.assertEqual(r["verdict"], "個数を増やすと基準割れ")
        self.assertEqual(r["max_pass_qty"], 1)

    def test_unknown_shop_is_reported(self):
        r = evaluate(Deal("x", "", 12044, 15000))
        self.assertIsNone(r["free_qty"])
        self.assertIn("買取店名", r["unknown"])
        self.assertEqual(r["verdict"], "利益商品（送料条件は未確認）")


class Match(unittest.TestCase):
    J = "4521329427782"

    def m(self, a, b, ja=J, jb=J, pa=None, pb=None):
        return compare({"jan": ja, "name": a, "price": pa}, {"jan": jb, "name": b, "price": pb})[0]

    def test_jan(self):
        self.assertTrue(valid_jan("4902370554359"))
        self.assertFalse(valid_jan("4902370554358"))
        self.assertEqual(self.m("A", "A", jb="4902370554359"), NG)
        self.assertEqual(self.m("A", "A", jb=""), CHECK)

    def test_pack_vs_box(self):
        self.assertEqual(self.m("【5パック】ホワイトフレア 拡張パック(カード7枚入り×5パックセット)", "拡張パック ホワイトフレア BOX"), NG)
        self.assertEqual(self.m("ホワイトフレア BOX 30パック入り", "拡張パック ホワイトフレア BOX"), OK)

    def test_carton(self):
        self.assertEqual(self.m("ウイスキー 700ml カートン付", "ウイスキー 700ml"), CHECK)
        self.assertEqual(self.m("カード 1カートン", "カード BOX"), NG)

    def test_capacity_color_model(self):
        self.assertEqual(self.m("iPhone 256GB ブラック", "iPhone 512GB ブラック"), NG)
        self.assertEqual(self.m("iPhone 256GB ブラック", "iPhone 256GB ホワイト"), NG)
        self.assertEqual(self.m("iPhone 256GB ブラック", "iPhone 256GB"), CHECK)
        self.assertEqual(self.m("モニター JN-MD-IPS133F", "JAPANNEXT JN-MD-IPS133F"), OK)
        self.assertEqual(self.m("モニター JN-MD-IPS133F", "JAPANNEXT JN-MD-IPS156F"), CHECK)

    def test_not_new_and_ratio(self):
        self.assertEqual(self.m("【アウトレット 展示品】OM-1", "OM-1"), NG)
        self.assertEqual(self.m("A", "A", pa=1000, pb=1500), OK)
        self.assertEqual(self.m("A", "A", pa=1000, pb=1501), CHECK)


class Run(unittest.TestCase):
    ROW = {"商品名": "A", "JAN": Match.J, "仕入価格": "10,000円", "買取価格": "12000", "買取JAN": Match.J, "買取商品名": "A",
           "買取店": "買取商店", "ポイント": "楽天5倍:5%:税抜::確認済|Qoo10実ポイント:350pt::なし:未確認"}

    def test_points_text(self):
        a, b = parse_points(self.ROW["ポイント"])
        self.assertEqual((a.rate, a.base, a.confirmed, a.cap_known), (Decimal("0.05"), "税抜", True, False))
        self.assertEqual((b.per_unit, b.cap_known, b.confirmed), (350, True, False))
        for bad in ("楽天:5%", "a:5:税込::確認済", "a:5%:税別::確認済", "a:5%:税込::たぶん"):
            with self.assertRaises(ValueError):
                parse_points(bad)

    def test_process(self):
        self.assertEqual(process(self.ROW)["verdict"], "利益商品")
        self.assertTrue(process({**self.ROW, "買取JAN": ""})["verdict"].endswith("要確認"))
        self.assertTrue(process({**self.ROW, "買取JAN": "4902370554359"})["verdict"].startswith("除外"))
        self.assertIn("+2,454円", to_markdown([process(self.ROW)]))


class FakeResponse:
    def __init__(self, data=None, status=200, headers=None):
        self.data, self.status_code, self.headers = data, status, headers or {}

    def json(self):
        return self.data

    def raise_for_status(self):
        assert self.status_code < 400


class FakeSession:
    def __init__(self, rs):
        self.rs, self.offsets = list(rs), []

    def get(self, url, headers, params, timeout):
        self.offsets.append(params["offset"])
        return self.rs.pop(0)


class Api(unittest.TestCase):
    def fetch(self, *rs):
        s = FakeSession(rs)
        return kaitorix_api.fetch_profit_ranking(key="k", session=s, sleep=lambda _: None), s.offsets

    def test_requires_key(self):
        with unittest.mock.patch.dict("os.environ", {}, clear=True), self.assertRaises(kaitorix_api.NotConfigured):
            kaitorix_api.fetch_profit_ranking(session=FakeSession([]))

    def test_restarts_when_list_changes(self):
        page = lambda v, items, total=3: FakeResponse({"version": v, "items": items, "total": total})
        r, off = self.fetch(page("1", [1, 2]), page("2", [9]), page("2", [7, 8]), page("2", [9]))
        self.assertEqual((r["items"], r["complete"], off), ([7, 8, 9], True, [0, 2, 0, 2]))

    def test_daily_limit(self):
        with self.assertRaises(RuntimeError):
            self.fetch(FakeResponse(status=429, headers={"Retry-After": "3600"}))


import unittest.mock  # noqa: E402

if __name__ == "__main__":
    unittest.main()

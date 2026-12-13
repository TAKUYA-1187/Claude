"""作業2（月次利益）と作業1-4（経費実績の台帳反映）のテスト。数値はすべてテスト用の架空値"""
import csv
import json
import os
import tempfile
import unittest

import apply_expenses
import expenses as ex
import ledger
import monthly_profit as mp

NOW = "2026-12-02T09:00:00+09:00"


def write(path, cols, rows, delim=","):
    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols, delimiter=delim)
        w.writeheader()
        w.writerows(rows)


def touch_recent(*paths):
    import time
    t = mp.datetime.fromisoformat(NOW).timestamp() - 3600
    for p in paths:
        os.utime(p, (t, t))


class MonthlyProfitTest(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        oc = ["amazon-order-id", "purchase-date", "order-status", "sku", "asin", "quantity", "item-price",
              "item-promotion-discount"]
        orders = []
        for i in range(116):
            orders.append({"amazon-order-id": f"A{i}", "purchase-date": "2026-11-10T03:00:00+00:00",
                           "order-status": "Shipped", "sku": "BT-01", "asin": "B0TEST0001", "quantity": 1,
                           "item-price": 8000, "item-promotion-discount": 0})
        for i in range(26):
            orders.append({"amazon-order-id": f"R{i}", "purchase-date": "2026-11-20T03:00:00+00:00",
                           "order-status": "Shipped", "sku": "RK-01", "asin": "B0TEST0002", "quantity": 1,
                           "item-price": 9000, "item-promotion-discount": 0})
        orders += [
            {"amazon-order-id": "X1", "purchase-date": "2026-11-11T03:00:00+00:00", "order-status": "Cancelled",
             "sku": "BT-01", "asin": "", "quantity": 1, "item-price": 8000, "item-promotion-discount": 0},
            # 10/31 16:00 UTC = 11/01 01:00 JST → 11月に含む
            {"amazon-order-id": "E1", "purchase-date": "2026-10-31T16:00:00+00:00", "order-status": "Shipped",
             "sku": "RK-01", "asin": "", "quantity": 1, "item-price": 9000, "item-promotion-discount": 500},
            # 11/30 15:30 UTC = 12/01 JST → 11月に含まない
            {"amazon-order-id": "E2", "purchase-date": "2026-11-30T15:30:00+00:00", "order-status": "Shipped",
             "sku": "RK-01", "asin": "", "quantity": 1, "item-price": 9000, "item-promotion-discount": 0},
        ]
        self.orders = os.path.join(self.d, "orders.txt")
        write(self.orders, oc, orders, delim="\t")
        self.exp = os.path.join(self.d, "exp.csv")
        write(self.exp, ex.COLS, [
            {"発生日": "2026-11-05", "対象": "ベッドテーブル", "費目": "仕入", "金額": 600000, "数量": 116,
             "証憑": "天瞳11月明細", "取込元": "天瞳明細"},
            {"発生日": "2026-11-05", "対象": "ベッドテーブル", "費目": "国内送料", "金額": 120000, "数量": "",
             "証憑": "天瞳11月明細", "取込元": "天瞳明細"},
            {"発生日": "2026-11-30", "対象": "机上ラック", "費目": "保管料", "金額": 10000, "数量": "",
             "証憑": "天瞳11月明細", "取込元": "天瞳明細"},
            {"発生日": "2026-11-30", "対象": "", "費目": "月額登録料", "金額": 4900, "数量": "",
             "証憑": "Amazon請求書", "取込元": "手入力"},
            {"発生日": "2026-11-30", "対象": "", "費目": "広告費", "金額": 3000, "数量": "",
             "証憑": "Amazon広告請求", "取込元": "手入力"},
            {"発生日": "2026-10-30", "対象": "机上ラック", "費目": "仕入", "金額": 99999, "数量": 1,
             "証憑": "10月分", "取込元": "天瞳明細"},
        ])
        self.map = os.path.join(self.d, "map.csv")
        write(self.map, ["SKU", "ASIN", "商品グループ"],
              [{"SKU": "BT-01", "ASIN": "B0TEST0001", "商品グループ": "ベッドテーブル"},
               {"SKU": "RK-01", "ASIN": "B0TEST0002", "商品グループ": "机上ラック"}])
        touch_recent(self.orders, self.exp)
        self.out = os.path.join(self.d, "out")

    def run_mp(self, *extra):
        return mp.main(["--month", "2026-11", "--orders", self.orders, "--expenses", self.exp,
                        "--products", self.map, "--out-dir", self.out, "--now", NOW, *extra])

    def result(self):
        with open(os.path.join(self.out, "2026-11_summary.json"), encoding="utf-8") as f:
            return json.load(f)

    def test_formula_month_boundary_and_allocation(self):
        self.run_mp()
        r = self.result()
        by = {p["商品グループ"]: p for p in r["products"]}
        bt, rk = by["ベッドテーブル"], by["机上ラック"]
        self.assertEqual((bt["販売個数"], rk["販売個数"]), (116, 27))     # キャンセル除外・JST月境界
        self.assertEqual(rk["売上金"], 26 * 9000 + 8500)                  # 割引を差し引く
        self.assertEqual(bt["出品料按分"] + rk["出品料按分"], 4900)          # 按分の合計が元の金額と一致
        self.assertEqual(bt["出品料按分"], 4900 * 116 // 143 + 1)
        self.assertEqual(bt["利益"], 116 * 8000 - 600000 - 120000 - bt["出品料按分"])
        self.assertEqual(rk["粗利枠（仕入前）"], 26 * 9000 + 8500 - 10000 - rk["出品料按分"])
        self.assertEqual(rk["仕入"], 0)                                     # 10月の仕入は含めない
        self.assertEqual(r["unallocated"], {"広告費": 3000})               # 対象なしの広告費は按分しない
        self.assertTrue(any("机上ラック: 仕入の実績がない" in i for i in r["issues"]))

    def test_expect_match_and_mismatch(self):
        self.run_mp()
        bt = {p["商品グループ"]: p for p in self.result()["products"]}["ベッドテーブル"]
        code = self.run_mp("--expect", f"ベッドテーブル:units=116:profit={bt['利益']}")
        self.assertTrue(all(l.startswith("✓") for l in self.result()["expect"]))
        code = self.run_mp("--expect", "ベッドテーブル:units=116:profit=30289")
        self.assertEqual(code, 1)
        lines = self.result()["expect"]
        self.assertTrue(any(l.startswith("✗") and "利益" in l for l in lines))
        self.assertTrue(any("内訳:" in l and "売上金の定義" in l for l in lines))   # 差分の原因を追える

    def test_stale_input_refused(self):
        old = mp.datetime.fromisoformat("2026-11-29T00:00:00+09:00").timestamp()
        os.utime(self.orders, (old, old))
        self.assertEqual(self.run_mp(), 2)
        self.assertFalse(os.path.exists(os.path.join(self.out, "2026-11_summary.json")))


class ApplyExpensesTest(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        row = {c: "" for c in ledger.MASTER_COLS}
        row.update({"商品キー": "JAN:4549995429213", "調査日時": "2026-12-01 08:00:00", "商品名": "テスト商品",
                    "JANコード": "4549995429213", "仕入価格": "20000", "買取価格": "22000", "仕入送料": "",
                    "販売手数料": "0", "発送費用": "600", "その他経費": "", "在庫状況": "在庫あり",
                    "情報源": "朝レポート"})
        ledger.write_csv(os.path.join(self.d, "master.csv"), ledger.MASTER_COLS, [row])
        self.exp = os.path.join(self.d, "exp.csv")

    def test_actual_values_fill_ledger(self):
        write(self.exp, ex.COLS, [
            {"発生日": "2026-12-03", "対象": "4549995429213", "費目": "仕入送料", "金額": 1200, "数量": 2,
             "証憑": "Yahoo注文#1", "取込元": "手入力"},
            {"発生日": "2026-12-03", "対象": "JAN:4549995429213", "費目": "その他経費", "金額": 330, "数量": 1,
             "証憑": "振込明細", "取込元": "手入力"},
            {"発生日": "2026-12-03", "対象": "4999999999999", "費目": "仕入送料", "金額": 500, "数量": 1,
             "証憑": "x", "取込元": "手入力"},
        ])
        code = apply_expenses.main(["--ledger-dir", self.d, "--expenses", self.exp])
        self.assertEqual(code, 1)                      # 台帳にない対象があるため要確認
        m = ledger.read_csv(os.path.join(self.d, "master.csv"), ledger.MASTER_COLS)
        self.assertEqual(len(m), 1)                    # 台帳にない商品は新規登録しない
        self.assertEqual((m[0]["仕入送料"], m[0]["その他経費"]), ("600", "330"))
        self.assertEqual(m[0]["現金利益"], str(22000 - 20000 - 600 - 600 - 330))
        self.assertIn("経費実績 仕入送料: 2026-12-03 Yahoo注文#1(1200円÷2個)", m[0]["情報源"])
        self.assertEqual(m[0]["調査日時"], "2026-12-01 08:00:00")
        h = ledger.read_csv(os.path.join(self.d, "history.csv"), ledger.HISTORY_COLS)
        self.assertEqual(len(h), 1)
        # 同じ経費を再度反映しても重複しない
        apply_expenses.main(["--ledger-dir", self.d, "--expenses", self.exp])
        self.assertEqual(len(ledger.read_csv(os.path.join(self.d, "history.csv"), ledger.HISTORY_COLS)), 1)
        m2 = ledger.read_csv(os.path.join(self.d, "master.csv"), ledger.MASTER_COLS)
        self.assertEqual(m2[0]["情報源"].count("経費実績 仕入送料"), 1)

    def test_rows_without_evidence_are_rejected(self):
        write(self.exp, ex.COLS, [{"発生日": "2026-12-03", "対象": "4549995429213", "費目": "仕入送料",
                                   "金額": 1200, "数量": 2, "証憑": "", "取込元": "手入力"}])
        self.assertEqual(apply_expenses.main(["--ledger-dir", self.d, "--expenses", self.exp]), 3)
        m = ledger.read_csv(os.path.join(self.d, "master.csv"), ledger.MASTER_COLS)
        self.assertEqual(m[0]["仕入送料"], "")         # 何も反映しない


if __name__ == "__main__":
    unittest.main()

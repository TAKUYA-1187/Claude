"""朝レポート（作業1-2）のテスト: 新系統のみ使用・36時間ガード・旧データ不使用の明記"""
import csv
import json
import os
import tempfile
import unittest

import morning_report as mr

FIELDS = ["jan", "ec_name", "kaitori_name", "kaitori_price", "yahoo_price", "shipping", "profit", "profit_rate",
          "point_rate", "effective_cost", "effective_profit", "effective_profit_rate", "note", "kaitori_url",
          "category", "yahoo_url", "yahoo_store", "yahoo_shipping", "kaitori_fetched_at", "yahoo_fetched_at"]


def row(name, kp, yp, fetched):
    eff = kp - round(yp * 0.95) - 600
    return {"jan": "1", "ec_name": name, "kaitori_name": name, "kaitori_price": kp, "yahoo_price": yp,
            "shipping": 600, "profit": kp - yp - 600, "effective_profit": eff, "note": "",
            "yahoo_fetched_at": fetched}


class MorningReportTest(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        json.dump({"run_at": "2026-07-15T15:41:29"}, open(os.path.join(self.d, "run_summary.json"), "w"))
        open(os.path.join(self.d, "profitable_latest.csv"), "w").write("旧データ\n")

    def write(self, status, gen, rows):
        json.dump({"status": status, "data_generated_at": gen, "reasons": [],
                   "kaitori": {"finished_at": gen, "unique_jan_new_price": 3},
                   "yahoo": {"targets": 3, "fresh_checked": 1, "uninvestigated_or_stale": 2,
                             "cycle": {"cycle_no": 1, "started_at": gen, "completed_at": None,
                                       "progress": {"対象": 3, "判定済み": 1}}}},
                  open(os.path.join(self.d, "kaitori_run_status.json"), "w"), ensure_ascii=False)
        with open(os.path.join(self.d, "kaitorishouten_all_latest.csv"), "w", encoding="utf-8-sig", newline="") as f:
            w = csv.DictWriter(f, fieldnames=FIELDS, extrasaction="ignore")
            w.writeheader()
            w.writerows(rows)

    def test_fresh_only_and_legacy_marked(self):
        self.write("部分成功", "2026-12-08 05:00:00",
                   [row("新しい行", 20000, 15000, "2026-12-08 05:00:00"),
                    row("古い行", 20000, 10000, "2026-12-05 05:00:00")])
        md, data = mr.build(self.d, mr.datetime(2026, 12, 8, 6, 30, tzinfo=mr.JST))
        self.assertTrue(data["deliver"])
        self.assertIn("新しい行", md)
        self.assertNotIn("古い行", md)                 # 36時間超の行は使わない
        self.assertIn("旧データ不使用", md)
        self.assertIn("2026-07-16 00:41", md)          # 旧系統の生成日時を明記
        self.assertIn("判定 1/3件", md)

    def test_stale_run_is_not_delivered(self):
        self.write("部分成功", "2026-12-01 08:26:31", [row("行", 20000, 15000, "2026-12-01 08:26:00")])
        md, data = mr.build(self.d, mr.datetime(2026, 12, 13, 6, 30, tzinfo=mr.JST))
        self.assertFalse(data["deliver"])
        self.assertIn("本日は配信なし", md)

    def test_failed_run_is_not_delivered(self):
        self.write("取得失敗", "2026-12-08 05:00:00", [])
        md, data = mr.build(self.d, mr.datetime(2026, 12, 8, 6, 30, tzinfo=mr.JST))
        self.assertFalse(data["deliver"])

    def test_zero_profitable_is_stated(self):
        self.write("正常終了", "2026-12-08 05:00:00", [row("赤字", 10000, 12000, "2026-12-08 05:00:00")])
        md, _ = mr.build(self.d, mr.datetime(2026, 12, 8, 6, 30, tzinfo=mr.JST))
        self.assertIn("利益商品は0件", md)


if __name__ == "__main__":
    unittest.main()

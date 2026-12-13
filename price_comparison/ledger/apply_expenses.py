#!/usr/bin/env python3
"""
台帳（master.csv）の経費欄に実績値を入れる — 2026-12-07 指示 作業1-4

  python3 apply_expenses.py --ledger-dir ../ledger_data \
      --expenses ../ledger_data/expenses/expenses_actual.csv [--dry-run]

  - 対象が台帳の商品（商品キー・JAN・ASIN）に一致する行だけを使う。台帳にない商品は新規登録しない
  - 台帳の経費列（仕入送料・販売手数料・発送費用・その他経費）に、1個あたりの実績値を入れる
      1個あたり = その商品・費目の直近の実績（同じ発生日の行は合算）÷ 数量（数量が空なら1個分とみなさない＝取込拒否）
  - 情報源に「経費実績: 証憑名」を追記。推定値は扱わない（入力ファイルに推定値を入れない運用）
  - 取込は ledger.merge を通すため、値が変わったときだけ価格履歴に残り、利益と基準判定が再計算される
終了コード: 0=反映 / 1=要確認の行あり（反映できた分は反映済み）/ 3=経費ファイルの形式エラー（何も反映しない）
"""
from __future__ import annotations

import argparse
import csv
import os
import sys
import tempfile
from collections import defaultdict
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import expenses as ex  # noqa: E402
import ledger  # noqa: E402

LEDGER_FEE_COLS = {"仕入送料": "仕入送料", "販売手数料": "販売手数料", "発送費用": "発送費用", "その他経費": "その他経費"}


def match_key(target: str, index: dict) -> dict | None:
    t = ex.norm(target)
    for cand in (t, "JAN:" + ledger.norm_code(t), "ASIN:" + ledger.norm_code(t)):
        if cand in index:
            return index[cand]
    return None


def build_rows(master: list[dict], exp_rows: list[dict]) -> tuple[list[dict], list[str]]:
    index = {}
    for m in master:
        index[m["商品キー"]] = m
        for k in ledger.identity_keys(m):
            index[k] = m
    issues = []
    # (商品キー, 台帳列) → 発生日ごとの (金額合計, 数量合計, 証憑)
    acc: dict[tuple[str, str], dict[str, list]] = defaultdict(lambda: defaultdict(lambda: [0, 0, set()]))
    for r in exp_rows:
        col = LEDGER_FEE_COLS.get(r["費目"])
        if col is None:
            continue                      # 仕入・保管料・広告費などは月次集計（monthly_profit）側で使う
        if not r["対象"]:
            continue                      # 全体経費は商品ごとの経費欄には入れない
        m = match_key(r["対象"], index)
        if m is None:
            issues.append(f"台帳にない対象「{r['対象']}」（{r['費目']} {r['金額']}円 / {r['証憑']}）→ 反映せず")
            continue
        if not r["数量"]:
            issues.append(f"{m['商品名'][:30]}: {r['費目']}の数量が空のため1個あたりを出せない（{r['証憑']}）→ 反映せず")
            continue
        a = acc[(m["商品キー"], col)][r["発生日"]]
        a[0] += r["金額"]
        a[1] += r["数量"]
        a[2].add(r["証憑"])

    per_key: dict[str, dict] = {}
    for (key, col), by_day in acc.items():
        day = max(by_day)                 # 直近の実績を採用
        amt, qty, docs = by_day[day]
        m = index[key]
        row = per_key.setdefault(key, {c: "" for c in ledger.MASTER_COLS})
        row.update({"JANコード": m["JANコード"], "ASIN": m["ASIN"], "型番": m["型番"], "商品名": m["商品名"],
                    "調査日時": m["調査日時"]})   # 調査日時は台帳の値を保つ（経費の発生日で巻き戻さない）
        row[col] = ledger.fmt_num(amt / qty)
        # 台帳は全角→半角に正規化して保存されるため、区切りは最初から半角で書く
        src = f"経費実績 {col}: {day} {'・'.join(sorted(docs))}({amt}円÷{qty}個)"
        row["情報源"] = (row["情報源"] + " / " if row["情報源"] else "") + src
    rows = []
    for key, row in per_key.items():
        base = index[key].get("情報源", "")
        base = ledger.norm(base).split(" / 経費実績")[0]   # 前回の経費実績表記は置き換える
        row["情報源"] = base + " / " + row["情報源"]
        rows.append(row)
    return rows, issues


def main(argv=None) -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--ledger-dir", required=True)
    p.add_argument("--expenses", required=True)
    p.add_argument("--dry-run", action="store_true")
    a = p.parse_args(argv)
    try:
        exp_rows = ex.read(a.expenses)
    except ex.ExpenseError as e:
        print(e)
        return 3
    master = ledger.read_csv(os.path.join(a.ledger_dir, "master.csv"), ledger.MASTER_COLS)
    rows, issues = build_rows(master, exp_rows)
    for i in issues:
        print("要確認:", i)
    print(f"経費実績 {len(exp_rows)}行 → 台帳の {len(rows)}商品に反映予定")
    if a.dry_run or not rows:
        return 1 if issues else 0
    with tempfile.NamedTemporaryFile("w", suffix=".csv", delete=False, encoding="utf-8-sig", newline="") as t:
        w = csv.DictWriter(t, fieldnames=ledger.MASTER_COLS, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)
        tmp = t.name
    try:
        r = ledger.merge(a.ledger_dir, tmp)
    finally:
        os.unlink(tmp)
    ledger.print_report(r)
    return 1 if issues or r["rejected"] or r["conflicts"] else 0


if __name__ == "__main__":
    sys.exit(main())

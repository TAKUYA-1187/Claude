#!/usr/bin/env python3
"""
商品別の月次利益を計算する — 2026-12-07 指示 作業2

  python3 monthly_profit.py --month 2026-11 \
      --orders  Amazon注文レポート.txt \
      --expenses ../ledger_data/expenses/expenses_actual.csv \
      --products ../ledger_data/expenses/product_map.csv \
      --out-dir ../ledger_data/monthly \
      [--payments Amazonペイメントの取引明細.csv] \
      [--expect "ベッドテーブル:units=116:profit=30289" --expect "机上ラック:units=26:pre_cogs=157954"]

利益 = 売上金 − 仕入 − 送料 − 保管料 − 広告費 − 出品料按分
粗利枠（仕入前）= 売上金 − 送料 − 保管料 − 広告費 − 出品料按分

  売上金 … 既定は注文レポートの商品代金（item-price − item-promotion-discount、キャンセル除く）。
           --payments（ペイメント取引明細）を渡した場合は、商品ごとの入金額（Amazon手数料控除後）を売上金にする。
           どちらを使ったかを出力に必ず書く（Muse算出値と突き合わせるとき、定義の違いが最大の差分要因になるため）
  仕入・送料・保管料・広告費 … 経費実績ファイル（expenses.py の形式）の、対象が商品グループに一致する行
  出品料按分 … 対象が空欄の「出品料」（月額登録料など）を、その月の販売個数の比率で各商品に按分
  対象が空欄の保管料・広告費・送料 … 勝手に按分せず「未配賦」として別に出す

商品グループの対応表（product_map.csv）: 列 SKU, ASIN, 商品グループ（SKUかASINのどちらかで一致）

鮮度ガード（既存仕様を維持）: 入力ファイルの取得日時が36時間より前なら取込拒否（終了コード2）。
  取得日時はファイル更新日時。ダウンロード日時が分かっている場合は --fetched-at で明示できる。
終了コード: 0=計算完了（期待値と一致）/ 1=期待値と不一致または要確認あり / 2=古いデータのため取込拒否 / 3=入力形式エラー
"""
from __future__ import annotations

import argparse
import csv
import io
import json
import os
import sys
from collections import defaultdict
from datetime import datetime, timedelta, timezone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import expenses as ex  # noqa: E402

JST = timezone(timedelta(hours=9))
MAX_AGE_H = 36
CANCELLED = {"cancelled", "canceled", "キャンセル", "キャンセル済み"}

# 注文レポートの列名ゆれ（英語版・日本語版）
ORDER_COLS = {
    "order_id": ["amazon-order-id", "注文番号", "Amazon注文番号"],
    "date": ["purchase-date", "購入日", "注文日"],
    "status": ["order-status", "注文ステータス", "item-status"],
    "sku": ["sku", "SKU", "出品者SKU"],
    "asin": ["asin", "ASIN"],
    "qty": ["quantity", "数量", "quantity-purchased"],
    "price": ["item-price", "商品価格", "商品の価格"],
    "promo": ["item-promotion-discount", "プロモーション割引"],
}
PAY_COLS = {
    "date": ["date/time", "日付/時間", "日付"],
    "type": ["type", "トランザクションの種類", "種類"],
    "sku": ["sku", "SKU"],
    "qty": ["quantity", "数量"],
    "total": ["total", "合計"],
}


def read_table(path: str) -> list[dict]:
    raw = open(path, "rb").read()
    for enc in ("utf-8-sig", "cp932"):
        try:
            text = raw.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    else:
        raise ex.ExpenseError(f"{path}: 文字コードを判別できません")
    lines = text.splitlines()
    # ペイメント明細は冒頭に説明行があるため、列名行（type/トランザクションの種類を含む行）から読む
    start = next((i for i, l in enumerate(lines[:20])
                  if any(k in l for k in ("amazon-order-id", "注文番号", "date/time", "日付/時間", "トランザクションの種類"))), 0)
    body = "\n".join(lines[start:])
    delim = "\t" if body.split("\n", 1)[0].count("\t") > body.split("\n", 1)[0].count(",") else ","
    return [{ex.norm(k): v for k, v in r.items() if k is not None} for r in csv.DictReader(io.StringIO(body), delimiter=delim)]


def pick(row: dict, names: list[str]) -> str:
    for n in names:
        if n in row and ex.norm(row[n]) != "":
            return ex.norm(row[n])
    return ""


def jst_month(s: str) -> str:
    """注文日時（ISO8601、UTCの場合あり）を日本時間の YYYY-MM にする"""
    s = ex.norm(s)
    try:
        d = datetime.fromisoformat(s.replace("Z", "+00:00"))
        if d.tzinfo is None:
            d = d.replace(tzinfo=JST)
        return d.astimezone(JST).strftime("%Y-%m")
    except ValueError:
        return s[:7].replace("/", "-")


def load_map(path: str) -> dict[str, str]:
    m = {}
    with open(path, encoding="utf-8-sig", newline="") as f:
        for r in csv.DictReader(f):
            g = ex.norm(r.get("商品グループ"))
            for k in ("SKU", "ASIN"):
                v = ex.norm(r.get(k))
                if v and g:
                    m[v] = g
    return m


def freshness(paths: list[str], now: datetime, fetched_at: str | None) -> list[str]:
    problems = []
    for p in paths:
        t = (datetime.fromisoformat(fetched_at).astimezone(JST) if fetched_at
             else datetime.fromtimestamp(os.path.getmtime(p), JST))
        age = (now - t).total_seconds() / 3600
        if age > MAX_AGE_H:
            problems.append(f"{os.path.basename(p)}: 取得 {t:%Y-%m-%d %H:%M}（{age:.0f}時間前）")
    return problems


def compute(month: str, orders: list[dict], exp_rows: list[dict], pmap: dict[str, str],
            payments: list[dict] | None = None) -> dict:
    issues: list[str] = []
    P = defaultdict(lambda: {"販売個数": 0, "売上金": 0, "仕入": 0, "送料": 0, "保管料": 0, "広告費": 0,
                             "出品料按分": 0, "仕入個数": 0})

    def group_of(sku: str, asin: str) -> str | None:
        return pmap.get(sku) or pmap.get(asin)

    unknown = defaultdict(int)
    for r in orders:
        if jst_month(pick(r, ORDER_COLS["date"])) != month:
            continue
        if pick(r, ORDER_COLS["status"]).lower() in CANCELLED:
            continue
        sku, asin = pick(r, ORDER_COLS["sku"]), pick(r, ORDER_COLS["asin"])
        qty = ex.to_int(pick(r, ORDER_COLS["qty"])) or 0
        g = group_of(sku, asin)
        if g is None:
            unknown[sku or asin] += qty
            continue
        P[g]["販売個数"] += qty
        if payments is None:
            price = ex.to_int(pick(r, ORDER_COLS["price"]))
            if price is None:
                issues.append(f"{pick(r, ORDER_COLS['order_id'])}: 商品価格が空（未出荷の可能性）→ 売上金0円で計上")
                price = 0
            P[g]["売上金"] += price - abs(ex.to_int(pick(r, ORDER_COLS["promo"])) or 0)
    for k, q in unknown.items():
        issues.append(f"対応表にないSKU/ASIN「{k}」{q}個 → 集計対象外（product_map.csvに追加してください）")

    basis = "注文レポートの商品代金（item-price − プロモーション割引）"
    if payments is not None:
        basis = "ペイメント取引明細の入金額（Amazon手数料控除後）"
        for r in payments:
            if jst_month(pick(r, PAY_COLS["date"])) != month:
                continue
            g = group_of(pick(r, PAY_COLS["sku"]), "")
            tot = ex.to_int(pick(r, PAY_COLS["total"]))
            if g is None or tot is None:
                continue
            P[g]["売上金"] += tot

    unallocated = defaultdict(int)
    listing_fee_total = 0
    for r in ex.in_month(exp_rows, month):
        cat = {"仕入送料": "送料", "発送費用": "送料"}.get(r["費目"], r["費目"])
        tgt = r["対象"]
        g = tgt if tgt in P or tgt in pmap.values() else group_of(tgt, tgt)
        if not tgt:
            if cat == "出品料":
                listing_fee_total += r["金額"]
            else:
                unallocated[cat] += r["金額"]
            continue
        if g is None:
            issues.append(f"経費の対象「{tgt}」が商品グループに対応しない（{r['費目']} {r['金額']}円 / {r['証憑']}）")
            continue
        if cat not in ("仕入", "送料", "保管料", "広告費", "出品料"):
            unallocated[f"{cat}（{g}）"] += r["金額"]
            continue
        key = "出品料按分" if cat == "出品料" else cat
        P[g][key] += r["金額"]
        if cat == "仕入" and r["数量"]:
            P[g]["仕入個数"] += r["数量"]

    total_units = sum(v["販売個数"] for v in P.values())
    if listing_fee_total:
        if total_units == 0:
            unallocated["出品料"] += listing_fee_total
        else:
            # 端数は販売個数の多い商品に寄せ、合計が元の金額と必ず一致するようにする
            shares = {g: listing_fee_total * v["販売個数"] // total_units for g, v in P.items()}
            rest = listing_fee_total - sum(shares.values())
            for g in sorted(P, key=lambda g: -P[g]["販売個数"])[:rest]:
                shares[g] += 1
            for g, s in shares.items():
                P[g]["出品料按分"] += s

    out = []
    for g, v in sorted(P.items(), key=lambda kv: -kv[1]["販売個数"]):
        pre = v["売上金"] - v["送料"] - v["保管料"] - v["広告費"] - v["出品料按分"]
        profit = pre - v["仕入"]
        if v["販売個数"] and not v["仕入"]:
            issues.append(f"{g}: 仕入の実績がない（利益は仕入0円として計算。要確認）")
        out.append({"商品グループ": g, **v, "粗利枠（仕入前）": pre, "利益": profit,
                    "1個あたり利益": round(profit / v["販売個数"]) if v["販売個数"] else ""})
    return {"month": month, "sales_basis": basis, "products": out, "listing_fee_total": listing_fee_total,
            "unallocated": dict(unallocated), "issues": issues,
            "totals": {k: sum(p[k] for p in out) for k in ("販売個数", "売上金", "仕入", "送料", "保管料", "広告費",
                                                          "出品料按分", "粗利枠（仕入前）", "利益")}}


def check_expect(result: dict, expects: list[str], tol_pct: float) -> list[str]:
    """期待値（Muse算出）との突き合わせ。不一致なら構成要素を並べて差分の原因を追えるようにする"""
    lines = []
    by = {p["商品グループ"]: p for p in result["products"]}
    names = {"units": "販売個数", "profit": "利益", "pre_cogs": "粗利枠（仕入前）", "sales": "売上金"}
    for e in expects:
        g, *kvs = e.split(":")
        p = by.get(g)
        if p is None:
            lines.append(f"✗ {g}: 集計結果に商品グループがない（product_map.csvの商品グループ名を確認）")
            continue
        for kv in kvs:
            k, v = kv.split("=")
            col, want = names[k], int(v)
            got = p[col]
            tol = 0 if k == "units" else max(1, abs(want) * tol_pct / 100)
            ok = abs(got - want) <= tol
            lines.append(f"{'✓' if ok else '✗'} {g} {col}: 計算 {got:,} ／ 期待 {want:,}（差 {got - want:+,}）")
            if not ok and k != "units":
                parts = "、".join(f"{c} {p[c]:,}" for c in ("売上金", "仕入", "送料", "保管料", "広告費", "出品料按分"))
                lines.append(f"    内訳: {parts} ／ 売上金の定義: {result['sales_basis']}")
    return lines


def main(argv=None) -> int:
    a = argparse.ArgumentParser()
    a.add_argument("--month", required=True)
    a.add_argument("--orders", required=True)
    a.add_argument("--expenses", required=True)
    a.add_argument("--products", required=True)
    a.add_argument("--out-dir", required=True)
    a.add_argument("--payments")
    a.add_argument("--expect", action="append", default=[])
    a.add_argument("--tolerance-pct", type=float, default=1.0, help="金額の許容差（%）。Muse算出値は「約」のため")
    a.add_argument("--fetched-at", help="入力ファイルの取得日時（ISO8601）。省略時はファイル更新日時")
    a.add_argument("--now", help="テスト用：現在時刻（ISO8601）")
    o = a.parse_args(argv)
    now = datetime.fromisoformat(o.now).astimezone(JST) if o.now else datetime.now(JST)

    inputs = [o.orders, o.expenses] + ([o.payments] if o.payments else [])
    stale = freshness(inputs, now, o.fetched_at)
    if stale:
        print(f"取込拒否（{MAX_AGE_H}時間より古いデータ）:\n  " + "\n  ".join(stale))
        print("最新のレポートをダウンロードし直してから実行してください。")
        return 2
    try:
        exp_rows = ex.read(o.expenses)
        orders = read_table(o.orders)
        payments = read_table(o.payments) if o.payments else None
        pmap = load_map(o.products)
    except (ex.ExpenseError, OSError) as e:
        print(e)
        return 3

    res = compute(o.month, orders, exp_rows, pmap, payments)
    os.makedirs(o.out_dir, exist_ok=True)
    cols = ["商品グループ", "販売個数", "売上金", "仕入", "仕入個数", "送料", "保管料", "広告費", "出品料按分",
            "粗利枠（仕入前）", "利益", "1個あたり利益"]
    csv_path = os.path.join(o.out_dir, f"{o.month}_商品別利益.csv")
    with open(csv_path, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols, extrasaction="ignore")
        w.writeheader()
        w.writerows(res["products"])
    res["inputs"] = {os.path.basename(p): datetime.fromtimestamp(os.path.getmtime(p), JST).strftime("%Y-%m-%d %H:%M")
                     for p in inputs}
    res["computed_at"] = now.strftime("%Y-%m-%d %H:%M")
    res["expect"] = check_expect(res, o.expect, o.tolerance_pct)
    with open(os.path.join(o.out_dir, f"{o.month}_summary.json"), "w", encoding="utf-8") as f:
        json.dump(res, f, ensure_ascii=False, indent=1)

    print(f"{o.month} 商品別利益（売上金の定義: {res['sales_basis']}）")
    for p in res["products"]:
        print(f"  {p['商品グループ']}: {p['販売個数']}個 ／ 売上金 {p['売上金']:,} ／ 粗利枠（仕入前） "
              f"{p['粗利枠（仕入前）']:,} ／ 利益 {p['利益']:+,}（{p['1個あたり利益']}/個）")
    if res["unallocated"]:
        print("  未配賦の経費: " + "、".join(f"{k} {v:,}円" for k, v in res["unallocated"].items()))
    for i in res["issues"]:
        print("  要確認:", i)
    for l in res["expect"]:
        print(l)
    print(f"出力: {csv_path}")
    bad = any(l.startswith("✗") for l in res["expect"]) or bool(res["issues"])
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())

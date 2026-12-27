"""候補CSVを読み、誤マッチ検出と利益の再計算を行って結果を書き出す。

使い方: python -m arbitrage.run 候補.csv --out 結果.md
列の意味は README.md を参照。通信・購入・申込は行わない。
"""
from __future__ import annotations

import argparse
import csv
import sys
from decimal import Decimal
from pathlib import Path

from .match import NG, OK, compare
from .profit import Deal, Point, evaluate


def _int(v):
    v = str(v or "").replace(",", "").replace("円", "").strip()
    return int(v) if v else None


def parse_points(text: str) -> list[Point]:
    """「名前:率%か固定pt:税込/税抜:上限:確認済」を | で区切る。

    例: 楽天5倍:5%:税抜::確認済|Yahoo!日曜特典:5%:税込:3000:未確認|Qoo10実ポイント:350pt::なし:確認済
    上限の空欄は不明、「なし」は上限なしを確認済み。
    """
    out = []
    for part in filter(None, (p.strip() for p in (text or "").split("|"))):
        f = [x.strip() for x in part.split(":")]
        if len(f) != 5 or f[4] not in ("確認済", "未確認"):
            raise ValueError(f"ポイントの書き方が違う: {part}")
        name, val, base, cap, conf = f
        kw = dict(base=base or "税込", cap=None if cap in ("", "なし") else _int(cap),
                  cap_known=cap == "なし", confirmed=conf == "確認済")
        if kw["base"] not in ("税込", "税抜"):
            raise ValueError(f"基準は税込か税抜: {part}")
        if val.endswith("%"):
            out.append(Point(name, Decimal(val[:-1]) / 100, **kw))
        elif val.endswith("pt"):
            out.append(Point(name, per_unit=_int(val[:-2]), **kw))
        else:
            raise ValueError(f"率は%、固定額はptで書く: {part}")
    return out


def process(row: dict) -> dict:
    d = Deal(name=row["商品名"], jan=row["JAN"], price=_int(row["仕入価格"]), buy_price=_int(row["買取価格"]),
             shop=row.get("買取店") or None, coupon=_int(row.get("クーポン")) or 0,
             inbound=_int(row.get("仕入送料")), outbound=_int(row.get("発送費")),
             points=parse_points(row.get("ポイント", "")), max_qty=_int(row.get("個数上限")))
    m, why = compare({"jan": row["JAN"], "name": row["商品名"], "price": d.unit_cost},
                     {"jan": row.get("買取JAN"), "name": row.get("買取商品名"), "price": d.buy_price})
    r = evaluate(d)
    if m == NG:
        r["verdict"] = "除外（別商品・条件外）"
    elif m != OK and r["verdict"].startswith("利益商品"):
        r["verdict"] += "・同一商品か要確認"
    return {**r, "match": m, "match_reasons": why, "row": row}


def yen(x) -> str:
    return "未確認" if x is None else f"{int(x):+,}円"


def to_markdown(results: list[dict]) -> str:
    lines = ["| 商品 | JAN | 実質価格 | 買取 | 1個の利益 | 利益率 | 送料無料の個数 | その個数の合計 | 判定 |",
             "| --- | --- | --- | --- | --- | --- | --- | --- | --- |"]
    notes = []
    for r in results:
        d, one, f = r["deal"], r["one"], r["at_free"]
        lines.append(f"| {d.name} | {d.jan} | {int(one['effective_unit']):,}円 | {d.buy_price:,}円 | {yen(one['profit'])} "
                     f"| {float(one['rate']) * 100:.1f}% | {r['free_qty'] or '未確認'} | {yen(f and f['profit'])} | {r['verdict']} |")
        notes.append(f"- {d.name}：照合={r['match']}（{'、'.join(r['match_reasons']) or '指摘なし'}）"
                     f"／未確認={'、'.join(r['unknown']) or 'なし'}")
    return "\n".join(lines + [""] + notes) + "\n"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("csv")
    ap.add_argument("--out")
    a = ap.parse_args(argv)
    with open(a.csv, encoding="utf-8-sig", newline="") as f:
        results, bad = [], 0
        for n, row in enumerate(csv.DictReader(f), 2):
            try:
                results.append(process(row))
            except (ValueError, KeyError, TypeError) as e:
                bad += 1
                print(f"{n}行目を読めない: {e!r}", file=sys.stderr)
    md = to_markdown(results)
    if a.out:
        Path(a.out).write_text(md, encoding="utf-8")
    else:
        print(md)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())

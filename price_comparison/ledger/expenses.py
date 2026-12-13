#!/usr/bin/env python3
"""
経費の実績値（推定値ではない）を扱う共通モジュール — 2026-12-07 指示 作業1-4・作業2

経費実績ファイル（正規化済み）: ledger_data/expenses/expenses_actual.csv
  列: 発生日, 対象, 費目, 金額, 数量, 証憑, 取込元
    発生日 … YYYY-MM-DD
    対象   … 商品キー（JAN:… / ASIN:…）、SKU、ASIN、または商品グループ名（例: ベッドテーブル）。全体の経費は空欄
    費目   … 仕入 / 仕入送料 / 送料 / 保管料 / 広告費 / 出品料 / 販売手数料 / 発送費用 / その他経費
    金額   … 税込の円。半角数字（マイナスは返金・値引き）
    数量   … 金額が何個分か（仕入なら仕入個数）。不明なら空欄
    証憑   … 明細のファイル名や請求書番号（どの書類の数字かを後から辿れるように必須）
    取込元 … 天瞳明細 / Amazonペイメント / 手入力 など

天瞳など外部の明細は import_expense_statement で上の形式に変換してから使う。
推定値・仮置きはこのファイルに入れない（入れた場合は台帳の「実績」表示が嘘になる）。
"""
from __future__ import annotations

import csv
import os
import re
import unicodedata
from datetime import datetime, timedelta, timezone

JST = timezone(timedelta(hours=9))
COLS = ["発生日", "対象", "費目", "金額", "数量", "証憑", "取込元"]
CATEGORIES = ["仕入", "仕入送料", "送料", "保管料", "広告費", "出品料", "販売手数料", "発送費用", "その他経費"]
ALIASES = {"仕入れ": "仕入", "仕入原価": "仕入", "商品代": "仕入", "仕入代金": "仕入",
           "配送料": "送料", "国内送料": "送料", "納品送料": "送料", "運賃": "送料",
           "倉庫保管料": "保管料", "在庫保管手数料": "保管料", "FBA在庫保管手数料": "保管料",
           "スポンサープロダクト": "広告費", "広告": "広告費", "Amazon広告": "広告費",
           "月額登録料": "出品料", "大口出品": "出品料", "出品手数料": "出品料",
           "その他": "その他経費"}


def norm(s) -> str:
    return unicodedata.normalize("NFKC", str(s or "")).strip()


def to_int(s) -> int | None:
    s = re.sub(r"[,円¥\s]", "", norm(s))
    if s in ("", "-"):
        return None
    try:
        return int(round(float(s)))
    except ValueError:
        return None


def category(s) -> str | None:
    c = norm(s)
    c = ALIASES.get(c, c)
    return c if c in CATEGORIES else None


class ExpenseError(ValueError):
    pass


def read(path: str) -> list[dict]:
    """経費実績ファイルを読み、形式を検証する。不正な行があれば理由つきで例外（黙って捨てない）。"""
    if not os.path.exists(path):
        return []
    rows, errors = [], []
    with open(path, encoding="utf-8-sig", newline="") as f:
        for i, r in enumerate(csv.DictReader(f), start=2):
            d = {c: norm(r.get(c)) for c in COLS}
            if not any(d.values()):
                continue
            cat = category(d["費目"])
            amt = to_int(d["金額"])
            errs = []
            if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", d["発生日"]):
                errs.append("発生日がYYYY-MM-DDでない")
            if cat is None:
                errs.append(f"費目「{d['費目']}」が不明")
            if amt is None:
                errs.append("金額が数字でない")
            if not d["証憑"]:
                errs.append("証憑が空（実績の根拠が辿れない）")
            q = to_int(d["数量"]) if d["数量"] else None
            if d["数量"] and (q is None or q <= 0):
                errs.append("数量が正の整数でない")
            if errs:
                errors.append(f"{i}行目: " + "、".join(errs))
                continue
            d.update(費目=cat, 金額=amt, 数量=q)
            rows.append(d)
    if errors:
        raise ExpenseError("経費実績ファイルに不正な行があります:\n" + "\n".join(errors))
    return rows


def in_month(rows: list[dict], month: str) -> list[dict]:
    return [r for r in rows if r["発生日"].startswith(month)]

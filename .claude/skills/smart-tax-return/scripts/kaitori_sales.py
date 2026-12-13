#!/usr/bin/env python3
"""買取店への売却（＝売上）を、仕訳チェックシートと買取履歴の両方から確認する。

せどりの売上は Amazon だけでなく、買取商店・モバイルミックス・買取wiki などの
買取店に売った代金も含む。会計士は銀行の入金を見て「売上高」に計上するので、
次の2つが起きると売上の漏れや二重計上になる。

  * 買取店の入金が、MF に連携していない口座に入っていた（→ 売上の計上漏れ）
  * 買取ではない入金が「売上高」になっている（→ 売上の過大計上）

このスクリプトは:

  1. 資料提出シート（Google スプレッドシートを .xlsx で書き出したもの）の
     仕訳チェックシートから「売上高」の仕訳を抜き出し、買取店ごと・月ごとに集計する
  2. 買取履歴 CSV（各買取店のマイページや買取完了メールから作る）を渡すと、
     1件ずつ入金と突き合わせ、入金が見つからない買取（計上漏れの候補）と、
     買取履歴に無い売上入金（中身を確認すべき入金）を書き出す

使い方:
    python3 kaitori_sales.py --sheet 資料提出シート.xlsx --out 出力フォルダ
    python3 kaitori_sales.py --sheet 資料提出シート.xlsx --history 買取履歴.csv --out 出力フォルダ
    python3 kaitori_sales.py --sheet 資料提出シート.xlsx --history 買取履歴.csv --period 2026-01:2026-06 --out 出力フォルダ
    python3 kaitori_sales.py --self-test

買取履歴 CSV の列（見出し名で判定。順番は自由）:
    日付（申込日・買取日）, 買取店, 金額（金額(円)）  …必須
    送金日, ステータス, 申込番号/取引ID, 商品（商品明細）, 数量, メモ  …任意
  日付は 2026/1/5・2026-01-05 のどちらでもよい。金額はカンマや「円」付きでもよい。
  送金日があればそれを基準に入金を探す（無ければ申込日）。
  ステータス列があれば「完了」を含む行だけを売上として照合し、それ以外（商品到着待ち等）は
  pending_history.csv に分けて出す。
  照合は1申込み＝1入金が基本。見つからない分だけ、同じ店・同じ日の申込みを合計して探し直す。

出力:
    sales_deposits.csv          売上高の仕訳一覧（買取店名を付けたもの）
    sales_summary.csv           買取店 × 月 の売上集計
    unmatched_history.csv       入金が見つからない買取（--history 指定時）
    unmatched_deposits.csv      買取履歴に無い売上入金（--history 指定時）
    pending_history.csv         ステータスが完了でない買取（売上に含めない）

標準ライブラリだけで動く（openpyxl 不要）。
"""

import argparse
import csv
import datetime as dt
import re
import sys
import unicodedata
import xml.etree.ElementTree as ET
import zipfile
from collections import defaultdict
from pathlib import Path

NS = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
RNS = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"

# 入金の摘要・補助科目に出る名前 → 買取店名。
# 振込名義は運営会社名になるので、サービス名と対応させておく。
# 新しい買取店が出てきたらここに足す（--alias で外部ファイルから足すこともできる）。
DEFAULT_ALIASES = [
    ("エルシーエス", "買取商店"),
    ("エルシ-エス", "買取商店"),
    ("買取商店", "買取商店"),
    ("ピーアンドジー", "買取wiki"),
    ("ピ-アンドジ-", "買取wiki"),
    ("買取WIKI", "買取wiki"),
    ("全日本通商", "買取一丁目"),
    ("ゼンニホンツウシヨウ", "買取一丁目"),
    ("買取一丁目", "買取一丁目"),
    ("モバイルミックス", "モバイルミックス"),
    ("MOBILEMIX", "モバイルミックス"),
    ("ノア商社", "買取ルデヤ"),
    ("ルデヤ", "買取ルデヤ"),
    ("カラフルスター", "家電市場"),
    ("家電市場", "家電市場"),
    ("エノキング", "買取エノキング"),
    ("AMAZON", "Amazon"),
    ("アマゾン", "Amazon"),
    ("メルカリ", "メルカリ"),
]

# 見出し（改行や空白を除いたもの）→ 内部名
SHEET_HEADERS = {
    "取引No": "no",
    "取引日": "date",
    "借方勘定科目": "dr_acct",
    "借方補助科目": "dr_sub",
    "借方取引先": "dr_partner",
    "借方金額(円)": "dr_amt",
    "貸方勘定科目": "cr_acct",
    "貸方補助科目": "cr_sub",
    "貸方取引先": "cr_partner",
    "貸方金額(円)": "cr_amt",
    "摘要": "memo",
}


def norm(s: str) -> str:
    """全角半角・大小文字・空白の揺れをなくす（照合用）。"""
    s = unicodedata.normalize("NFKC", s or "").upper()
    return re.sub(r"[\s・･]", "", s)


def to_int(s) -> int:
    s = unicodedata.normalize("NFKC", str(s or "")).replace(",", "").replace("円", "").strip()
    if not s:
        return 0
    return int(round(float(s)))


def to_date(s):
    """Excel のシリアル値・2026/1/5・2026-01-05 を date にする。"""
    s = unicodedata.normalize("NFKC", str(s or "")).strip()
    if not s:
        return None
    if re.fullmatch(r"\d+(\.\d+)?", s):
        return dt.date(1899, 12, 30) + dt.timedelta(days=int(float(s)))
    m = re.match(r"(\d{4})[/\-年.](\d{1,2})[/\-月.](\d{1,2})", s)
    if m:
        return dt.date(*map(int, m.groups()))
    return None


def shop_of(text: str, aliases) -> str:
    t = norm(text)
    for key, name in aliases:
        if norm(key) in t:
            return name
    return ""


def load_aliases(path):
    aliases = list(DEFAULT_ALIASES)
    if path:
        with open(path, encoding="utf-8-sig", newline="") as f:
            for row in csv.reader(f):
                if len(row) >= 2 and row[0].strip() and not row[0].startswith("#"):
                    aliases.insert(0, (row[0].strip(), row[1].strip()))
    return aliases


# ---------------------------------------------------------------- xlsx 読み込み

def _col_index(ref: str) -> int:
    v = 0
    for ch in re.match(r"[A-Z]+", ref).group():
        v = v * 26 + ord(ch) - 64
    return v


def read_xlsx_sheet(path, tab_hint="仕訳チェックシート"):
    """tab_hint を名前に含む最初のシートを {行番号: {列番号: 値}} で返す。"""
    with zipfile.ZipFile(path) as z:
        shared = []
        if "xl/sharedStrings.xml" in z.namelist():
            root = ET.fromstring(z.read("xl/sharedStrings.xml"))
            for si in root.findall("m:si", NS):
                shared.append("".join(t.text or "" for t in si.iter(f"{{{NS['m']}}}t")))
        wb = ET.fromstring(z.read("xl/workbook.xml"))
        rels = ET.fromstring(z.read("xl/_rels/workbook.xml.rels"))
        target = {r.get("Id"): r.get("Target") for r in rels}
        sheets = [(s.get("name"), s.get(f"{{{RNS}}}id")) for s in wb.iter(f"{{{NS['m']}}}sheet")]
        chosen = next(((n, rid) for n, rid in sheets if tab_hint in n), None)
        if not chosen:
            raise SystemExit(f"「{tab_hint}」を含むタブが無い。タブ: {[n for n, _ in sheets]}")
        name, rid = chosen
        xml_path = "xl/" + target[rid].lstrip("/").removeprefix("xl/")
        root = ET.fromstring(z.read(xml_path))
    rows = {}
    for row in root.iter(f"{{{NS['m']}}}row"):
        rn = int(row.get("r"))
        for c in row.findall("m:c", NS):
            t, v = c.get("t"), c.find("m:v", NS)
            if t == "s" and v is not None:
                val = shared[int(v.text)]
            elif t == "inlineStr":
                val = "".join(x.text or "" for x in c.iter(f"{{{NS['m']}}}t"))
            else:
                val = v.text if v is not None else ""
            if val != "":
                rows.setdefault(rn, {})[_col_index(c.get("r"))] = val
    return name, rows


def journal_from_rows(rows):
    """見出し行を探し、仕訳を dict のリストにする。"""
    header_row, colmap = None, {}
    for rn in sorted(rows):
        found = {}
        for ci, val in rows[rn].items():
            key = re.sub(r"\s", "", str(val))
            if key in SHEET_HEADERS:
                found[SHEET_HEADERS[key]] = ci
        if {"no", "date", "cr_acct", "cr_amt"} <= found.keys():
            header_row, colmap = rn, found
            break
    if header_row is None:
        raise SystemExit("仕訳チェックシートの見出し行（取引No・取引日・貸方勘定科目…）が見つからない")
    out = []
    for rn in sorted(r for r in rows if r > header_row):
        r = rows[rn]
        rec = {k: r.get(ci, "") for k, ci in colmap.items()}
        if not rec.get("no"):
            continue
        rec["row"] = rn
        out.append(rec)
    return out


# ---------------------------------------------------------------- 売上の抽出

def sales_deposits(journal, aliases):
    """貸方が売上高の仕訳（＝入金で売上を計上したもの）。"""
    out = []
    for j in journal:
        if norm(j.get("cr_acct")) != norm("売上高"):
            continue
        text = " ".join(str(j.get(k, "")) for k in ("cr_sub", "cr_partner", "memo"))
        d = to_date(j.get("date"))
        out.append({
            "シート行": j["row"],
            "取引No": to_int(j.get("no")),
            "入金日": d.isoformat() if d else "",
            "月": d.strftime("%Y-%m") if d else "",
            "買取店": shop_of(text, aliases) or "（不明）",
            "金額": to_int(j.get("cr_amt") or j.get("dr_amt")),
            "入金口座": j.get("dr_sub", ""),
            "補助科目": j.get("cr_sub", ""),
            "摘要": j.get("memo", ""),
        })
    out.sort(key=lambda x: (x["入金日"], x["取引No"]))
    return out


def summarize(deposits):
    months = sorted({d["月"] for d in deposits if d["月"]})
    table = defaultdict(lambda: defaultdict(int))
    for d in deposits:
        table[d["買取店"]][d["月"]] += d["金額"]
    shops = sorted(table, key=lambda s: -sum(table[s].values()))
    rows = [["買取店"] + months + ["合計"]]
    for s in shops:
        vals = [table[s].get(m, 0) for m in months]
        rows.append([s] + vals + [sum(vals)])
    col_tot = [sum(table[s].get(m, 0) for s in shops) for m in months]
    rows.append(["合計"] + col_tot + [sum(col_tot)])
    return rows


# ---------------------------------------------------------------- 買取履歴との照合

HISTORY_HEADERS = {
    "date": ("日付", "買取日", "取引日", "成約日", "申込日", "date"),
    "paid": ("送金日", "入金日", "振込日", "支払日"),
    "shop": ("買取店", "店舗", "店名", "買取先", "shop"),
    "amount": ("金額", "金額(円)", "買取金額", "合計", "入金額", "振込金額", "amount"),
    "item": ("商品", "商品名", "商品明細", "品名", "item"),
    "qty": ("数量", "個数", "qty"),
    "memo": ("メモ", "備考", "memo"),
    "status": ("ステータス", "状態", "status"),
    "id": ("申込番号/取引ID", "申込番号", "取引ID", "買取番号", "id"),
}

# ステータス列があるとき、これを含まない行（査定中・商品到着待ち・キャンセル等）は売上に数えない
DONE_WORDS = ("完了", "入金済")


def read_history(paths, aliases):
    items = []
    for p in paths:
        for enc in ("utf-8-sig", "cp932"):
            try:
                with open(p, encoding=enc, newline="") as f:
                    rows = list(csv.reader(f))
                break
            except UnicodeDecodeError:
                continue
        else:
            raise SystemExit(f"文字コードが読めない: {p}")
        if not rows:
            continue
        head = [norm(h) for h in rows[0]]
        idx = {}
        for key, names in HISTORY_HEADERS.items():
            for i, h in enumerate(head):
                if h in {norm(n) for n in names}:
                    idx[key] = i
                    break
        missing = {"date", "shop", "amount"} - idx.keys()
        if missing:
            raise SystemExit(f"{p}: 列が足りない {sorted(missing)}（見出し: {rows[0]}）")
        for r in rows[1:]:
            g = lambda k: r[idx[k]] if k in idx and idx[k] < len(r) else ""
            d = to_date(g("date"))
            if not d:
                continue
            status = g("status").strip()
            items.append({
                "日付": d,
                "送金日": to_date(g("paid")),
                "買取店": shop_of(g("shop"), aliases) or g("shop").strip(),
                "金額": to_int(g("amount")),
                "商品": g("item"),
                "数量": g("qty"),
                "メモ": g("memo"),
                "ステータス": status,
                "確定": (not status) or any(w in status for w in DONE_WORDS),
                "ID": g("id"),
                "ファイル": Path(p).name,
            })
    return items


def reconcile(history, deposits, window_days=14, early_days=1):
    """買取1件ずつ、同じ買取店・同じ金額の入金と1対1で結ぶ。

    基準日は送金日（無ければ買取日）。入金日が基準日の early_days 日前〜window_days 日後なら一致とみなす。
    1件ずつで見つからなかったものは、同じ店・同じ基準日の買取を合計して再度探す
    （複数の申込みがまとめて1回で振り込まれる場合があるため）。
    """
    pool = [dict(d, _used=False) for d in deposits]

    def find(shop, amount, day):
        cand = [
            d for d in pool
            if not d["_used"] and d["買取店"] == shop and d["金額"] == amount and d["入金日"]
            and -early_days <= (dt.date.fromisoformat(d["入金日"]) - day).days <= window_days
        ]
        if not cand:
            return None
        cand.sort(key=lambda d: (abs((dt.date.fromisoformat(d["入金日"]) - day).days), d["入金日"]))
        cand[0]["_used"] = True
        return cand[0]

    confirmed = [h for h in history if h.get("確定", True)]
    base = lambda h: h.get("送金日") or h["日付"]
    left = []
    for h in sorted(confirmed, key=lambda h: (base(h), h["買取店"])):
        if not find(h["買取店"], h["金額"], base(h)):
            left.append(h)

    batches = defaultdict(list)
    for h in left:
        batches[(h["買取店"], base(h))].append(h)
    unmatched_hist = []
    for (shop, day), hs in sorted(batches.items(), key=lambda x: (x[0][1], x[0][0])):
        if len(hs) > 1 and find(shop, sum(h["金額"] for h in hs), day):
            continue
        for h in hs:
            unmatched_hist.append({
                "買取日": h["日付"].isoformat(), "買取店": shop, "金額": h["金額"], "ID": h.get("ID", ""),
                "商品": (h["商品"] or "")[:200], "件数": 1,
                "考えられること": "入金がMF未連携の口座に入った／金額違い（手数料・送料差引）／入金がまだ",
            })
    unmatched_dep = [
        {k: v for k, v in d.items() if not k.startswith("_")}
        for d in pool if not d["_used"] and d["買取店"] not in ("Amazon", "メルカリ")
    ]
    return unmatched_hist, unmatched_dep


# ---------------------------------------------------------------- 出力

def write_csv(path, rows, header=None):
    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        if rows and isinstance(rows[0], dict):
            header = header or list(rows[0].keys())
            w.writerow(header)
            for r in rows:
                w.writerow([r.get(h, "") for h in header])
        else:
            if header:
                w.writerow(header)
            w.writerows(rows)


def run(sheet, history_paths, out_dir, tab, alias_file, window, period=None):
    aliases = load_aliases(alias_file)
    tab_name, rows = read_xlsx_sheet(sheet, tab)
    journal = journal_from_rows(rows)
    deps = sales_deposits(journal, aliases)
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    write_csv(out / "sales_deposits.csv", deps)
    summary = summarize(deps)
    write_csv(out / "sales_summary.csv", summary)

    print(f"タブ: {tab_name}  仕訳 {len(journal)} 件 / 売上高 {len(deps)} 件")
    for r in summary[1:]:
        print(f"  {r[0]:<12} {r[-1]:>14,} 円")
    unknown = [d for d in deps if d["買取店"] == "（不明）"]
    if unknown:
        print(f"※ 買取店を特定できない売上入金が {len(unknown)} 件。--alias で名義を登録するか中身を確認すること")

    if history_paths:
        hist = read_history(history_paths, aliases)
        pend = [h for h in hist if not h["確定"]]
        if pend:
            write_csv(out / "pending_history.csv", [
                {"買取日": h["日付"].isoformat(), "買取店": h["買取店"], "金額": h["金額"],
                 "ステータス": h["ステータス"], "ID": h["ID"], "商品": h["商品"]} for h in pend])
            print(f"※ 未確定（ステータスが完了以外）{len(pend)} 件・{sum(h['金額'] for h in pend):,} 円は売上に含めず pending_history.csv に出力")
        if period:
            lo, hi = period
            hist = [h for h in hist if lo <= (h.get("送金日") or h["日付"]).isoformat()[:7] <= hi]
        uh, ud = reconcile(hist, deps, window)
        write_csv(out / "unmatched_history.csv", uh,
                  ["買取日", "買取店", "金額", "ID", "商品", "件数", "考えられること"])
        write_csv(out / "unmatched_deposits.csv", ud)
        print(f"買取履歴 {len(hist)} 行 → 入金が見つからない買取 {len(uh)} 件 / 履歴に無い売上入金 {len(ud)} 件")
    print(f"出力: {out}")


# ---------------------------------------------------------------- 自己テスト

def self_test():
    aliases = load_aliases(None)
    journal = [
        {"row": 10, "no": "1", "date": "46030", "cr_acct": "売上高", "cr_sub": "㈱エルシーエス-買取商店",
         "cr_amt": "100000", "dr_sub": "銀行A", "memo": "振込 カ)エルシ-エス"},
        {"row": 11, "no": "2", "date": "46040", "cr_acct": "売上高", "cr_sub": "",
         "cr_amt": "50000", "dr_sub": "銀行A", "memo": "振込 ゼンニホンツウシヨウ(カ"},
        {"row": 12, "no": "3", "date": "46041", "cr_acct": "未払金", "cr_amt": "999"},
        {"row": 13, "no": "4", "date": "46045", "cr_acct": "売上高", "cr_sub": "",
         "cr_amt": "7000", "memo": "振込 ナゾノカイシャ"},
    ]
    deps = sales_deposits(journal, aliases)
    assert [d["買取店"] for d in deps] == ["買取商店", "買取一丁目", "（不明）"], deps
    s = summarize(deps)
    assert s[-1][-1] == 157000, s
    base = dt.date(1899, 12, 30)
    hist = [
        {"日付": base + dt.timedelta(days=46028), "買取店": "買取商店", "金額": 60000, "商品": "A", "数量": "", "メモ": "", "ファイル": ""},
        {"日付": base + dt.timedelta(days=46028), "買取店": "買取商店", "金額": 40000, "商品": "B", "数量": "", "メモ": "", "ファイル": ""},
        {"日付": base + dt.timedelta(days=46050), "買取店": "モバイルミックス", "金額": 30000, "商品": "C", "数量": "", "メモ": "", "ファイル": ""},
        {"日付": base + dt.timedelta(days=46038), "送金日": base + dt.timedelta(days=46040), "買取店": "買取一丁目",
         "金額": 50000, "商品": "D", "確定": True},
        {"日付": base + dt.timedelta(days=46044), "買取店": "買取商店", "金額": 7000, "商品": "E", "確定": False},
    ]
    uh, ud = reconcile(hist, deps, 14)
    assert [u["買取店"] for u in uh] == ["モバイルミックス"], uh
    assert [d["買取店"] for d in ud] == ["（不明）"], ud  # 買取一丁目は送金日で一致、未確定の7000円は照合しない
    assert to_date("2026/1/5") == dt.date(2026, 1, 5) and to_int("1,234円") == 1234
    print("self-test OK")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--sheet", help="資料提出シートを .xlsx で書き出したファイル")
    ap.add_argument("--tab", default="仕訳チェックシート①", help="読むタブ名（部分一致）")
    ap.add_argument("--history", nargs="*", default=[], help="買取履歴 CSV（複数可）")
    ap.add_argument("--alias", help="名義→買取店名 の対応表 CSV（2列: 名義の一部, 買取店名）")
    ap.add_argument("--window", type=int, default=14, help="買取日から入金までの許容日数")
    ap.add_argument("--period", help="照合する月の範囲 例: 2026-01:2026-06（仕訳チェックシートの対象期間に合わせる）")
    ap.add_argument("--out", default="kaitori_out", help="出力フォルダ")
    ap.add_argument("--self-test", action="store_true")
    a = ap.parse_args()
    if a.self_test:
        self_test()
        return
    if not a.sheet:
        ap.error("--sheet が必要（または --self-test）")
    period = tuple(a.period.split(":")) if a.period else None
    run(a.sheet, a.history, a.out, a.tab, a.alias, a.window, period)


if __name__ == "__main__":
    sys.exit(main())

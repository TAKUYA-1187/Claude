# -*- coding: utf-8 -*-
"""Build the v8 check of the user's 2026-12-19 launch plan on their own workbook
(リサーチ表_天瞳フォーマット_厳選50商品_2026-12-19.xlsx): every original sheet is kept as it is, and
sheets are added in front that recompute all 50 products with the real costs (tax-exclusive sales,
the 2026 Amazon fees, tariff by HS code, 天瞳 storage per m³, China-side costs, the plan's own ad CPA),
re-check the Sagawa size of every parcel, add the lead time to the cash payback, and show the
Amazon.co.jp / 1688 state of 2026-12-20.

usage: OEM_V8=<dir with v8.json, p50.json> python3 build_v8.py <plan50.xlsx> <out.xlsx>
"""
import json
import os
import re
import sys
from urllib.parse import quote

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "v2"))
import build_v2 as B  # noqa: E402
import analyze_v4 as A  # noqa: E402
import data_v8 as D  # noqa: E402
import data_v8_text as T  # noqa: E402
from openpyxl import load_workbook  # noqa: E402
from openpyxl.formatting.rule import CellIsRule, FormulaRule  # noqa: E402
from openpyxl.styles import Font  # noqa: E402
from openpyxl.utils import get_column_letter as CL  # noqa: E402

put, head_row, link_sheet = B.put, B.head_row, B.link_sheet
YEN, PCT, CNY = B.YEN, B.PCT, B.CNY
M3 = '0.000"m³"'
AMZ = "https://www.amazon.co.jp/dp/"
DATE = "2026-12-20"
V8 = os.environ["OEM_V8"]
PLAN = json.load(open(os.path.join(V8, "p50.json"), encoding="utf-8"))
RES = json.load(open(os.path.join(V8, "v8.json"), encoding="utf-8")) if os.path.exists(os.path.join(V8, "v8.json")) else {}

AS = "'前提条件（実費）'"
P = {k: f"{AS}!$B${r}" for k, r in dict(tax=4, feeA=5, feeB=6, fth=7, cpa=8, ret=9, stor=10, sdays=11, smin=12, cn=13,
                                         lead=14, lag=15, ad10=16, hi=17, lo=18).items()}
SG = dict(up=f"{AS}!$B$22:$B$32", kg=f"{AS}!$C$22:$C$32", rate=f"{AS}!$D$22:$D$32")
PV = dict(tax=0.10, feeA=0.154, feeB=0.104, fth=20000, cpa=968, ret=0.03, stor=77, sdays=45, smin=200, cn=0.08,
          lead=2.0, lag=0.5, ad10=0.10, hi=0.15, lo=0.05)


def kg_of(x):
    m = re.search(r"[\d.]+", str(x.get("kg") or ""))
    return float(m.group(0)) if m else None


def improve(x):
    t = " ".join((x.get("texts") or {}).values())
    m = re.search(r"改良費[^\d]{0,3}([\d,]+)\s*[〜~～-]\s*([\d,]+)", t)
    return (int(m.group(1).replace(",", "")) + int(m.group(2).replace(",", ""))) / 2 if m else 0


def link_kind(u):
    u = str(u or "")
    if "detail.1688.com/offer/" in u:
        return "商品ページ"
    if "wiki.1688.com" in u:
        return "1688百科（記事）"
    if any(k in u for k in ("/market/", "/chanpin/", "tw.1688.com/item", "/xunjia/")):
        return "検索・一覧ページ"
    return "未確認" if "1688" not in u else "その他"


# ---------------------------------------------------------------------------------------------- python mirror
def ship(s3, kg):
    if s3 > 260 or kg > 50:
        return None
    return next(rate for up, mkg, rate in A.SAGAWA if s3 <= up and kg <= mkg)


def fee(price, cls):
    if cls == "F":
        return PV["feeA"] * min(price, PV["fth"]) + PV["feeB"] * max(0, price - PV["fth"])
    return price * (PV["feeA"] if cls == "A" else PV["feeB"])


def calc(x):
    cls, duty, _ = D.P[x["rank"]]
    p, cny, fx = x["price"], x["cny"], x["rate"]
    cbm = x["L"] * x["Wd"] * x["H"] / 1e6
    J = cny * fx
    plan_gross = p - J - x["dom"] - p * 0.165 - J * 0.2 - x["O"] * cbm
    plan_strict = plan_gross - PV["cpa"] - p * PV["ret"] - 200
    S = p / (1 + PV["tax"])
    dom = ship(x["L"] + x["Wd"] + x["H"], kg_of(x) or 0)
    fr = x["O"] * cbm
    stor = max(PV["smin"], cbm * PV["stor"] * PV["sdays"])
    real = None if dom is None else (S - fee(p, cls) - dom - S * PV["ret"] - stor - J * (1 + PV["cn"]) - (J + fr) * duty
                                     - fr - improve(x) - PV["cpa"])
    inv = x["W"] * (J * (1 + PV["cn"]) + (J + fr) * duty + fr)
    plan_pay = (x["W"] * (J + fr)) / (plan_strict * x["T"]) if plan_strict > 0 else None
    pay = (PV["lead"] + x["W"] / x["T"] + PV["lag"]) if real and real > 0 else None
    return dict(plan_gross=plan_gross, plan_strict=plan_strict, S=S, dom=dom, real=real, m=(real / S if real is not None else None),
                diff=(real - plan_strict if real is not None else None), month=(real * x["T"] if real is not None else None),
                ad10=(real + PV["cpa"] - S * PV["ad10"] if real is not None else None), inv=inv, plan_pay=plan_pay, pay=pay, cbm=cbm)


def judge(e):
    if e["real"] is None:
        return "C（佐川で送れない）"
    return "A" if e["m"] >= PV["hi"] else ("B" if e["m"] >= PV["lo"] else "C")


# ---------------------------------------------------------------------------------------------- sheets
def build_assumptions(ws):
    ws.column_dimensions["A"].width = 50
    for col, w in zip("BCD", (12, 12, 80)):
        ws.column_dimensions[col].width = w
    put(ws, "A1", "前提条件（実費込み再計算）― 黄色＝入力。変えると01・00・02シートが再計算されます", B.F_TITLE, border=False)
    put(ws, "A2", "天瞳 送料・保管料一覧表（2024.1.6版）／Amazon販売手数料（2026年4月改定）／税関 実行関税率表（2026年10月31日版）。", B.F_NOTE, border=False)
    rows = [
        (4, "消費税率（売上）", 0.10, PCT, "課税事業者（インボイス登録）前提：売上の10%は納税、輸入消費税と手数料の消費税は仕入税額控除で戻る。免税事業者ならこの前提は変わる（下の注）"),
        (5, "販売手数料A（ホーム・キッチン・ペット・DIY等）", 0.154, PCT, "税抜。売上750円超の15%→15.4%（2026年4月改定）"),
        (6, "販売手数料B（カー用品・スポーツ＆アウトドア・楽器等）", 0.104, PCT, "税抜。10%→10.4%"),
        (7, "家具（区分F）：15.4%が適用される上限額", 20000, YEN, "家具は2万円までの部分15.4%、超える部分10.4%"),
        (8, "広告CPA（円/個）", 968, YEN, "資料の『直近7日実績』と同じ値"),
        (9, "返品・破損 売上比", 0.03, PCT, "資料と同じ3%（税抜売上に掛ける）"),
        (10, "保管料（円/m³/日）", 77, YEN, "天瞳料金表"),
        (11, "平均保管日数", 45, "0", "入庫から出荷まで"),
        (12, "保管検品の下限（円/個）", 200, YEN, "資料の¥200。かさばる商品は77円/m³×日数の方が大きくなる"),
        (13, "中国側諸費用（国内送料・代行・検品）原価比", 0.08, PCT, "資料の『商品原価』には含まれていない費用"),
        (14, "発注から販売開始までの月数", 2.0, "0.0", "生産2〜3週＋春節（2027/2/5〜13）＋海上・通関・入庫"),
        (15, "Amazonの入金までの遅れ（月）", 0.5, "0.0", "2週間ごとの入金"),
        (16, "参考：広告を売上の10%とした場合", 0.10, PCT, "高単価品はCPA固定より割合で見る方が安全"),
        (17, "判定A：実費込み利益率（税抜売上比）の下限", 0.15, PCT, ""),
        (18, "判定B：同下限（これ未満はC）", 0.05, PCT, ""),
    ]
    for r, label, v, fmt, note in rows:
        put(ws, f"A{r}", label)
        put(ws, f"B{r}", v, fmt=fmt, fill=B.FILL_IN)
        put(ws, f"C{r}", note, B.F_NOTE, border=False)
    put(ws, "A20", "佐川急便（天瞳料金表。備品代・手数料込み）", B.F_SUB, border=False)
    for col, h in zip("ABCD", ("サイズ", "三辺合計（以下）cm", "重量（以下）kg", "送料（円/個口）")):
        put(ws, f"{col}21", h, B.F_HEAD, fill=B.FILL_HEAD, align=B.WRAP_C)
    names = ["60", "80", "100", "140（120は料金表に無く140扱い）", "160", "170", "180", "200", "220", "240", "260"]
    for i, ((up, kg, rate), nm) in enumerate(zip(A.SAGAWA, names)):
        r = 22 + i
        put(ws, f"A{r}", nm + "サイズ")
        put(ws, f"B{r}", up)
        put(ws, f"C{r}", kg)
        put(ws, f"D{r}", rate, fmt=YEN, fill=B.FILL_IN)
    notes = [
        "・三辺合計260cm超または50kg超は1個口で送れない（料金表『特大サイズ』：2〜3個口に分けて発送できるようにする）。分割できない商品は天瞳の佐川便では出荷不可。",
        "・資料の粗利（テンプレート式）は税込の販売価額をそのまま売上にし、輸入消費税（原価×10%）を費用にしている＝免税事業者の計算。課税事業者は売上の1/11を納税し、輸入消費税は控除で戻る。",
        "・テンプレートの関税10%・手数料16.5%は一律。実際は品目の実行税率（家具・鉄鋼製品は無税、袋物8%等）とカテゴリ別手数料（カー用品・アウトドアは10.4%）。",
        "・回収期間：資料は『仕入れ総額÷月間利益』で、発注から販売開始までの約2か月と入金の遅れを含まない。ここでは『発注から販売開始まで＋初回ロットの販売期間＋入金の遅れ』で見る。",
    ]
    for i, t in enumerate(notes):
        r = 34 + i
        ws.merge_cells(f"A{r}:D{r}")
        put(ws, f"A{r}", t, B.F_SMALL, align=B.WRAP_TL, border=False)
        ws.row_dimensions[r].height = 30


RC = ["順位", "商品名（クリックで元シート）", "区分", "資料の判定", "販売価額", "仕入原価（元）", "レート", "梱包の三辺合計", "梱包重量kg",
      "国内送料（資料）", "国内送料（料金表で再判定）", "CBM", "国際単価", "月販見込み", "仕入れ個数", "資料の粗利/個", "資料の厳しめ利益/個",
      "税抜売上", "手数料区分", "販売手数料", "返品・破損", "保管検品", "仕入原価（中国側諸費用込）", "関税率", "関税", "国際送料", "改良費",
      "広告（CPA）", "実費込み利益/個", "実費込み利益率", "資料との差（厳しめ比）", "実費込み月間利益", "広告10%なら利益/個",
      "初回発注の資金（関税・諸費用込）", "輸入消費税（立替・後で控除）", "初回ロットの販売期間（月）", "資料の回収期間（月）",
      "初回ロットの回収（発注から・月）", "修正判定", "関税の根拠", "市場の売れ筋価格（12/20）", "その価格での実費込み利益/個", "売れ筋の根拠"]
RW = [5, 30, 8, 16, 9, 8, 6, 7, 7, 9, 10, 8, 8, 7, 7, 9, 10, 9, 6, 9, 8, 8, 10, 6, 8, 8, 8, 8, 11, 9, 10, 11, 10, 12, 11, 9, 9, 10, 12, 34,
      10, 11, 30]


def build_recalc(ws, rows):
    put(ws, "A1", "実費込み再計算（全50商品）― 元シートの販売価額・原価・梱包・月販・発注数を参照し、実際の費用で計算し直した利益", B.F_TITLE, border=False)
    put(ws, "A2", "資料の値（E〜Q列）は元シートの式。R列以降が実費込み（課税事業者・2026年手数料・品目別関税・天瞳保管料・中国側諸費用8%・資料の広告CPA¥968）。"
                  "黄色＝入力（手数料区分・関税率・改良費・梱包重量）。元シートの販売価額・原価を変えるとここも変わります。", B.F_NOTE, border=False)
    head_row(ws, 4, RC, RW, height=54)
    for x, r in rows:
        sh = f"'{x['sheet']}'"
        cls, duty, duty_note = D.P[x["rank"]]
        f = {
            "A": x["rank"], "C": D.WAVE.get(x["rank"], ""), "D": x.get("judge"),
            "E": f"={sh}!G7", "F": f"={sh}!H7", "G": f"={sh}!I7", "H": f"={sh}!I4+{sh}!J4+{sh}!K4", "I": kg_of(x),
            "J": f"={sh}!K7", "K": f'=IF(OR(H{r}>260,I{r}>50),"不可",_xlfn.MINIFS({SG["rate"]},{SG["up"]},">="&H{r},{SG["kg"]},">="&I{r}))',
            "L": f"={sh}!N5", "M": f"={sh}!O7", "N": f"={sh}!T7", "O": f"={sh}!W7",
            "P": f"={sh}!Q7", "Q": f"=P{r}-{P['cpa']}-E{r}*{P['ret']}-200",
            "R": f"=E{r}/(1+{P['tax']})", "S": cls,
            "T": f'=IF(S{r}="F",{P["feeA"]}*MIN(E{r},{P["fth"]})+{P["feeB"]}*MAX(0,E{r}-{P["fth"]}),E{r}*IF(S{r}="A",{P["feeA"]},{P["feeB"]}))',
            "U": f"=R{r}*{P['ret']}", "V": f"=MAX({P['smin']},L{r}*{P['stor']}*{P['sdays']})", "W": f"=F{r}*G{r}*(1+{P['cn']})",
            "X": duty, "Y": f"=(F{r}*G{r}+M{r}*L{r})*X{r}", "Z": f"=M{r}*L{r}", "AA": improve(x), "AB": f"={P['cpa']}",
            "AC": f'=IF(ISNUMBER(K{r}),R{r}-T{r}-K{r}-U{r}-V{r}-W{r}-Y{r}-Z{r}-AA{r}-AB{r},"送料不可")',
            "AD": f'=IFERROR(AC{r}/R{r},"-")', "AE": f'=IFERROR(AC{r}-Q{r},"-")', "AF": f'=IFERROR(AC{r}*N{r},"-")',
            "AG": f'=IFERROR(AC{r}+AB{r}-R{r}*{P["ad10"]},"-")', "AH": f"=O{r}*(W{r}+Y{r}+Z{r})",
            "AI": f"=O{r}*(F{r}*G{r}+Z{r}+Y{r})*{P['tax']}", "AJ": f"=O{r}/N{r}",
            "AK": f'=IF(Q{r}>0,{sh}!X7/(Q{r}*N{r}),"-")',
            "AL": f'=IF(AND(ISNUMBER(AC{r}),AC{r}>0),{P["lead"]}+AJ{r}+{P["lag"]},"回収不可")',
            "AM": f'=IF(NOT(ISNUMBER(AC{r})),"C（佐川で送れない）",IF(AD{r}>={P["hi"]},"A",IF(AD{r}>={P["lo"]},"B","C")))',
            "AN": duty_note,
            "AO": T.MARKET.get(x["rank"], (None, ""))[0],
            "AP": (f'=IF(AND(ISNUMBER(AO{r}),ISNUMBER(K{r})),AO{r}/(1+{P["tax"]})-IF(S{r}="F",{P["feeA"]}*MIN(AO{r},{P["fth"]})+{P["feeB"]}*MAX(0,AO{r}-{P["fth"]}),'
                   f'AO{r}*IF(S{r}="A",{P["feeA"]},{P["feeB"]}))-K{r}-AO{r}/(1+{P["tax"]})*{P["ret"]}-V{r}-W{r}-Y{r}-Z{r}-AA{r}-AB{r},"")'),
            "AQ": T.MARKET.get(x["rank"], (None, ""))[1],
        }
        fmts = {"E": YEN, "F": CNY, "G": "0.0", "H": "0", "I": "0.0", "J": YEN, "K": YEN, "L": M3, "M": YEN, "N": "#,##0", "O": "#,##0",
                "P": YEN, "Q": YEN, "R": YEN, "T": YEN, "U": YEN, "V": YEN, "W": YEN, "X": PCT, "Y": YEN, "Z": YEN, "AA": YEN, "AB": YEN,
                "AC": YEN, "AD": PCT, "AE": YEN, "AF": YEN, "AG": YEN, "AH": YEN, "AI": YEN, "AJ": "0.0", "AK": "0.0", "AL": "0.0",
                "AO": YEN, "AP": YEN}
        for col, v in f.items():
            bold = col in ("AC", "AD", "AM", "Q")
            put(ws, f"{col}{r}", v, B.F_BOLD if bold else B.F_SMALL, fmt=fmts.get(col),
                fill=B.FILL_IN if col in ("I", "S", "X", "AA", "AO") else None, align=B.WRAP_TL if col in ("AN", "D", "AQ") else B.WRAP_C)
        cell = put(ws, f"B{r}", x["name"], B.F_LINK, align=B.WRAP_TL)
        link_sheet(cell, f"{sh}!A1")
        ws.row_dimensions[r].height = 30
    last = rows[-1][1]
    for txt, fill in (("A", B.FILL_GO), ("B", B.FILL_COND), ("C", B.FILL_NO)):
        ws.conditional_formatting.add(f"AM5:AM{last}", FormulaRule(formula=[f'LEFT(AM5,1)="{txt}"'], fill=fill))
    ws.conditional_formatting.add(f"AC5:AE{last}", CellIsRule(operator="lessThan", formula=["0"], font=Font(color="C00000", bold=True)))
    ws.conditional_formatting.add(f"AP5:AP{last}", CellIsRule(operator="lessThan", formula=["0"], font=Font(color="C00000", bold=True)))
    ws.conditional_formatting.add(f"K5:K{last}", CellIsRule(operator="equal", formula=['"不可"'], fill=B.FILL_NO, font=Font(color="C00000", bold=True)))
    ws.freeze_panes = "C5"
    ws.auto_filter.ref = f"A4:AQ{last}"


def build_summary(ws, rows, E):
    ws.column_dimensions["A"].width = 6
    ws.column_dimensions["B"].width = 34
    for col, w in zip("CDEFGHIJKLMNO", (8, 10, 11, 11, 11, 9, 11, 9, 9, 11, 10, 11, 46)):
        ws.column_dimensions[col].width = w
    put(ws, "A1", f"販売着手プラン（2026-12-19）の検証結果（{DATE}）", B.F_TITLE, border=False)
    put(ws, "A2", "資料の数値を、実際にかかる費用（課税事業者の消費税・2026年の手数料・品目別関税・天瞳の保管料・中国側諸費用）とAmazon・1688の当日データで再計算。"
                  "元の50商品シート・一覧はそのまま後ろに残しています。", B.F_NOTE, border=False)
    for i, t in enumerate(SUMMARY):
        ws.merge_cells(f"A{4 + i}:O{4 + i}")
        put(ws, f"A{4 + i}", t, B.F_BASE, align=B.WRAP_TL, border=False)
        ws.row_dimensions[4 + i].height = 58
    r0 = 5 + len(SUMMARY)
    head_row(ws, r0, ["順位", "商品", "区分", "販売価額", "資料の厳しめ利益/個", "実費込み利益/個", "差", "実費込み利益率", "実費込み月間利益",
                      "資料の回収（月）", "修正後の回収（発注から・月）", "修正判定", "市場の売れ筋価格", "その価格での利益/個", "主な理由"], None, height=40)
    R = "'01_実費込み再計算'"
    order = [x for x, _ in rows if x["rank"] in D.WAVE] + [x for x, _ in rows if x["rank"] == 6]
    rowmap = {x["rank"]: r for x, r in rows}
    for i, x in enumerate(order):
        r, rr = r0 + 1 + i, rowmap[x["rank"]]
        vals = [(x["rank"], None), (x["name"], None), (f"={R}!C{rr}", None), (f"={R}!E{rr}", YEN), (f"={R}!Q{rr}", YEN), (f"={R}!AC{rr}", YEN),
                (f"={R}!AE{rr}", YEN), (f"={R}!AD{rr}", PCT), (f"={R}!AF{rr}", YEN), (f"={R}!AK{rr}", "0.0"), (f"={R}!AL{rr}", "0.0"),
                (f"={R}!AM{rr}", None), (f'=IF(ISNUMBER({R}!AO{rr}),{R}!AO{rr},"")', YEN), (f"={R}!AP{rr}", YEN), (REASON.get(x["rank"], ""), None)]
        for j, (v, fmt) in enumerate(vals, start=1):
            put(ws, f"{CL(j)}{r}", v, B.F_BOLD if j in (6, 12) else B.F_SMALL, fmt=fmt, align=B.WRAP_TL if j in (2, 15) else B.WRAP_C)
        ws.row_dimensions[r].height = 44
    last = r0 + len(order)
    for txt, fill in (("A", B.FILL_GO), ("B", B.FILL_COND), ("C", B.FILL_NO)):
        ws.conditional_formatting.add(f"L{r0 + 1}:L{last}", FormulaRule(formula=[f'LEFT(L{r0 + 1},1)="{txt}"'], fill=fill))
    ws.conditional_formatting.add(f"F{r0 + 1}:G{last}", CellIsRule(operator="lessThan", formula=["0"], font=Font(color="C00000", bold=True)))
    ws.conditional_formatting.add(f"N{r0 + 1}:N{last}", CellIsRule(operator="lessThan", formula=["0"], font=Font(color="C00000", bold=True)))
    ws.freeze_panes = f"C{r0 + 1}"


def build_cash(ws, rows):
    """Month-by-month cash of the first wave: order paid in month 0, sales start after the lead time."""
    put(ws, "A1", "第1陣の資金繰り（発注月＝0。販売開始は前提条件の月数後、入金は翌月）", B.F_TITLE, border=False)
    put(ws, "A2", "初回ロットのみ（追加発注なし）。支払＝初回発注の資金（原価・中国側諸費用・関税・国際送料）＋輸入消費税（後の申告で控除されるが一旦は現金で払う）。"
                  "入金＝売れた個数×（実費込み利益＋仕入関連費用の回収分）。", B.F_NOTE, border=False)
    R = "'01_実費込み再計算'"
    first = [(x, r) for x, r in rows if D.WAVE.get(x["rank"]) == "第1陣"]
    head = ["月"]
    for x, _ in first:
        head += [f"{x['name'][:10]} 販売数", "入出金", "累計"]
    head += ["3商品の累計"]
    head_row(ws, 4, head, [6] + [10, 11, 11] * len(first) + [12], height=40)
    for m in range(0, 9):
        r = 5 + m
        put(ws, f"A{r}", m, B.F_BOLD, align=B.WRAP_C)
        tot = []
        for k, (x, rr) in enumerate(first):
            c0 = 2 + k * 3
            cs, cc, ccum = CL(c0), CL(c0 + 1), CL(c0 + 2)
            start = f"ROUNDUP({P['lead']},0)"
            sold_prev = f"SUM({cs}$5:{cs}{r - 1})" if m > 0 else "0"
            put(ws, f"{cs}{r}", f"=IF({m}>={start},MIN({R}!N{rr},{R}!O{rr}-{sold_prev}),0)", B.F_SMALL, fmt="#,##0", align=B.WRAP_C)
            unit_cash = f"(IFERROR({R}!AC{rr},0)+{R}!W{rr}+{R}!Y{rr}+{R}!Z{rr})"
            pay = f"-({R}!AH{rr}+{R}!AI{rr})" if m == 0 else "0"
            inflow = f"+{CL(c0)}{r - 1}*{unit_cash}" if m > 0 else ""
            vat_back = ""
            put(ws, f"{cc}{r}", f"={pay}{inflow}{vat_back}", B.F_SMALL, fmt=YEN)
            put(ws, f"{ccum}{r}", f"=SUM({cc}$5:{cc}{r})", B.F_BOLD, fmt=YEN)
            tot.append(f"{ccum}{r}")
        put(ws, f"{CL(2 + len(first) * 3)}{r}", "=" + "+".join(tot), B.F_BOLD, fmt=YEN)
    ws.conditional_formatting.add(f"B5:{CL(2 + len(first) * 3)}13", CellIsRule(operator="lessThan", formula=["0"], font=Font(color="C00000")))
    put(ws, "A15", "累計がプラスに転じた月＝初回ロットの回収月（輸入消費税は申告時に控除されるため、実際の負担はその分小さい）。"
                   "資料の『0.8〜1.7ヶ月』は発注から販売開始までの期間と入金の遅れを含まない。", B.F_NOTE, border=False)
    ws.freeze_panes = "B5"


def build_amazon(ws):
    put(ws, "A1", f"Amazon.co.jp の実勢（{DATE} 取得：資料の競合ASINの商品ページと市場検索の上位）", B.F_TITLE, border=False)
    put(ws, "A2", "月販＝『過去1か月でN点以上購入』の下限（0＝バッジ無し）。検索は1ページ目、¥2,000以上を月販→評価数の順。", B.F_NOTE, border=False)
    head_row(ws, 4, ["順位", "商品", "区分", "ASIN", "価格", "月販", "評価数", "★", "商品名（クリックでAmazon）"], [5, 24, 14, 13, 9, 7, 8, 5, 80], height=30)
    r = 5
    for x in sorted(PLAN, key=lambda x: x["rank"]):
        key = D.KEY.get(x["rank"])
        if not key or key not in RES:
            continue
        d = RES[key]
        items = []
        for a, det in (d.get("det") or {}).items():
            items.append(("資料の競合（商品ページ）", dict(asin=a, price=det.get("price"), bought=det.get("bought"), reviews=det.get("reviews"),
                                                      rating=det.get("rating"), title=det.get("title", ""))))
        seen = {a for a in (d.get("det") or {})}
        cards = [c for kw, lst in (d.get("search") or {}).items() for c in lst if (c.get("price") or 0) >= 2000]
        for c in sorted(cards, key=lambda c: (-(c.get("bought") or 0), -(c.get("reviews") or 0))):
            if c["asin"] in seen:
                continue
            seen.add(c["asin"])
            items.append(("市場上位", c))
            if len(items) >= 8:
                break
        for tag, c in items:
            vals = [x["rank"], x["name"][:20], tag, c["asin"], c.get("price"), c.get("bought") or 0, c.get("reviews"), c.get("rating"), (c.get("title") or "")[:110]]
            for j, v in enumerate(vals, start=1):
                cell = put(ws, f"{CL(j)}{r}", v, B.F_SMALL, fmt=YEN if j == 5 else ("#,##0" if j in (6, 7) else None),
                           align=B.WRAP_TL if j in (2, 9) else B.WRAP_C)
                if j == 9:
                    cell.font = B.F_LINK
                    cell.hyperlink = AMZ + c["asin"]
            r += 1
    ws.freeze_panes = "D5"


def build_1688(ws):
    put(ws, "A1", f"1688の実勢（{DATE}・検索ページのカード価格＝最安SKU）と、資料の1688リンクの種類", B.F_TITLE, border=False)
    put(ws, "A2", "商品詳細ページは自動アクセスでロボット確認（スライダー）が出るため開いていない。SKU別価格・外箱寸法は工場への見積で確認。", B.F_NOTE, border=False)
    head_row(ws, 4, ["順位", "商品", "資料の仕入原価（元）", "資料の1688リンク", "リンクの種類", "仕様一致品の件数", "P25（元）", "中央値（元）", "P75（元）",
                     "月销最多の出品（クリックで1688）", "価格（元）", "月销"], [5, 26, 9, 30, 14, 8, 8, 8, 8, 50, 8, 7], height=36)
    r = 5
    for x in sorted(PLAN, key=lambda x: x["rank"]):
        key = D.KEY.get(x["rank"])
        offers = [o for o in (RES.get(key, {}).get("cn") or []) if not o.get("ad")] if key else []
        pr = sorted(o["price"] for o in offers)

        def q(p):
            if not pr:
                return None
            k = (len(pr) - 1) * p
            f = int(k)
            c = min(f + 1, len(pr) - 1)
            return pr[f] + (pr[c] - pr[f]) * (k - f)
        top = offers[0] if offers else None
        vals = [x["rank"], x["name"][:26], x.get("cny"), str(x.get("l1688") or "")[:80], link_kind(x.get("l1688")),
                len(offers) if key else None, q(.25), q(.5), q(.75), (top or {}).get("title", "")[:60], (top or {}).get("price"), (top or {}).get("sold")]
        for j, v in enumerate(vals, start=1):
            cell = put(ws, f"{CL(j)}{r}", v, B.F_SMALL, fmt=CNY if j in (3, 7, 8, 9, 11) else ("#,##0" if j == 12 else None),
                       align=B.WRAP_TL if j in (2, 4, 10) else B.WRAP_C)
            if j == 4 and str(x.get("l1688") or "").startswith("http"):
                cell.font = B.F_LINK
                cell.hyperlink = x["l1688"]
            if j == 10 and top:
                cell.font = B.F_LINK
                cell.hyperlink = top["url"]
        if link_kind(x.get("l1688")) != "商品ページ":
            ws[f"E{r}"].fill = B.FILL_COND
        r += 1
    ws.freeze_panes = "C5"


SUMMARY, REASON = [], {}


def main(src, out):
    global SUMMARY, REASON
    wb = load_workbook(src)
    rows = [(x, 5 + i) for i, x in enumerate(sorted(PLAN, key=lambda x: x["rank"]))]
    E = {x["rank"]: calc(x) for x, _ in rows}
    SUMMARY, REASON = T.SUMMARY, T.REASON
    names = ["00_検証結果", "01_実費込み再計算", "02_資金繰り（第1陣）", "03_Amazon実勢", "04_1688実勢", "前提条件（実費）"]
    S = {n: wb.create_sheet(n) for n in names}
    build_assumptions(S["前提条件（実費）"])
    build_recalc(S["01_実費込み再計算"], rows)
    build_summary(S["00_検証結果"], rows, E)
    build_cash(S["02_資金繰り（第1陣）"], rows)
    build_amazon(S["03_Amazon実勢"])
    build_1688(S["04_1688実勢"])
    orig = [ws for ws in wb.worksheets if ws.title not in names]
    wb._sheets = [S[n] for n in names[:5]] + orig + [S["前提条件（実費）"]]
    wb.active = 0
    for ws in wb.worksheets:
        ws.sheet_view.tabSelected = ws is S["00_検証結果"]
    wb.save(out)
    for x, _ in rows:
        e = E[x["rank"]]
        fmt = lambda v, k=1: "-" if v is None else str(round(v, k) if k else round(v))  # noqa: E731
        print(f"{x['rank']:2d} {D.WAVE.get(x['rank'], ''):4s} plan {e['plan_strict']:7.0f} real {fmt(e['real'], 0):>7} m {fmt(e['m'] and e['m'] * 100):>6} "
              f"diff {fmt(e['diff'], 0):>6} pay {fmt(e['plan_pay'])}→{fmt(e['pay'])} dom {x['dom']}/{e['dom']} {judge(e):10s} {x['name'][:20]}")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])

"""仕入側と買取側が同じ商品かを点検する。

JAN・型番・容量・色・入数を比べ、「一致 / 要確認 / 不一致」と理由を返す。
片方にしか書かれていない情報は不一致にせず「要確認」に留める（推測で合格にも不合格にもしない）。
"""
from __future__ import annotations

import html
import re
import unicodedata

OK, CHECK, NG = "一致", "要確認", "不一致"
SUSPECT_RATIO = 1.5  # 買取価格 ÷ 仕入価格がこれを超えたら要確認

NOT_NEW = ["中古", "アウトレット", "展示品", "訳あり", "ジャンク", "整備済", "再生品", "開封済", "箱なし",
           "箱無し", "外装箱傷", "未検品", "バラ売り", "ばら売り", "シュリンクなし", "ダウンロード版"]
COLORS = {
    "黒": ["ブラック", "BLACK", "黒"], "白": ["ホワイト", "WHITE", "白"],
    "銀": ["シルバー", "SILVER"], "金": ["ゴールド", "GOLD"],
    "赤": ["レッド"], "青": ["ブルー"], "緑": ["グリーン"], "桃": ["ピンク"], "紫": ["パープル"],
    "灰": ["グレー", "グレイ", "GRAY", "GREY"], "橙": ["オレンジ"], "黄": ["イエロー"],
}


def norm(s) -> str:
    return unicodedata.normalize("NFKC", html.unescape(str(s or ""))).upper().strip()


def valid_jan(jan: str) -> bool:
    if not re.fullmatch(r"\d{8}|\d{13}", jan or ""):
        return False
    d = [int(c) for c in jan]
    total = sum(x * (3 if i % 2 == 0 else 1) for i, x in enumerate(reversed(d[:-1])))
    return (10 - total % 10) % 10 == d[-1]


def models(name: str) -> set[str]:
    """英字と数字を両方含む5文字以上の語を型番とみなす（容量・寸法などは除く）。"""
    out = set()
    for t in re.findall(r"[A-Z0-9][A-Z0-9\-/]{3,}[A-Z0-9]", norm(name)):
        c = re.sub(r"[\-/]", "", t)
        if len(c) < 5 or not re.search(r"[A-Z]", c) or not re.search(r"\d", c):
            continue
        if re.fullmatch(r"[\d]+(GB|TB|MB|ML|MM|CM|KG|MAH|HZ|WH|W|V|G|L|K|P|PT)+", c):
            continue
        out.add(c)
    return out


def capacities(name: str) -> set[str]:
    return {f"{n}{u}" for n, u in re.findall(r"(\d+(?:\.\d+)?)\s*(GB|TB|ML)(?![A-Z])", norm(name))}


def colors(name: str) -> set[str]:
    n = norm(name)
    return {k for k, ws in COLORS.items() if any(w in n for w in ws)}


def pack(name: str) -> dict:
    """入数の手がかり。単品パック・複数パック・BOX を分ける。"""
    n = norm(name)
    # 「拡張パック」「○枚入り×5パックセット」のような商品説明を除いてから数える
    m = re.search(r"(\d+)\s*(?:パック|PACK)", n)
    return {"packs": int(m.group(1)) if m else (1 if "パック販売" in n else None),
            "box": bool(re.search(r"BOX|ボックス|1箱", n)),
            "carton": bool(re.search(r"カートン(?!付)", n)),  # 「カートン付」は化粧箱付きの意味
            "gift_box": "カートン付" in n}


def compare(src: dict, buy: dict) -> tuple[str, list[str]]:
    """src / buy は {"jan","name","price", 任意で "model","color","capacity"}。"""
    ng, chk = [], []
    sj, bj = str(src.get("jan") or "").strip(), str(buy.get("jan") or "").strip()
    if not sj or not bj:
        chk.append("JANが片方しかない")
    elif sj != bj:
        ng.append(f"JANが違う（{sj} / {bj}）")
    for side, j in (("仕入", sj), ("買取", bj)):
        if j and not valid_jan(j):
            ng.append(f"{side}側JANのチェックデジットが不正")

    sn, bn = src.get("name") or "", buy.get("name") or ""
    if not sn.strip() or not bn.strip():
        chk.append("商品名が片方しかない")

    for w in NOT_NEW:
        if norm(w) in norm(sn):
            ng.append(f"仕入側が新品条件外の表記（{w}）")

    sm, bm = models(f"{sn} {src.get('model') or ''}"), models(f"{bn} {buy.get('model') or ''}")
    if sm and bm:
        if not any(a in b or b in a for a in sm for b in bm):
            chk.append(f"型番が一致しない（{'/'.join(sorted(sm))} / {'/'.join(sorted(bm))}）")
    elif sm or bm:
        chk.append("型番が片方にしかない")

    for label, f, key in (("容量", capacities, "capacity"), ("色", colors, "color")):
        a, b = f(f"{sn} {src.get(key) or ''}"), f(f"{bn} {buy.get(key) or ''}")
        if a and b and not a & b:
            ng.append(f"{label}が違う（{'/'.join(sorted(a))} / {'/'.join(sorted(b))}）")
        elif bool(a) != bool(b):
            chk.append(f"{label}が片方にしかない")

    p, q = pack(sn), pack(bn)
    if p["carton"] != q["carton"]:
        ng.append("カートンと単位が違う")
    if p["gift_box"] != q["gift_box"]:
        chk.append("化粧箱（カートン付）の表記が片方にしかない")
    if q["box"] and not p["box"] and p["packs"]:
        ng.append(f"入数が違う（仕入 {p['packs']}パック / 買取 BOX）")
    elif q["box"] != p["box"]:
        chk.append("BOX表記が片方にしかない")

    sp, bp = src.get("price"), buy.get("price")
    if sp and bp and bp / sp > SUSPECT_RATIO:
        chk.append(f"買取価格が仕入価格の{bp / sp:.1f}倍")
    return (NG if ng else CHECK if chk else OK), ng + chk

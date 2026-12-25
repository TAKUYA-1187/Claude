"""楽天アフィリエイト X・Threads・楽天ROOM 共通の補助ツール（標準ライブラリのみ・通信なし・投稿しない）。

  python rxt.py import dotの納品.txt --out 候補.csv      （Googleドキュメントをテキストで保存したもの）
  python rxt.py check  候補.csv --date 2026-12-25 [--ledger 台帳.csv] --out out/
  python rxt.py draft  候補.csv --date 2026-12-25 [--ledger 台帳.csv] --out out/
  python rxt.py lint   投稿文.txt [--price 3980] [--useful]
  python rxt.py report 台帳.csv --week 2026-12-28 --out out/

空欄は「未確認・未取得」として扱い、0 とは区別する。
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import json
import math
import re
import sys
import unicodedata
import urllib.parse
from difflib import SequenceMatcher
from pathlib import Path

HERE = Path(__file__).resolve().parent
RULES = json.loads((HERE / "rules.json").read_text(encoding="utf-8"))
C = RULES["基準"]
MEDIA = list(RULES["媒体"])  # X・Threads・楽天ROOM
UNKNOWN = "媒体不明"
LINK_SLOT = "［Museが発行したX用リンク］"
SLOT_RE = re.compile(r"［Museが発行した[^］]*用リンク］")
RAKUTEN_LINK_HOSTS = {"a.r10.to", "hb.afl.rakuten.co.jp"}

# 台帳の列名のゆれ。左が標準名
ALIASES = {
    "媒体": ["SNS", "チャネル", "プラットフォーム"],
    "投稿ID": ["ID", "post_id"], "公開日時": ["投稿日時", "実投稿日時JST", "公開日時JST", "日時"],
    "種別": ["区分"], "型": ["成功者型", "投稿型"], "商品名": ["商品"],
    "商品URL": ["楽天商品URL", "元URL", "商品ページURL"], "本文": ["投稿文", "投稿本文"],
    "公開URL": ["投稿URL", "XのURL", "XURL"], "表示数": ["表示", "インプレッション", "imp"],
    "クリック数": ["クリック", "リンククリック"], "成果件数": ["成約", "成約数", "発生件数"],
    "発生報酬": ["発生"], "確定報酬": ["確定"], "計測日時": ["確認日時"],
}


# ---------- 読み取り ----------
def read_csv(path) -> list[dict]:
    raw = Path(path).read_bytes()
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = raw.decode("cp932")
    rows = list(csv.DictReader(text.splitlines(keepends=True)))
    return [{(k or "").strip(): (v or "").strip() if not isinstance(v, list) else v for k, v in r.items()} for r in rows]


def write_csv(path: Path, rows: list[dict], cols: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, cols, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)


def read_ledger(path) -> list[dict]:
    rows = read_csv(path)
    out = []
    for r in rows:
        n = dict(r)
        for std, alts in ALIASES.items():
            if std not in n:
                n[std] = next((r[a] for a in alts if a in r), "")
        n["媒体"] = media_of(n)
        out.append(n)
    if rows and not any(k in rows[0] for k in ("公開日時", *ALIASES["公開日時"])):
        raise SystemExit("台帳に「公開日時」にあたる列がありません。templates/台帳.csv の列名に合わせてください")
    return out


def media_of(r: dict) -> str:
    """媒体名をそろえる。空欄なら公開URLから判断し、分からなければ「媒体不明」。"""
    s = unicodedata.normalize("NFKC", r.get("媒体") or "").strip().lower()
    for name, words in (("楽天ROOM", ("room", "ルーム")), ("Threads", ("threads", "スレッズ")), ("X", ("twitter", "ツイッター"))):
        if any(w in s for w in words):
            return name
    if s == "x":
        return "X"
    host = urllib.parse.urlsplit((r.get("公開URL") or "").strip()).netloc.lower().removeprefix("www.")
    return {"x.com": "X", "twitter.com": "X", "threads.com": "Threads", "threads.net": "Threads", "room.rakuten.co.jp": "楽天ROOM"}.get(host, UNKNOWN)


def num(s) -> float | None:
    """数値にする。空欄・読めない値は None（0 にしない）。"""
    s = unicodedata.normalize("NFKC", str(s or "")).replace(",", "").replace("円", "").replace("¥", "").replace("件", "").strip()
    s = s.rstrip("~〜%")
    return float(s) if re.fullmatch(r"-?\d+(\.\d+)?", s) else None


def when(s) -> dt.datetime | None:
    s = str(s or "").strip().replace("/", "-").replace("T", " ").replace(" JST", "")
    s = re.sub(r"\+09:?00$", "", s)
    for f in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d"):
        try:
            return dt.datetime.strptime(s, f)
        except ValueError:
            pass
    return None


# ---------- 商品の同定 ----------
def item_key(url: str) -> str | None:
    """楽天の商品URLを「店/商品番号」にする。広告リンクは包みを外す。短縮リンクは特定できないので None。"""
    for _ in range(4):
        p = urllib.parse.urlsplit((url or "").strip())
        host = p.netloc.lower()
        if host == "hb.afl.rakuten.co.jp":
            q = urllib.parse.parse_qs(p.query)
            url = (q.get("pc") or q.get("m") or [""])[0]
            continue
        if host in ("item.rakuten.co.jp", "m.rakuten.co.jp"):
            seg = [x for x in urllib.parse.unquote(p.path).split("/") if x]
            if len(seg) >= 2:
                return f"{seg[0]}/{seg[1]}".lower()
        if host == "books.rakuten.co.jp":
            m = re.match(r"/rb/(\d+)", p.path)
            if m:
                return f"books/{m.group(1)}"
        return None
    return None


def norm_name(s: str) -> str:
    return re.sub(r"[^0-9a-zぁ-んァ-ヶ一-龠ー]", "", unicodedata.normalize("NFKC", s or "").lower())


def models(s: str) -> set[str]:
    """型番らしい語（英字と数字を含む5文字以上）。"""
    s = unicodedata.normalize("NFKC", s or "").upper()
    return {t.replace("-", "") for t in re.findall(r"[A-Z0-9][A-Z0-9-]{4,}", s) if re.search(r"[A-Z]", t) and re.search(r"\d", t)}


def same_product(a: str, b: str) -> bool:
    if models(a) & models(b):
        return True
    x, y = norm_name(a), norm_name(b)
    return bool(x and y) and SequenceMatcher(None, x, y).ratio() >= C["名称類似しきい値"]


# ---------- dotの納品文書の取り込み ----------
CAND_COLS = (HERE / "templates" / "候補.csv").read_text(encoding="utf-8").strip().split(",")


def jp(s: str) -> str:
    """NFKCで半角になった記号を、日本語の文の中では全角に戻す。"""
    s = re.sub(r"(?<=[^\x00-\x7f]):(?!//)", "：", s)
    return re.sub(r"\(([^()]*[^\x00-\x7f][^()]*)\)", r"（\1）", s)


def parse_doc(text: str) -> tuple[list[dict], list[str]]:
    """「01 商品名｜店」「事実：価格／★評価／件数」「A：」「B：」「商品 URL」「価格 URL」の形を候補CSVの行にする。

    読めなかった項目は空欄のままにし、2つ目の戻り値で知らせる。
    """
    text = unicodedata.normalize("NFKC", text.lstrip("\ufeff")).replace("\r", "").replace("\\_", "_").replace("\\#", "#").replace("|", "｜")
    m = re.search(r"対象[::]\s*(\d{4})年(\d{1,2})月(\d{1,2})日", text) or re.search(r"RAK-X-(\d{4})(\d{2})(\d{2})-", text)
    day = f"{int(m[1])}-{int(m[2]):02d}-{int(m[3]):02d}" if m else ""
    m = (re.search(r"調査[::]\s*(\d{4})年(\d{1,2})月(\d{1,2})日\s*(\d{1,2}:\d{2})", text)
         or re.search(r"確認[::]\s*(\d{4})-(\d{1,2})-(\d{1,2})\s+(\d{1,2}:\d{2})", text))
    seen = f"{int(m[1])}-{int(m[2]):02d}-{int(m[3]):02d} {m[4].zfill(5)}" if m else ""
    # 商品欄だけを読む（お役立ち案も「01」で始まるため、「事実:」が続くものに限る）
    heads = list(re.finditer(r"(?m)^(?:#+\s*)?(\d{2})\s+(.+)\n+\s*事実[::]", text))
    rows, notes = [], [f"{n}が読めない" for n, v in (("対象日", day), ("調査日時", seen)) if not v]
    for i, h in enumerate(heads):
        body = text[h.start():heads[i + 1].start() if i + 1 < len(heads) else len(text)]
        body = re.split(r"(?m)^(?:#+\s*)?(?:[B-D]｜|【)", body)[0]
        line = lambda label: (re.search(rf"(?m)^{label}[::]\s*(.+)$", body) or ["", ""])[1].strip()
        fact, unsure = line("事実"), line("未確認(?:・公開前確認)?")
        angle = lambda v: jp(re.sub(r"^#?PR\s*", "", line(rf"(?:推測・)?(?:切り口)?{v}")))
        name, _, shop = h[2].strip().partition("｜")
        price = re.search(r"([\d,]+)円(\s*[~〜])?", fact)
        star, cnt = re.search(r"★\s*([\d.]+)", fact), re.search(r"([\d,]+)件", fact)
        url = re.search(r"(?m)^商品[::\s]\s*(https?://\S+)", body)
        src = re.search(r"(?m)^価格(?:・順位)?[::\s]\s*(https?://\S+)", body)
        num_id = re.search(r"/daily/(\d+)", src[1]) if src else None
        genre = RULES["ランキング番号"].get(num_id[1], "") if num_id else ""
        limits = [x for x in fact.split("。") if re.search(r"まで|締切|期間限定", x)]
        spec = [x.strip() for x in fact.split("。") if x.strip() and x not in limits and not re.search(r"★|料率|\d位|クーポン|セール|ポイント", x)]
        rid = f"D{day[5:7]}{day[8:]}-{h[1]}"
        said = re.search(r"料率(?:ジャンル)?\s*(\d+)%", fact)
        if said and RULES["ジャンル料率"].get(genre) != int(said[1]):
            notes.append(f"{rid}：文書の料率{said[1]}%と料率表が合わない（{genre or 'ジャンル不明'}）")
        row = {"候補ID": rid, "対象日": day, "商品名": jp(name.strip()), "ショップ": shop.strip(), "ジャンル": genre,
               "商品URL": url[1] if url else "", "価格": price[1].replace(",", "") if price else "",
               "価格種別": "最低表示" if price and price[2] else "通常", "評価": star[1] if star else "",
               "レビュー数": cnt[1].replace(",", "") if cnt else "", "価格確認日時": seen, "価格出典": src[1] if src else "",
               "特徴": "。".join(spec), "案A": angle("A"), "案B": angle("B"),
               "注意事項": "。".join([f"期限：{x.strip()}" for x in limits] + ([unsure.rstrip("。")] if unsure else []))}
        rows.append(row)
        notes += [f"{rid}：{k}が読めない" for k in ("商品URL", "価格", "評価", "レビュー数", "ジャンル", "案A", "案B") if not row[k]]
    if not rows:
        notes.append("商品候補を1件も読めない")
    return rows, notes


def parse_useful(text: str) -> list[str]:
    """納品文書のお役立ち案（リンクなし投稿）を取り出す。"""
    text = unicodedata.normalize("NFKC", text).replace("\r", "").replace("\\.", ".").replace("|", "｜")
    m = re.search(r"(?m)^.*役立ち投稿.*案.*$", text)
    if not m:
        return []
    part = re.split(r"(?m)^(?:【|[A-D]｜)", text[m.end():])[0]
    return [jp(x.strip()) for x in re.findall(r"(?m)^\d{1,2}(?:\.|\s)\s*(.+)$", part)]


# ---------- 候補チェック ----------
def day_plan(day: dt.date) -> tuple[int, int]:
    """(商品投稿数, お役立ち投稿数)"""
    sale = any(a <= day.isoformat() <= b for a, b in RULES["セール期間"])
    return (5, 0) if sale or day.day % 5 == 0 else (4, 1)


def quota(media: str, day: dt.date) -> tuple[int, int]:
    """媒体ごとの1日の本数。Xは従来の配分、ほかは rules.json の値。"""
    p = RULES["媒体"][media]["1日の本数"]
    return day_plan(day) if p == "曜日配分" else tuple(p)


def rate_of(r: dict, day: dt.date) -> tuple[float | None, int, str]:
    """(料率%, 優先段 0=料率アップ確認済み 1=4%ジャンル 2=その他, 説明)"""
    base = RULES["ジャンル料率"].get(r.get("ジャンル", ""))
    up, seen = num(r.get("料率アップ")), when(r.get("料率アップ確認日時"))
    if up:
        # 料率は毎日0時に更新されるため、投稿日当日の確認だけを「確認済み」とする
        if seen and seen.date() == day:
            return up, 0, f"料率アップ{up:g}%（確認済み）"
        note = f"料率アップ{up:g}%は投稿日当日の確認なし"
    else:
        note = "料率アップ未確認"
    if base is None:
        return None, 2, f"ジャンル不明・{note}"
    return base, 1 if base >= 4 else 2, f"ジャンル{base}%・{note}"


def score(price, rate, rating, reviews, up_confirmed) -> tuple[float, float | None]:
    """100点満点＝想定報酬40・評価20・レビュー20・価格帯20。想定報酬は表示価格×料率の目安。"""
    reward = None
    if price is not None and rate is not None:
        reward = price * rate / 100
        if not up_confirmed:
            reward = min(reward, RULES["報酬上限_1個"])
    s = 40 * min((reward or 0) / 320, 1)  # 320円＝8,000円×4%で満点
    s += 20 * max(0, min(((rating or 0) - C["評価下限"]) / (5 - C["評価下限"]), 1))
    rv = reviews or 0
    s += 20 * max(0, min(math.log10(max(rv, 1) / C["レビュー下限"]) / math.log10(20), 1))  # 1万件で満点
    if price is not None and C["価格下限"] <= price <= C["価格上限"]:
        s += 20
    return round(s, 1), None if reward is None else round(reward)


def dup_in(rows: list[dict], key: str | None, name: str, day: dt.date) -> tuple[str, dict | None, int]:
    """直近の投稿と比べる。("重複"か"疑い"か"", 相手の投稿, 何日前)"""
    suspect = ("", None, 0)
    for p in sorted(rows, key=lambda p: when(p["公開日時"]), reverse=True):
        days = (day - when(p["公開日時"]).date()).days
        if days >= C["再掲禁止日数"]:
            continue
        if key and key == item_key(p.get("商品URL")):
            return "重複", p, days
        if not suspect[0] and same_product(name, p.get("商品名", "")):
            suspect = ("疑い", p, days)
    return suspect


def expired(r: dict, day: dt.date) -> list[str]:
    """注意事項・特徴にある「M/Dまで」「M/D正午まで」が、投稿日の終わりより前に切れるものを返す。"""
    text = unicodedata.normalize("NFKC", f"{r.get('注意事項', '')} {r.get('特徴', '')}")
    out = []
    for m in re.finditer(r"(?<![\d/])(\d{1,2})/(\d{1,2})\s*(正午|\d{1,2}:\d{2})?\s*まで", text):
        year = day.year + (1 if int(m[1]) == 1 and day.month == 12 else -1 if int(m[1]) == 12 and day.month == 1 else 0)
        try:
            d = dt.date(year, int(m[1]), int(m[2]))
        except ValueError:
            continue
        if d < day:
            out.append(f"期限切れ：{m[0]}")
        elif d == day and m[3]:
            out.append(f"当日中に期限が切れる：{m[0]}")
    return out


def check(cands: list[dict], ledger: list[dict] | None, day: dt.date, media=("X",), prev: list[dict] = ()) -> list[dict]:
    """media＝投稿を考えている媒体。どの媒体にも出せない候補だけを除外にする。prev＝前日までの候補。"""
    posted = [p for p in ledger or [] if p.get("種別") != "お役立ち" and when(p.get("公開日時"))]
    unknown_links = sum(1 for p in posted if not item_key(p.get("商品URL")) and not p.get("商品名"))
    out, seen = [], []
    for r in cands:
        ng, warn = [], []
        key, name = item_key(r.get("商品URL")), r.get("商品名", "")
        price, rating, reviews = num(r.get("価格")), num(r.get("評価")), num(r.get("レビュー数"))
        rate, tier, rate_note = rate_of(r, day)

        # 重複
        if not key:
            ng.append("商品URLから楽天の商品を特定できない")
        for k2, n2, id2 in seen:
            if key and key == k2:
                ng.append(f"候補内で重複（{id2}）")
                break
            if same_product(name, n2):
                warn.append(f"候補内に同じ商品の疑い（{id2}）")
                break
        seen.append((key, name, r.get("候補ID", "")))
        usable, dups = [], []
        if ledger is None:
            usable, dup = list(media), "未照合（台帳なし）"
        else:
            for m in MEDIA:
                # 媒体が分からない投稿は、どの媒体の投稿でもありうるものとして数える
                kind, p, days = dup_in([p for p in posted if media_of(p) in (m, UNKNOWN)], key, name, day)
                if kind != "重複" and m in media:
                    usable.append(m)
                if kind:
                    dups.append(f"{m}：{'重複' if kind == '重複' else '重複の疑い'}（{p.get('投稿ID')}・{days}日前）")
            dup = "／".join(dups) or (f"一部未照合（商品を特定できない投稿{unknown_links}件）" if unknown_links else "重複なし")
            if not usable:
                ng.append("投稿済み商品（使える媒体なし）")
            elif dups:
                warn.append("投稿済み、または同じ商品の疑い。出す場合は切り口と文面を変える")
        for q in prev:
            if key and key == item_key(q.get("商品URL")):
                warn.append(f"前の候補と同じ商品（{q.get('候補ID')}）")
                break
        if re.search(RULES["薬機法の対象外語"], unicodedata.normalize("NFKC", name)):
            ng.append("薬機法の対象になりうる商品（当面は扱わない）")
        elif r.get("ジャンル") in RULES["薬機法を確認するジャンル"]:
            warn.append("薬機法の対象商品でないか確認")

        # 基準
        for label, v, lo in (("評価", rating, C["評価下限"]), ("レビュー数", reviews, C["レビュー下限"])):
            if v is None:
                ng.append(f"{label}が未記入")
            elif v < lo:
                ng.append(f"{label}{v:g}が基準{lo:g}未満")
        if price is None:
            ng.append("価格が未記入")
        elif not C["価格下限"] <= price <= C["価格上限"]:
            warn.append(f"価格{price:,.0f}円が目安{C['価格下限']:,}〜{C['価格上限']:,}円の外")
        if r.get("価格種別") == "最低表示":
            warn.append("価格は最低表示額（選択肢ごとの価格を確認）")
        warn += expired(r, day)
        if rate is None:
            warn.append("ジャンルが料率表にない")

        # 投稿前にMuseが実画面で埋める項目
        todo = []
        if r.get("在庫確認") != "あり":
            todo.append("在庫")
        t = when(r.get("価格確認日時"))
        if not t or t.date() != day or r.get("価格種別") == "最低表示":  # 価格は投稿日当日の確認を必須にする
            todo.append("価格")
        if tier != 0:
            todo.append("料率アップの有無")
        todo.append("成果対象店舗か")
        s, reward = score(price, rate, rating, reviews, tier == 0)
        out.append({**r, "商品キー": key or "", "判定": "除外" if ng else "条件付き" if warn else "適合",
                    "優先段": tier, "スコア": s, "想定報酬_目安円": "" if reward is None else reward, "料率": rate_note,
                    "重複": dup, "使える媒体": "・".join(usable), "除外理由": "／".join(ng), "注意": "／".join(warn), "投稿前にMuseが確認": "・".join(todo)})
    rank = {"適合": 0, "条件付き": 1, "除外": 2}
    in_band = lambda r: "目安" not in r["注意"]
    out.sort(key=lambda r: (r["判定"] == "除外", r["優先段"], not in_band(r), rank[r["判定"]], -r["スコア"]))
    for i, r in enumerate(out, 1):
        r["順位"] = i if r["判定"] != "除外" else ""
    return out


CHECK_COLS = ["順位", "候補ID", "判定", "商品名", "スコア", "優先段", "想定報酬_目安円", "価格", "価格種別", "評価", "レビュー数",
              "ジャンル", "料率", "重複", "使える媒体", "除外理由", "注意", "投稿前にMuseが確認", "商品キー", "商品URL"]


# ---------- 投稿文 ----------
def x_len(text: str) -> int:
    """Xの文字数（日本語2・英数1・URL23。280以内）。リンク欄は23で数える。"""
    text = SLOT_RE.sub("https://a.r10.to/x", unicodedata.normalize("NFC", text))
    urls = re.findall(r"https?://[!-~]+", text)
    rest = re.sub(r"https?://[!-~]+", "", text)
    return 23 * len(urls) + sum(1 if o <= 4351 or 8192 <= o <= 8205 or 8208 <= o <= 8223 or 8242 <= o <= 8247 else 2 for o in map(ord, rest))


def length(text: str, media: str) -> int:
    """媒体ごとの数え方での文字数。X以外は見たままの文字数（リンク欄は30字とみなす）。"""
    return x_len(text) if media == "X" else len(SLOT_RE.sub("x" * 30, unicodedata.normalize("NFC", text)))


def lint(text: str, cand: dict | None = None, past: list[str] = (), useful: bool = False, media: str = "X") -> list[str]:
    """公開前の機械点検。問題の一覧を返す（空なら合格）。内容の正しさは保証しない。"""
    bad = []
    flat = unicodedata.normalize("NFKC", text)
    urls = re.findall(r"https?://[!-~]+", text)
    media = media if media in MEDIA else "X"
    conf = RULES["媒体"][media]
    n = length(text, media)
    if n > conf["文字数上限"]:
        bad.append(f"文字数超過 {n}/{conf['文字数上限']}")
    for label, pat in RULES["禁止表現"]:
        m = re.search(pat, flat, re.I)
        if m:
            bad.append(f"{label}：「{m.group(0)}」")
    links = len(urls) + len(SLOT_RE.findall(text))
    if useful:
        if links:
            bad.append("お役立ち投稿にリンクがある")
    else:
        # 「PRなし」「広告ではありません」のような打ち消しは、表記があることにしない
        if not re.match(r"[#＃]?(PR|広告|プロモーション)(?![A-Za-z])(?!\s*(なし|無し|では|じゃ|でない|ではない))", text.lstrip()):
            bad.append("先頭にPR表記がない")
        if links != conf["リンク数"]:
            bad.append(f"リンクが{links}本（{media}は{conf['リンク数']}本にする）")
        for u in urls:
            if urllib.parse.urlsplit(u).netloc.lower() not in RAKUTEN_LINK_HOSTS:
                bad.append(f"楽天が発行したリンクではない：{u}")
        if "楽天" not in re.sub(r"https?://\S+", "", text):
            bad.append("リンク先が楽天と分からない")
    prices = [int(p.replace(",", "")) for p in re.findall(r"(\d[\d,]*)円", flat)]
    if prices and not useful:
        ref = num((cand or {}).get("価格"))
        if ref is None or any(p != ref for p in prices):
            bad.append("本文の価格が確認済み価格と一致しない")
        if not re.search(r"\d{1,2}/\d{1,2}.{0,8}(時点|確認)", flat):
            bad.append("価格に確認日時がない")
    core = lambda s: re.sub(r"https?://\S+|\s|[#＃]PR|" + SLOT_RE.pattern, "", s)
    for old in past:
        if core(old) and SequenceMatcher(None, core(text), core(old), autojunk=False).ratio() >= C["本文類似しきい値"]:
            bad.append("過去・同日の投稿と似すぎている")
            break
    return bad


def points(cand: dict, day: dt.date, n: int) -> list[str]:
    """ジャンル別の確認ポイントをn個。候補と日付で入れ替え、毎回同じ並びにしない。"""
    pool = RULES["確認ポイント"].get(cand.get("ジャンル", "")) or RULES["確認ポイント"]["共通"]
    k = (day.toordinal() + int(re.sub(r"\D", "", cand.get("候補ID", ""))[-2:] or 0)) % len(pool)
    return (pool[k:] + pool[:k])[:n]


def build(cand: dict, body: str, day: dt.date, media: str = "X") -> str:
    """PR→本文→商品名→価格（当日確認済みの時だけ）→リンク。長ければ商品名を縮める。"""
    price_line = ""
    t = when(cand.get("価格確認日時"))
    if t and t.date() == day and cand.get("価格種別") != "最低表示" and num(cand.get("価格")):
        price_line = f"{num(cand['価格']):,.0f}円（{t.month}/{t.day} {t:%H:%M}時点・税込、変動あり）\n"
    name = cand.get("短縮名") or cand.get("商品名", "")
    if media == "Threads":  # 会話の入口になる本文→見るところ→商品
        see = "\n".join(f"・{x}" for x in points(cand, day, 3))
        return f"#PR\n{body.strip()}\n\n選ぶ前に見ておきたいところ\n{see}\n\n{name}\n{price_line}楽天市場で詳細を見る\n［Museが発行したThreads用リンク］"
    if media == "楽天ROOM":  # 商品は投稿に付くためリンクなし。商品ページの表記と確認点を短く
        spec = f"商品ページの表記：{cand['特徴']}\n" if cand.get("特徴") else ""
        tag = re.split(r"[・、]", cand.get("ジャンル") or "お買い物")[0]
        return f"#PR\n{body.strip()}\n\n{spec}確認したい点：{'／'.join(points(cand, day, 2))}\n{price_line}\n#楽天ROOM #{tag}"
    while True:
        text = f"#PR\n{body.strip()}\n\n{name}\n{price_line}楽天市場で詳細を見る\n{LINK_SLOT}"
        if x_len(text) <= 280 or len(name) <= 12:
            return text
        name = name.rstrip("…")[:-2] + "…"


def allocate(checked: list[dict], day: dt.date, media) -> list[tuple[dict, str, str]]:
    """候補を媒体に割り振る（同じ日に同じ商品を複数の媒体へ出さない）。残りは予備。"""
    left, out = [r for r in checked if r["判定"] != "除外"], []
    for m in media:
        want = quota(m, day)[0]
        ok = lambda r: m in (r.get("使える媒体") or "X").split("・")
        for cap in (C["同じ媒体の同ジャンル_1日"], 99):  # まずジャンルを散らし、足りなければ緩める
            for r in list(left):
                mine = [x for x, mm, _ in out if mm == m]
                if len(mine) < want and ok(r) and sum(x.get("ジャンル") == r.get("ジャンル") for x in mine) < cap:
                    out.append((r, m, "当日枠"))
                    left.remove(r)
    for r in left:
        m = next((m for m in media if m in (r.get("使える媒体") or "X").split("・")), None)
        if m:
            out.append((r, m, "予備"))
    return out


def drafts(checked: list[dict], day: dt.date, past: list[str], media=("X",)) -> list[dict]:
    """案A・案Bのうち点検に通った方を1本だけ選ぶ。通らなければ理由を残す。媒体をまたいでも似た文面は不合格。"""
    out, texts = [], list(past)
    for r, m, slot in allocate(checked, day, media):
        tried, pick = [], None
        for v in ("BA" if m == "Threads" else "AB"):
            if not r.get(f"案{v}"):
                continue
            text = build(r, r[f"案{v}"], day, m)
            bad = lint(text, r, texts, media=m)
            if not bad:
                pick = (v, text)
                break
            tried.append((v, text, bad))
        d = {"媒体": m, "候補ID": r["候補ID"], "商品名": r["商品名"], "商品URL": r.get("商品URL", ""), "ジャンル": r.get("ジャンル", ""), "判定": r["判定"],
             "注意": r["注意"], "確認": r["投稿前にMuseが確認"], "注意事項": r.get("注意事項", ""), "枠": slot}
        if pick:
            texts.append(pick[1])
            d.update(案=pick[0], 本文=pick[1], 文字数=length(pick[1], m), 結果="合格")
        else:
            v, text, bad = tried[0] if tried else ("-", "", ["案A・案Bが空欄"])
            d.update(案=v, 本文=text, 文字数=length(text, m), 結果="要修正：" + "／".join(bad), 枠="-")
        out.append(d)
    return out


def useful_drafts(ideas: list[str], day: dt.date, past: list[str], media) -> list[dict]:
    """お役立ち案を媒体に1本ずつ割り振る（同じ案を複数の媒体に出さない）。"""
    slots = [m for m in media for _ in range(quota(m, day)[1])]
    out = []
    for i, text in enumerate(ideas):
        m = slots[i] if i < len(slots) else ""
        bad = lint(text, past=past, useful=True, media=m or "X")
        out.append({"媒体": m or "予備", "本文": text, "結果": "合格" if not bad else "要修正：" + "／".join(bad)})
    return out


def drafts_md(ds: list[dict], day: dt.date, useful_ds: list[dict] = (), media=("X",)) -> str:
    ok = sum(1 for d in ds if d["結果"] == "合格")
    need = "、".join(f"{m} 商品{quota(m, day)[0]}・お役立ち{quota(m, day)[1]}" for m in media)
    md = [f"# {day} 投稿ドラフト（未投稿）", "", f"当日枠：{need}。機械点検に合格：{ok}/{len(ds)}本。",
          "1本ずつ人が確認して手で公開する。まとめて自動投稿しない。",
          "公開前にMuseが実画面の確認とリンク発行を行う。合格は形式の点検結果で、内容の正しさは保証しない。"]
    for d in ds:
        md += ["", f"## 【{d['媒体']}・{d['枠']}】{d['候補ID']} {d['商品名']}（案{d['案']}・{d['文字数']}/{RULES['媒体'][d['媒体']]['文字数上限']}）", f"- 点検：{d['結果']}", f"- 判定：{d['判定']}　{d['注意']}",
               f"- 投稿前に確認：{d['確認']}"]
        if d["注意事項"]:
            md.append(f"- 商品ごとの注意：{d['注意事項']}")
        md += ["", "```", d["本文"], "```"]
    if useful_ds:
        md += ["", "# お役立ち投稿（リンクなし）"]
        for d in useful_ds:
            md += ["", f"## 【{d['媒体']}】点検：{d['結果']}", "", "```", d["本文"], "```"]
    return "\n".join(md) + "\n"


# ---------- 台帳集計 ----------
def tally(rows: list[dict]) -> dict:
    """計測値があるものだけを合計する。率は、分母と分子の両方がある投稿だけで計算する。"""
    v = {k: [num(r.get(k)) for r in rows] for k in ("表示数", "クリック数", "成果件数", "発生報酬", "確定報酬")}
    total = lambda k: sum(x for x in v[k] if x is not None) if any(x is not None for x in v[k]) else None

    def ratio(a, b):
        ps = [(x, y) for x, y in zip(v[a], v[b]) if x is not None and y is not None]
        den = sum(y for _, y in ps)
        return sum(x for x, _ in ps) / den if den else (math.nan if ps else None)  # 分母が0なら nan
    return {"投稿数": len(rows), "計測済み": sum(x is not None for x in v["表示数"]), **{k: total(k) for k in v},
            "CTR": ratio("クリック数", "表示数"), "CVR": ratio("成果件数", "クリック数"),
            "EPC": ratio("発生報酬", "クリック数"), "千表示報酬": None if (e := ratio("発生報酬", "表示数")) is None else e * 1000}


def show(x, kind="") -> str:
    if x is None:
        return "未取得"
    if math.isnan(x):
        return "算出不可"
    return f"{x * 100:.2f}%" if kind == "%" else f"{x:,.1f}" if kind == "." else f"{x:,.0f}"


def report(ledger: list[dict], monday: dt.date) -> str:
    end = monday + dt.timedelta(days=6)
    week = [r for r in ledger if when(r.get("公開日時")) and monday <= when(r["公開日時"]).date() <= end]
    prev = [r for r in ledger if when(r.get("公開日時")) and monday - dt.timedelta(days=7) <= when(r["公開日時"]).date() < monday]
    t, p = tally(week), tally(prev)
    md = [f"# 週次レポート {monday}〜{end}", "", "| 指標 | 今週 | 前週 |", "|---|---:|---:|"]
    for k in ("投稿数", "計測済み", "表示数", "クリック数", "成果件数", "発生報酬", "確定報酬"):
        md.append(f"| {k} | {show(t[k])} | {show(p[k]) if prev else '記録なし'} |")
    for k in ("CTR", "CVR"):
        md.append(f"| {k} | {show(t[k], '%')} | {show(p[k], '%') if prev else '記録なし'} |")
    for k, label in (("EPC", "EPC（1クリックの発生報酬・円）"), ("千表示報酬", "千表示あたりの発生報酬（円）")):
        md.append(f"| {label} | {show(t[k], '.')} | {show(p[k], '.') if prev else '記録なし'} |")
    md += ["", "未取得は0ではない。率は、両方の数値がそろった投稿だけで計算している。分母が0の時は「算出不可」とする。"]
    if not week:
        md += ["", "この週の投稿は台帳に記録がない。投稿がなかったのか、記入もれかは台帳だけでは分からない。"]

    md += ["", "## 媒体別", "", "| 媒体 | 投稿 | 表示 | クリック | CTR | 成果 | 発生報酬 | 確定報酬 | EPC | 前週の投稿 | 前週の発生報酬 |", "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for m in MEDIA + ([UNKNOWN] if any(media_of(r) == UNKNOWN for r in week) else []):
        g, q = tally([r for r in week if media_of(r) == m]), tally([r for r in prev if media_of(r) == m])
        cells = ["-"] * 7 if not g["投稿数"] else [show(g["表示数"]), show(g["クリック数"]), show(g["CTR"], "%"), show(g["成果件数"]), show(g["発生報酬"]), show(g["確定報酬"]), show(g["EPC"], ".")]
        md.append(f"| {m} | {g['投稿数']} | {' | '.join(cells)} | {q['投稿数']} | {show(q['発生報酬']) if q['投稿数'] else '-'} |")

    for axis in ("型", "ジャンル", "時間帯"):
        groups: dict[str, list] = {}
        for r in week:
            k = f"{when(r['公開日時']).hour:02d}時台" if axis == "時間帯" else r.get(axis) or "未記入"
            groups.setdefault(f"{media_of(r)}｜{k}", []).append(r)
        md += ["", f"## {axis}別", "", f"| 媒体｜{axis} | 投稿 | 表示 | クリック | CTR | 発生報酬 | 判断 |", "|---|---:|---:|---:|---:|---:|---|"]
        for k, rs in sorted(groups.items(), key=lambda kv: -(c if (c := tally(kv[1])["CTR"]) is not None and not math.isnan(c) else -1)):
            g = tally(rs)
            enough = (g["表示数"] or 0) >= C["判断に必要な表示数"] and (g["クリック数"] or 0) >= C["判断に必要なクリック数"]
            md.append(f"| {k} | {g['投稿数']} | {show(g['表示数'])} | {show(g['クリック数'])} | {show(g['CTR'], '%')} | {show(g['発生報酬'])} | {'比較できる' if enough else '件数不足・保留'} |")

    md += ["", "## 投稿ID別", "", "| 投稿ID | 媒体 | 商品名 | 表示 | クリック | CTR | 成果 | CVR | 発生報酬 | 確定報酬 | EPC |", "|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for r in sorted(week, key=lambda r: (media_of(r), when(r["公開日時"]))):
        g = tally([r])
        md.append(f"| {r.get('投稿ID') or 'ID空欄'} | {media_of(r)} | {(r.get('商品名') or r.get('種別') or '-').replace('|', '｜')[:24]} | " + " | ".join(
            [show(g["表示数"]), show(g["クリック数"]), show(g["CTR"], "%"), show(g["成果件数"]), show(g["CVR"], "%"), show(g["発生報酬"]), show(g["確定報酬"]), show(g["EPC"], ".")]) + " |")

    issues = audit(ledger, monday, end)
    md += ["", "## 台帳の点検", ""] + ([f"- {i}" for i in issues] or ["- 指摘なし"])
    return "\n".join(md) + "\n"


def audit(ledger: list[dict], start: dt.date, end: dt.date) -> list[str]:
    out = []
    bad = [r.get("投稿ID") or "ID空欄" for r in ledger if not when(r.get("公開日時"))]
    if bad:
        out.append(f"公開日時が読めず集計に入らない：{', '.join(bad)}")
    for col in ("投稿ID", "公開URL"):
        vals = [r.get(col) for r in ledger if r.get(col)]
        dup = sorted({v for v in vals if vals.count(v) > 1})
        if dup:
            out.append(f"{col}の重複：{', '.join(dup)}")
    rows = sorted((r for r in ledger if when(r.get("公開日時"))), key=lambda r: when(r["公開日時"]))
    seen: dict[str, list] = {}
    for r in rows:
        k, m = item_key(r.get("商品URL")), media_of(r)
        if not k:
            continue
        # 媒体が分からない投稿は、どの媒体とも比べる
        for q in reversed(seen.get(k, [])):
            if UNKNOWN in (m, media_of(q)) or m == media_of(q):
                if (when(r["公開日時"]) - when(q["公開日時"])).days < C["再掲禁止日数"]:
                    out.append(f"同じ商品を{C['再掲禁止日数']}日以内に再掲：{q.get('投稿ID')} と {r.get('投稿ID')}（{m}・{k}）")
                break
        seen.setdefault(k, []).append(r)
    inweek = [r for r in rows if start <= when(r["公開日時"]).date() <= end]
    for r in inweek:
        rid = r.get("投稿ID") or "ID空欄"
        if media_of(r) == UNKNOWN:
            out.append(f"{rid}：媒体が分からない")
        if not r.get("公開URL"):
            out.append(f"{rid}：公開URLなし（公開の確認が取れない）")
        if r.get("本文"):
            for b in lint(r["本文"], r, useful=r.get("種別") == "お役立ち", media=media_of(r)):
                out.append(f"{rid}：{b}")
        if r.get("種別") == "商品" and "価格確認日時" in r:
            day = when(r["公開日時"]).date()
            for col in ("価格確認日時", "在庫確認日時"):
                t = when(r.get(col))
                if not t:
                    out.append(f"{rid}：{col}が未記入")
                elif t.date() != day or (t > when(r["公開日時"]) and when(r["公開日時"]).time() != dt.time(0)):
                    out.append(f"{rid}：{col}が公開当日の公開前ではない")
            if not r.get("本文") and not re.fullmatch(r"あり|有|○|PR", r.get("PR表記", "")):
                out.append(f"{rid}：PR表記の確認がない")
            link = r.get("公式リンク", "")
            if media_of(r) != "楽天ROOM" and urllib.parse.urlsplit(link).netloc.lower() not in RAKUTEN_LINK_HOSTS:
                out.append(f"{rid}：楽天が発行した公式リンクの記録がない")
        i, c = num(r.get("表示数")), num(r.get("クリック数"))
        if i is not None and c is not None and c > i:
            out.append(f"{rid}：クリック数が表示数より多い")
    core = lambda t: re.sub(r"https?://\S+|\s|[#＃]PR|" + SLOT_RE.pattern, "", t or "")
    for i, r in enumerate(inweek):
        for q in inweek[:i]:
            pair, a, b = f"{q.get('投稿ID')} と {r.get('投稿ID')}", core(q.get("本文")), core(r.get("本文"))
            if a and b and SequenceMatcher(None, a, b, autojunk=False).ratio() >= C["本文類似しきい値"]:
                out.append(f"文面が似すぎている：{pair}")
            k1, k2 = item_key(q.get("商品URL")), item_key(r.get("商品URL"))
            if k1 and k1 == k2 and media_of(q) != media_of(r) and when(q["公開日時"]).date() == when(r["公開日時"]).date():
                out.append(f"同じ商品を同じ日に複数の媒体へ投稿：{pair}")
    for m in MEDIA:
        mine = [r for r in inweek if media_of(r) == m]
        for q, r in zip(mine, mine[1:]):
            t1, t2 = when(q["公開日時"]), when(r["公開日時"])
            if (t2 - t1).total_seconds() < C["連投とみなす間隔_分"] * 60 and (t1.hour, t1.minute, t2.hour, t2.minute) != (0, 0, 0, 0):
                out.append(f"{m}：投稿の間隔が{C['連投とみなす間隔_分']}分未満（{q.get('投稿ID')} と {r.get('投稿ID')}）")
        if not mine or not RULES["媒体"][m]["本数を点検"]:
            continue
        for n in range((end - start).days + 1):
            d = start + dt.timedelta(days=n)
            rs = [r for r in mine if when(r["公開日時"]).date() == d]
            u = sum(r.get("種別") == "お役立ち" for r in rs)
            if (len(rs) - u, u) != quota(m, d):
                out.append(f"{d} {m}：実績 商品{len(rs) - u}・お役立ち{u}（計画 商品{quota(m, d)[0]}・お役立ち{quota(m, d)[1]}）")
    return out


# ---------- コマンド ----------
def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    for c in ("check", "draft"):
        s = sub.add_parser(c)
        s.add_argument("candidates")
        s.add_argument("--date", required=True, type=dt.date.fromisoformat)
        s.add_argument("--ledger")
        s.add_argument("--media", default="・".join(MEDIA), help="例: X・Threads・楽天ROOM")
        s.add_argument("--prev", action="append", default=[], help="前日までの候補CSV（複数可）")
        s.add_argument("--useful", help="お役立ち案を含む納品文書（テキスト）")
        s.add_argument("--out", default="out", type=Path)
    s = sub.add_parser("import")
    s.add_argument("doc")
    s.add_argument("--out", required=True, type=Path)
    s = sub.add_parser("lint")
    s.add_argument("file")
    s.add_argument("--price")
    s.add_argument("--useful", action="store_true")
    s.add_argument("--media", default="X", choices=MEDIA)
    s = sub.add_parser("report")
    s.add_argument("ledger")
    s.add_argument("--week", required=True, type=dt.date.fromisoformat, help="週の月曜日")
    s.add_argument("--out", default="out", type=Path)
    a = ap.parse_args(argv)

    if a.cmd == "import":
        rows, notes = parse_doc(Path(a.doc).read_text(encoding="utf-8-sig"))
        write_csv(a.out, rows, CAND_COLS)
        print(f"{len(rows)}件を取り込み", *notes, sep="\n- ")
        return 1 if notes else 0
    if a.cmd == "lint":
        text = Path(a.file).read_text(encoding="utf-8")
        bad = lint(text, {"価格": a.price}, useful=a.useful, media=a.media)
        print(f"{length(text, a.media)}/{RULES['媒体'][a.media]['文字数上限']}", "合格" if not bad else "要修正：" + "／".join(bad))
        return 1 if bad else 0
    if a.cmd == "report":
        if a.week.weekday():
            ap.error("--week には月曜日の日付を指定してください")
        a.out.mkdir(parents=True, exist_ok=True)
        dest = a.out / f"週次レポート_{a.week}.md"
        dest.write_text(report(read_ledger(a.ledger), a.week), encoding="utf-8")
        print(dest)
        return 0
    led = read_ledger(a.ledger) if a.ledger else None
    media = re.split(r"[・,、]", a.media)
    if set(media) - set(MEDIA):
        ap.error(f"--media は {'・'.join(MEDIA)} から選んでください")
    res = check(read_csv(a.candidates), led, a.date, media, [r for f in a.prev for r in read_csv(f)])
    write_csv(a.out / f"候補チェック_{a.date}.csv", res, CHECK_COLS)
    count = {k: sum(r["判定"] == k for r in res) for k in ("適合", "条件付き", "除外")}
    print(f"候補{len(res)}件", count, "台帳照合:", "あり" if led is not None else "なし")
    if a.cmd == "draft":
        past = [r["本文"] for r in led or [] if r.get("本文")]
        ds = drafts(res, a.date, past, media)
        us = useful_drafts(parse_useful(Path(a.useful).read_text(encoding="utf-8-sig")), a.date, past, media) if a.useful else []
        (a.out / f"投稿ドラフト_{a.date}.md").write_text(drafts_md(ds, a.date, us, media), encoding="utf-8")
        print("ドラフト合格", sum(d["結果"] == "合格" for d in ds), "/", len(ds))
    return 0


if __name__ == "__main__":
    sys.exit(main())

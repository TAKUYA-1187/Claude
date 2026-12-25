import datetime as dt
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import rxt

DAY = dt.date(2026, 12, 25)
OK = "#PR\n年末の台所を整えたい人へ。\n\n保存容器\n楽天市場で詳細を見る\nhttps://a.r10.to/abc"


def cand(**k):
    return {"候補ID": "X1", "商品名": "保存容器セット", "ジャンル": "食品", "商品URL": "https://item.rakuten.co.jp/shop/a1/", "価格": "4,000",
            "価格種別": "通常", "評価": "4.6", "レビュー数": "1,200", "価格確認日時": "2026-12-25 07:00", "在庫確認": "あり", "案A": "容量を比べて選ぶ。", **k}


def one(ledger=None, **k):
    return rxt.check([cand(**k)], ledger, DAY)[0]


def post(**k):
    return {"投稿ID": "P1", "公開日時": "2026-12-24 12:00", "種別": "商品", "商品名": "別の品", "商品URL": "https://item.rakuten.co.jp/s/z/",
            "公開URL": "https://x.com/a/status/1", **k}


# --- 商品の同定と重複 ---
@pytest.mark.parametrize("url,key", [
    ("https://item.rakuten.co.jp/Shop/A1/?scid=x#r", "shop/a1"),
    ("https://hb.afl.rakuten.co.jp/hgc/zzz/?pc=https%3A%2F%2Fitem.rakuten.co.jp%2Fshop%2Fa1%2F&m=x", "shop/a1"),
    ("https://books.rakuten.co.jp/rb/18526192/?l-id=1", "books/18526192"),
    ("https://a.r10.to/abc", None), ("", None), ("https://item.rakuten.co.jp/shop/", None), ("https://example.com/shop/a1/", None)])
def test_item_key(url, key):
    assert rxt.item_key(url) == key


def test_duplicate_against_ledger():
    r = one([post(商品URL="https://item.rakuten.co.jp/shop/a1/?s-id=9")])
    assert r["判定"] == "除外" and "P1" in r["重複"]


def test_repost_allowed_after_window():
    assert one([post(商品URL="https://item.rakuten.co.jp/shop/a1/", 公開日時="2026-11-25 12:00")])["重複"] == "重複なし"
    assert "重複（" in one([post(商品URL="https://item.rakuten.co.jp/shop/a1/", 公開日時="2026-11-26 12:00")])["重複"]


def test_same_model_other_shop_is_suspect_not_excluded():
    r = one([post(商品名="COSORI CAF-DC601 別店")], 商品名="ノンフライヤー CAF-DC601 6L")
    assert r["判定"] == "条件付き" and "疑い" in r["重複"]


def test_no_ledger_and_unresolvable_link_are_not_called_clean():
    assert "未照合" in one(None)["重複"]
    assert "一部未照合" in one([post(商品URL="https://a.r10.to/abc", 商品名="")])["重複"]


def test_duplicate_within_candidates():
    rs = rxt.check([cand(), cand(候補ID="X2")], [], DAY)
    assert [r["判定"] for r in rs].count("除外") == 1


# --- 基準 ---
@pytest.mark.parametrize("k,verdict", [
    ({"評価": "4.3"}, "適合"), ({"評価": "4.29"}, "除外"), ({"評価": ""}, "除外"),
    ({"レビュー数": "500"}, "適合"), ({"レビュー数": "499"}, "除外"),
    ({"価格": "3000"}, "適合"), ({"価格": "2999"}, "条件付き"), ({"価格": "8000"}, "適合"), ({"価格": "8001"}, "条件付き"),
    ({"価格": ""}, "除外"), ({"価格種別": "最低表示"}, "条件付き"), ({"ジャンル": "なぞ"}, "条件付き")])
def test_criteria(k, verdict):
    assert one([], **k)["判定"] == verdict


def test_rate_up_needs_same_day_confirmation():
    assert one([], 料率アップ="10", 料率アップ確認日時="2026-12-25 07:00")["優先段"] == 0
    assert one([], 料率アップ="10", 料率アップ確認日時="2026-12-24 23:00")["優先段"] == 1
    assert one([], 料率アップ="10")["優先段"] == 1


def test_price_must_be_checked_on_the_day():
    assert "価格" in one([], 価格確認日時="2026-12-24 23:59")["投稿前にMuseが確認"]
    assert "価格" not in one([])["投稿前にMuseが確認"]


def test_order_is_rate_up_then_4_percent():
    rs = rxt.check([cand(候補ID="家電", 商品名="炊飯器", ジャンル="家電", 商品URL="https://item.rakuten.co.jp/s/1/", 評価="5"),
                    cand(候補ID="食品", 商品名="お米", 商品URL="https://item.rakuten.co.jp/s/2/"),
                    cand(候補ID="UP", 商品名="毛布", ジャンル="家電", 商品URL="https://item.rakuten.co.jp/s/3/", 料率アップ="8", 料率アップ確認日時="2026-12-25")], [], DAY)
    assert [r["候補ID"] for r in rs] == ["UP", "食品", "家電"]


def test_reward_cap():
    assert rxt.score(100000, 4, 4.5, 1000, False)[1] == 1000
    assert rxt.score(100000, 10, 4.5, 1000, True)[1] == 10000


def test_num_keeps_blank_and_zero_apart():
    assert rxt.num("") is None and rxt.num("0") == 0 and rxt.num("１，５８４円") == 1584 and rxt.num("3,280円〜") == 3280 and rxt.num("不明") is None


def test_day_plan():
    assert rxt.day_plan(dt.date(2026, 12, 25)) == (5, 0) and rxt.day_plan(dt.date(2026, 12, 26)) == (4, 1) and rxt.day_plan(dt.date(2026, 12, 30)) == (5, 0)


# --- 投稿文 ---
def test_lint_ok():
    assert rxt.lint(OK) == []


@pytest.mark.parametrize("text,word", [
    (OK.replace("#PR\n", ""), "PR表記"), (OK.replace("#PR", "#AD"), "PR表記"), (OK.replace("#PR", "PROの技"), "PR表記"),
    (OK.replace("a.r10.to", "bit.ly"), "楽天が発行"), (OK + "\nhttps://a.r10.to/b", "2本"),
    (OK.replace("楽天市場", "公式"), "楽天と分からない"), (OK + "あ" * 140, "文字数超過"),
    (OK.replace("整えたい人へ", "使ってみたら良かった"), "体験談"), (OK.replace("整えたい人へ", "最安です"), "誇張"),
    (OK.replace("整えたい人へ", "リポストして"), "拡散"), (OK.replace("整えたい人へ", "残りわずか"), "煽り"),
    (OK.replace("整えたい人へ", "3,980円"), "一致しない")])
def test_lint_catches(text, word):
    assert any(word in b for b in rxt.lint(text)), rxt.lint(text)


def test_lint_price_needs_match_and_time():
    t = OK.replace("保存容器\n", "4,000円\n")
    assert rxt.lint(t, cand()) == ["価格に確認日時がない"]
    assert rxt.lint(t.replace("4,000円", "4,000円（12/25 07:00時点）"), cand()) == []


def test_lint_does_not_flag_normal_words():
    assert rxt.lint(OK.replace("整えたい人へ", "使い分けたい人へ。寸法を必ず確認")) == []


def test_lint_similarity_and_useful():
    assert "似すぎ" in rxt.lint(OK, past=[OK.replace("abc", "zzz")])[0]
    assert rxt.lint("大掃除は1か所だけ。15分で終わる場所から。", useful=True) == []
    assert rxt.lint("大掃除 https://a.r10.to/x", useful=True)


def test_x_len():
    assert rxt.x_len("あa") == 3 and rxt.x_len("https://a.r10.to/abc") == 23 and rxt.x_len(rxt.LINK_SLOT) == 23
    assert rxt.x_len("https://a.r10.to/abcです") == 27


def test_build_shows_price_only_when_confirmed_today():
    assert "4,000円（12/25 07:00時点" in rxt.build(cand(), "本文", DAY)
    assert "円" not in rxt.build(cand(価格確認日時="2026-12-24 17:26"), "本文", DAY)
    assert "円" not in rxt.build(cand(価格種別="最低表示"), "本文", DAY)


def test_drafts_fall_back_to_b():
    d = rxt.drafts(rxt.check([cand(案A="最安です", 案B="容量を比べて選ぶ。")], [], DAY), DAY, [])[0]
    assert d["案"] == "B" and d["結果"] == "合格"


# --- 台帳 ---
def test_tally_blank_is_not_zero():
    t = rxt.tally([{"表示数": "1000", "クリック数": "10"}, {"表示数": "500", "クリック数": ""}, {}])
    assert t["表示数"] == 1500 and t["CTR"] == 0.01 and t["計測済み"] == 2 and t["発生報酬"] is None and t["CVR"] is None


def test_audit_and_report():
    led = [post(投稿ID="A", 公開日時="2026-12-21 08:00", 商品URL="https://item.rakuten.co.jp/s/z/", 表示数="100", クリック数="5"),
           post(投稿ID="B", 公開日時="2026-12-22 08:00", 商品URL="https://item.rakuten.co.jp/s/z/", 公開URL=""),
           post(投稿ID="C", 公開日時="あとで", 公開URL="https://x.com/a/status/3")]
    md = rxt.report(led, dt.date(2026, 12, 21))
    for s in ("再掲：A と B", "B：公開URLなし", "集計に入らない：C", "件数不足・保留", "| CTR | 5.00%", "| 発生報酬 | 未取得"):
        assert s in md, s


def test_ledger_aliases_and_cp932(tmp_path):
    f = tmp_path / "l.csv"
    f.write_bytes("投稿日時,投稿URL,クリック\n2026/12/24 12:00,https://x.com/a/status/1,3\n".encode("cp932"))
    r = rxt.read_ledger(f)[0]
    assert r["公開日時"] and r["公開URL"] and r["クリック数"] == "3"
    f.write_text("a,b\n1,2\n", encoding="utf-8")
    with pytest.raises(SystemExit):
        rxt.read_ledger(f)


def test_cli(tmp_path):
    c = tmp_path / "c.csv"
    rxt.write_csv(c, [cand()], list(cand()))
    assert rxt.main(["draft", str(c), "--date", "2026-12-25", "--out", str(tmp_path / "o")]) == 0
    assert "保存容器セット" in (tmp_path / "o" / "投稿ドラフト_2026-12-25.md").read_text(encoding="utf-8")


DOC = """\ufeff楽天アフィリエイトX運用｜12月25日分
担当：dot 対象：2026年12月25日（金）
調査：2026年12月24日 17:26〜17:32 JST
A｜候補
01 さば（訳あり）｜魚の店
事実：3,490円〜／★4.78／39,797件。食品5位。12/25正午までのセール表示。基本料率ジャンル4%。
A：冷凍ストックに。
B：量を比べる。
未確認：在庫。
商品 https://item.rakuten.co.jp/fish/10000077/
価格 https://ranking.rakuten.co.jp/daily/100227/

02 ブラシ
事実：3,800円／★4.60。基本料率ジャンル4%。
A：形を比べる。
B：色を選ぶ。
商品 https://item.rakuten.co.jp/b/1/
価格 https://ranking.rakuten.co.jp/daily/562637/

B｜お役立ち投稿案
01 朝：大掃除の前に分ける。
"""


def test_import_doc():
    rows, notes = rxt.parse_doc(DOC)
    a, b = rows
    assert (a["候補ID"], a["価格"], a["価格種別"], a["評価"], a["レビュー数"], a["ジャンル"], a["ショップ"]) == ("D1225-01", "3490", "最低表示", "4.78", "39797", "食品", "魚の店")
    assert a["価格確認日時"] == "2026-12-24 17:26" and "正午まで" in a["注意事項"] and a["案B"] == "量を比べる。"
    assert b["価格種別"] == "通常" and b["レビュー数"] == "" and b["案B"] == "色を選ぶ。"
    assert any("D1225-02：レビュー数" in n for n in notes) and any("料率表が合わない" in n for n in notes)
    assert not any("D1225-01" in n for n in notes)


def test_import_unreadable_doc_is_reported():
    assert rxt.parse_doc("別の文書")[0] == [] and "1件も読めない" in rxt.parse_doc("別の文書")[1][-1]


def test_lint_rejects_negated_pr_label():
    """「PRなし」などの打ち消しは、PR表記として認めない。"""
    for head in ("PRなし", "PR無し", "広告ではありません", "#PR じゃないです", "プロモーションではない"):
        bad = rxt.lint(f"{head} 冬のおやつ 楽天市場 https://a.r10.to/abcd12")
        assert "先頭にPR表記がない" in bad, head


def test_lint_accepts_pr_label_forms():
    for head in ("#PR", "＃PR", "PR｜", "PR:", "広告", "プロモーション"):
        bad = rxt.lint(f"{head} 冬のおやつ 楽天市場 https://a.r10.to/abcd12")
        assert "先頭にPR表記がない" not in bad, head


# --- X・Threads・楽天ROOM 共通 ---
ALL = rxt.MEDIA
SAME = "https://item.rakuten.co.jp/shop/a1/"


@pytest.mark.parametrize("row,media", [
    ({"媒体": "Twitter"}, "X"), ({"媒体": "Ｘ"}, "X"), ({"媒体": "スレッズ"}, "Threads"), ({"媒体": "楽天ルーム"}, "楽天ROOM"),
    ({"公開URL": "https://www.threads.com/@a/post/1"}, "Threads"), ({"公開URL": "https://room.rakuten.co.jp/a/1"}, "楽天ROOM"),
    ({"公開URL": "https://x.com/a/status/1"}, "X"), ({}, "媒体不明"), ({"媒体": "Facebook"}, "媒体不明")])
def test_media_of(row, media):
    assert rxt.media_of(row) == media


def test_posted_media_is_blocked_and_others_stay_open():
    r = rxt.check([cand()], [post(商品URL=SAME)], DAY, ALL)[0]
    assert r["使える媒体"] == "Threads・楽天ROOM" and r["判定"] == "条件付き" and "X：重複" in r["重複"]


def test_posted_everywhere_or_unknown_media_is_excluded():
    led = [post(商品URL=SAME, 媒体=m, 投稿ID=m) for m in ALL]
    assert rxt.check([cand()], led, DAY, ALL)[0]["判定"] == "除外"
    assert rxt.check([cand()], [post(商品URL=SAME, 公開URL="")], DAY, ALL)[0]["判定"] == "除外"


def test_yakkiho_words_and_previous_candidates():
    assert one([], 商品名="薬用シャンプー 詰替")["判定"] == "除外"
    assert "薬機法" in one([], 商品名="ヘアブラシ", ジャンル="美容・コスメ・香水")["注意"]
    assert "前の候補" in rxt.check([cand()], [], DAY, prev=[cand(候補ID="D1224-01")])[0]["注意"]


def many():
    g = ["食品", "食品", "ペット・ペットグッズ", "キッズ・ベビー・マタニティ", "インテリア・寝具・収納", "キッチン用品・食器・調理器具", "日用品雑貨・文房具・手芸"]
    n = ["北海道の帆立", "黒毛和牛スライス", "ペットシーツ", "紙おむつ", "三つ折りマットレス", "水切りラック", "フェイスタオル"]
    return [cand(候補ID=f"D-{i:02d}", 商品名=n[i], ジャンル=g[i], 商品URL=f"https://item.rakuten.co.jp/s/{i}/", 特徴="3サイズ展開",
                 案A=f"{n[i]}を選ぶなら寸法から。", 案B=f"買い足す前に{n[i]}の残りを数える。") for i in range(7)]


def test_drafts_split_products_between_media():
    ds = rxt.drafts(rxt.check(many(), [], dt.date(2026, 12, 26), ALL), dt.date(2026, 12, 26), [], ALL)
    assert len({d["候補ID"] for d in ds}) == len(ds) == 7 and all(d["結果"] == "合格" for d in ds), ds
    today = [d["媒体"] for d in ds if d["枠"] == "当日枠"]
    assert (today.count("X"), today.count("Threads"), today.count("楽天ROOM")) == (4, 2, 1)
    x = [d["ジャンル"] for d in ds if d["媒体"] == "X"]
    assert len(set(x)) == len(x)


def test_media_rules_in_lint():
    th, room = (rxt.build(many()[0], "寸法から選ぶ。", DAY, m) for m in ("Threads", "楽天ROOM"))
    c = many()[0]
    assert rxt.lint(th, c, media="Threads") == [] and rxt.lint(room, c, media="楽天ROOM") == []
    assert "リンクが1本" in rxt.lint(th, c, media="楽天ROOM")[0] and "リンクが0本" in rxt.lint(room, c, media="Threads")[0]
    assert any("文字数超過" in b for b in rxt.lint(th + "あ" * 500, media="Threads"))
    assert not any("文字数超過" in b for b in rxt.lint(th + "あ" * 200, media="Threads"))
    assert any("似すぎ" in b for b in rxt.lint(th.replace("Threads用", "X用"), past=[th]))


def test_report_by_media():
    led = [post(投稿ID="A", 媒体="X", 公開日時="2026-12-21 08:00", 商品URL=SAME, 本文="同じ文面で紹介します。寸法と色を比べる。", 表示数="1000", クリック数="10", 発生報酬="50"),
           post(投稿ID="B", 媒体="Threads", 公開日時="2026-12-21 08:00", 商品URL=SAME, 本文="同じ文面で紹介します。寸法と色を比べる。", 表示数="2000", 公開URL="https://www.threads.com/@a/post/1"),
           post(投稿ID="C", 媒体="Threads", 公開日時="2026-12-21 08:10", 商品URL="https://item.rakuten.co.jp/s/c/", 公開URL="https://www.threads.com/@a/post/2")]
    md = rxt.report(led, dt.date(2026, 12, 21))
    for s in ("| X | 1 | 1,000 | 10 | 1.00% | 未取得 | 50 | 未取得 | 5.0 |", "| Threads | 2 | 2,000 | 未取得 | 未取得 |", "| 楽天ROOM | 0 | - |",
              "似すぎている：A と B", "複数の媒体へ投稿：A と B", "Threads：投稿の間隔が60分未満（B と C）", "| 千表示あたりの発生報酬（円） | 50.0 |"):
        assert s in md, (s, md)
    assert "2026-12-22 Threads：実績" not in md and "2026-12-22 X：実績" in md
    assert "記録がない" in rxt.report(led, dt.date(2026, 12, 28))


DOC26 = """楽天アフィリエイトX運用｜12月26日分
RAK-X-20261226-01｜dot｜確認：2026-12-25 04:57〜04:59 JST
01 帆立（甲羅組）
事実：4,999円／★4.55／15,509件／食品デイリー12位／基本料率4%（個別未確認）。割れの表記。1kg。
商品：https://item.rakuten.co.jp/kouragumi/200240/
価格・順位：https://ranking.rakuten.co.jp/daily/100227/
推測・切り口A：#PR 年末の食卓：量で選ぶ。
推測・切り口B：#PR 冷凍庫の空きを見る。
未確認・公開前確認：価格を再確認。
【一次選別ログ】
【非広告・役立ち投稿3案】（リンクなし）
1. 買い出し前メモ：3つ確認。
2. 単価で比べる。
【成功者型】
1. 数えない行
"""


def test_import_newer_doc_format():
    rows, notes = rxt.parse_doc(DOC26)
    r = rows[0]
    assert notes == [] and (r["候補ID"], r["対象日"], r["価格確認日時"], r["価格"], r["ジャンル"]) == ("D1226-01", "2026-12-26", "2026-12-25 04:57", "4999", "食品")
    assert r["案A"] == "年末の食卓：量で選ぶ。" and r["特徴"] == "割れの表記。1kg" and "再確認" in r["注意事項"] and r["商品名"] == "帆立（甲羅組）"
    assert rxt.parse_useful(DOC26) == ["買い出し前メモ：3つ確認。", "単価で比べる。"]


@pytest.mark.parametrize("note,word", [
    ("期限：12/25正午までのセール", "当日中"), ("12/24までのクーポン", "期限切れ"), ("12/25までのクーポン", ""), ("1/5までのクーポン", ""), ("在庫を確認", "")])
def test_deadline(note, word):
    got = "／".join(rxt.expired({"注意事項": note}, DAY))
    assert (word in got) if word else got == ""


def test_report_lists_each_post():
    led = [post(投稿ID="T1", 媒体="Threads", 公開日時="2026-12-21 08:00", 表示数="1000", クリック数="20", 成果件数="1", 発生報酬="120", 確定報酬="")]
    assert "| T1 | Threads | 別の品 | 1,000 | 20 | 2.00% | 1 | 5.00% | 120 | 未取得 | 6.0 |" in rxt.report(led, dt.date(2026, 12, 21))


def test_zero_denominator_differs_from_missing():
    t = rxt.tally([{"表示数": "100", "クリック数": "0", "成果件数": "0", "発生報酬": "0"}])
    assert t["CTR"] == 0 and rxt.show(t["CVR"], "%") == rxt.show(t["EPC"], ".") == "算出不可"
    assert rxt.show(rxt.tally([{"表示数": "0", "クリック数": "0"}])["CTR"], "%") == "算出不可" and rxt.show(rxt.tally([{}])["CTR"], "%") == "未取得"
    assert "算出不可" in rxt.report([post(公開日時="2026-12-21 08:00", 表示数="0", クリック数="0")], dt.date(2026, 12, 21))


def test_ledger_publication_checks():
    ok = post(投稿ID="T1", 媒体="Threads", 公開日時="2026-12-21 08:00", 価格確認日時="2026-12-21 07:30", 在庫確認日時="2026-12-21 07:30",
              公式リンク="https://a.r10.to/abc", PR表記="あり", 公開URL="https://www.threads.com/@a/post/1")
    audit = lambda **k: "／".join(rxt.audit([{**ok, **k}], dt.date(2026, 12, 21), dt.date(2026, 12, 27)))
    assert audit() == ""
    assert "価格確認日時が未記入" in audit(価格確認日時="")
    assert "在庫確認日時が公開当日" in audit(在庫確認日時="2026-12-20 23:00") and "価格確認日時が公開当日" in audit(価格確認日時="2026-12-21 09:00")
    assert "PR表記の確認がない" in audit(PR表記="なし") and "公式リンクの記録がない" in audit(公式リンク="https://bit.ly/x")
    assert "先頭にPR表記がない" in audit(本文="寸法で選ぶ。楽天市場 https://a.r10.to/abc")

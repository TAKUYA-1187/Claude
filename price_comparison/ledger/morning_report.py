#!/usr/bin/env python3
"""
朝レポート用のデータ（復旧後の新系統）を1つにまとめる — 2026-12-07 指示 作業1-2

  python3 morning_report.py --out-dir ../data/output [--now 2026-12-08T06:30:00+09:00]

出力:
  data/output/morning_report_latest.md    … 朝レポートの本文（そのまま配信できる形）
  data/output/morning_report_latest.json  … 同じ内容の数値（検証用）

方針:
  - 読むのは新系統（kaitori_run_status.json / kaitorishouten_all_latest.csv / yahoo_cycle.json）だけ
  - 旧系統（2026-07-16生成の profitable_latest.csv など）は一切使わない。レポートに「旧データ不使用」と明記する
  - Yahoo!確認日時が36時間以内の行だけを使う。古い行は件数だけ示す
  - 実行状態が「取得失敗」、またはデータ生成が36時間より前なら「本日は配信なし（理由）」
  - 数値はCSVの値のみ。0件なら0件と書く
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import sys
from datetime import datetime, timedelta, timezone

JST = timezone(timedelta(hours=9))
MAX_AGE_H = 36
# 旧系統（src.main）の出力。2026-07-15 15:41 UTC（＝2026-07-16 00:41 JST）以降更新されていない
LEGACY_FILES = ["profitable_latest.csv", "profitable_latest.json", "amazon_profitable_latest.csv",
                "amazon_profitable_latest.json", "run_summary.json"]
FIXED_FOOTER = ("※買取価格・EC価格は日々変動します。仕入れ前に必ず買取商店サイトで最新買取額を、Yahoo!商品ページで"
                "商品状態(新品/中古/ばら売り/コード品)と送料を確認してください。ポイント還元率は会員状況・曜日で変動します"
                "(既定5%で計算)。本情報は教育目的であり利益を保証するものではありません。")


def parse(s: str | None) -> datetime | None:
    if not s:
        return None
    try:
        return datetime.strptime(s, "%Y-%m-%d %H:%M:%S").replace(tzinfo=JST)
    except ValueError:
        return None


def hours(now: datetime, t: datetime | None) -> float:
    return (now - t).total_seconds() / 3600 if t else 1e9


def legacy_info(out_dir: str) -> dict:
    """旧系統ファイルの生成日時（run_summary.json の run_at、UTC表記）を確認する"""
    info = {"files": [f for f in LEGACY_FILES if os.path.exists(os.path.join(out_dir, f))], "generated_at_jst": None}
    p = os.path.join(out_dir, "run_summary.json")
    if os.path.exists(p):
        try:
            run_at = json.load(open(p, encoding="utf-8")).get("run_at")
            t = datetime.fromisoformat(run_at).replace(tzinfo=timezone.utc).astimezone(JST)
            info["generated_at_jst"] = t.strftime("%Y-%m-%d %H:%M")
        except Exception:
            pass
    return info


def build(out_dir: str, now: datetime) -> tuple[str, dict]:
    st_path = os.path.join(out_dir, "kaitori_run_status.json")
    legacy = legacy_info(out_dir)
    legacy_line = ("旧データ不使用: 旧系統の出力（" + "、".join(legacy["files"]) + "／"
                   + (legacy["generated_at_jst"] or "生成日時不明") + " JST生成）はこのレポートに使っていません。"
                   ) if legacy["files"] else "旧データ不使用"
    data = {"generated_at": now.strftime("%Y-%m-%d %H:%M"), "deliver": False, "reason": "", "legacy": legacy}
    title = f"💰 利益商品朝レポ {now.strftime('%m/%d')}"

    if not os.path.exists(st_path):
        data["reason"] = "実行状態ファイルがない"
        return f"{title}\n本日は配信なし（{data['reason']}）\n{legacy_line}\n", data
    st = json.load(open(st_path, encoding="utf-8"))
    gen = parse(st.get("data_generated_at"))
    data.update(status=st.get("status"), data_generated_at=st.get("data_generated_at"),
                reasons=st.get("reasons") or [])
    if st.get("status") == "取得失敗":
        data["reason"] = "直近の実行が取得失敗"
    elif hours(now, gen) > MAX_AGE_H:
        data["reason"] = f"データ生成が{MAX_AGE_H}時間より前（{st.get('data_generated_at')}）"
    if data["reason"]:
        return f"{title}\n本日は配信なし（{data['reason']}）\n{legacy_line}\n", data

    rows = list(csv.DictReader(open(os.path.join(out_dir, "kaitorishouten_all_latest.csv"), encoding="utf-8-sig")))
    fresh = [r for r in rows if hours(now, parse(r.get("yahoo_fetched_at"))) <= MAX_AGE_H]
    stale = len(rows) - len(fresh)
    plus = [r for r in fresh if int(r["effective_profit"]) >= 1]
    plus.sort(key=lambda r: -int(r["effective_profit"]))
    ten = []
    for r in fresh:
        kp, yp, eff = int(r["kaitori_price"]), int(r["yahoo_price"]), int(r["effective_profit"])
        alt = kp - round(yp * 0.9) - int(r.get("shipping") or 600)
        if alt >= 1 and eff < 1:
            ten.append((alt, r))
    ten.sort(key=lambda x: -x[0])

    k, y = st.get("kaitori") or {}, st.get("yahoo") or {}
    cyc = y.get("cycle") or {}
    prog = cyc.get("progress") or {}
    data.update(deliver=True, fresh_rows=len(fresh), stale_rows=stale, profitable=len(plus),
                ten_percent=len(ten), cycle=cyc)

    L = [title, ""]
    L.append(f"実行状態: {st.get('status')}" + (f"（{' / '.join(data['reasons'])}）" if data["reasons"] else ""))
    L.append(f"データ生成: {st.get('data_generated_at')} JST ／ 買取価格の取得: {k.get('finished_at') or '不明'}"
             + (f"（{k['reused_from']} 取得分を再利用）" if k.get("reused_from") else ""))
    L.append(f"Yahoo!確認済み（36時間以内）: {y.get('fresh_checked', '不明')}件 ／ 対象 {y.get('targets', '不明')}件"
             f"（未調査・鮮度切れ {y.get('uninvestigated_or_stale', '不明')}件）")
    if cyc:
        L.append(f"全件サイクル#{cyc.get('cycle_no')}: 開始 {cyc.get('started_at')} ／ 判定 {prog.get('判定済み')}"
                 f"/{prog.get('対象')}件 ／ " + (f"完走 {cyc['completed_at']}" if cyc.get("completed_at") else "巡回中"))
    L.append(legacy_line)
    L.append("")
    L.append(f"■✅ 実質利益プラス商品（36時間以内に確認した行のみ・{len(plus)}件）")
    if plus:
        L.append("商品名 / 買取額 / 仕入値 / 額面利益 / 実質利益 / 確認日時 / 注意")
        for r in plus:
            mark = "⚠️" if r.get("note") else ""
            L.append(f"{mark}{r['kaitori_name']} / {int(r['kaitori_price']):,}円 / {int(r['yahoo_price']):,}円 / "
                     f"{int(r['profit']):,}円 / {int(r['effective_profit']):,}円 / {r['yahoo_fetched_at'][5:16]} / "
                     f"{r.get('note') or '-'}")
    else:
        L.append("本日の更新分で利益商品は0件")
    L.append("")
    L.append(f"■📈 還元10%なら黒字の追加候補（{len(ten)}件中 上位5件）")
    for alt, r in ten[:5]:
        L.append(f"{r['kaitori_name']} / 買取 {int(r['kaitori_price']):,}円 / 仕入 {int(r['yahoo_price']):,}円 / "
                 f"還元10%時 {alt:,}円")
    if not ten:
        L.append("0件")
    L.append("")
    L.append(f"■📊 データ概況: 買取カタログ {k.get('unique_jan_new_price', '不明')}件 ／ 突合 {len(rows)}件"
             f"（うち36時間超で除外 {stale}件）")
    L.append("■🔗 リンク: 買取商店 https://www.kaitorishouten-co.jp/ ／ Yahoo!ショッピング https://shopping.yahoo.co.jp/ ／ "
             "結果CSV https://github.com/TAKUYA-1187/Claude/tree/claude/ledger-import/price_comparison/data/output")
    L.append(FIXED_FOOTER)
    return "\n".join(L) + "\n", data


def main(argv=None) -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--out-dir", required=True)
    p.add_argument("--now", help="テスト用：現在時刻（ISO8601）")
    a = p.parse_args(argv)
    now = datetime.fromisoformat(a.now).astimezone(JST) if a.now else datetime.now(JST)
    os.makedirs(a.out_dir, exist_ok=True)
    md, data = build(a.out_dir, now)
    with open(os.path.join(a.out_dir, "morning_report_latest.md"), "w", encoding="utf-8") as f:
        f.write(md)
    with open(os.path.join(a.out_dir, "morning_report_latest.json"), "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    print(md)
    return 0


if __name__ == "__main__":
    sys.exit(main())

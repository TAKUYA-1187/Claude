# git push 403 の原因と対処（2026-12-07 指示 作業1-3）

## 結論
スケジュール実行（Claudeの定期セッション）から push する必要をなくしました。
データ更新の起動と結果のコミットは、すべて GitHub Actions が自分のトークン（GITHUB_TOKEN）で行います。

## 何が起きていたか
- 旧「利益商品 毎朝レポート」の定期セッションは、手順2で `.refresh` をコミットして push し、
  その push をきっかけに GitHub Actions を動かしていた
- この定期セッションには、リポジトリへの書き込み権限が付いていない（定期実行の設定にリポジトリが紐づいていない）。
  そのため push が 403（権限なし）で拒否されていた
- 対話セッション（リポジトリを書き込み権限つきで追加したもの）からの push は通る。
  2026-12-13 のこのセッションでも claude/ledger-import と既定ブランチへの push が成功している

## 対処（実装済み）
1. 既定ブランチに `.github/workflows/yahoo_cycle_kicker.yml` を追加。毎時23分（UTC）に
   claude/ledger-import の「Price Comparison Update」を cycle_only で起動する
2. 「Price Comparison Update」は結果（CSV・状態ファイル・朝レポート本文）を自分でコミットして push する
3. 朝レポートの定期セッションは読むだけ（push しない）。`RESUME_PROMPT.md` を参照

## 自動起動が止まったときの手動取込（代替手段）
1. ブラウザで https://github.com/TAKUYA-1187/Claude/actions を開く
2. 左の一覧から「Price Comparison Update」をクリック
3. 右上の「Run workflow」をクリック
4. 「Use workflow from」で `claude/ledger-import` を選ぶ
5. 「cycle_only」にチェック、「collect」のチェックを外す、「mode」は buyback を選ぶ
6. 緑の「Run workflow」をクリック
7. 数秒後に一覧の先頭に黄色の丸（実行中）が出る。2〜5分で緑のチェックになれば成功
   - 赤い×になった場合はクリックし、赤くなった手順名を開いてエラー文をMuseに共有する
8. 成功すると claude/ledger-import に「chore: update profitable products list」コミットが増える

## Actionsも使えない場合（最終手段）
手元のMacで次を実行する（YAHOO_APP_ID が必要）。
```
cd Claude/price_comparison/scripts
YAHOO_APP_ID=（アプリケーションID） KAITORI_REUSE_HOURS=6 python3 kaitori_catalog.py
cd ../ledger && python3 morning_report.py --out-dir ../data/output
cd ../.. && git add -A price_comparison/data price_comparison/ledger_data
git commit -m "chore: manual cycle run" && git push origin claude/ledger-import
```

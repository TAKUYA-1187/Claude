"""買取X 公式 Open API から利益ランキングを取得する。

買取Xの利用規約（第10条）は、Open API 以外の方法での機械的な取得を禁止している。
そのためページのスクレイピングは実装しない。利益ランキングAPIは Unlimited プラン専用。
KAITORIX_API_KEY がなければ通信せずに終了する。値上がりランキングのAPIは公式資料に見当たらない。

取得データは規約の保存期間に従い、公開リポジトリにはコミットしない。
"""
from __future__ import annotations

import os
import time

URL = "https://kaitorix.app/open/api/ranking/profit"


class NotConfigured(RuntimeError):
    pass


def fetch_profit_ranking(params: dict | None = None, key: str | None = None, session=None,
                         sleep=time.sleep, max_requests: int = 50) -> dict:
    key = key or os.getenv("KAITORIX_API_KEY", "")
    if not key:
        raise NotConfigured("KAITORIX_API_KEY が未設定（Unlimitedプランの契約と承認が必要）")
    if session is None:
        import requests
        session = requests.Session()
    q = {"min_profit": 500, "min_rate": 3, "limit": 100, **(params or {})}
    items, offset, version, total = [], 0, "", None
    for i in range(max_requests):
        if i:
            sleep(1.1)  # 1リクエスト/秒の制限
        r = session.get(URL, headers={"Authorization": f"Bearer {key}"},
                        params={**q, "offset": offset, "version": version}, timeout=30)
        if r.status_code == 429:
            wait = int(r.headers.get("Retry-After") or 1)
            if wait > 5:
                raise RuntimeError("買取X APIの日次上限に達した")
            sleep(wait)
            continue
        r.raise_for_status()
        data = r.json()
        if version and data["version"] != version:  # 一覧が更新されたので先頭から取り直す
            items, offset, version = [], 0, data["version"]
            continue
        version, total = data["version"], data["total"]
        items += data["items"]
        offset += len(data["items"])
        if not data["items"] or offset >= total:
            return {"items": items, "total": total, "complete": True}
    return {"items": items, "total": total, "complete": False}

"""買取商店の新品買取価格を取得し、Yahoo!ショッピングの新品最安値と突合する（2026-11-28 復旧版）

取得方法:
  買取商店は2026年にReact製サイトへ移行し、旧来のHTML（/products/A/list_category/B）は廃止された。
  現行サイトが公開ページの表示に使う読み取り専用API GET /api/v1/products を使う。
  robots.txt で /api/v1/products は明示的に Allow されている（他の /api/ は Disallow のため使わない）。

Yahoo!の問い合わせ:
  - 新品買取価格がある商品のJANだけを問い合わせる（condition=new, in_stock=true, janCode一致のみ採用）
  - 結果は data/state/yahoo_price_cache.json にキャッシュし、YAHOO_CACHE_HOURS 以内のものは再取得しない（差分取得）
  - 利用枠は src/yahoo_budget.py で一元管理。429 で即停止。枠内で「最後に調べた日時が古い順」に巡回する

出力:
  data/output/kaitorishouten_catalog_latest.csv    … 買取商店の新品買取価格（取得日時つき）
  data/output/kaitorishouten_all_latest.csv        … 新鮮なYahoo価格と突合できたもの
  data/output/kaitorishouten_profitable_latest.csv … 実質利益プラスのもの
  data/output/kaitori_run_status.json             … 実行状態（正常終了／部分成功／取得失敗／古いデータ使用）と件数

取得0件・異常時は既存の出力を上書きせず、状態ファイルに「取得失敗」を記録する。
"""
from __future__ import annotations

import csv
import json
import logging
import os
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from src.yahoo_budget import BudgetExhausted, RateLimited, YahooBudget  # noqa: E402

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s: %(message)s")
log = logging.getLogger("catalog")
JST = timezone(timedelta(hours=9))

BASE = "https://www.kaitorishouten-co.jp"
API = f"{BASE}/api/v1/products"
OUT_DIR = ROOT / "data" / "output"
STATE_DIR = ROOT / "data" / "state"
CACHE_FILE = STATE_DIR / "yahoo_price_cache.json"
ROTATION_FILE = STATE_DIR / "yahoo_rotation.json"
STATUS_FILE = OUT_DIR / "kaitori_run_status.json"

UA = {"User-Agent": "Mozilla/5.0 (compatible; LIFESTAR-price-research/2.0)", "Accept": "application/json"}
THROTTLE_SEC = float(os.getenv("CRAWL_THROTTLE", "1.5"))
PER_PAGE = 100
MAX_PAGES = int(os.getenv("KAITORI_MAX_PAGES", "200"))
MIN_EXPECTED_ITEMS = int(os.getenv("KAITORI_MIN_ITEMS", "1000"))   # これ未満は異常（部分取得）とみなす
SHIPPING_COST = int(os.getenv("SHIPPING_COST", "600"))
MIN_PROFIT = int(os.getenv("MIN_PROFIT", "1"))
POINT_RATE = float(os.getenv("POINT_RATE", "0.05"))
CACHE_HOURS = float(os.getenv("YAHOO_CACHE_HOURS", "20"))
FRESH_HOURS = float(os.getenv("FRESH_HOURS", "36"))
SUSPECT_RATIO = float(os.getenv("SUSPECT_RATIO", "1.5"))          # 買取÷仕入がこれを超えたら要確認                 # 突合に使うYahoo価格の鮮度上限
YAHOO_APP_ID = os.getenv("YAHOO_APP_ID", "")

CAUTION_WORDS = ["中古", "ばら売り", "バラ売り", "ジャンク", "訳あり", "アウトレット",
                 "箱なし", "箱無し", "ダウンロード", "コード", "未検品", "再生品", "整備済",
                 "修理品", "外装箱傷", "傷あり", "展示品", "開封済"]


def now() -> datetime:
    return datetime.now(JST)


def ts(d: datetime) -> str:
    return d.strftime("%Y-%m-%d %H:%M:%S")


STORE_CAUTION_WORDS = ["アウトレット", "リユース", "中古", "リサイクル", "買取", "質屋", "訳あり", "ジャンク", "B級", "展示"]


def caution_note(ec_name: str, store: str = "") -> str:
    hits = [w for w in CAUTION_WORDS if w in ec_name]
    shits = [w for w in STORE_CAUTION_WORDS if w in (store or "")]
    parts = []
    if hits:
        parts.append("/".join(hits))
    if shits:
        parts.append("ストア名に" + "/".join(shits))
    return "要確認: " + "、".join(parts) if parts else ""


# ---- 買取商店 ---------------------------------------------------------------
def fetch_kaitori(session=None) -> tuple[dict[str, dict], dict]:
    """全商品をページ送りで取得。新品買取価格（price_new）があるJANだけを返す。"""
    s = session or requests.Session()
    s.headers.update(UA)
    catalog: dict[str, dict] = {}
    st = {"pages_ok": 0, "pages_failed": 0, "items_seen": 0, "items_with_new_price": 0,
          "items_without_jan": 0, "api_total": None, "started_at": ts(now())}
    page = 1
    while page <= MAX_PAGES:
        try:
            r = s.get(API, params={"per_page": PER_PAGE, "page": page, "nolog": 1}, timeout=30)
            r.raise_for_status()
            data = r.json()
        except Exception as e:
            st["pages_failed"] += 1
            log.warning("買取商店 page %d 取得失敗: %s", page, e)
            if st["pages_failed"] >= 3:
                break
            time.sleep(THROTTLE_SEC * 3)
            continue
        fetched_at = ts(now())
        items = data.get("items") or []
        st["api_total"] = data.get("total")
        st["pages_ok"] += 1
        for it in items:
            st["items_seen"] += 1
            jan = str(it.get("jan") or "").strip()
            pn = (it.get("price_new") or {}).get("amount")
            if not jan:
                st["items_without_jan"] += 1
                continue
            if not pn or it.get("price_undecided"):
                continue
            st["items_with_new_price"] += 1
            prev = catalog.get(jan)
            if prev is None or pn > prev["price"]:
                catalog[jan] = {"name": it.get("name") or "", "price": int(pn), "fetched_at": fetched_at,
                                "site_update_date": it.get("update_date") or "",
                                "category": it.get("category") or "", "product_id": it.get("id")}
        total = data.get("total") or 0
        if not items or page * PER_PAGE >= total:
            break
        page += 1
        time.sleep(THROTTLE_SEC)
    st["finished_at"] = ts(now())
    st["unique_jan_new_price"] = len(catalog)
    return catalog, st


# ---- Yahoo!（キャッシュ・差分取得・巡回） -------------------------------------
def load_cache() -> dict:
    if CACHE_FILE.exists():
        try:
            return json.loads(CACHE_FILE.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {}


def save_cache(cache: dict):
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    CACHE_FILE.write_text(json.dumps(cache, ensure_ascii=False), encoding="utf-8")


def age_hours(stamp: str | None) -> float:
    if not stamp:
        return 1e9
    return (now() - datetime.strptime(stamp, "%Y-%m-%d %H:%M:%S").replace(tzinfo=JST)).total_seconds() / 3600


def prioritize(due: list[str], catalog: dict, cache: dict) -> tuple[list[str], list[str]]:
    """問い合わせ順を決める。
    1) 一度も調べていないJANを先に、カテゴリーを1件ずつ順番に回す（ラウンドロビン）。
       各カテゴリー内は買取価格の高い順。前回の続きのカテゴリーから始める。
    2) その後に、調べたことはあるがキャッシュが古いJANを、確認日時の古い順。
    """
    never = [j for j in due if not cache.get(j, {}).get("checked_at")]
    stale = sorted((j for j in due if cache.get(j, {}).get("checked_at")), key=lambda j: cache[j]["checked_at"])
    groups: dict[str, list[str]] = {}
    for j in never:
        groups.setdefault(catalog.get(j, {}).get("category") or "(なし)", []).append(j)
    cats = sorted(groups)
    for c in cats:
        groups[c].sort(key=lambda j: -catalog.get(j, {}).get("price", 0))
    start = 0
    if ROTATION_FILE.exists() and cats:
        try:
            last = json.loads(ROTATION_FILE.read_text(encoding="utf-8")).get("next_category")
            start = cats.index(last) if last in cats else 0
        except Exception:
            start = 0
    order = cats[start:] + cats[:start]
    rr = []
    while any(groups[c] for c in order):
        for c in order:
            if groups[c]:
                rr.append(groups[c].pop(0))
    return rr + stale, order


def save_rotation(order: list[str], queried_jans: list[str], catalog: dict):
    if not order:
        return
    last_cat = catalog.get(queried_jans[-1], {}).get("category") if queried_jans else None
    nxt = order[(order.index(last_cat) + 1) % len(order)] if last_cat in order else order[0]
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    ROTATION_FILE.write_text(json.dumps({"next_category": nxt, "categories": len(order)}, ensure_ascii=False),
                             encoding="utf-8")


def refresh_yahoo(jans: list[str], cache: dict, budget: YahooBudget, catalog: dict | None = None,
                  cycle: dict | None = None) -> dict:
    """問い合わせが必要なJANだけを、prioritize() の順に問い合わせる。
    cycle（全件サイクル）を渡した場合は「このサイクル開始後にまだ確認していない対象JAN」が対象。
    渡さない場合は従来どおりキャッシュが YAHOO_CACHE_HOURS より古いJAN。"""
    st = {"targets": len(jans), "cached_fresh": 0, "queried": 0, "found": 0, "not_found": 0,
          "failed": 0, "stopped_reason": None}
    if cycle is not None:
        due = cycle_pending(cycle, jans, cache)
    else:
        due = [j for j in jans if age_hours(cache.get(j, {}).get("checked_at")) >= CACHE_HOURS]
    st["cached_fresh"] = len(jans) - len(due)
    due, order = prioritize(due, catalog or {}, cache)
    queried_jans: list[str] = []
    if not YAHOO_APP_ID:
        st["stopped_reason"] = "YAHOO_APP_ID 未設定"
        return st
    for jan in due:
        params = {"appid": YAHOO_APP_ID, "jan_code": jan, "sort": "+price", "results": 10,
                  "in_stock": "true", "condition": "new"}
        try:
            data = budget.get(params)
        except (RateLimited, BudgetExhausted) as e:
            st["stopped_reason"] = str(e)
            break
        except Exception as e:
            st["failed"] += 1
            log.warning("Yahoo %s 失敗: %s", jan, e)
            if cycle is not None:
                # 同じJANで毎回失敗してサイクルが永久に終わらないのを防ぐ。内訳では「取得エラー」に数える
                cache[jan] = {"checked_at": ts(now()), "error": str(e)[:200]}
            continue
        st["queried"] += 1
        queried_jans.append(jan)
        hits = [h for h in (data.get("hits") or []) if str(h.get("janCode") or "") == jan and h.get("price")]
        entry = {"checked_at": ts(now())}
        if hits:
            best = min(hits, key=lambda h: h["price"])
            ship = best.get("shipping") or {}
            entry.update({"price": int(best["price"]), "name": best.get("name") or "", "url": best.get("url") or "",
                          "shipping_name": ship.get("name") if isinstance(ship, dict) else "",
                          "store": (best.get("seller") or {}).get("name", "") if isinstance(best.get("seller"), dict) else ""})
            st["found"] += 1
        else:
            st["not_found"] += 1
        cache[jan] = entry
        if st["queried"] % 100 == 0:
            save_cache(cache)
    save_cache(cache)
    save_rotation(order, queried_jans, catalog or {})
    st["categories"] = len(order)
    st["queried_categories"] = len({(catalog or {}).get(j, {}).get("category") for j in queried_jans})
    return st


# ---- 全件サイクル（2026-12-07 指示 作業1-1） -----------------------------------
# 対象JANをサイクル開始時に固定し、全件を1回ずつ確認し終えたら「完走」として日時と内訳を記録する。
# 1回の実行は YahooBudget の上限（既定28回）で止まるため、1時間ごとの実行を積み重ねて完走させる。
CYCLE_MIN_HOURS = float(os.getenv("YAHOO_CYCLE_MIN_HOURS", "20"))   # 前サイクル開始からこの時間は次を始めない
KAITORI_REUSE_HOURS = float(os.getenv("KAITORI_REUSE_HOURS", "0"))  # >0 なら、この時間以内の買取カタログを再利用


def _state(name: str) -> Path:
    return STATE_DIR / name


def load_cycle() -> dict | None:
    f = _state("yahoo_cycle.json")
    if not f.exists():
        return None
    try:
        c = json.loads(f.read_text(encoding="utf-8"))
        tf = _state("yahoo_cycle_targets.txt")
        c["_targets"] = set(tf.read_text(encoding="utf-8").split()) if tf.exists() else set()
        return c
    except Exception:
        return None


def save_cycle(c: dict):
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    out = {k: v for k, v in c.items() if not k.startswith("_")}
    _state("yahoo_cycle.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")


def start_or_continue_cycle(jans: list[str]) -> tuple[dict, bool]:
    """未完了のサイクルがあれば継続。完走済みなら CYCLE_MIN_HOURS 経過後に新サイクルを開始。"""
    c = load_cycle()
    if c and not c.get("completed_at"):
        return c, False
    if c and age_hours(c.get("started_at")) < CYCLE_MIN_HOURS:
        return c, False            # 完走直後。次サイクルの開始まで待つ（問い合わせなし）
    c = {"cycle_no": (c or {}).get("cycle_no", 0) + 1, "started_at": ts(now()), "target_count": len(jans),
         "completed_at": None, "runs": 0, "requests": 0, "rate_limited": 0, "_targets": set(jans)}
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    _state("yahoo_cycle_targets.txt").write_text("\n".join(sorted(jans)) + "\n", encoding="utf-8")
    save_cycle(c)
    return c, True


def _done_in_cycle(c: dict, entry: dict | None) -> bool:
    at = (entry or {}).get("checked_at")
    return bool(at) and at >= c["started_at"]


def cycle_pending(c: dict, jans: list[str], cache: dict) -> list[str]:
    if c.get("completed_at"):
        return []
    tg = c.get("_targets") or set()
    return [j for j in jans if j in tg and not _done_in_cycle(c, cache.get(j))]


def cycle_progress(c: dict, catalog: dict, cache: dict) -> dict:
    """判定件数と内訳。カタログから消えた対象JANは『買取終了（対象外）』として完了扱い。"""
    tg = c.get("_targets") or set()
    b = {"対象": len(tg), "判定済み": 0, "価格あり": 0, "該当なし": 0, "買取終了（対象外）": 0,
         "取得エラー": 0, "うち実質利益プラス": 0, "うち要確認注記": 0, "未判定": 0}
    for j in tg:
        e = cache.get(j)
        if j not in catalog:
            b["買取終了（対象外）"] += 1
            b["判定済み"] += 1
            continue
        if not _done_in_cycle(c, e):
            b["未判定"] += 1
            continue
        b["判定済み"] += 1
        if "price" in e:
            b["価格あり"] += 1
            yp, kp = e["price"], catalog[j]["price"]
            if kp - int(round(yp * (1 - POINT_RATE))) - SHIPPING_COST >= MIN_PROFIT:
                b["うち実質利益プラス"] += 1
            if caution_note(e.get("name", ""), e.get("store", "")) or (yp and kp / yp > SUSPECT_RATIO):
                b["うち要確認注記"] += 1
        elif e.get("error"):
            b["取得エラー"] += 1
        else:
            b["該当なし"] += 1
    return b


def finish_cycle_run(c: dict, catalog: dict, cache: dict, budget: YahooBudget, yst: dict) -> dict:
    c["runs"] = c.get("runs", 0) + 1
    c["requests"] = c.get("requests", 0) + budget.counts["requests"]
    c["rate_limited"] = c.get("rate_limited", 0) + budget.counts["rate_limited"]
    prog = cycle_progress(c, catalog, cache)
    c["progress"] = prog
    c["last_run_at"] = ts(now())
    if not c.get("completed_at") and prog["未判定"] == 0:
        c["completed_at"] = ts(now())
        hist = _state("yahoo_cycle_history.csv")
        new = not hist.exists()
        with hist.open("a", newline="", encoding="utf-8-sig") as f:
            w = csv.writer(f)
            if new:
                w.writerow(["cycle_no", "started_at", "completed_at", "runs", "requests", "rate_limited"] + list(prog))
            w.writerow([c["cycle_no"], c["started_at"], c["completed_at"], c["runs"], c["requests"],
                        c["rate_limited"]] + list(prog.values()))
        log.info("全件サイクル#%s 完走: %s → %s", c["cycle_no"], c["started_at"], c["completed_at"])
    save_cycle(c)
    append_quota_log(budget, yst, c)
    return c


def append_quota_log(budget: YahooBudget, yst: dict, c: dict | None):
    """実行ごとのYahoo!利用量（クォータ記録）。429の発生時刻もここで追える。"""
    f = _state("yahoo_quota_log.csv")
    new = not f.exists()
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    k = budget.counts
    with f.open("a", newline="", encoding="utf-8-sig") as fh:
        w = csv.writer(fh)
        if new:
            w.writerow(["run_at", "requests", "ok", "http_error", "network_error", "rate_limited", "daily_used",
                        "run_budget", "interval_sec", "stopped_reason", "cycle_no", "cycle_done", "cycle_targets"])
        p = (c or {}).get("progress") or {}
        w.writerow([ts(now()), k["requests"], k["ok"], k["http_error"], k["network_error"], k["rate_limited"],
                    budget.state["used"], budget.per_run, budget.interval, yst.get("stopped_reason") or "",
                    (c or {}).get("cycle_no", ""), p.get("判定済み", ""), p.get("対象", "")])


def load_recent_catalog() -> tuple[dict | None, dict | None]:
    """KAITORI_REUSE_HOURS 以内に取得した買取カタログがあれば再利用する（毎時実行で買取商店に負荷をかけない）。"""
    if KAITORI_REUSE_HOURS <= 0 or not STATUS_FILE.exists():
        return None, None
    try:
        prev = json.loads(STATUS_FILE.read_text(encoding="utf-8"))
        k = prev.get("kaitori") or {}
        fin = k.get("finished_at")
        if prev.get("status") == "取得失敗" or not fin or age_hours(fin) > KAITORI_REUSE_HOURS:
            return None, None
        if k.get("pages_failed"):
            return None, None
        cat = {}
        with (OUT_DIR / "kaitorishouten_catalog_latest.csv").open(encoding="utf-8-sig") as fh:
            for r in csv.DictReader(fh):
                cat[r["jan"]] = {"name": r["name"], "price": int(r["kaitori_price"]), "fetched_at": r["fetched_at"],
                                 "site_update_date": r.get("site_update_date", ""), "category": r.get("category", "")}
        if len(cat) != k.get("unique_jan_new_price"):
            return None, None
        k = dict(k)
        k["reused_from"] = fin
        return cat, k
    except Exception as e:
        log.warning("買取カタログの再利用に失敗（再取得します）: %s", e)
        return None, None


# ---- 状態判定 ---------------------------------------------------------------
def decide_status(k: dict, y: dict, matched_fresh: int, targets: int) -> tuple[str, list[str]]:
    reasons = []
    if k["unique_jan_new_price"] == 0:
        return "取得失敗", ["買取商店の新品買取価格を1件も取得できなかった"]
    partial = False
    if k["pages_failed"] or k["items_seen"] < MIN_EXPECTED_ITEMS or \
            (k["api_total"] and k["items_seen"] < k["api_total"]):
        partial = True
        reasons.append(f"買取商店の取得が不完全（{k['items_seen']}/{k['api_total']}件、失敗ページ{k['pages_failed']}）")
    if y["stopped_reason"]:
        partial = True
        reasons.append(f"Yahoo!の問い合わせを途中で停止: {y['stopped_reason']}")
    if y["failed"]:
        partial = True
        reasons.append(f"Yahoo!の問い合わせ失敗 {y['failed']}件")
    if matched_fresh == 0 and targets:
        return "取得失敗", reasons + ["鮮度内のYahoo!価格が1件もなく突合できなかった"]
    if matched_fresh < targets:
        partial = True
        reasons.append(f"未調査・鮮度切れで突合できなかった商品 {targets - matched_fresh}件（次回以降に巡回）")
    return ("部分成功" if partial else "正常終了"), reasons


def write_csv(path: Path, fields: list[str], rows: list[dict]):
    tmp = path.with_suffix(".tmp")
    with tmp.open("w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)
    os.replace(tmp, path)


def main() -> int:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    started = now()
    catalog, kst = load_recent_catalog()
    if catalog is None:
        catalog, kst = fetch_kaitori()
    else:
        log.info("買取カタログを再利用（%s 取得分、%.0f時間以内）", kst["reused_from"], KAITORI_REUSE_HOURS)
    log.info("買取商店: 取得 %s件 / API総数 %s / 新品買取価格あり %d JAN",
             kst["items_seen"], kst["api_total"], kst["unique_jan_new_price"])

    status = {"run_at": ts(started), "data_generated_at": None, "status": None, "reasons": [],
              "sources": {"kaitori": API, "yahoo": "Yahoo!ショッピング商品検索API v3 (condition=new, in_stock=true)"},
              "kaitori": kst}

    if kst["unique_jan_new_price"] == 0:
        prev = json.loads(STATUS_FILE.read_text(encoding="utf-8")) if STATUS_FILE.exists() else {}
        status.update(status="取得失敗", reasons=["買取商店の新品買取価格を1件も取得できなかった（前回の出力を保持）"],
                      data_generated_at=prev.get("data_generated_at"), yahoo={})
        STATUS_FILE.write_text(json.dumps(status, ensure_ascii=False, indent=1), encoding="utf-8")
        log.error("取得失敗: 出力ファイルは更新していません")
        return 0

    budget = YahooBudget.shared()
    cache = load_cache()
    jans = sorted(catalog, key=lambda j: -catalog[j]["price"])   # 高額商品から優先
    cycle, started = start_or_continue_cycle(jans)
    if started:
        log.info("全件サイクル#%s を開始（対象 %d JAN）", cycle["cycle_no"], cycle["target_count"])
    yst = refresh_yahoo(jans, cache, budget, catalog, cycle=cycle)
    yst["api_counts"] = budget.counts
    yst["daily_used"] = budget.state["used"]
    budget.save()
    cycle = finish_cycle_run(cycle, catalog, cache, budget, yst)
    yst["cycle"] = {k: cycle.get(k) for k in ("cycle_no", "started_at", "completed_at", "target_count",
                                             "runs", "requests", "rate_limited", "progress")}

    both, uninvestigated = [], 0
    for jan in jans:
        it, y = catalog[jan], cache.get(jan)
        if not y or "price" not in y or age_hours(y.get("checked_at")) > FRESH_HOURS:
            if not y or age_hours(y.get("checked_at")) > FRESH_HOURS:
                uninvestigated += 1
            continue
        yp = y["price"]
        profit = it["price"] - yp - SHIPPING_COST
        eff_cost = int(round(yp * (1 - POINT_RATE)))
        note = caution_note(y.get("name", ""), y.get("store", ""))
        if yp and it["price"] / yp > SUSPECT_RATIO:
            # 例: 買取はBOX/本体、Yahooは1パック/ミニボトル。JANの誤登録もありうる
            sus = f"買取価格がYahoo価格の{it['price'] / yp:.1f}倍（単位違い・JAN誤登録の疑い）"
            note = (note + "、" + sus) if note else "要確認: " + sus
        eff = it["price"] - eff_cost - SHIPPING_COST
        both.append({
            "jan": jan, "ec_name": y.get("name", ""), "kaitori_name": it["name"], "kaitori_price": it["price"],
            "yahoo_price": yp, "shipping": SHIPPING_COST, "profit": profit,
            "profit_rate": round(profit / yp, 4) if yp else 0, "point_rate": POINT_RATE,
            "effective_cost": eff_cost, "effective_profit": eff,
            "effective_profit_rate": round(eff / eff_cost, 4) if eff_cost else 0,
            "note": note,
            "kaitori_url": BASE,   # 個別商品ページのURL形式は未確認のためトップを記載（商品名で検索）
            "category": it["category"], "yahoo_url": y.get("url", ""), "yahoo_store": y.get("store", ""),
            "yahoo_shipping": y.get("shipping_name", ""),
            "kaitori_fetched_at": it["fetched_at"], "yahoo_fetched_at": y["checked_at"],
        })
    both.sort(key=lambda r: r["effective_profit"], reverse=True)
    fresh_checked = sum(1 for j in jans if age_hours(cache.get(j, {}).get("checked_at")) <= FRESH_HOURS)

    fields = ["jan", "ec_name", "kaitori_name", "kaitori_price", "yahoo_price", "shipping", "profit", "profit_rate",
              "point_rate", "effective_cost", "effective_profit", "effective_profit_rate", "note", "kaitori_url",
              "category", "yahoo_url", "yahoo_store", "yahoo_shipping", "kaitori_fetched_at", "yahoo_fetched_at"]
    write_csv(OUT_DIR / "kaitorishouten_catalog_latest.csv",
              ["jan", "name", "kaitori_price", "category", "fetched_at", "site_update_date", "yahoo_checked_at"],
              [{"jan": j, "name": catalog[j]["name"], "kaitori_price": catalog[j]["price"],
                "category": catalog[j]["category"], "fetched_at": catalog[j]["fetched_at"],
                "site_update_date": catalog[j]["site_update_date"],
                "yahoo_checked_at": cache.get(j, {}).get("checked_at", "未調査")} for j in jans])
    write_csv(OUT_DIR / "kaitorishouten_all_latest.csv", fields, both)
    write_csv(OUT_DIR / "kaitorishouten_profitable_latest.csv", fields,
              [r for r in both if r["effective_profit"] >= MIN_PROFIT])

    st, reasons = decide_status(kst, yst, fresh_checked, len(jans))
    yst.update({"fresh_checked": fresh_checked, "uninvestigated_or_stale": uninvestigated,
                "matched": len(both), "profitable": sum(1 for r in both if r["effective_profit"] >= MIN_PROFIT)})
    status.update(status=st, reasons=reasons, data_generated_at=ts(now()), yahoo=yst)
    STATUS_FILE.write_text(json.dumps(status, ensure_ascii=False, indent=1), encoding="utf-8")
    log.info("状態: %s %s", st, " / ".join(reasons))
    log.info("突合 %d件（利益プラス %d件）、Yahoo問い合わせ %d回（本日累計 %d回）",
             len(both), yst["profitable"], yst["queried"], yst["daily_used"])
    return 0


if __name__ == "__main__":
    sys.exit(main())

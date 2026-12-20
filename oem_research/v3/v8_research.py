# -*- coding: utf-8 -*-
"""v8 (2026-12-20): check of the user's 2026-12-19 launch plan (第1陣・第2陣・季節商品・保留上位).

For each product: the competitor ASINs named in the plan (Amazon.co.jp product pages), the market
searches that show current prices and purchase badges, and spec-matched 1688 market searches
(detail.1688.com needs a captcha for automated access, so offer pages are not opened).

usage: OEM_CACHE=<dir> OEM_DELAY=8 python3 v8_research.py <out_dir>
"""
import json
import os
import sys

import scrape as S
from v7_research import matched

# key -> (ASINs, Amazon searches, 1688 queries, regexes that ALL must match, exclude regex, yuan floor)
C8 = {
    "wardrobe":  (["B0CPDKK65H", "B0CPDKQ3V2"], ["ワードローブ 折りたたみ 扉付き", "折りたたみ クローゼット 組立不要"],
                  ["一体折叠衣柜 免安装 带门", "折叠衣柜 免安装 塑料 挂衣 大号"], [r"衣柜|衣橱|收纳柜"], r"布衣柜|无纺布|配件|挂杆$", 40),
    "trunk":     ([], ["トランクオーガナイザー 60L", "トランク 収納ボックス 車 折りたたみ 蓋付き"],
                  ["后备箱收纳箱 折叠 皮革 带盖 大号", "汽车后备箱储物箱 折叠 皮革 60L"], [r"后备箱|尾箱|车载", r"收纳|储物|整理"], r"挂袋|座椅|配件", 15),
    "spice":     (["B0CW1T3LRH"], ["調味料ラック 回転 2段", "スパイスラック 回転"],
                  ["旋转调料架 双层 厨房", "调味料架 旋转 两层 置物架"], [r"调料|调味|置物"], r"瓶$|配件|单层", 8),
    "shampoo":   ([], ["ディスペンサー マグネット ボトル 3本", "シャンプー ディスペンサー 壁掛け 3連"],
                  ["壁挂 皂液器 三格 免打孔 磁吸", "磁吸 沐浴露 洗发水 分装瓶 壁挂 三头"], [r"皂液|分装|沐浴|洗发|乳液"], r"感应|电动|自动", 10),
    "petcircle": (["B0CN2LKXM5"], ["ペットサークル パネル 12枚", "ペットサークル スチール 大型 パネル"],
                  ["宠物围栏 铁艺 狗围栏 12片", "狗围栏 室内 铁艺 自由组合 大型"], [r"围栏|护栏|笼"], r"塑料|亚克力|透明|配件", 40),
    "sinkunder": (["B0018R2WFU"], ["シンク下 スライド 収納 2段", "シンク下 収納 引き出し 伸縮"],
                  ["下水槽 置物架 抽拉 双层 伸缩", "水槽下置物架 抽拉式 双层 厨房"], [r"置物架|收纳架|收纳"], r"配件|单层", 10),
    "poptent":   ([], ["ポップアップテント ファミリー 4人", "ワンタッチテント 4人用 5人用"],
                  ["全自动 速开 帐篷 4-6人 免搭建", "户外帐篷 全自动 速开 加厚 防雨 4人"], [r"帐篷", r"自动|速开|免搭"], r"单人|儿童|沙滩|配件", 60),
    "screentarp":(["B0BN7T1LVQ"], ["スクリーンタープ", "スクリーンタープ 3m"],
                  ["天幕帐篷 3x3 四面 纱网 户外", "户外天幕 纱网 四面围 凉亭 3米"], [r"天幕|凉亭|帐篷|纱网"], r"配件|地钉|单人", 80),
    "widecot":   ([], ["コット ワイド", "キャンプ コット 2WAY"],
                  ["行军床 加宽 折叠 户外 高低", "折叠行军床 宽 户外 两用 露营"], [r"床"], r"床垫|睡袋|配件|儿童", 60),
    "hexatarp":  ([], ["TC ヘキサタープ", "ヘキサタープ ポール セット"],
                  ["TC 六角天幕 涤棉 带杆", "六角天幕 涤棉 TC 防晒 露营"], [r"天幕|蝶形|六角"], r"配件|地钉|绳", 60),
    "workbench": ([], ["作業台 ペグボード", "ワークベンチ 120cm"],
                  ["工作台 洞洞板 钳工 1.2米", "重型工作台 带挂板 车间 1.2米"], [r"工作台|操作台"], r"配件|台钳$", 150),
}


def run(out):
    S.session_init()
    p = os.path.join(out, "v8.json")
    res = json.load(open(p, encoding="utf-8")) if os.path.exists(p) else {}
    for k, (asins, kws, qs, musts, excl, floor) in C8.items():
        r = res.setdefault(k, {})
        if "cn" not in r or not r.get("cn_all"):
            allo = []
            for q in qs:
                allo += S.m1688_market(q)
            r["cn_all"] = len(allo)
            r["cn"] = sorted(matched(allo, musts, excl, floor), key=lambda o: -o["sold"])
            json.dump(res, open(p, "w", encoding="utf-8"), ensure_ascii=False)
        for a in asins:
            if not r.get("det", {}).get(a, {}).get("ok"):
                r.setdefault("det", {})[a] = S.amazon_detail(a)
                json.dump(res, open(p, "w", encoding="utf-8"), ensure_ascii=False)
        for kw in kws:
            if not r.get("search", {}).get(kw):
                r.setdefault("search", {})[kw] = S.amazon_search(kw)
                json.dump(res, open(p, "w", encoding="utf-8"), ensure_ascii=False)
        print(k, r.get("cn_all"), len(r["cn"]), {a: (d.get("price"), d.get("bought")) for a, d in r.get("det", {}).items()},
              {kw: len(v) for kw, v in r.get("search", {}).items()}, flush=True)
    print("DONE", flush=True)


if __name__ == "__main__":
    os.makedirs(sys.argv[1], exist_ok=True)
    run(sys.argv[1])

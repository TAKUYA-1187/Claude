#!/usr/bin/env python3
"""
x05r Jingle Bells の展開版 (約 17 分、ピアノ＋柔らかいそり鈴) を作り、自己検収する。2026-12-24。

    python3 prepare_salamander.py --variant 48k24
    python3 prepare_vcsl_sleigh.py
    PYTHONHASHSEED=0 python3 make_x05r_long.py

出力 (out/release_2026-12-24/)
  x05r_long.flac / x05r_long.mp3   (音声は大きいので git に入れない。ハッシュは x05r_long_provenance.md)
  x05r_long_provenance.md          構成 (チャプター)・出典・音源・サンプルレート・再現方法・ハッシュ・検収
  x05r_long_qa.json                自己検収の実測値
  x05r_long_chapters.txt           YouTube の説明欄に貼るチャプター
"""

from __future__ import annotations

import hashlib
import json
import subprocess
import sys
import tempfile
from collections import Counter
from pathlib import Path

import numpy as np
from scipy.ndimage import uniform_filter1d

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
from bgm_studio import dsp, video as V                          # noqa: E402
from bgm_studio import x05r_long as X                            # noqa: E402
from make_orig01 import write_wav24                              # noqa: E402
from make_x05r_v3 import decode, ebur128, ffprobe, silences, reference_tone, sha256   # noqa: E402
from qa_check import octave_bands, BELLS_BAND_WINDOW              # noqa: E402

OUT = ROOT / "out" / "release_2026-12-24"
NAMES = ["C", "C#", "D", "Eb", "E", "F", "F#", "G", "Ab", "A", "Bb", "B"]
STYLE_JA = {"intro": "和音を静かに", "quarters": "低音＋2 音（4 分音符）", "quarters8": "4 分音符に 8 分音符を少し",
            "flow8": "8 分音符の分散和音", "arp_up": "上行する分散和音", "block": "和音を下から転がす",
            "quarters4": "ゆっくりの 4 分音符", "block4": "ゆっくり和音を転がす", "high_dyads": "右手が上で和音、旋律は左手",
            "box": "オルゴール風（旋律を高く）", "coda": "和音を下から分散して終わる"}
BELL_JA = {"none": "なし", "two_four": "2・4 拍", "quarters": "毎拍", "shake": "頭で軽く振る",
           "shake_end": "最後の和音で振る", "none|two_four": "後半だけ 2・4 拍"}
VAR_JA = {"plain": "そのまま", "aug": "音価 2 倍（ゆっくり）", "up": "1 オクターブ上", "tenor": "1 オクターブ下（左手）"}


def nm(m):
    return f"{NAMES[m % 12]}{m // 12 - 1}"


def mmss(t):
    t = int(round(t))
    return f"{t // 60}:{t % 60:02d}"


def clicks_fast(x, thresh_db=18.0):
    """make_orig01.clicks と同じ判定 (2 階差分が前後 50 ms の RMS より thresh_db 大きい所) を、移動平均で速く計算する"""
    m = x.mean(axis=1).astype(np.float64)
    d2 = np.abs(np.diff(m, n=2))
    rms = np.sqrt(uniform_filter1d(d2 ** 2, size=int(0.05 * dsp.SR), mode="constant")) + 1e-9
    idx = np.nonzero(d2 > rms * 10 ** (thresh_db / 20))[0]
    return idx / dsp.SR, d2


def chapters(segs):
    """調が変わる所ごとにまとめた YouTube のチャプター (最初は 0:00)"""
    out, cur = [], None
    for sg in segs:
        key = sg["key"]
        label = {"intro": "Jingle Bells (C major)"}.get(sg["part"])
        if sg["part"] == "coda":
            label = "Ending"
        elif sg["part"] == "link":
            continue
        elif label is None and key != cur:
            label = f"Jingle Bells in {X.KEY_NAMES[key]}"
        if label and (not out or out[-1][1] != label) and (key != cur or sg["part"] in ("intro", "coda")):
            t = 0.0 if not out else sg["start_s"]
            # 前の部分が「つなぎ」なら、そこから章を始める
            prev = segs[sg["index"] - 1] if sg["index"] > 0 else None
            if prev is not None and prev["part"] == "link" and prev["key"] == key:
                t = prev["start_s"]
            out.append((t, label))
            cur = key
    # 10 秒未満の章は前に寄せる
    merged = []
    for t, l in out:
        if merged and t - merged[-1][0] < 10:
            continue
        merged.append((t, l))
    return merged


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    dsp.set_tuning(440.0)
    ff = V.ffmpeg_exe()
    x, info = X.render()
    flac, mp3 = OUT / "x05r_long.flac", OUT / "x05r_long.mp3"
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        wav = td / "x05r_long.wav"
        write_wav24(wav, x)
        del x
        subprocess.run([ff, "-y", "-v", "error", "-i", str(wav), "-c:a", "flac", "-sample_fmt", "s32", str(flac)], check=True)
        subprocess.run([ff, "-y", "-v", "error", "-i", str(wav), "-c:a", "libmp3lame", "-b:a", "320k", str(mp3)], check=True)
        ref = reference_tone(td)

    xf = decode(flac)
    pf, pm = ffprobe(flac), ffprobe(mp3)
    ef, em = ebur128(flac), ebur128(mp3)
    dur = len(xf) / dsp.SR
    segs = info["segs"]
    final_damper = info["pedal_lifts_s"][-1]
    on = np.array(info["onsets"])
    cand_t, d2 = clicks_fast(xf)
    iso_raw = sorted({round(float(c), 3) for c in cand_t if np.min(np.abs(on - c)) > 0.015})
    lvl = {c: round(float(20 * np.log10(d2[max(0, int(c * dsp.SR) - 2): int(c * dsp.SR) + 3].max() + 1e-12)), 1) for c in iso_raw}
    isolated = [c for c in iso_raw if lvl[c] >= -90.0]
    eff = [round(float(dsp.SR * 2 ** (-r["cents"] / 1200)), 1) for r in ref]
    mono = xf.mean(axis=1).astype(np.float64)
    h = dsp.SR
    db1 = 20 * np.log10(np.sqrt((mono[: len(mono) // h * h].reshape(-1, h) ** 2).mean(1)) + 1e-12)
    jumps = [(i, round(float(db1[i] - db1[i - 1]), 1)) for i in range(1, len(db1)) if db1[i] - db1[i - 1] > 6.0]
    bands = {k: round(float(v), 1) for k, v in octave_bands(mono).items()}
    del mono
    mel = [(q, d, m) for q, d, m, _ in info["mel"]]
    acc = info["acc"]
    acc_sorted = sorted(acc)
    starts = [a[0] for a in acc_sorted]
    import bisect
    clash = []
    for q, d, m in mel:
        j = bisect.bisect_left(starts, q - 16.0)
        for a0, ad, am, _ in acc_sorted[j: bisect.bisect_left(starts, q + d)]:
            if a0 < q + d and q < a0 + ad and (m - am) % 12 in (1, 11):
                clash.append({"time_s": round(info["tm"](max(q, a0)), 2), "melody": nm(m), "accomp": nm(am)})
    sil = silences(xf, final_damper)
    bell_time = sum(sg["end_s"] - sg["start_s"] for sg in segs if sg["bells"] not in ("none", "shake", "shake_end"))
    qa = {
        "file": "x05r_long.flac",
        "duration_s": round(dur, 2), "duration_mmss": mmss(dur),
        "sample_rate": {"declared_flac_header_hz": int(pf["streams"][0]["sample_rate"]) if "streams" in pf else None,
                        "declared_mp3_header_hz": int(pm["streams"][0]["sample_rate"]) if "streams" in pm else None,
                        "flac_bits": pf["streams"][0].get("bits_per_raw_sample") if "streams" in pf else None,
                        "effective_hz_from_reference_tone": eff,
                        "effective_vs_declared_percent": [round(float(100 * (e / dsp.SR - 1)), 3) for e in eff],
                        "pass": all(abs(e / dsp.SR - 1) < 0.005 for e in eff)},
        "integrated_lufs": {"ffmpeg_flac": ef["I_lufs"], "ffmpeg_mp3": em["I_lufs"], "internal": round(dsp.lufs_integrated(xf), 2),
                            "criterion": "-14±1 (目安)"},
        "loudness_range_lu": ef["LRA_lu"],
        "true_peak": {"ffmpeg_flac_dbtp": ef["true_peak_dbfs"], "ffmpeg_mp3_dbtp": em["true_peak_dbfs"],
                      "internal_4x_dbtp": round(dsp.true_peak_db(xf), 2), "criterion": "-1.0 dBTP 以下",
                      "pass": (ef["true_peak_dbfs"] or 0) <= -1.0 and (em["true_peak_dbfs"] or 0) <= -1.0},
        "clipping_samples_abs_ge_0_9999": int((np.abs(xf) >= 0.9999).sum()),
        "isolated_clicks": {"count": len(isolated), "times_s": isolated,
                            "raw_detections_before_level_floor": [{"time_s": c, "step_dbfs": lvl[c]} for c in iso_raw][:20],
                            "method": "2 階差分が前後 50 ms の RMS より 18 dB 以上大きい所のうち、打鍵・鈴の時刻から 15 ms より離れたもの。段差が -90 dBFS 未満は数えない"},
        "silence_inside_song": {"runs_s": sil, "count": len(sil),
                                "method": "10 ms ごとの RMS が -55 dBFS 以下で 0.45 秒以上続く所 (最後のペダルを上げる前まで)"},
        "reference_pitch": {"declared": "A4 = 440 Hz", "measurements": ref, "pass": all(abs(r["cents"]) <= 10 for r in ref)},
        "loudness_jumps_over_6db_per_1s": jumps,
        "bands_db_rel_250_500": bands,
        "band_issues_BELLS_window": [f"{k}: {bands[k]}" for k, (lo, hi) in BELLS_BAND_WINDOW.items() if not lo <= bands[k] <= hi],
        "melody_accomp_semitone_overlaps": clash,
        "melody_vs_accompaniment": info["melody_vs_rest_db"],
        "limiter": info["limiter"],
        "lowest_note": nm(info["lowest_note"]),
        "bells": {k: v for k, v in info["bells"].items() if k != "events"} | {"time_with_bell_rhythm_s": round(bell_time, 1),
                                                                              "share_of_song": round(bell_time / dur, 2)},
        "variety": {"sections": len(segs), "keys": dict(Counter(sg["key"] for sg in segs if sg["part"] not in ("link",))),
                    "melody_variants": dict(Counter(sg["variant"] for sg in segs)),
                    "accompaniment_styles": dict(Counter(sg["style"] for sg in segs)),
                    "slow_sections_s": round(sum(sg["end_s"] - sg["start_s"] for sg in segs if sg["variant"] == "aug"), 1)},
        "sections": [{k: sg[k] for k in ("index", "title", "part", "key", "bpm", "variant", "harmony", "style", "bells", "start_s", "end_s")}
                     for sg in segs],
        "resampling": {"per_note": "1 回 (音の高さ合わせ・移調・48k→44.1k を同時に)", "unique_resample_operations": info["resample_calls"]},
        "not_listened_by_human": ["全体の流れ (飽きないか・つなぎが自然か)", "調が変わる所", "ゆっくりの部分の長さ", "左手の旋律の部分",
                                  "オルゴール風の高い部分 (耳に刺さらないか)", "鈴の量と、鈴のない部分との差", "音色"],
    }
    (OUT / "x05r_long_qa.json").write_text(json.dumps(qa, ensure_ascii=False, indent=1), encoding="utf-8")
    ch = chapters(segs)
    (OUT / "x05r_long_chapters.txt").write_text("\n".join(f"{mmss(t)} {l}" for t, l in ch) + "\n", encoding="utf-8")
    write_provenance(info, qa, ch, flac, mp3)
    print(json.dumps({k: qa[k] for k in ("duration_mmss", "sample_rate", "integrated_lufs", "loudness_range_lu", "true_peak",
                                          "clipping_samples_abs_ge_0_9999", "isolated_clicks", "silence_inside_song",
                                          "reference_pitch", "loudness_jumps_over_6db_per_1s", "bands_db_rel_250_500",
                                          "band_issues_BELLS_window", "melody_accomp_semitone_overlaps",
                                          "melody_vs_accompaniment", "limiter", "bells", "variety")}, ensure_ascii=False, indent=1))
    return 0


def write_provenance(info, qa, ch, flac, mp3):
    L = []
    w = L.append
    segs = info["segs"]
    w("# x05r Jingle Bells 展開版（約 17 分、ピアノ＋柔らかいそり鈴）：出典と制作の記録\n")
    w("作成：2026-12-24（Claude）。オーナーが本編の音に決めた x05r v5（`out/release_2026-11-15d/`）を土台にした展開版。"
      "**音色・流れの合否は Claude では判定していません**（Claude は音を聞けません）。\n")
    w("## 1. 概要\n")
    w("| 項目 | 内容 |\n|---|---|")
    w(f"| 長さ | {qa['duration_mmss']}（{qa['duration_s']} 秒） |")
    w(f"| 部分 | {len(segs)}（つなぎを含む）。調：ハ長調・ヘ長調・ト長調・変ロ長調・ニ長調・イ長調 |")
    w("| 楽器 | ピアノ（Salamander Grand Piano V3、原本 48kHz/24bit）と、柔らかいそり鈴（VCSL、CC0）。歌声・効果音なし |")
    w("| 基準音 | A4 = 440 Hz、平均律 |")
    w(f"| 速さ | ♩=72〜86（部分ごと）。句の終わりで少しゆっくり、部分の終わりで一息 |")
    w(f"| 鈴 | 拍に合わせて鳴る部分は全体の {int(qa['bells']['share_of_song'] * 100)}%。ゆっくりの部分・オルゴール風の部分には入れない |")
    w("| 同じ音のくり返し | なし。同じ 60 秒をループしていない。全部の部分を、楽譜データから 1 回で演奏し直している |\n")
    w("## 2. 構成（チャプターの元）\n")
    w("| 時刻 | 部分 | 調 | ♩ | 旋律 | 伴奏 | 鈴 |\n|---|---|---|---|---|---|---|")
    for sg in segs:
        w(f"| {mmss(sg['start_s'])} | {sg['title']} | {X.KEY_NAMES[sg['key']]} | {sg['bpm']} | {VAR_JA[sg['variant']]} | "
          f"{'・'.join(STYLE_JA[s] for s in sg['style'].split('|'))} | {BELL_JA[sg['bells']]} |")
    w("\n**YouTube の説明欄に貼るチャプター**（`x05r_long_chapters.txt` と同じ）\n")
    w("```\n" + "\n".join(f"{mmss(t)} {l}" for t, l in ch) + "\n```\n")
    w("## 3. 旋律と和音の出典\n")
    w("- 旋律は、合格した 60 秒版（v4・v5）と同じ。出典・採譜表・今の一般的な形との差分表は `out/release_2026-11-15d/x05r_provenance.md` の 5〜6 節")
    w("  - ヴァース：1857 年版（Levy Collection 062.044、J. Pierpont、Oliver Ditson）を基本に、2 小節だけ 1908/1913 年版")
    w("  - サビ：1908/1913 年版（『The Most Popular Home Songs』、George Rosey 編曲）。7 小節目の 1 音だけ今の一般的な形（オーナーの指示）")
    w("- 旋律の変奏は、音の並びを変えずに、音価を 2 倍にする・1 オクターブ上げる／下げる・移調するだけ")
    w("- 和音・伴奏・つなぎ・終わりは、すべて Claude が新しく作った（旧 x05・Hardy／England 等の和音記号・Rosey の伴奏・既存の録音は使っていない）")
    w("  - 和音の組：v4 の組（std）と、新しく付けたもう 1 組（alt）")
    w("  - alt（ヴァース、変ロ長調で）：" + " | ".join(X.VERSE_ALT))
    w("  - alt（サビ、変ロ長調で）：" + " | ".join(X.CHORUS_ALT))
    w("  - つなぎ（次の調で）：" + " | ".join(X.LINK_CH) + "。旋律は同じ音をくり返す短い動機（新しく作ったもの）")
    w(f"- 旋律と伴奏が半音でぶつかる所：{len(qa['melody_accomp_semitone_overlaps'])}（楽譜の長さで調べた）\n")
    w("## 4. 音源とクレジット\n")
    w("| 音源 | ライセンス | 表示 |\n|---|---|---|")
    w("| Salamander Grand Piano V3（Alexander Holm） | CC BY 3.0 | **必要** |")
    w("| VCSL Sleigh Bells（Versilian Studios） | CC0 1.0 | 不要（入れてもよい） |\n")
    w("```\nPiano: Salamander Grand Piano V3 by Alexander Holm (CC BY 3.0)\nhttps://creativecommons.org/licenses/by/3.0/\n"
      "Sleigh bells: Versilian Community Sample Library (CC0)\n```\n")
    w("- 人が弾いた録音ではありません。「real piano」「live」とは書かない。AI 使用の開示は「はい」。子ども向けは「いいえ」\n")
    w("## 5. サンプルレート・再現・ハッシュ\n")
    w("| 段階 | 内容 |\n|---|---|")
    w("| 準備 | ピアノ 48 kHz / 24 bit（ヘッダーを確かめる、変換なし）、鈴 44.1 kHz / 24 bit（変換なし） |")
    w(f"| 描画 | 44.1 kHz。1 音につき 1 回だけ再サンプリング（音の高さ合わせ・移調・48k→44.1k を同時に）。組み合わせ {qa['resampling']['unique_resample_operations']} 通り |")
    w("| 書き出し | FLAC 44.1 kHz / 24 bit / ステレオ、MP3 44.1 kHz / 320 kbps |")
    sr_ = qa["sample_rate"]
    w(f"| 実測 | FLAC ヘッダー {sr_['declared_flac_header_hz']} Hz・{sr_['flac_bits']} bit。基準音から逆算した実効レートとの差 "
      + "・".join(f"{d:+.3f}" for d in sr_["effective_vs_declared_percent"]) + " % |\n")
    w("```\npython3 prepare_salamander.py --variant 48k24\npython3 prepare_vcsl_sleigh.py\nPYTHONHASHSEED=0 python3 make_x05r_long.py\n```\n")
    w(f"- x05r_long.flac：{flac.stat().st_size:,} バイト、SHA-256 `{sha256(flac)}`")
    w(f"- x05r_long.mp3：{mp3.stat().st_size:,} バイト、SHA-256 `{sha256(mp3)}`")
    w("- 音声ファイルは大きいので git には入れていない（上のコマンドで同じものを作り直せる）\n")
    w("## 6. 自己検収（機械で確認した項目）\n")
    q = qa
    w("| 項目 | 結果 | 基準 |\n|---|---|---|")
    w(f"| サンプルレート | {sr_['declared_flac_header_hz']} Hz（MP3 も {sr_['declared_mp3_header_hz']} Hz） | 宣言と実効の差 0.5% 未満 |")
    w(f"| Integrated LUFS | FLAC {q['integrated_lufs']['ffmpeg_flac']}、MP3 {q['integrated_lufs']['ffmpeg_mp3']}（ffmpeg） | -14±1（目安） |")
    w(f"| True Peak | FLAC {q['true_peak']['ffmpeg_flac_dbtp']}、MP3 {q['true_peak']['ffmpeg_mp3_dbtp']} dBTP | -1.0 以下 |")
    w(f"| クリップ | {q['clipping_samples_abs_ge_0_9999']} | 0 |")
    w(f"| 孤立クリック | {q['isolated_clicks']['count']} | 0 |")
    w(f"| 曲中の無音（-55 dBFS・0.45 秒以上） | {q['silence_inside_song']['count']} | 0 |")
    w("| 基準音 A4 | " + "、".join(f"{r['measured_hz']} Hz（{r['cents']:+.2f} cent）" for r in q['reference_pitch']['measurements']) + " | ±10 cent |")
    w(f"| LRA | {q['loudness_range_lu']} LU | （参考） |")
    w(f"| 1 秒ごとの音量が 6 dB 以上上がる所 | {len(q['loudness_jumps_over_6db_per_1s'])}" +
      ("（" + "、".join(f"{mmss(t)} +{v} dB" for t, v in q['loudness_jumps_over_6db_per_1s']) + "）" if q['loudness_jumps_over_6db_per_1s'] else "") + " | （参考） |")
    w(f"| 帯域（250〜500 Hz を 0） | " + " / ".join(f"{k} Hz {v:+.1f}" for k, v in q['bands_db_rel_250_500'].items()) + " | （参考）鈴の曲の目安 |")
    w(f"| 旋律と伴奏の音量差 | 旋律が {q['melody_vs_accompaniment']['melody_minus_accompaniment_db']:+.1f} dB | （参考） |")
    lim = q["limiter"]
    w(f"| コンプレッサー・リミッター | 最大 {lim['compressor']['max_reduction_db']} dB・{lim['max_gain_reduction_db']} dB | （参考） |\n")
    w("**まだ人の耳で聴いていない項目**：" + "、".join(q["not_listened_by_human"]) + "\n")
    w("## 7. 未確認のこと\n")
    w("1. 60 秒版と同じ：1908/1913 年版のサビの来歴と米国以外での扱い、Levy（JHU）の画像の利用条件のページ（取得できていない）")
    w("2. 全体の流れ・調の変わり目・鈴の量：人の耳で聴いていない")
    (OUT / "x05r_long_provenance.md").write_text("\n".join(L) + "\n", encoding="utf-8")


if __name__ == "__main__":
    raise SystemExit(main())

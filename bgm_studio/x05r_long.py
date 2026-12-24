"""
x05r_long：Jingle Bells の展開版 (約 17 分)。2026-12-24。

オーナーが本編の音に決めた x05r v5 (ピアノ＋柔らかいそり鈴、♩=84、ハ長調) を土台に、
同じ 60 秒のくり返しにはせず、調・速さ・伴奏の形・旋律の位置・和音・鈴の有無を部分ごとに変える。

- 旋律：v4/v5 と同じ出典 (ヴァースは 1857 年版を基本に 2 小節だけ 1908/1913 年版、サビは 1908/1913 年版、
  サビ 7 小節目の 1 音だけ今の一般的な形)。x05r_v2.plan_melody と x05r_v4.chorus_plan をそのまま使う
- 旋律の変奏 (音の並びは変えない)：
    plain  そのまま
    aug    音価を 2 倍 (半分の速さ。静かな部分)
    up     1 オクターブ上 (オルゴールのような高い所)
    tenor  1 オクターブ下 (左手の中音域で旋律、右手が上で和音)
- 和音：v4 の和音 (std) と、新しく付けたもう 1 組 (alt)。つなぎ (link) は 4 つの和音で次の調の属和音へ
- 伴奏の形：quarters / quarters8 / flow8 / arp_up / block / quarters4 / block4 / high_dyads / box
- 鈴：none / two_four (2・4 拍) / quarters (毎拍) / shake (部分の頭で軽く振る)
- 変ロ長調で組み、部分ごとに移調する (C=+2, F=-5, G=-3, B♭=0, D=+4, A=-1)。移調は 1 音ごとの高さ合わせの中で行う

ピアノ：Salamander Grand Piano V3 (48k/24bit 原本、CC BY 3.0)。鈴：VCSL のそり鈴 (CC0)。
"""

from __future__ import annotations

import bisect

import numpy as np

from . import dsp
from . import x05r_v2 as V2
from . import x05r_v3 as V3
from . import x05r_v4 as V4
from .grand import Grand
from .sleigh import Sleigh

SLUG = "x05r_long"
SEED = 20261224
BELL_BELOW_PIANO_DB = 18.0
KEYS = {"C": 2, "F": -5, "G": -3, "Bb": 0, "D": 4, "A": -1}
KEY_NAMES = {"C": "C major", "F": "F major", "G": "G major", "Bb": "B♭ major", "D": "D major", "A": "A major"}

VERSE_ALT = ["Bb", "Gm7", "Bb/D", "Eb6", "Cm7", "Dm7", "Gm7", "F",
             "Bb", "Bb7", "Eb", "Eb6", "Cm7", "F", "F7", "Bb"]
CHORUS_ALT = ["Bb", "Dm7", "Gm7", "F6", "Eb", "Bb/F", "C7", "F",
              "Bb", "Bb7/D", "Gm7", "Bb7", "Eb", "Bb/F", "F7", "Bb"]
LINK_CH = ["Gm7", "Cm7", "F7sus4", "F7"]
LINK_MEL = [[("D5", .5), ("D5", .5), ("D5", 1.0)], [("C5", .5), ("C5", .5), ("C5", 1.0)],
            [("Bb4", 2.0)], [("A4", 1.0), ("C5", 1.0)]]

# (名前, 部分, 調, ♩, 旋律の変奏, 和音, 伴奏, 鈴, 強さの増減, 旋律の下の音)
PLAN = [
    ("Opening theme", "intro", "C", 84, "plain", "std", "intro", "shake", 0, False),
    ("Verse", "verse", "C", 84, "plain", "std", "quarters|quarters8", "none|two_four", 0, False),
    ("Chorus", "chorus", "C", 84, "plain", "std", "flow8", "quarters", 0, True),
    ("To F major", "link", "F", 80, "plain", "link", "block", "none", -8, False),
    ("Verse in F, rising arpeggios", "verse", "F", 80, "plain", "std", "arp_up", "none", -2, False),
    ("Chorus in F, melody in the left hand", "chorus", "F", 80, "tenor", "std", "high_dyads", "two_four", -2, False),
    ("Slow chorus in F", "chorus", "F", 76, "aug", "std", "quarters4", "none", -5, False),
    ("To G major", "link", "G", 80, "plain", "link", "block", "none", -8, False),
    ("Verse in G, music box", "verse", "G", 84, "up", "std", "box", "none", -3, False),
    ("Chorus in G", "chorus", "G", 84, "plain", "alt", "flow8", "quarters", 0, False),
    ("Slow verse in G", "verse", "G", 76, "aug", "alt", "block4", "none", -5, False),
    ("Chorus in G, again", "chorus", "G", 84, "plain", "std", "arp_up", "quarters", 2, True),
    ("To B♭ major", "link", "Bb", 78, "plain", "link", "block", "none", -8, False),
    ("Slow verse in B♭", "verse", "Bb", 76, "aug", "std", "quarters4", "none", -5, False),
    ("Chorus in B♭", "chorus", "Bb", 80, "plain", "alt", "quarters", "two_four", -2, False),
    ("Verse in B♭, melody in the left hand", "verse", "Bb", 80, "tenor", "alt", "high_dyads", "two_four", -2, False),
    ("Chorus in B♭, flowing", "chorus", "Bb", 80, "plain", "std", "flow8", "quarters", 0, False),
    ("Slow chorus in B♭", "chorus", "Bb", 74, "aug", "alt", "block4", "none", -6, False),
    ("To D major", "link", "D", 82, "plain", "link", "block", "shake", -8, False),
    ("Chorus in D", "chorus", "D", 86, "plain", "std", "flow8", "quarters", 0, False),
    ("Verse in D", "verse", "D", 86, "plain", "alt", "arp_up", "two_four", 0, False),
    ("Chorus in D, again", "chorus", "D", 86, "plain", "alt", "flow8", "quarters", 2, True),
    ("Slow chorus in D", "chorus", "D", 76, "aug", "std", "quarters4", "none", -5, False),
    ("To A major", "link", "A", 80, "plain", "link", "block", "none", -8, False),
    ("Verse in A, music box", "verse", "A", 84, "up", "std", "box", "none", -3, False),
    ("Chorus in A", "chorus", "A", 84, "plain", "std", "flow8", "quarters", 0, False),
    ("Slow verse in A", "verse", "A", 76, "aug", "alt", "block4", "none", -6, False),
    ("Slow chorus in A", "chorus", "A", 76, "aug", "std", "quarters4", "none", -5, False),
    ("To F major again", "link", "F", 80, "plain", "link", "block", "none", -8, False),
    ("Verse in F", "verse", "F", 82, "plain", "std", "quarters8", "none", -2, False),
    ("Chorus in F, rising arpeggios", "chorus", "F", 82, "plain", "alt", "arp_up", "two_four", -1, False),
    ("Back to C major", "link", "C", 78, "plain", "link", "block", "none", -8, False),
    ("Chorus in C, music box", "chorus", "C", 80, "up", "alt", "box", "none", -4, False),
    ("Quiet verse in C", "verse", "C", 72, "aug", "std", "block4", "none", -6, False),
    ("Quiet chorus in C", "chorus", "C", 72, "aug", "alt", "quarters4", "none", -5, False),
    ("Verse in C", "verse", "C", 84, "plain", "std", "quarters|quarters8", "none|two_four", 0, False),
    ("Last chorus", "chorus", "C", 84, "plain", "std", "flow8", "quarters", 0, True),
    ("Ending", "coda", "C", 84, "plain", "coda", "coda", "shake_end", 0, False),
]


def melody_bars(part):
    """部分の旋律を、2/4 の小節 (2 拍) ごとの [(MIDI, 拍)] の列で返す (変ロ長調)"""
    if part == "intro":
        return V3.intro_melody()
    if part == "verse":
        return [b[2] for b in V2.plan_melody(V2.VERSE_PLAN, V2.VERSE_1857, 0)]
    if part == "chorus":
        return [b[2] for b in V4.chorus_plan()]
    if part == "coda":
        return V2.CODA_MEL
    if part == "link":
        return [[(V2.nn(n), d) for n, d in bar] for bar in LINK_MEL]
    raise KeyError(part)


def chords_for(part, harm):
    if part == "intro":
        return V4.INTRO_CH
    if part == "coda":
        return V4.CODA_CH
    if part == "link":
        return LINK_CH
    if part == "verse":
        return V4.VERSE_CH if harm == "std" else VERSE_ALT
    return V4.CHORUS_CH if harm == "std" else CHORUS_ALT


def _clash(m, pcs):
    return any((m - p) % 12 in (1, 11) for p in pcs)


def _place(pc, lo):
    return lo + (pc - lo) % 12


def accompaniment_cell(s, d, name, mel, style, prev_bass, harm_on):
    """1 つの和音 (s 拍から d 拍) の伴奏。mel はこの和音の間に鳴る旋律 [(拍, 長さ, MIDI)]"""
    root, bass_pc, pcs = V2.chord(name)
    mpcs = {m % 12 for _, _, m in mel}
    low = min((m for _, _, m in mel), default=V2.nn("F5"))
    high = max((m for _, _, m in mel), default=V2.nn("F5"))
    cands = [bass_pc] + [p for p in pcs if p != bass_pc]
    bass = None
    for pc in cands:                                            # 低音が旋律と半音でぶつかるなら、和音の別の音を低音に
        b = min((x for x in range(V2.nn("Bb1"), V2.nn("B2") + 1) if x % 12 == pc), key=lambda x: (abs(x - prev_bass), x))
        if not _clash(b, mpcs):
            bass = b
            break
    third = next((p for p in pcs if (p - root) % 12 in (3, 4, 5)), pcs[1])
    fifth = (root + 7) % 12
    seventh = next((p for p in pcs if (p - root) % 12 in (9, 10, 11)), None)
    out = []

    def add(q, m, role):
        if m is None or _clash(m, mpcs):
            return
        if role in ("acc", "harm") and style not in ("high_dyads",) and m > low - 3:
            return
        out.append((s + q, d - q, m, role))

    if bass is not None:
        out.append((s, d, bass, "bass"))
    b0 = bass if bass is not None else V2.nn("Bb2")
    tenor_lo = b0 + 7 if b0 < V2.nn("E2") else b0 + 3
    if style == "box":
        tenor_lo = V2.nn("C4")
    g1 = _place(third, tenor_lo)
    g2 = _place(seventh if seventh is not None else fifth, g1 + 1)
    f5 = b0 + 7 if not _clash(b0 + 7, mpcs) else b0 + 12
    ten = _place(third, b0 + 12)
    octv = b0 + 12
    if style == "intro":
        add(0.5, g1, "acc"); add(0.5, g2, "acc")
    elif style == "quarters":
        add(1.0, g1, "acc"); add(1.0, g2, "acc")
    elif style == "quarters8":
        add(0.5, f5, "acc"); add(1.0, g1, "acc"); add(1.0, g2, "acc")
    elif style == "flow8":
        add(0.5, f5, "acc"); add(1.0, ten, "acc"); add(1.5, f5, "acc")
    elif style == "arp_up":
        add(0.5, f5, "acc"); add(1.0, octv, "acc"); add(1.5, ten, "acc")
    elif style == "block":
        for k, m in enumerate((f5, g1, g2)):
            add(0.06 * (k + 1), m, "acc")
    elif style == "quarters4":                                   # ゆっくりの部分：8 分音符で静かに流れる分散和音 (音が途切れない)
        for k, m in enumerate((f5, ten, f5, octv, f5, ten, f5)):
            add(0.5 * (k + 1), m, "acc")
    elif style == "block4":                                      # ゆっくりの部分：和音を転がしてから、8 分音符の分散和音
        for k, m in enumerate((f5, g1, g2)):
            add(0.08 * (k + 1), m, "acc")
        for k, m in enumerate((ten, f5, octv, f5, ten, f5)):
            add(1.0 + 0.5 * k, m, "acc")
    elif style == "box":
        add(1.0, g1, "acc"); add(1.0, g2, "acc")
    elif style == "high_dyads":                                  # 旋律が左手の中音域。右手は旋律より上で、裏拍に軽く
        r1 = _place(third, high + 3)
        r2 = _place(seventh if seventh is not None else fifth, r1 + 1)
        for q in (0.5, 1.5):
            for m in (r1, r2):
                if m <= V2.nn("A5"):
                    add(q, m, "acc")
    if harm_on:
        for q, dd, m in mel:
            if abs((q - s) % 1.0) < 1e-9:
                h = [m - k for k in (3, 4, 8, 9) if (m - k) % 12 in pcs and not _clash(m - k, mpcs)]
                top_acc = max([n[2] for n in out if n[3] == "acc"] + [b0 + 12])
                if h and h[0] > top_acc:
                    out.append((q, dd, h[0], "harm"))
    return out, (bass if bass is not None else prev_bass)


def coda_cells(s0, chords, mel):
    out = []
    for i, (s, d, name) in enumerate(chords):
        root, bass_pc, pcs = V2.chord(name)
        mpcs = {m % 12 for q, dd, m in mel if q < s + d and s < q + dd}
        if i == 2:
            roll = [V2.nn(n) for n in ("Bb1", "F2", "D3", "C4", "F4", "G4", "D5")]
            out += [(s + 0.12 * k, 4.0 - 0.12 * k, m, "roll") for k, m in enumerate(roll)]
            continue
        if i == 3:
            continue
        bass = V2.nn("Bb1") + (bass_pc - V2.nn("Bb1")) % 12
        third = next((p for p in pcs if (p - root) % 12 in (3, 4, 5)), pcs[1])
        roll = [bass, bass + 7, _place(third, bass + 12)]
        roll = [m for m in roll if not _clash(m, mpcs)]
        out += [(s + 0.12 * k, d - 0.12 * k, m, "roll") for k, m in enumerate(roll)]
    return out


def build():
    """全体の楽譜。notes = [(拍, 長さ, MIDI, 役割, 部分の番号)]、cells = [(拍, 長さ, 和音名, 部分の番号)]、segs = 部分の情報"""
    notes, cells, segs = [], [], []
    t = 0.0
    prev_bass = V2.nn("Bb1")
    for k, (title, part, key, bpm, var, harm, style, bells, dyn, harm_on) in enumerate(PLAN):
        shift = KEYS[key]
        bars = melody_bars(part)
        chs = chords_for(part, harm)
        unit = 4.0 if var == "aug" else 2.0
        mel = []
        q = t
        for bar in bars:
            for m, dd in bar:
                dd2 = dd * (2.0 if var == "aug" else 1.0)
                if m is not None:
                    mm = m + (12 if var == "up" else -12 if var == "tenor" else 0)
                    mel.append((q, dd2, mm))
                q += dd2
        seg_notes, seg_cells = [], []
        styles = style.split("|")
        for i, name in enumerate(chs):
            s = t + i * unit
            seg_cells.append((s, unit, name, k))
            if part == "coda":
                continue
            st = styles[0] if (len(styles) == 1 or i < len(chs) // 2) else styles[1]
            cm = [(q_, d_, m_) for q_, d_, m_ in mel if q_ < s + unit and s < q_ + d_]
            acc, prev_bass = accompaniment_cell(s, unit, name, cm, st, prev_bass,
                                                harm_on and i >= len(chs) // 2)
            seg_notes += acc
        if part == "coda":
            seg_notes += coda_cells(t, [(c[0], c[1], c[2]) for c in seg_cells], mel)
        seg_notes = [(q_, d_, m_, r_, k) for q_, d_, m_, r_ in seg_notes]
        seg_notes += [(q_, d_, m_, "mel", k) for q_, d_, m_ in mel]
        length = unit * len(chs)
        segs.append(dict(index=k, title=title, part=part, key=key, shift=shift, bpm=bpm, variant=var, harmony=harm,
                         style=style, bells=bells, dyn=dyn, harm=harm_on, start_beat=t, beats=length, unit=unit))
        notes += seg_notes
        cells += seg_cells
        t += length
    notes.sort(key=lambda n: (n[0], n[2]))
    return notes, cells, segs, t


def apply_shift(notes, segs):
    """部分ごとに移調する。低音が C2 より下になるときは 1 オクターブ上げる"""
    out = []
    for q, d, m, role, k in notes:
        mm = m + segs[k]["shift"]
        if role in ("bass", "roll") and mm < V2.nn("C2"):
            mm += 12
        out.append((q, d, mm, role, k))
    return out


def tempo_map(cells, segs, total):
    rng = np.random.default_rng(SEED + 1)
    units = int(round(total / 2.0))
    f = np.zeros(units)
    for u in range(units):
        q = 2.0 * u
        k = next(sg["index"] for sg in segs if sg["start_beat"] - 1e-9 <= q < sg["start_beat"] + sg["beats"] - 1e-9)
        sg = segs[k]
        spb = 60.0 / sg["bpm"]
        x = 1.0 + float(rng.normal(0, 0.010))
        rel = q - sg["start_beat"]
        phrase = 16.0 if sg["variant"] == "aug" else 8.0
        if (rel + 2.0) % phrase < 1e-9:
            x *= 1.04
        if rel + 2.0 >= sg["beats"] - 1e-9 and sg["part"] != "coda":
            x *= 1.10 if sg["part"] == "link" else 1.07
        if sg["part"] == "coda":
            x *= (1.10, 1.16, 1.30, 1.30)[int(rel // 2.0)]
        f[u] = spb * x
    starts = np.concatenate([[0.0], np.cumsum(2.0 * f)])

    def tm(q: float) -> float:
        u = min(int(q // 2.0), units - 1)
        return float(starts[u] + (q - 2.0 * u) * f[u])
    return tm


def velocities(notes, segs):
    rng = np.random.default_rng(SEED + 2)
    base_part = {"intro": 46, "verse": 56, "chorus": 60, "link": 50, "coda": 44}
    mel = sorted((q, d, i) for i, (q, d, m, role, k) in enumerate(notes) if role == "mel")
    mel_on = [q for q, _, _ in mel]
    entry = {round(q1, 6) for (q0, d0, _), (q1, d1, _) in zip(mel, mel[1:]) if d0 >= 1.5}
    vel = []
    for q, d, m, role, k in notes:
        sg = segs[k]
        rel = q - sg["start_beat"]
        phrase = 16.0 if sg["variant"] == "aug" else 8.0
        arch = 3.0 if sg["variant"] == "aug" else 5.0
        v = base_part[sg["part"]] + sg["dyn"] + arch * np.sin(np.pi * ((rel % phrase) / phrase))
        beat = q % 4.0
        if not (sg["variant"] == "aug" and role in ("mel", "bass")):   # ゆっくりの部分は、旋律と低音の拍頭の強調をしない (句の入りを穏やかに)
            v += 3.0 if beat < 1e-9 else 1.0 if abs(beat - 2) < 1e-9 else -2.0 if beat % 1.0 > 1e-9 else 0.0
        if d <= 0.25:
            v -= 3.0
        mb = m - sg["shift"] - (12 if sg["variant"] == "up" else -12 if sg["variant"] == "tenor" else 0)
        if role == "mel":
            v += 3.0 + 0.12 * (mb - V2.nn("D5"))
            if sg["part"] == "coda":
                v -= 8.0 if rel >= 2.0 - 1e-9 else 4.0              # 60 秒版と同じ (終わりの動機を少し弱く)
            if sg["variant"] == "up":
                v -= 4.0                                            # 高い音域は明るく聞こえるので少し弱く
            if sg["variant"] == "tenor":
                v += 3.0                                            # 中音域の旋律が伴奏に埋もれないように
        elif role == "harm":
            v -= 28.0
        elif role == "bass":
            v -= 12.0 + (3.0 if sg["variant"] == "aug" else 0.0)    # ゆっくりの部分は、句の入りの低音を少し弱く
        elif role == "roll":                                        # 60 秒版 (v4・v5) と同じ強さ
            final = rel >= 4.0 - 1e-9
            v = base_part[sg["part"]] - (18.0 if final else 8.0 if rel >= 2.0 - 1e-9 else 4.0 + 4.0) - 0.6 * (m - V2.nn("Bb1")) / 3.0
        else:
            v -= 25.0 if sg["style"] != "box" else 28.0
            if sg["variant"] == "aug":
                v += 0.0                                            # 8 分音符で途切れずに動く (強さは v5 の伴奏と同じ)
            j = bisect.bisect_right(mel_on, q + 1e-9)
            if j == 0 or q - mel_on[j - 1] >= 1.0 - 1e-9:
                v += 6.0                                            # 旋律をのばしている間・休んでいる間の伴奏は少し支える
        if round(q, 6) in entry and sg["part"] in ("verse", "chorus"):
            v -= 5.0                                                # のばした音の後の句の入りを少し弱く
        vel.append(int(np.clip(round(v + rng.normal(0, 2.0)), 18, 96)))
    return vel


def pedal_changes(cells):
    out, prev = [], None
    for s, d, name, k in cells:
        if name != prev or s % 4.0 < 1e-9 or d > 2.0:
            out.append(s)
        if d > 2.0:
            out.append(s + d / 2.0)                                 # 4 拍の和音でも、2 拍ごとに踏み直す (響きを濁らせない)
        prev = name
    return sorted(set(out))


def bell_events(segs):
    ev = []
    for sg in segs:
        b, s0, n = sg["bells"], sg["start_beat"], sg["beats"]
        if b == "none":
            continue
        if b == "shake":
            ev.append((s0, "shake", -6.0))
        elif b == "shake_end":
            ev.append((s0 + 4.0, "shake_end", -4.0))
        elif b in ("two_four", "quarters", "none|two_four"):
            start = s0 + (n / 2.0 if b == "none|two_four" else 0.0)
            for q in np.arange(start, s0 + n - 1e-9, 1.0):
                beat = int(round(q - s0)) % 4
                if b != "quarters" and beat not in (1, 3):
                    continue
                g = 0.0 if beat in (1, 3) else -4.0
                left = s0 + n - q
                if left <= 4.0 + 1e-9:
                    g -= 1.5 * (5.0 - left)                         # 部分の終わりの 2 小節で少しずつ弱く
                ev.append((float(q), "hit", g))
    return ev


def render(sr: int = dsp.SR):
    assert sr == dsp.SR
    V2._Q.update(V3._Q_EXTRA)
    rng = np.random.default_rng(SEED)
    notes_bb, cells, segs, total = build()
    vel = velocities(notes_bb, segs)
    notes = apply_shift(notes_bb, segs)
    tm = tempo_map(cells, segs, total)
    piano = Grand("48k24", hammer=True)
    changes = [tm(b) for b in pedal_changes(cells)]
    final_roll = [c for c in cells if c[3] == len(segs) - 1][2][0]
    lifts = np.array(sorted([c + 0.035 for c in changes[1:]] + [tm(final_roll) + 5.0]))

    def sound_end(key_up):
        nxt = lifts[lifts >= key_up]
        return float(nxt[0]) if len(nxt) else key_up

    mel_q = sorted({q for q, d, m, role, k in notes if role == "mel"})
    events = []
    for (q, d, m, role, k), v in zip(notes, vel):
        t = tm(q) + float(np.clip(rng.normal(0, 0.006), -0.016, 0.016))
        if role == "mel":
            t -= 0.010
            j = bisect.bisect_right(mel_q, q + 1e-9)
            nxt = mel_q[j] if j < len(mel_q) else None
            key_up = tm(q + d) + (0.03 if nxt is not None and nxt - (q + d) < 1e-9 else -0.02)
        else:
            key_up = tm(q + d) - 0.01
        if role == "acc" and d < 2.0:
            t += 0.010 * (m % 3)
        events.append(dict(t=max(0.0, t), q=q, beat_dur=d, m=m, vel=v, role=role, seg=k,
                           key_up=key_up, sound_end=max(sound_end(key_up), key_up)))

    n = int((max(e["sound_end"] for e in events) + 2.5) * sr)
    buf = np.zeros((n, 2), dtype=np.float32)
    mel_buf = np.zeros((n, 2), dtype=np.float32)
    for e in events:
        y = piano.strike(e["m"], e["vel"], e["sound_end"] - e["t"], held_s=e["key_up"] - e["t"])
        y = y * (V2.MELODY_VOICING if e["role"] == "mel" else V4.ACC_GAIN)
        i0 = int(e["t"] * sr)
        kk = min(len(y), n - i0)
        buf[i0:i0 + kk] += y[:kk]
        if e["role"] == "mel":
            mel_buf[i0:i0 + kk] += y[:kk]
    stem = V2._stem_ratio(mel_buf, buf - mel_buf)
    del mel_buf

    # そり鈴 (v5 と同じ録音・同じ丸め方。全体でピアノより 18 dB 小さく)
    sl = Sleigh(SEED)
    brng = np.random.default_rng(SEED + 3)
    bells = np.zeros_like(buf)
    bev = []
    for q, kind, g in bell_events(segs):
        t = max(0.0, tm(q) + float(np.clip(brng.normal(0, 0.003), -0.008, 0.008)))
        y = sl.hit(g) if kind == "hit" else sl.shake(2.0 if kind == "shake" else 4.0, g,
                                                       fade_in=0.3 if kind == "shake" else 0.4,
                                                       fade_out=1.5 if kind == "shake" else 3.0)
        i0 = int(t * sr)
        kk = min(len(y), n - i0)
        bells[i0:i0 + kk] += y[:kk]
        bev.append({"time_s": round(t, 3), "beat": float(q), "kind": kind, "relative_db": round(g, 1)})
    bells[:, 0] *= 0.85
    lp, lb = dsp.lufs_integrated(buf), dsp.lufs_integrated(bells)
    bells *= np.float32(dsp.db2lin((lp - BELL_BELOW_PIANO_DB) - lb))
    buf += bells
    del bells

    ir = dsp.make_reverb_ir(2.2, rt60=1.4, damp=0.55, predelay=0.016, width=0.75, seed=V4.SEED)
    x = dsp.reverb(buf, ir, mix=0.15, tail=False)[:n]
    del buf
    x = dsp.highpass(x, 35.0, order=2)
    nf = int(0.3 * sr)
    x[-nf:] *= np.linspace(1, 0, nf, dtype=np.float32)[:, None]
    x, comp = V4.gentle_compressor(x)
    lufs_raw, tp_raw = dsp.lufs_integrated(x), dsp.true_peak_db(x)
    gain_db = V3.TARGET_LUFS - lufs_raw
    ceiling = V3.CEILING_DBTP
    for _ in range(6):
        y, lim = V3.lookahead_limiter(x * np.float32(dsp.db2lin(gain_db)), ceiling)
        if dsp.true_peak_db(y) <= -1.0:
            break
        ceiling -= 0.2
    x = y
    lim.update(compressor=comp, ceiling_db=round(ceiling, 2), makeup_gain_db=round(gain_db, 2),
               lufs_before=round(lufs_raw, 2), true_peak_before_db=round(tp_raw, 2))

    for sg in segs:
        sg["start_s"] = round(tm(sg["start_beat"]), 2)
        sg["end_s"] = round(tm(sg["start_beat"] + sg["beats"]), 2)
    acc = [(e["q"], e["beat_dur"], e["m"], e["vel"]) for e in events if e["role"] != "mel"]
    info = dict(
        mel=[(e["q"], e["beat_dur"], e["m"], segs[e["seg"]]["title"]) for e in events if e["role"] == "mel"],
        acc=acc, events=events, cells=cells, segs=segs, total_beats=total, limiter=lim,
        lowest_note=min(m for _, _, m, _ in acc), onsets=sorted({round(e["t"], 3) for e in events} | {b["time_s"] for b in bev}),
        pedal_lifts_s=[round(float(c), 3) for c in lifts], samples_used=dict(sorted(piano.used.items())),
        resample_calls=piano.resample_calls, tm=tm, melody_vs_rest_db=stem,
        bells=dict(events=bev, n_hits=sum(b["kind"] == "hit" for b in bev), n_shakes=sum(b["kind"] != "hit" for b in bev),
                   piano_lufs=round(lp, 2), below_piano_db=BELL_BELOW_PIANO_DB),
    )
    return x, info

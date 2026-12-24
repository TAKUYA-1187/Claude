# x05r Jingle Bells 展開版（約 17 分、ピアノ＋柔らかいそり鈴）：出典と制作の記録

作成：2026-12-24（Claude）。オーナーが本編の音に決めた x05r v5（`out/release_2026-11-15d/`）を土台にした展開版。**音色・流れの合否は Claude では判定していません**（Claude は音を聞けません）。

## 1. 概要

| 項目 | 内容 |
|---|---|
| 長さ | 16:36（995.59 秒） |
| 部分 | 38（つなぎを含む）。調：ハ長調・ヘ長調・ト長調・変ロ長調・ニ長調・イ長調 |
| 楽器 | ピアノ（Salamander Grand Piano V3、原本 48kHz/24bit）と、柔らかいそり鈴（VCSL、CC0）。歌声・効果音なし |
| 基準音 | A4 = 440 Hz、平均律 |
| 速さ | ♩=72〜86（部分ごと）。句の終わりで少しゆっくり、部分の終わりで一息 |
| 鈴 | 拍に合わせて鳴る部分は全体の 35%。ゆっくりの部分・オルゴール風の部分には入れない |
| 同じ音のくり返し | なし。同じ 60 秒をループしていない。全部の部分を、楽譜データから 1 回で演奏し直している |

## 2. 構成（チャプターの元）

| 時刻 | 部分 | 調 | ♩ | 旋律 | 伴奏 | 鈴 |
|---|---|---|---|---|---|---|
| 0:00 | Opening theme | C major | 84 | そのまま | 和音を静かに | 頭で軽く振る |
| 0:06 | Verse | C major | 84 | そのまま | 低音＋2 音（4 分音符）・4 分音符に 8 分音符を少し | 後半だけ 2・4 拍 |
| 0:29 | Chorus | C major | 84 | そのまま | 8 分音符の分散和音 | 毎拍 |
| 0:52 | To F major | F major | 80 | そのまま | 和音を下から転がす | なし |
| 0:58 | Verse in F, rising arpeggios | F major | 80 | そのまま | 上行する分散和音 | なし |
| 1:23 | Chorus in F, melody in the left hand | F major | 80 | 1 オクターブ下（左手） | 右手が上で和音、旋律は左手 | 2・4 拍 |
| 1:47 | Slow chorus in F | F major | 76 | 音価 2 倍（ゆっくり） | ゆっくりの 4 分音符 | なし |
| 2:38 | To G major | G major | 80 | そのまま | 和音を下から転がす | なし |
| 2:44 | Verse in G, music box | G major | 84 | 1 オクターブ上 | オルゴール風（旋律を高く） | なし |
| 3:07 | Chorus in G | G major | 84 | そのまま | 8 分音符の分散和音 | 毎拍 |
| 3:31 | Slow verse in G | G major | 76 | 音価 2 倍（ゆっくり） | ゆっくり和音を転がす | なし |
| 4:22 | Chorus in G, again | G major | 84 | そのまま | 上行する分散和音 | 毎拍 |
| 4:45 | To B♭ major | B♭ major | 78 | そのまま | 和音を下から転がす | なし |
| 4:51 | Slow verse in B♭ | B♭ major | 76 | 音価 2 倍（ゆっくり） | ゆっくりの 4 分音符 | なし |
| 5:42 | Chorus in B♭ | B♭ major | 80 | そのまま | 低音＋2 音（4 分音符） | 2・4 拍 |
| 6:06 | Verse in B♭, melody in the left hand | B♭ major | 80 | 1 オクターブ下（左手） | 右手が上で和音、旋律は左手 | 2・4 拍 |
| 6:31 | Chorus in B♭, flowing | B♭ major | 80 | そのまま | 8 分音符の分散和音 | 毎拍 |
| 6:55 | Slow chorus in B♭ | B♭ major | 74 | 音価 2 倍（ゆっくり） | ゆっくり和音を転がす | なし |
| 7:47 | To D major | D major | 82 | そのまま | 和音を下から転がす | 頭で軽く振る |
| 7:53 | Chorus in D | D major | 86 | そのまま | 8 分音符の分散和音 | 毎拍 |
| 8:16 | Verse in D | D major | 86 | そのまま | 上行する分散和音 | 2・4 拍 |
| 8:39 | Chorus in D, again | D major | 86 | そのまま | 8 分音符の分散和音 | 毎拍 |
| 9:01 | Slow chorus in D | D major | 76 | 音価 2 倍（ゆっくり） | ゆっくりの 4 分音符 | なし |
| 9:52 | To A major | A major | 80 | そのまま | 和音を下から転がす | なし |
| 9:59 | Verse in A, music box | A major | 84 | 1 オクターブ上 | オルゴール風（旋律を高く） | なし |
| 10:22 | Chorus in A | A major | 84 | そのまま | 8 分音符の分散和音 | 毎拍 |
| 10:45 | Slow verse in A | A major | 76 | 音価 2 倍（ゆっくり） | ゆっくり和音を転がす | なし |
| 11:36 | Slow chorus in A | A major | 76 | 音価 2 倍（ゆっくり） | ゆっくりの 4 分音符 | なし |
| 12:27 | To F major again | F major | 80 | そのまま | 和音を下から転がす | なし |
| 12:33 | Verse in F | F major | 82 | そのまま | 4 分音符に 8 分音符を少し | なし |
| 12:56 | Chorus in F, rising arpeggios | F major | 82 | そのまま | 上行する分散和音 | 2・4 拍 |
| 13:20 | Back to C major | C major | 78 | そのまま | 和音を下から転がす | なし |
| 13:27 | Chorus in C, music box | C major | 80 | 1 オクターブ上 | オルゴール風（旋律を高く） | なし |
| 13:51 | Quiet verse in C | C major | 72 | 音価 2 倍（ゆっくり） | ゆっくり和音を転がす | なし |
| 14:45 | Quiet chorus in C | C major | 72 | 音価 2 倍（ゆっくり） | ゆっくりの 4 分音符 | なし |
| 15:39 | Verse in C | C major | 84 | そのまま | 低音＋2 音（4 分音符）・4 分音符に 8 分音符を少し | 後半だけ 2・4 拍 |
| 16:02 | Last chorus | C major | 84 | そのまま | 8 分音符の分散和音 | 毎拍 |
| 16:25 | Ending | C major | 84 | そのまま | 和音を下から分散して終わる | 最後の和音で振る |

**YouTube の説明欄に貼るチャプター**（`x05r_long_chapters.txt` と同じ）

```
0:00 Jingle Bells (C major)
0:52 Jingle Bells in F major
2:38 Jingle Bells in G major
4:45 Jingle Bells in B♭ major
7:47 Jingle Bells in D major
9:52 Jingle Bells in A major
12:27 Jingle Bells in F major
13:20 Jingle Bells in C major
16:25 Ending
```

## 3. 旋律と和音の出典

- 旋律は、合格した 60 秒版（v4・v5）と同じ。出典・採譜表・今の一般的な形との差分表は `out/release_2026-11-15d/x05r_provenance.md` の 5〜6 節
  - ヴァース：1857 年版（Levy Collection 062.044、J. Pierpont、Oliver Ditson）を基本に、2 小節だけ 1908/1913 年版
  - サビ：1908/1913 年版（『The Most Popular Home Songs』、George Rosey 編曲）。7 小節目の 1 音だけ今の一般的な形（オーナーの指示）
- 旋律の変奏は、音の並びを変えずに、音価を 2 倍にする・1 オクターブ上げる／下げる・移調するだけ
- 和音・伴奏・つなぎ・終わりは、すべて Claude が新しく作った（旧 x05・Hardy／England 等の和音記号・Rosey の伴奏・既存の録音は使っていない）
  - 和音の組：v4 の組（std）と、新しく付けたもう 1 組（alt）
  - alt（ヴァース、変ロ長調で）：Bb | Gm7 | Bb/D | Eb6 | Cm7 | Dm7 | Gm7 | F | Bb | Bb7 | Eb | Eb6 | Cm7 | F | F7 | Bb
  - alt（サビ、変ロ長調で）：Bb | Dm7 | Gm7 | F6 | Eb | Bb/F | C7 | F | Bb | Bb7/D | Gm7 | Bb7 | Eb | Bb/F | F7 | Bb
  - つなぎ（次の調で）：Gm7 | Cm7 | F7sus4 | F7。旋律は同じ音をくり返す短い動機（新しく作ったもの）
- 旋律と伴奏が半音でぶつかる所：0（楽譜の長さで調べた）

## 4. 音源とクレジット

| 音源 | ライセンス | 表示 |
|---|---|---|
| Salamander Grand Piano V3（Alexander Holm） | CC BY 3.0 | **必要** |
| VCSL Sleigh Bells（Versilian Studios） | CC0 1.0 | 不要（入れてもよい） |

```
Piano: Salamander Grand Piano V3 by Alexander Holm (CC BY 3.0)
https://creativecommons.org/licenses/by/3.0/
Sleigh bells: Versilian Community Sample Library (CC0)
```

- 人が弾いた録音ではありません。「real piano」「live」とは書かない。AI 使用の開示は「はい」。子ども向けは「いいえ」

## 5. サンプルレート・再現・ハッシュ

| 段階 | 内容 |
|---|---|
| 準備 | ピアノ 48 kHz / 24 bit（ヘッダーを確かめる、変換なし）、鈴 44.1 kHz / 24 bit（変換なし） |
| 描画 | 44.1 kHz。1 音につき 1 回だけ再サンプリング（音の高さ合わせ・移調・48k→44.1k を同時に）。組み合わせ 472 通り |
| 書き出し | FLAC 44.1 kHz / 24 bit / ステレオ、MP3 44.1 kHz / 320 kbps |
| 実測 | FLAC ヘッダー 44100 Hz・24 bit。基準音から逆算した実効レートとの差 -0.039・-0.055 % |

```
python3 prepare_salamander.py --variant 48k24
python3 prepare_vcsl_sleigh.py
PYTHONHASHSEED=0 python3 make_x05r_long.py
```

- x05r_long.flac：142,936,843 バイト、SHA-256 `1d6fb3872dc6be1a443fb4fbbb55013e0e6050712870a78fd22469747e0d17e1`
- x05r_long.mp3：39,826,329 バイト、SHA-256 `8b7be20fc13a31e3aa09083bfab61a10d9629136ba7b1b19b0d6f380d3f0ac21`
- 音声ファイルは大きいので git には入れていない（上のコマンドで同じものを作り直せる）

## 6. 自己検収（機械で確認した項目）

| 項目 | 結果 | 基準 |
|---|---|---|
| サンプルレート | 44100 Hz（MP3 も 44100 Hz） | 宣言と実効の差 0.5% 未満 |
| Integrated LUFS | FLAC -14.4、MP3 -14.4（ffmpeg） | -14±1（目安） |
| True Peak | FLAC -1.2、MP3 -1.1 dBTP | -1.0 以下 |
| クリップ | 0 | 0 |
| 孤立クリック | 0 | 0 |
| 曲中の無音（-55 dBFS・0.45 秒以上） | 0 | 0 |
| 基準音 A4 | 440.174 Hz（+0.68 cent）、440.241 Hz（+0.95 cent） | ±10 cent |
| LRA | 5.0 LU | （参考） |
| 1 秒ごとの音量が 6 dB 以上上がる所 | 14（0:52 +8.4 dB、1:50 +6.2 dB、4:51 +7.9 dB、4:57 +6.2 dB、5:22 +9.3 dB、5:42 +9.2 dB、7:47 +6.1 dB、14:17 +6.1 dB、14:21 +6.8 dB、15:15 +7.0 dB、15:25 +7.1 dB、15:38 +6.9 dB、16:19 +6.8 dB、16:28 +7.5 dB） | （参考） |
| 帯域（250〜500 Hz を 0） | 500 Hz +2.0 / 1000 Hz -9.6 / 2000 Hz -18.3 / 4000 Hz -25.1 / 8000 Hz -32.4 | （参考）鈴の曲の目安 |
| 旋律と伴奏の音量差 | 旋律が +4.3 dB | （参考） |
| コンプレッサー・リミッター | 最大 5.36 dB・1.99 dB | （参考） |

**まだ人の耳で聴いていない項目**：全体の流れ (飽きないか・つなぎが自然か)、調が変わる所、ゆっくりの部分の長さ、左手の旋律の部分、オルゴール風の高い部分 (耳に刺さらないか)、鈴の量と、鈴のない部分との差、音色

## 7. 未確認のこと

1. 60 秒版と同じ：1908/1913 年版のサビの来歴と米国以外での扱い、Levy（JHU）の画像の利用条件のページ（取得できていない）
2. 全体の流れ・調の変わり目・鈴の量：人の耳で聴いていない

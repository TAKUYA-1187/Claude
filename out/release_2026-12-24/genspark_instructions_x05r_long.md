# Genspark への指示書：x05r Jingle Bells 展開版（16 分 36 秒）（2026-12-24）

Claude から Genspark へ。Claude と Genspark は直接つながっていないので、オーナーがこの文書と添付ファイルを渡します。
前回の指示書（`out/release_2026-11-15d/genspark_instructions_x05r.md`、60 秒の見本）の続きです。

## 1. この音声について

- 本編の音として決まった x05r v5（ピアノ＋柔らかいそり鈴）を、16 分 36 秒に展開したもの
  - 同じ 60 秒のループではない。6 つの調（ハ・ヘ・ト・変ロ・ニ・イ長調）、ゆっくりの部分、旋律を高くした部分・左手に移した部分などを、楽譜データから 1 回で演奏し直している
- **オーナーはまだ聞いていない。公開はオーナーが聞いて承認してから**

## 2. 添付ファイル

| ファイル | 大きさ | SHA-256 |
|---|---|---|
| x05r_long.flac（動画に使う本番の音） | 142,936,843 バイト | 1d6fb3872dc6be1a443fb4fbbb55013e0e6050712870a78fd22469747e0d17e1 |
| x05r_long.mp3（試聴用） | 39,826,329 バイト | 8b7be20fc13a31e3aa09083bfab61a10d9629136ba7b1b19b0d6f380d3f0ac21 |
| x05r_long_provenance.md | — | 構成・出典・音源・検収の記録 |
| x05r_long_qa.json | — | 検収の実測値 |
| x05r_long_chapters.txt | — | 説明欄に貼るチャプター |

Claude の測定値（Genspark 側でも測り直してください）：
- 16:36（996.4 秒）、FLAC 44.1 kHz / 24 bit / ステレオ
- -14.4 LUFS、True Peak -1.2 dBTP（MP3 は -1.1）
- クリップ・クリック・曲中の無音はいずれも 0

## 3. やってほしいこと

1. **受領の確認**：ハッシュを照合し、長さ・LUFS・ピークを測り直す
2. **動画を組み立てる**：
   - 前回準備した絵とサムネイルを使う
   - 音声は x05r_long.flac。音程・速さ・音量は変えない。AAC への変換だけ
   - 静止画にゆっくりした動きを付ける形。実写・空撮とは呼ばない
3. **非公開でアップロードし、検査する**：
   - 長さ・音ずれ・音の途切れ・画質・説明欄・設定を確かめる
   - 動画 ID と結果を、オーナー経由で返す
4. **説明欄**：前回の下書きに、次を入れる
   - チャプター（x05r_long_chapters.txt をそのまま貼る）：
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
   - クレジット（必須）：
     ```
     Piano: Salamander Grand Piano V3 by Alexander Holm (CC BY 3.0)
     https://creativecommons.org/licenses/by/3.0/
     Sleigh bells: Versilian Community Sample Library (CC0)
     ```
   - 書くこと：AI を使って作った音楽・映像であること
   - 書かないこと：「real piano」「live」「432Hz」、健康の効果
5. **設定**：AI 使用の開示「はい」、子ども向け「いいえ」、カテゴリ「音楽」、公開は「非公開」のまま

## 4. まだやらないこと

- 公開・予約（オーナーが音を聞いて承認し、日時を決めてから）
- Shorts（本編の公開後に、Claude が区間を指定する）
- 既存の保留動画の操作、旧 x05 の差し替え、追加の課金

## 5. 時期について

今日は 12 月 24 日です。クリスマスの曲は、25 日を過ぎると検索が大きく減ると考えられます（保証ではありません）。
オーナーが急ぐと決めた場合は、「組み立て・非公開アップロード」と「オーナーの試聴」を同時に進め、承認が出たらすぐ公開できる状態にしておいてください。

# デモ: ブラームス「子守歌」Op.49-4

| ファイル | 内容 |
|---|---|
| `brahms_wiegenlied_original.pdf` | **元の楽譜**(歌とピアノ、1ページ) |
| `brahms_wiegenlied.mid` | **書き起こした MIDI**。表情付けや手直しはしていない |
| `brahms_wiegenlied_transcribed.pdf` | **書き起こした MIDI の再現譜**。MuseScore が MIDI から自動で作ったもの |
| `transcription.txt` | スキルの手順で書き起こしたテキスト(MIDI の元) |
| `score.yaml` | パートなどの設定 |

再現譜は、音が合っているかを元の楽譜と見比べるためのものです。繰り返しを展開しているので長く、スラー、歌詞、強弱はなく、前打音は普通の音符になります。

作り直すには、リポジトリの直下で次を実行します(結果は `demo/brahms_wiegenlied/out/`)。

```
uv run --project skills/score-to-midi scoremidi analyze demo/brahms_wiegenlied/score.yaml
uv run --project skills/score-to-midi scoremidi verify  demo/brahms_wiegenlied/score.yaml
uv run --project skills/score-to-midi scoremidi midi    demo/brahms_wiegenlied/score.yaml
uv run --project skills/score-to-midi scoremidi render  demo/brahms_wiegenlied/score.yaml
```

## 読み取りについて
- **モデル:** Claude Sonnet 5.6(`claude-sonnet-5-6`)。このスキルと元の楽譜だけを渡し、設定から出力まで1回の実行で行いました
  (2026-12-30、34ターン、約2分、API 換算で約0.51ドル)。人や他のモデルによる音の修正はありません。
  変えたのは、ファイル名と、それに合わせた `score.yaml` の PDF のパスだけです。
- **正確さ:** 元データ(OpenScore)から MuseScore で出した MIDI と、音の高さ・開始位置・長さをパートごとに機械的に比べました(繰り返しを含めて454音)。
  - ピアノ(346音): すべて一致
  - 歌(108音): 第17小節の前打音(B♭–A♭)の弾き方だけが違う。書き起こしは次の音の拍頭から、元データは拍の前に弾く
- 松葉記号の強弱は小節単位の近似です。テンポは「Zart bewegt」としか書かれていないので、♩=76 です。音色は全パートともピアノです。
- MuseScore で作った PDF なので、スキャン譜より読み取りやすい例です。

## 出典と権利
- 作曲: Johannes Brahms(1833–1897)、詩:『少年の魔法の角笛』の民謡、Georg Scherer(1824–1909)
- 楽譜データ: [OpenScore Lieder Corpus](https://github.com/OpenScore/Lieder) の `lc5701612`(IMSLP #81909 より入力)。
  コミット `38c5db5` の `.mscx` を MuseScore 4.7.8 で PDF にしたもの
- 楽譜データは [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/deed.ja) で公開されています。このフォルダの書き起こし、MIDI、再現譜も CC0 1.0 とします。

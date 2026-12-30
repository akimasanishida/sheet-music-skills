# デモ: シューベルト「さすらい人の夜の歌」D.768

| ファイル | 内容 |
|---|---|
| `score.pdf` | 元の楽譜(歌とピアノ、14小節、1ページ) |
| `score.yaml` | パートと音部記号の設定 |
| `transcription.txt` | スキルの手順で書き起こしたテキスト |
| `wandrers_nachtlied.mid` | そこから出力した MIDI。表情付けや手直しはしていない |

作り直すには、リポジトリの直下で次を実行します。

```
uv run --project skills/score-to-midi scoremidi analyze demo/wandrers_nachtlied/score.yaml
uv run --project skills/score-to-midi scoremidi verify  demo/wandrers_nachtlied/score.yaml
uv run --project skills/score-to-midi scoremidi midi    demo/wandrers_nachtlied/score.yaml
```

## 読み取りについて
- **モデル:** Claude Sonnet 5.6(`claude-sonnet-5-6`)。このスキルと `score.pdf` だけを渡し、設定から MIDI の出力まで1回の実行で行いました
  (2026-12-30、41ターン、約3分、API 換算で約0.67ドル)。人や他のモデルによる音の修正はありません。
  変えたのは、フォルダ構成に合わせた `score.yaml` の PDF のパスだけです。
- **正確さ:** 元データ(OpenScore)から MuseScore で出した MIDI と、音の高さ・開始位置・長さを機械的に比べました。326音のうち、違うのは次の2点だけです。
  - 第10・12小節の回音(ターン)の弾き方
  - 第7小節から第8小節への F4。楽譜の弧をタイと読んだが、元データではスラーとして入力されている
- フェルマータと松葉記号は音に反映していません。テンポは「Langsam」としか書かれていないので、♩=50 です。
- 音色は全パートともピアノです。
- MuseScore で作った PDF なので、スキャン譜より読み取りやすい例です。

## 出典と権利
- 作曲: Franz Schubert(1797–1828)、詩: Johann Wolfgang von Goethe(1749–1832)
- 楽譜データ: [OpenScore Lieder Corpus](https://github.com/OpenScore/Lieder)、
  [lc6486443](https://musescore.com/user/27638568/scores/6486443)(入力: pental、IMSLP #16364 より)。コミット `38c5db5` の `.mscx` を MuseScore 4.7.8 で PDF にしたもの
- 楽譜データは [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/deed.ja) で公開されています。このフォルダの書き起こしと MIDI も CC0 1.0 とします。

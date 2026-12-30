# sheet-music-skills

楽譜を扱う [Claude Code](https://claude.com/claude-code) 用スキル集です。

| スキル | 内容 |
|---|---|
| [`score-to-midi`](skills/score-to-midi/) | 楽譜の PDF(浄書データ・スキャンのどちらも)を MIDI に書き起こす |

## インストール
[uv](https://docs.astral.sh/uv/) が必要です。再現譜の出力には MuseScore 4 の `mscore` も使います。

Claude Code で次を実行します。

```
/plugin install score-to-midi --marketplace akimasanishida/sheet-music-skills
```

プラグインを使わない場合は、スキルのフォルダを `~/.claude/skills/`(全プロジェクト共通)か、プロジェクトの `.claude/skills/` に置きます。

```
git clone https://github.com/akimasanishida/sheet-music-skills
ln -s "$PWD/sheet-music-skills/skills/score-to-midi" ~/.claude/skills/score-to-midi
```

## 使い方
Claude Code で「`<PDF のパス>` を MIDI にして」と頼みます。

## score-to-midi の仕組み
- **音の高さ**は画像解析(五線、小節線、符頭の検出)で決めます。
- **リズム、タイ、臨時記号、強弱**などは、Claude が拡大画像を読んでテキストに書き起こします。
- `verify` が両者を突き合わせ、食い違いが0件になるまで直します。

楽譜認識ソフト(OMR)は使いません。`verify` が0件でも誤りが残ることはあります。臨時記号はどの楽譜でも、
2分音符・全音符の高さはスキャンの場合に照合の対象外なので、耳でも確認してください。

## デモ
[`demo/brahms_wiegenlied/`](demo/brahms_wiegenlied/) に、ブラームスの「子守歌」(CC0 の楽譜)と、このスキルで作った MIDI・再現譜があります。

## 開発
```
cd skills/score-to-midi
uv run pytest
```
楽譜の PDF、書き起こし、MIDI は、デモ以外はコミットしません(`.gitignore` 済み)。

## ライセンス
[MIT License](LICENSE) です。ただし `demo/` の中身(楽譜、書き起こし、MIDI、再現譜)は
[CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/deed.ja) です。出典は[デモの README](demo/brahms_wiegenlied/README.md) にあります。

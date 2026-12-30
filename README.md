# score-to-midi

楽譜の PDF(浄書データ・スキャンのどちらも)を MIDI に書き起こす、Claude Code 用のスキルと Python ツールです。

- **音の高さ**は画像解析(五線、小節線、符頭の検出)で決めます。
- **リズム、タイ、臨時記号、強弱**などは、Claude が拡大画像を読んでテキストに書き起こします。
- `verify` が両者を突き合わせ、食い違いが0件になるまで直します。

楽譜認識ソフト(OMR)は使いません。`verify` が0件でも、誤りが残ることはあります。スキャンでは2分音符・全音符の高さ、
どの楽譜でも臨時記号が照合の対象外なので、`scripts/recheck_*.py` と耳での確認を併用してください。

## 準備
必要なもの: [uv](https://docs.astral.sh/uv/)、Claude Code。再現譜の出力(`render`)には MuseScore 4 の `mscore` も必要です。

```
uv sync
uv run pytest
```

## 使い方
このフォルダで Claude Code を起動し、「`<PDF のパス>` を MIDI にして」と頼みます。

別のプロジェクトから使うときは、スキルのフォルダにリンクを張ります。

```
ln -s <このリポジトリ>/.claude/skills/score-to-midi <プロジェクト>/.claude/skills/score-to-midi
```

## 構成
| 場所 | 内容 |
|---|---|
| `.claude/skills/score-to-midi/` | 手順書(`SKILL.md`)、書き起こしの書式、過去の失敗例、ページ担当 AI への指示文、補助スクリプト |
| `scoremidi/` | 画像解析、照合、MIDI 出力。PDF の処理は `pdf.py` にまとめてある |
| `tests/` | テスト。楽譜の画像はテスト自身が描く |

楽譜の PDF、書き起こし、MIDI はこのリポジトリに含めません(`scores/` などは `.gitignore` 済み)。

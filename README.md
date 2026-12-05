# donebell / pc

[sense](https://github.com/donebell/sense)を使うPC解析CLIと録音回帰テスト。
標準入力の8 kHz・モノラル・PCM16 little-endianを10-bit相当へ量子化し、CSVを標準出力へ書く。

## テスト・解析

Rust/Cargoが必要。テスト用WAVは`tests/fixtures/`に同梱しているので、
テストだけならFFmpeg・Pythonは不要。

```sh
cargo test --locked
```

元録音`recordings/beep0.m4a`（調理完了）・`beep1.m4a`（忘れ防止）から再解析するには、
FFmpegとPython 3（追加パッケージ不要）も必要。

```sh
bash scripts/analyze.sh
```

`analysis/`のWAV・CSV・SVGを上書きする。元録音と回帰テスト用WAVは変更しない。
回帰テストはイベント数・種類・時刻を固定WAVで検証する。
FFmpegの版などで再変換結果が変わる場合があるため、fixtureの更新は明示的に行う。

CLI単体の例：

```sh
cargo build --release --locked
ffmpeg -v error -i recordings/beep0.m4a -ac 1 -ar 8000 -f s16le - | target/release/analyze > result.csv
```

CSVの`zero`列は、背景パワーと同時に校正・追従した入力0点（10-bit相当の単位）。

`scripts/compare_windows.py`は検出方式を比較したオフライン実験用で、実運用の検出器ではない。

```sh
python3 -m unittest discover -s scripts -p 'test_*.py'
python3 scripts/compare_windows.py
```

比較実験の実行前には`bash scripts/analyze.sh`でWAVを生成しておく。
各1件の録音での検証であり、生活音に対する誤検出率は未検証。

## 関連リポジトリ

- [sense](https://github.com/donebell/sense): 共通の検出ライブラリ
- [firmware](https://github.com/donebell/firmware): CH32V003実機検証用

現在は0点校正の同時開発のため、`sense`を隣接する`../sense`から参照する。
公開時は変更を含むGitコミットへ再固定する。Git固定へ戻した後も、
共通ライブラリを同時に開発するときは、コミットしないローカル設定で差し替えられる。

```sh
cargo --config 'patch."https://github.com/donebell/sense".sense.path="../sense"' test
```

ライセンスは未設定（録音を含む再利用条件は別途確認）。

# E9　可視経路の探索予算を含めたOSS比較

[設計上の判断](design.md#単体検証と配布) · [次の判定](roadmap.md#単体の受入と競合比較) · [対照実験](../research/two-times/compare_oss.py) · [有限反例](causality-study.md)

2026-12-31、日本時間。**NetworkX は全経路の照合に、SQLite は訪問順を含む比較に使う。Swift の置換は見送る。** 同じ入力の全回答を比較できた一方、両OSSを呼ぶ研究用コードには v1 の通信検査が揃っていない。全経路列挙後の件数制限では打切り時の根拠が変わった。

## どこまで実物を使ったか

- **NetworkX 3.7**　[リリース](https://networkx.org/documentation/stable/release/release_3.7.html) と [MultiDiGraph.add_edge](https://github.com/networkx/networkx/blob/networkx-3.7/networkx/classes/multidigraph.py#L427-L531) を確認。並行辺を別のキーで登録した。時間計測には実際の `MultiDiGraph.out_edges(keys=True)` を使い、隣接先ごとのグループを辺ID順に並べ直して訪問する。別に[公開の all_simple_edge_paths と内部のスタック探索](https://github.com/networkx/networkx/blob/networkx-3.7/networkx/algorithms/simple_paths.py#L262-L428)も実行した。こちらは深さを制約できる。型・二期間・可視性の照合、v1 順への整列、件数の制限は検証側の処理で、訪問予算はない。後者の実行時間は表に含めない。
- **SQLite 3.50.4**　[実行版](https://www.sqlite.org/releaselog/3_50_4.html) の [select.c の multiSelect](https://github.com/sqlite/sqlite/blob/version-3.50.4/src/select.c#L2796-L2898) は複合 SELECT の順序指定や `UNION ALL` を処理する。[ORDER BY の仕様](https://www.sqlite.org/lang_select.html#orderby)に従い、物理的な読取順に依存しない。[既存SQL](../research/two-times/visits.py) で可視辺を毎回メモリ内の表に入れ、索引を作り、根の辺と自己結合で得た子の訪問列を合わせる。照合失敗の行も残す。訪問順を明示し、上限の次の1行まで取得して終了と打切りを区別する。この論理上限からDB内部で読む行数やメモリの上限は導けない。
- **Graphiti**　[公開仕様](https://github.com/getzep/graphiti#readme) と [edge_search](https://github.com/getzep/graphiti/blob/main/graphiti_core/search/search.py#L270-L476) で、検索方法の組合せ、再順位付け、上位件数での制限を確認した。今回は変動する main の読解で、[以前の固定版調査](references.md#r03-graphiti)とは別。候補生成には有用だが、許可済みの辺での訪問数と全経路の網羅性をこの順位から導けない。データベース・検索モデルを含む取込や検索は実行せず、性能比較から除いた。

## 同じ要求での照合

[合成入力](../research/two-times/fixtures.py) と適合例を同じ UTF-8 JSON Lines にし、release 版 `tokigraph` と、実際の NetworkX と SQLite を使う2つの Python プロセスへ順番に渡した。両比較用実装は辺の並べ替え、重複・区間・辺数の検査、可視化、訪問列からの打切りと応答の組み立てを共用する。入力を正規化する処理が共通なので完全に独立した正解表ではない。別系統の対照として、通常の入力から直接グラフを作る全経路列挙と [E8 の手書き期待値](causality-study.md#可視性と探索予算) を使った。

| 検査 | 実測 |
| --- | --- |
| 適合例10、1,025辺の超過1、上限・可視性など216設定×2時点、6負荷×2時点 | 合計455要求。両比較用実装ともSwiftと455件一致。識別子、版、順序付き出典、網羅性、理由、エラーを含む復号済み応答全体を比較 |
| 内訳 | complete 20、partial 286、unknown 145、invalid 3、limit 1。正常応答は451件、経路は延べ430件 |
| NetworkX で訪問数を制限せず列挙 | 451件すべてでSwiftの経路が整列後の先頭部分と一致。complete 20件では全経路一致。先頭 `limit` 件をそのまま回答とする対照では **145/451件で経路差** |
| 従来のSQLite二時点検査も再実行 | 216組で両側の出力一致。E9と入力が重なるため合算しない |

例えば `matrix()` の深さ2、訪問上限1、件数上限1、complete の入力では、根から1辺を調べた段階で予算を使い切る。次の辺があるので回答は空の `partial/edge_limit`。同じ有効時と観測時で訪問予算を無視すれば、経路が見つかる。打切りは資料が消えた証拠にならない。

## 往復時間

macOS arm64、Apple Swift 6.4.4、CPython 3.12.13。プロセスは常駐、照会は直列。各方式が同じ2要求を受け、毎回索引やグラフを作り、JSONの回答を読み戻すまでを計測した。1組は有効時を固定して観測時を15:00、15:05とした **公開CLI相当の2往復**。共有前処理を使う内部関数 `evaluatePair` の費用は [E7](apply-study.md) を参照。入力バイト列の生成、起動と正解比較は時間外。各負荷で方式の実行順を3回入れ替え、各回2組の予熱と7組の本計測を実施。21組を昇順に並べ、11番目と20番目を記載した。単位は ms/組、中央値 / p95。

| 入力名 | 辺数・スレッド数 | 返却数（先 / 後） | Swift CLI | NetworkX 利用 | SQLite 利用 |
| --- | --- | --- | ---: | ---: | ---: |
| tiny | 8・1 | 1 / 2 | 0.440 / 0.786 | 0.129 / 0.677 | 0.224 / 1.440 |
| sparse | 256・1 | 1 / 2 | 9.022 / 11.339 | 2.330 / 3.387 | 2.432 / 3.248 |
| hub | 256・1 | 1 / 2 | 10.601 / 12.638 | 1.185 / 2.376 | 2.230 / 3.071 |
| wide | 256・32 | 32 / 64 | 10.679 / 11.768 | 2.013 / 3.566 | 2.338 / 3.338 |
| sparse-max | 1,024・1 | 1 / 2 | 34.373 / 38.201 | 5.888 / 11.958 | 5.829 / 7.518 |
| wide-max | 1,024・64 | 64 / 64 | 40.974 / 46.154 | 6.163 / 7.326 | 7.627 / 9.491 |

wide-max の後半だけが件数上限で partial。sparse は起点から到達しない辺が多く、hub は同じスレッドに資料辺が集中する。比較用コードは生成済みの型・UTC形式を信頼し、重複JSONキーや不正UTF-8、型・サイズ・出力上限等を網羅する [ProductWire](../Sources/TokiGraph/ProductWire.swift) を実装していない。速度差を入力検査だけに帰因することもできない。共用Macの並行負荷を統制しておらず、永続化、認可、最低OS、最大RSS、実利用や統合性能は未測定。切替の前に、同等の防御と交換応答の検査を加え、別時間帯で再測定する。

## 再現手順

単体ルートから実行。開発用Pythonに加え、比較時だけ Python 3.12 と `networkx==3.7` を用意し、`sqlite3.sqlite_version` を記録する。今回の実測では既存のローカルキャッシュを使用した。両OSSは本体と通常CIの依存に加えていない。

```sh
make release
python3 -B research/two-times/compare_oss.py .build/release/tokigraph e9.json
```

このMacでは上の直接実行に代えて次の手順を使う。対象の Python を PATH で選択しておく。

```zsh
V=$(~/.local/bin/verify-tmp new) || exit 1
~/.local/bin/verify-tmp run "$V" /bin/zsh -eu <<'ZSH'
set -o pipefail
J="$VERIFY_TMP/target"
R="/Volumes/Satechi/Codex/Research/tokigraph-oss-${VERIFY_TMP:t}/results"
export HOME="$VERIFY_TMP/home" XDG_CACHE_HOME="$VERIFY_TMP/cache"
export DEVELOPER_DIR=/Applications/Xcode.app/Contents/Developer
export SDKROOT="$DEVELOPER_DIR/Platforms/MacOSX.platform/Developer/SDKs/MacOSX.sdk"
export CLANG_MODULE_CACHE_PATH="$J/clang" SWIFT_MODULECACHE_PATH="$J/swift" SWIFTPM_MODULECACHE_OVERRIDE="$J/swift"
mkdir -p "$HOME" "$XDG_CACHE_HOME" "$R"
make release 2>&1 | tee "$VERIFY_LOGS/build.log"
python3 -B research/two-times/compare_oss.py "$J/spm/release/tokigraph" "$R/e9.json" 2>&1 | tee "$VERIFY_LOGS/e9.log"
python3 -B research/two-times/visits.py "$J/spm/release" "$R" 2>&1 | tee "$VERIFY_LOGS/visits.log"
ZSH
```

run-id は `tokigraph-oss-20261231-ed1c4a4f`、検証領域は `v-130afe4bed1c4a4f`。`/Volumes/Satechi/Codex/Research/tokigraph-oss-20261231-ed1c4a4f/results/` の `e9.json` に各組のナノ秒、判定数、版、ハッシュを、`visits.json` に二時点検査の計測列を記録した。再実行では新規のファイルを使う。 同じ領域の `e8.json` は検証用CLIの期限・重複キー対策後に再確認した E8 の集計。E9 は専用の合成データ用ドライバで測定した。

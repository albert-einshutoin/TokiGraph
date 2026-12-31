# E10　公開BGPグラフと共通の交換検査

[設計判断](design.md#公開グラフでの検証と索引の改善) · [次の判定](roadmap.md#e10公開データで確認した不足と採否) · [前回の合成比較](oss-study.md) · [再現手順](#再現手順)

2026-12-31、日本時間。**Swift の索引を始点ごとの整列に変更した。** 変更前後・NetworkX・SQLite の4方式で48条件の出力と訪問数が一致した。入力検査後の処理は条件別の時間比の中央値で18.6%短縮した。交換全体の時間比は1.007倍で、利用者が待つ時間の短縮は確認できない。比較用OSSの本体採用は見送る。

## 公表値と適用範囲

以下は公表側の測定。今回の実測や同じタスクの順位には含めない。

| 対象と一次資料 | 公開された条件と数値 | TokiGraph との違い |
| --- | --- | --- |
| [NVIDIA の NetworkX 比較](https://docs.nvidia.com/cugraph/26.10/nx_cugraph/benchmarks/) | NetworkX 3.4.2 と nx-cugraph 25.02.00a36、Xeon w9-3495X と RTX 3090、CUDA 12.8。表の `bfs_edges` は netscience（1,461頂点・5,484辺）で CPU 295.556 µs、GPU 8.488 ms。LiveJournal（4,847,571頂点・68,993,773辺）で CPU 75.646秒、GPU 35.329秒 | ベンダー比較。探索木の列挙で二時点、複数の根拠、権限、交換再検査を測っていない。GPU導入の根拠にはしない |
| [SQLite の公式実験](https://www.sqlite.org/fasterthanfs.html) と [利用者の階層照会実験](https://sqlite.org/forum/info/016a25083a9f8eb5c6532ed5a961eb7c2362f667cbca305f65dccb2e82170df7) | 公式記事は8,000〜12,000バイトのランダムなBLOB 10万個で個別ファイルとの比較を行い、約35%の改善と環境依存性を報告。別のフォーラム投稿では高さ6の10分木1,000,001頂点の子孫ID集計が再帰CTE 0.63秒、手動結合0.36秒、NOT MATERIALIZED 指定0.24秒 | 前者はストレージの比較、後者は機種・版の特定できない投稿者の実測。今回は固定2段のメモリ内自己結合を使い、索引構築も含めた |
| [Zep 論文 Table 2](https://arxiv.org/pdf/2501.13956#page=7) と [Graphiti の edge_search](https://github.com/getzep/graphiti/blob/main/graphiti_core/search/search.py#L270-L476) | LongMemEval S と GPT-4o で全履歴の60.2%・28.9秒に対し、Zep は71.2%・2.58秒。平均文脈量は115k対1.6kトークン | Zep の回答評価。Graphiti の main では候補を再順位付けして件数で制限する。上位にない資料の不存在は示せない。モデルを実行せず、論文値をOSS単体の性能に転用しない |

NetworkX 3.7 は [out_edges のキー](https://networkx.org/documentation/stable/reference/classes/generated/networkx.MultiDiGraph.out_edges.html) と [実装の列挙順](https://github.com/networkx/networkx/blob/networkx-3.7/networkx/classes/reportviews.py#L1141-L1147) を確認した。隣接先ごとに列挙されるので、[前回と同じ比較用処理](../research/two-times/compare_oss.py)で多重辺を区別し、各始点の辺ID順に戻した。全経路の照合には別途 [all_simple_edge_paths](https://github.com/networkx/networkx/blob/networkx-3.7/networkx/algorithms/simple_paths.py#L262-L421) を使った。SQLite 3.50.4 は [複合 SELECT の処理](https://github.com/sqlite/sqlite/blob/version-3.50.4/src/select.c#L2844-L2885) と [索引と整列の説明](https://www.sqlite.org/queryplanner.html) を確認した。[既存のSQL](../research/two-times/visits.py)は起点の行と子の自己結合を合わせ、不一致の可視辺を訪問列に残し、順序と予算の次の1行を明示する。SQL内部の走査行数を論理訪問数と混同しない。

## 公開データと付与した条件

- [Stanford SNAP AS-733](https://snap.stanford.edu/data/as-733.html) は Oregon Route Views のBGPログを基にした733時点のAS接続網。J. Leskovec、J. Kleinberg、C. Faloutsos（KDD 2005）。[2000-01-02 の単一スナップショット](https://snap.stanford.edu/data/as20000102.txt.gz)だけを使った。ページでは6,474頂点・13,895辺、ファイルのヘッダーは13,233辺。実際のデータ行を無向辺として重複検査し、13,895辺、自己ループ1,323本を確認した。差の原因は未確認。自己ループも1本として保持した。圧縮ファイルの SHA-256 は `b5bbd9318d2e3d7fa64be29068f53d5553f0af4729cda4e53203a125f1e414f0`。
- [入力生成](../research/two-times/as_graph.py)では、各起点から隣接先への辺と、起点自身を除く各隣接先から出る辺の数を合計。全6,474起点中1,704起点で1,024辺を超えた。合計、起点の次数、頂点IDの順に並べ、1・10・20・30・40・50・60・65・70・80・95・100百分位の12起点を選んだ。起点の辺を優先してID順に採り、残枠に子の辺を固定シードで抽出。大きすぎる3起点は必ず入力を partial とした。最大の起点では1,459本のうち根の1,024本だけが入り、子がない。これを完全な不在とは扱わない。
- **実データは接続関係だけ**。起点→隣接先を thread、次を document とし、辺ID、出典、可視性、時刻は検証用に生成した。辺番号の19での剰余が7なら不可視。子の番号が11・13・17の倍数なら順に遅着・観測終了・有効終了を付け、先に該当する条件を使った。日本時間で有効時15:00、観測時15:00と15:05、訪問予算8と1,024、深さ2、件数64。計48要求。ユーザーの業務データや実際の権限・訂正履歴は使っていない。AS経路の因果や通信の到達を判断する実験でもない。

## 同じ交換境界での実測

[Swift 検査側](../research/two-times/Boundary.swift)で `ProductWire.decode` と `ProductPort<EvidenceQuery>.call` を実行。要求の型、日時、文脈、再符号化サイズを検査してから、[比較ドライバ](../research/two-times/as_compare.py)が同じ元のJSONバイト列を各プロセスへ渡す。交換応答は同じ変更後カーネルで型・識別子・原本版・上限・全回答の再評価を通す。計測値は応答外で分離する。各方式が同一の検査を受ける。実際のホストの認可やDBの読出しは含まず、検証用の不可視辺はローカルの比較用プロセスだけに渡した。

毎回の処理に可視化と索引・グラフ構築を含め、永続キャッシュは使わない。Swift は辺の重複と期間を検査し、NetworkX と SQLite は共通の正規化と打切り処理を使う。両OSSはライブラリ実物と比較用Pythonコードを合わせた測定。Swift の再評価が全方式に含まれるため、独立した製品間の優劣は分からない。

| 照合対象 | 実測 |
| --- | --- |
| 4方式の各48要求 | いずれも論理訪問3,539回、1,136経路返却。訪問数・順序・根拠・網羅性・理由の差0件。complete 10、edge_limit 16、result_limit 10、source_incomplete 12 |
| [実際のrelease CLIの独立検査](../research/two-times/as_audit.py) | NetworkX で全列挙した入力内の延べ13,240経路に対し、可視辺の訪問位置から打切りを算出。34要求で返らなかった12,104経路は訪問上限6,520・件数上限5,584。期待した予算内の欠落・余分な経路・誤った完全判定は各0件 |
| 失敗と境界 | 交換試験で応答不一致・異常終了・タイムアウトは0件。入力を切り出したときの原グラフ側の未収載経路は上の分母に含まない。入力が partial なら表の内訳には source_incomplete が優先される |

macOS arm64、Apple Swift 6.4.4、CPython 3.12.13。起動済みプロセスを直列に使い、各条件で計数を兼ねた予熱1回、順を巡回した計測5回。表は各方式240点をまとめた中央値 / p95（ms、昇順120番目 / 228番目）。最大RSSは macOS の `/usr/bin/time -l` によるプロセス単位のピーク。共通の検査プロセス11.94 MiBと運転側は別。Python起動とライブラリの常駐分を含み、1件当たりの増分ではない。

| 実装 | 型検査後の準備・探索・出力構築 | 検査・通信・再評価を含む交換全体 | 処理プロセスの最大RSS |
| --- | ---: | ---: | ---: |
| Swift 変更前 | 0.119 / 0.610 | 10.977 / 63.449 | 10.17 MiB |
| Swift 変更後 | 0.060 / 0.542 | 11.158 / 60.670 | 9.67 MiB |
| NetworkX 3.7 | 0.874 / 6.537 | 10.544 / 62.047 | 44.00 MiB |
| SQLite 3.50.4 | 1.256 / 5.696 | 9.632 / 68.551 | 25.03 MiB |

**同じ条件同士の比較**　各要求の5回の中央値で変更後を変更前で割り、その48比の中央値を取ると、準備・探索は0.814倍（39件短縮）、交換全体は1.007倍（23件短縮）。別に直接 `Product.respond` を呼んだ計測用プロセスは0.964倍（28件短縮）、全240点の p95 は25.992→26.603 ms。これは入力を行単位で読む試作で、製品CLIの速度ではない。表の集計値同士の比とは区別する。

初案では根の辺しかない最大起点にも子の空リストを作成した。観測時15:00、予算1,024の処理中央値が同じ試行内で355→587 µs だったため、他の始点の可視辺がない場合は子の索引を作らないよう変更した。再試行の同条件は769→207 µs。15:05 は350→389 µs で、一律の改善は観測していない。共用Macで並行負荷が変動し、変更前の交換 p95 も初回18.843 ms、再試行63.449 ms と開いた。**交換全体の改善、OSSに対する速度優位、実業務での回収率は未確認**。次は入力検査・再符号化・通信・再照合を分け、検査をすべて残して低負荷時にも測る。

## 再現手順

単体ルートから実行。Swift 6 と Xcode、開発依存と NetworkX 3.7 を読み込める Python 3.12 を用意する。 `BASELINE` は変更前のソースを保持する既存の単体ルート。変更前の `EvidenceQuery.swift` は SHA-256 `fa3e90ddc34db48d15f7ba026f9de8c67476e597496434f1bd207c75bf2cf086`、最終版は `9b401c6e02c14e58ee0882a16b039204057cbaa517d37cf8446f5bd6d9c3b209`。今回は編集前に旧版をビルドした。[計数用コンパイル](../research/two-times/build_probe.py)はメモリ上で訪問数の記録だけを加え、Swift ソースを標準入力からコンパイルする。旧版がなければ前後比は再測定できない。保存した `final.json` があれば現行のCLI照合部分だけを再実行できる。

```zsh
V=$(~/.local/bin/verify-tmp new) || exit 1
~/.local/bin/verify-tmp run "$V" /bin/zsh -eu <<'ZSH'
set -o pipefail
J="$VERIFY_TMP/target"
R="/Volumes/Satechi/Codex/Research/tokigraph-as-${VERIFY_TMP:t}/results"
export HOME="$VERIFY_TMP/home" XDG_CACHE_HOME="$VERIFY_TMP/cache"
export DEVELOPER_DIR=/Applications/Xcode.app/Contents/Developer
export SDKROOT="$DEVELOPER_DIR/Platforms/MacOSX.platform/Developer/SDKs/MacOSX.sdk"
export CLANG_MODULE_CACHE_PATH="$J/clang" SWIFT_MODULECACHE_PATH="$J/swift" SWIFTPM_MODULECACHE_OVERRIDE="$J/swift"
mkdir -p "$HOME" "$XDG_CACHE_HOME" "$R"
curl --fail --silent --show-error --max-time 25 --max-filesize 262144 --proto '=https' \
  https://snap.stanford.edu/data/as20000102.txt.gz -o "$J/as.txt.gz"
P="$PWD/research/two-times"
(cd "$BASELINE" && python3 -B "$P/build_probe.py" "$J/before")
python3 -B "$P/build_probe.py" "$J/after"
python3 -B "$P/as_compare.py" "$J" "$R/final.json"
make contract test verify evidence
python3 -B "$P/as_audit.py" "$J/spm/release/tokigraph" "$J/as.txt.gz" "$R/final.json" "$R/audit.json"
python3 -B "$P/compare_oss.py" "$J/spm/release/tokigraph" "$R/legacy-oss.json"
python3 -B research/shared/check_rules.py
ZSH
```

`BASELINE` はシェルで事前に export する。最後の行は Lean 4.37.1 を PATH に置いた規則検査。今回の検証領域は `v-532fdcf5a9f54af1`。集計先は `/Volumes/Satechi/Codex/Research/tokigraph-as-20261231-a9f54af1/results/`。初案は `as.json`、再試行は `final.json`、独立検査は `audit.json`、E9 の回帰は `legacy-oss.json` に保存。後者は旧条件の455要求で再度一致し、通信検査が異なるので時間を上表に含めない。

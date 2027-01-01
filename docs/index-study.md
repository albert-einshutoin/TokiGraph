# E15　100万辺の履歴、逆引きと再構築

2027-01-01（日本時間）。[設計](design.md#履歴の復元と経路の影響) · [ロードマップ](roadmap.md#e15過去の復元経路と索引) · [実装](../Sources/TokiGraph/EvidenceQuery.swift) · [回帰試験](../Tests/TokiGraphTests/TemporalIndexTests.swift)

## 選んだ範囲

- 公開 `graph/query/v1` は従来の2段。複数の根拠を落とさず、網羅性と打切り理由を返す。探索規則、公開型、通信、CLI、適合例を維持した。
- 組込用 `changes` は同じ許可範囲・原本版で過去を再構成する。旧結果の再利用では再付与された辺を回収できず、IDだけの差では同じ資料の訂正を検出できない。[これまでの反例](references.md#e2-再照会と差分)に加え、同じ見積もりへの旧経路を観測時刻の境界で閉じて別の根拠に差し替え、別の有効時で新版も期間外になる事例を試験した。影響候補は差のある資料ID。中間の全イベント、消滅の理由、業務の再実行を推定しない。
- 組込用 `PathIndex` は再照会で構築費を分担できる場合に使う。隣接先の並びを辺IDで固定し、可視辺のみにする。全件が可視なら配列を共有し、一部だけなら可視辺を抽出した配列を保持する。原本を変更しても作成済みの索引は書き換わらない。結果キャッシュ、永続ファイル、モデル、ネットワーク処理は持たない。
- [NetworkX の最短路](https://networkx.org/documentation/stable/reference/algorithms/generated/networkx.algorithms.shortest_paths.unweighted.single_source_shortest_path.html)と[方向・深さ・隣接順の指定](https://networkx.org/documentation/stable/reference/algorithms/generated/networkx.algorithms.traversal.breadth_first_search.bfs_edges.html)を参考に、単位コストの有向グラフに幅優先探索を採用。最初の到達で決められる1経路を返す。循環と並行辺の全経路列挙は対象外。複数の根拠を要求する依頼→スレッド→資料には引き続き `documents` または v1 を使う。
- [SQLite の複合索引](https://www.sqlite.org/queryplanner.html)を順逆に使い分け、[トランザクション](https://www.sqlite.org/lang_transaction.html)と[読取分離](https://www.sqlite.org/isolation.html)を確認した。増分と再構築の比較に採用。製品がホストの保存・消去を引き取る需要は確認できず、製品依存に加えなかった。

## ホストからの使い方

公開クライアントは従来どおり2回照会できる。以下は同一モジュールに組み込むときの例。`snapshot` はホストが許可した E12 の6項目、`readCurrent` は古い読取処理の外から現在値を取得する処理。各呼出しの前後で確認し、変更・取得失敗時は結果を返さない。

```swift
let delta = try EvidenceQuery.changes(
    input, validAt: input.validAt, knownAt: later,
    snapshot: snapshot, currentSnapshot: readCurrent)
let targets = delta.affectedTargets

var header = input
header.edges = []
let index = try EvidenceQuery.PathIndex(
    header, edges: authorizedEdges, direction: .forward,
    snapshot: snapshot, currentSnapshot: readCurrent)
let documents = try index.documents(header, currentSnapshot: readCurrent)
let paths = try index.paths(
    to: target, validAt: header.validAt, knownAt: later,
    maxDepth: 4, maxVisits: 10_000, limit: 1, currentSnapshot: readCurrent)
```

- `changes` は通常の入力上限。両断面の全経路を資料・順序付き辺ID・順序付き出典で照合する。removed と added は各断面の探索順、affectedTargets は重複なしのID昇順。未知または部分探索は uncertain。現在権限で許可される履歴だけを使う。
- 新しい索引は**辺が空で coverage が complete のヘッダー**と、同じ原本版の辺配列から構築する。受け渡し前の権限と完全性はホストが保証する。ヘッダーの始点と原本版をスナップショットに照合する。上限1,048,576辺は100万辺に訂正履歴の余裕を持たせた内部の件数制限。メモリ上限の保証ではない。可視性にかかわらずID重複、型違反、不正期間を拒否する。通常の v1 は1,024辺のまま。
- `documents` は正方向のみ。同じ始点・原本版の空ヘッダーで時点、訪問枠、返却枠を指定し、v1 と同じ探索を行う。`paths` は別に深さ1〜4、訪問1〜10,000、返却1〜100を指定する。時点外の可視辺も訪問する。上限超過は limit。宛先指定なら始点自身は0段、未到達は指定範囲内に経路なし。省略時は始点を除く全到達先。いずれも nodes、edgeIds、evidenceRefs は探索順。
- 影響元の逆引きでは資料を始点として改めて認可し、`.reverse` の索引で `paths` を使う。辺の方向を反転しても閲覧権限は増えない。許可は方向・用途・中間ノード・出典と両時点に適用し、閲覧世代に結び付ける。権限を確定できない場合は呼ばない。到達は業務上の因果を保証しない。
- キャッシュの再利用は同じ主体・範囲・始点・方向・業務・版・閲覧世代に限定。世代を再利用しない。変更時は旧索引と派生結果を破棄し、完全な現行版を再構築する。権限変更は denied、業務版・原本版の変更は stale。読取不能も伝播する。打切りと撤回が競合した場合も旧版の打切り理由を返さない。利用直前の再確認・排他はホストの責務。同じ誤った版を両側が申告する場合や、権限外の情報を可視の出典に混ぜた場合は検出できない。

## 実測

macOS arm64、Apple Swift 6.4.4、Python 3.12.13、SQLite 3.50.4、NetworkX 3.7。共有Mac上で他製品と並行作業。ビルド1ジョブ、測定は直列。並列比較の2読者だけ同時実行した。全件合成データ。p95 は3回予熱後30回の昇順29番目。CPU時刻、実運用の認可・入出力、独立ホストの完結率は含まない。

### 二時点の照合と複数段

[Delta.swift](../research/two-times/Delta.swift) は単独2回＋同じ経路比較と、検査・索引を共有する changes を交互に実行した。2辺は遅着1件、他は同じ60資料の旧根拠を閉じて新根拠を追加。両方で入力検査・出力検査を行い、要求範囲は固定、権限確認には固定値を返す。通信・符号化を含めない。全件で出力を読み戻して一致を確認した。

| 辺数 | 単独2回 中央値 / p95（ms） | 共有 中央値 / p95（ms） |
| ---: | ---: | ---: |
| 2 | 0.0106 / 0.0311 | 0.0062 / 0.0358 |
| 128 | 0.610 / 1.078 | 0.297 / 0.546 |
| 1,024 | 4.275 / 5.833 | 2.091 / 3.107 |

2辺では p95 の改善が再現しなかった。権限・根拠照合の共通化と中規模以上の費用に限って組込用に採用した。公開操作の追加には交換全体の実測が必要。

[Routes.swift](../research/two-times/Routes.swift) と [routes.py](../research/two-times/routes.py) は8始点×順逆×有効2時点×観測2時点×深さ4通り。35辺に自己ループ、並行辺、不可視、未観測、期間終了を含む。NetworkX の MultiDiGraph に条件適合辺をID順で投入し、同じ2ノード間では最小の辺IDを選んだ。256照会で到達1,310、深さ内で不達482。入力順を変えた場合と不可視辺を取り除いた場合も含め3通り、ノード・辺・出典・順序の差0。訪問打切りは別に単体試験で検査。固定2段は時点2通り、訪問枠11通り、返却枠6通りの132条件で通常評価と索引が一致した。

### 10万起点と100万辺

[Indexed.swift](../research/two-times/Indexed.swift) と [scale.py](../research/two-times/scale.py) を使用した。元は起点ごとに親1辺・文書9辺。集中分布は10起点に1つの親とその9文書を同じスレッドに接続し、そこを照会した。各辺のIDは数値順と文字列順を合わせ、資料・辺・出典を同一にした。SQL は数値の半開区間、Swift は UTC 秒。v1 の1回の通信で100万辺を扱えるという意味ではない。

- 同一起点を繰り返して正方向の先頭20件を測定。通常9件、集中は9万件中20件。SQL は21件目の有無で打切りを判定できるこの分布に限定した。親が1辺で、時点外の辺も含め1,024訪問より先に結果上限か終端に達する。SQL を任意の v1 訪問制限の代替には使えない。初期と更新後とも返した全要素を照合した。
- Swift の逆方向は1資料から指定起点までの最短1経路で、SQLite 逆方向の先頭経路と照合。逆方向の全経路検索と計時を混同しない。各 Swift プロセスの最大RSSには合成入力・実行系を含む。構築には全行の検査と整列を含み、合成行の生成は含まない。

| Swift の処理 | 構築 ms 通常 / 集中 | 定常 p95 ms 通常 / 集中 | 最大RSS MB 通常 / 集中 |
| --- | ---: | ---: | ---: |
| 正方向の初期索引 | 2,401 / 2,591 | 0.0023 / 0.0108 | 267 / 246 |
| 逆方向の初期索引 | 2,943 / 2,763 | 0.0134 / 0.0481 | 416 / 415 |
| 訂正・撤回後の正方向再構築 | 2,406 / 2,189 | 0.0130 / 0.0060 | 497 / 487 |

全可視でも新配列を作った初回試作の最大RSSは通常596 MB、集中588 MB。可視の入力をそのまま共有して減らした。一部が不可視の再構築では見せられる辺だけを複製する。長い参照や同時に複数索引を持つ場合のメモリは未測定。定常の暫定目標50/200 msには収まったが、構築を含む初回には収まらない。集中では先頭20件の取得30回すべてが partial。完全な過去復元や件数確定には採用しない。

### SQLite での増分と逆引き

各構成で同一の異なる30起点と30資料を照会。前方索引は (src, kind, id)、逆方向は (dst, kind, id)。自動索引を無効にし、実行計画と先頭21件の全要素を確認した。逆方向も複数の依頼を返す自己結合。表中の単位は ms、通常 / 集中。構築は各段階の追加費用。格納量はチェックポイント後のDB本体で両分布共通。

| 構成 | 構築 | 正引き p95 | 逆引き p95 | 容量 bytes |
| --- | ---: | ---: | ---: | ---: |
| 整数主キー、隣接索引なし | 334 / 337 | 48.98 / 21.40 | 42.96 / 2.01 | 28,057,600 |
| 正方向のみ | 179 / 186 | 0.009 / 0.016 | 45.59 / 1.97 | 45,051,904 |
| 両方向 | 162 / 157 | 0.007 / 0.060 | 0.004 / 0.015 | 62,078,976 |

- 同一起点での正引き p95 は両方向索引で0.0050 / 0.0090 ms。SQLite のプロセス最大RSSは33 / 31 MB。ファイルのキャッシュはこの値に含まれない。数値化、時刻検査、明示的な現行版の確認、呼出言語の相違があるため Swift と速度や容量の優劣を判定しない。逆方向索引は約17 bytes/辺を追加する。
- SQLite を WAL、synchronous=FULL とした。1,000辺の観測期間を閉じて新版を挿入し、別の1万辺を不可視にする。版と一括確定した所要は3.85 / 4.15 ms、WALは各506,792 bytes。独立した合成行から両索引を再構築する費用は684 / 687 ms。1回ずつの比較で比は0.56 / 0.60%。全1,001,000行の主キーと全列が一致。更新箇所は連続IDで、乱雑な更新や確定前のホスト側検査を含まない。一般的な増分優位は未確認。
- 途中で例外を発生させ、旧版のままロールバックしたことを確認した。同一内容の再投入を無変更、同版衝突・版飛び・逆行を拒否。既知の固定バッチに限定した試作であり、任意の取込契約は実装していない。撤回後も開いた読取トランザクションから旧行を読めた。別接続の現在版では非表示。さらに論理消去し、再接続時の991,000行と旧版の拒否を確認した。物理消去、電断、実DBの障害復旧は検査していない。
- 読取専用の500照会×2を直列と2スレッドで各3回。中央値は通常5.68→11.34 ms、集中10.39→20.67 ms。Pythonのスレッドと接続の開始費用を含む。この負荷で並列化を既定にする根拠はない。Swift の並列性能は未測定。

## 再現

macOS、Swift 6、[開発用依存](../requirements-dev.txt)、NetworkX 3.7、Lean 4.37.1 が利用できる環境で、製品ルートから実行する。研究プログラムは生成した合成入力専用。SQLite の作業ファイルは一時領域内に作り、終了時に削除する。

```zsh
df -h /Volumes/Satechi
V=$(~/.local/bin/verify-tmp new) || exit 1
~/.local/bin/verify-tmp run "$V" /bin/zsh -eu <<'ZSH'
set -o pipefail
J="$VERIFY_TMP/target"
R="/Volumes/Satechi/Codex/Research/tokigraph-index-${VERIFY_TMP:t}/results"
P=research/two-times
export HOME="$VERIFY_TMP/home" XDG_CACHE_HOME="$VERIFY_TMP/cache"
export DEVELOPER_DIR=/Applications/Xcode.app/Contents/Developer
export SDKROOT="$DEVELOPER_DIR/Platforms/MacOSX.platform/Developer/SDKs/MacOSX.sdk"
export CLANG_MODULE_CACHE_PATH="$J/clang" SWIFT_MODULECACHE_PATH="$J/swift" SWIFTPM_MODULECACHE_OVERRIDE="$J/swift"
mkdir -p "$HOME" "$XDG_CACHE_HOME" "$R"
for name in Indexed Routes Delta; do
  swiftc -swift-version 6 -j 1 -O -whole-module-optimization -parse-as-library \
    Sources/TokiGraph/{ProductWire,EvidenceQueryContract,EvidenceQuery}.swift \
    "$P/$name.swift" -o "$J/$name"
done
python3 -B "$P/routes.py" "$J/Routes" > "$R/checked-routes.json"
"$J/Delta" > "$R/checked-delta.json"
for mode in normal hub; do
  python3 -B "$P/scale.py" "$mode" > "$R/final-db-$mode.json"
  for phase in initial reverse rebuild; do
    "$J/Indexed" "$mode" "$phase" > "$R/checked-$phase-$mode.json"
  done
done
python3 -B "$P/check_scale.py" "$R"
python3 -B research/shared/check_rules.py
make ci PYTHON=python3 JOBS=1
python3 -B "$P/compare_oss.py" "$J/spm/release/tokigraph" "$R/after.json"
ZSH
```

[完全検証](../AGENTS.md#単体の開発と検証)ではSwift 32件、Python 5件、適合10件、通信11件、有限検査2,508要求・972状態、配布8項目を確認した。変更前 `fd095acafd59cff71f458d6293b2842b5288030a` と変更後で既存の NetworkX・SQLite 比較は各455要求で一致し、430経路。既存Lean 8定理と破壊例2件は従来の規則に関する検査。新しい探索や永続更新の形式証明には数えない。

検証領域は `v-fb9039edc8a444f2`。集計は `/Volumes/Satechi/Codex/Research/tokigraph-index-v-fb9039edc8a444f2/results/`。最終測定は `checked-*.json` と `final-db-*.json`。旧構成の対照は `swift-*.json`、従来のOSS比較は `before.json` と `after.json`。中間段階の結果は採用判定から分離した。

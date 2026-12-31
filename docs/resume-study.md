# E12　分割照会の現在性と永続ストアの障害復旧

2026-12-31、日本時間。[設計](design.md#分割中の更新と再開) · [採否](roadmap.md#e12端末間の変更と障害後の一貫性) · [前回](history-study.md) · [再現手順](#再現手順)

**採用範囲**　[EvidenceQuery.collect](../Sources/TokiGraph/EvidenceQuery.swift) でホストから渡された範囲、業務、業務版、原本版、閲覧世代を各ページ前と返却前に照合する。変更時に途中から継ぎ足す方式は見送った。ホストによる最新の許可確認と、保存する瞬間の再照合も必要になる。検証用ホストは障害後に全体を再検索して置換した。TokiGraph の公開 v1 に保存・同期・再試行機能は追加しない。

## 失敗の再現と原因

旧カーネルで親1本、子2本、件数上限1を使った。1ページ目の応答前に別接続が閲覧世代を1から2へ更新した。最初のトランザクションから見える世代は1で、旧入力に対する2件の応答は両方とも正当なため、再確認をしない接続では complete となった。読取トランザクションを終了してから読むと2になった。ホスト側の実障害の発生は確認していない。

- [SQLite の分離](https://www.sqlite.org/isolation.html)と[トランザクション](https://www.sqlite.org/lang_transaction.html)から、保持中の読取では他接続の確定後も以前の状態が見える。現在性の確認には別の新しい読取が必要。別端末の同期遅延は新しい読取だけで解決しない。
- [WAL の仕組みと制約](https://www.sqlite.org/wal.html)に従い、ファイルの読書きは同一Mac上だけで行った。端末を模した試験では別々のDBファイルを用意し、更新の到着順を制御した。ネットワーク上でWALを共有していない。
- 保存直前に書込みトランザクションを確保し、世代を照合してから置き換える。競合して SQLITE_BUSY になった場合は結果を確定しない。古い読取を使った新カーネルでも、更新した原本の旧回答が通る反例を全3方式で確認した。検証用ホストの保存時の照合はこれを拒否した。最新値の信頼性は呼出元に依存する。

## 合成した180日分の更新

[再生処理](../research/two-times/resume.py) と [Swift 計測器](../research/two-times/History.swift) を使用。時刻を日ごとに進めた合成入力で、180日間稼働した実績には含めない。同じスレッドを指す親2本、子3本のうち2本は同じ資料宛て。通常6経路、親1本の閲覧停止後は3経路。原本訂正は辺IDを維持して出典だけを変更する。更新側は別のローカルプロセス。1日1回、原本変更、業務版変更、閲覧切替、閲覧切替を2回確定して元の範囲に戻す場合、最新値を取得できない場合、変更なしを各30回。各区分で送信前、1ページ目の応答中、最終ページの応答中を各10回試した。確認不能だけは注入した信号。

Swift、NetworkX 3.7、SQLite 3.50.4 の実装を [E11 と同じ交換境界](history-study.md#交換全体と打切り) で直列実行。閲覧判定・永続化は共通の検証用ホスト。毎回深さ2、1回1,024訪問・2経路、1試行256ページ・32,768訪問、交換ごとに5秒の期限。各日を5秒未満で終えることも検査した。再照会が必要なら再確認した範囲で先頭から1度だけ実行する。旧版のテスト用ポートは固定の業務版ラベルを使用し、業務版変更はホスト側で照合した。新計測器は固定した業務版もポートに渡す。処理系の優劣を決める比較には用いない。

| 接続条件 | 最新状態と順序まで一致 | 更新・確認不能後の旧入力での追加照会 | 全照会 | 訪問 | 古い経路 / 欠落 / 重複 |
| --- | ---: | ---: | ---: | ---: | ---: |
| 旧版でホストの再確認も省いた反例 | 30/180 | 250 | 540 | 1,350 | 180 / 180 / 0 |
| 旧版＋保存時に確認・再照会 | 180/180 | 250 | 990 | 2,475 | 0 / 0 / 0 |
| 新版＋各ページ前・返却前・保存時に確認 | 180/180 | 0 | 740 | 1,875 | 0 / 0 / 0 |

各行の件数は3方式のそれぞれで同じ。初行で世代が違ったのは120日、確認不能のまま採ったのは30日。版だけが変わって経路が同じ場合も世代不一致に含めた。新方式は版違い60件、閲覧世代違い60件、確認不能30件で処理を止め、150件を再照会した。拒否件数と古い経路の誤採用は別指標。既に送信したページは取り消せない。ここでの追加照会数は更新後に新しく送った旧入力の件数である。

| 1日当たりの経過 p50 / p95、ms | 保存時だけ確認 | 新方式 |
| --- | ---: | ---: |
| Swift | 4.94 / 9.89 | 5.03 / 10.49 |
| NetworkX | 6.54 / 13.53 | 7.03 / 13.67 |
| SQLite | 4.28 / 6.45 | 3.77 / 6.77 |

各180点の昇順90・171番目。更新、検証用プロセス間の通信、再検索、保存と読戻しを含む。各DBの終了後の容量は90,112 B。呼出は同品質の対照から25.3%減少。共用Macで各方式を順次1巡した値で、時間短縮は一律でない。現行版だけの再検査では Swift の p50 / p95 は1.26 / 1.94 msまで変動した。

## 保存障害と二重計上

SQLite の使い捨てDBを WAL・synchronous FULL に設定した。書込み専用子プロセスを COMMIT 直前または直後に `os._exit` で終了させた。他の接続を閉じた状態でWALを残し、新たに接続して integrity_check、確定済みの結果、新しい範囲での再検索、保存後の再接続を検査した。WALは直前で0 B、直後で4,152 B。直前は未確定分0件、直後は6経路が残った。プロセスの終了は実行したが、物理的な電源断やストレージ故障は起こしていない。

経路の同一性は資料ID・順序付き辺ID・出典の組で判定。余分な同一経路のコピーを重複、最新の正解集合にない異なる経路を古い証拠として別々に数える。初期状態の別々の6経路を同じ資料IDだけでまとめない。

| COMMIT 後の再開条件 | 単純追記の重複 | 単純追記の古い証拠 | 照合・置換後の重複 / 古い証拠 |
| --- | ---: | ---: | ---: |
| 受取り確認だけを失う | 6 | 0 | 0 / 0 |
| 閲覧できる親が1本減る | 3 | 3 | 0 / 0 |
| 原本の出典が変わる | 0 | 6 | 0 / 0 |

COMMIT 前の3条件では両方式とも0件。単純追記は比較用の反例で、旧製品が備える保存方式ではない。照合・置換では1方式6条件をすべて回復し、3方式で18/18件。DBの再接続から再検索・再保存・再読込までの6件の範囲は Swift 5.32〜13.16 ms、NetworkX 5.23〜18.09 ms、SQLite 5.65〜8.92 ms。DBの構造検査が通っても保存内容に旧出典が混ざる反例を別途試し、原本と独立に再計算した正解との照合で棄却して再取得した。

[別ストア試験](../research/two-times/replica.py) では1ページ目の後に接続不能を模擬し、処理を停止。誤ったアダプタが先行2経路だけを最終回答として保存した状態を作って子プロセスを終了した。正本で原本変更、次に閲覧撤回を確定し、端末側は逆順で受け取った。再起動時の未完結果を拒否し、連絡不能、閲覧世代違い、原本版違い、同期完了後に届く旧世代の4条件すべてで新たなページの送信は0件。同期後は2回で最新3経路を回収し、遅い旧書込みも拒否した。単純に継ぎ足すと古い証拠2件が残る。全3方式で一致。

## 始点の取り違え

**追加検査**　[スキーマの Input](../contracts/v1/schema.json#L45) と [Request](../contracts/v1/schema.json#L119) は始点と業務IDをそれぞれ独立に要求する。修正前の内部 Snapshot は承認済みの始点を持たず、同じ原本版なら別業務から取り違えた始点を検出できなかった。検証用のホストが承認したのは業務 workA の始点 A。始点 B とその配下の2辺を付けて [交換計測器](../research/two-times/History.swift) に渡すと、旧版は最初の1要求で2辺を渡した。すべて架空の値で、外部には送信していない。

修正後はホストの承認値を Snapshot の末尾の `startId` に設定する。初期値も最新値もホストが権限に基づいて選ぶ。検証用の watch 入力では `watch 1 s workA r rev a A` として独立に始点 A を指定し、最新状態を読む際にも6項目を返した。原本版は同じ rev とし、最新の始点が途中で変わる条件では子2本を1件ずつの2ページに分けた。

| 条件 | 結果 | 交換先に渡った要求数 |
| --- | --- | ---: |
| ヘッダーが B、a、workA の各場合 | 全件 denied | 各0 |
| 現在の承認済み始点が初回照会前・2ページ目前・最終返却前に変わる | 全件 denied、途中結果なし | 順に0・1・2 |
| 承認済み始点 A とヘッダーが一致し、業務IDが workA | 2経路を回収 | 2 |

[回帰試験](../Tests/TokiGraphTests/EvidencePairTests.swift)は `swift test -j 1 --scratch-path "$VERIFY_TMP/target/spm" --filter EvidencePairTests` で実行する。異なる始点・大小文字違い・業務IDの誤用、最新値の不正な空文字、各境界での変更、業務IDと始点が異なる正当な照会を含む。下記の現行版だけの手順で180日分の合成履歴、保存前後の中断、別ストアの試験も再実行できる。

追加検査では Swift 15件、Python 5件、v1 適合10件と通信11件、有限検査2,508要求、OSS比較455要求、既存の Lean 8定理と破壊例2件の検査が成功した。3方式とも合成した180日分の再生で180件すべて一致し、保存障害6件と別ストアでの復帰を再確認した。

追加検査のカーネル SHA-256 は `db2187c5b5ea1d2c398b462a06015ce30ed590c9b4b4f6ee6f93d677b35ae842`。検証領域 `v-e1299f41da694edd`。集計は `/Volumes/Satechi/Codex/Research/tokigraph-start-20261231-da694edd/results/` の `probe.json`、`current.json`、`replica.json`。以下の旧版との比較と版識別値は始点の追加前に記録したもの。

## 再現手順

macOS 27.0 arm64、Swift 6.4.4、CPython 3.12.13、NetworkX 3.7、SQLite 3.50.4、単体の開発依存、Lean 4.37.1。前回のキャッシュを読み取り利用した。比較時だけ、E11 の研究用計測器もある既存の単体ルートを `BASELINE` として事前に export する。旧 EvidenceQuery.swift は SHA-256 `7c874fc902eba8e26c70da3c2ec5e2b3e8f79fedf7ece0e6e7fdb3c86d2a1301`、今回の版は `5aea548fc84c27973bdade1444ffeb0b2bf05beb4b1fbe2fba59426288971eb0`。今回は編集前に旧版をビルドした。

```zsh
df -h /Volumes/Satechi
V=$(~/.local/bin/verify-tmp new) || exit 1
~/.local/bin/verify-tmp run "$V" /bin/zsh -eu <<'ZSH'
set -o pipefail
J="$VERIFY_TMP/target"
R="/Volumes/Satechi/Codex/Research/tokigraph-resume-${VERIFY_TMP:t}/results"
export HOME="$VERIFY_TMP/home" XDG_CACHE_HOME="$VERIFY_TMP/cache"
export DEVELOPER_DIR=/Applications/Xcode.app/Contents/Developer
export SDKROOT="$DEVELOPER_DIR/Platforms/MacOSX.platform/Developer/SDKs/MacOSX.sdk"
export CLANG_MODULE_CACHE_PATH="$J/clang" SWIFT_MODULECACHE_PATH="$J/swift" SWIFTPM_MODULECACHE_OVERRIDE="$J/swift"
mkdir -p "$HOME" "$XDG_CACHE_HOME" "$R"
P=research/two-times
python3 -B "$P/build_history.py" "$J/after"
python3 -B "$P/build_probe.py" "$J/worker"
if [[ -n "${BASELINE:-}" ]]; then
  (cd "$BASELINE" && python3 -B "$P/build_history.py" "$J/before")
  python3 -B "$P/resume.py" "$J" "$(mktemp -d "$VERIFY_TMP/tmp/job.XXXXXXXX")" "$R/final.json"
fi
python3 -B "$P/resume.py" "$J" "$(mktemp -d "$VERIFY_TMP/tmp/job.XXXXXXXX")" "$R/current.json" --current-only
python3 -B "$P/replica.py" "$J" "$(mktemp -d "$VERIFY_TMP/tmp/job.XXXXXXXX")" "$R/replica.json"
python3 -B research/shared/check_rules.py
make contract test verify evidence
python3 -B "$P/compare_oss.py" "$J/spm/release/tokigraph" "$R/legacy-oss.json"
ZSH
```

[Swift 回帰試験](../Tests/TokiGraphTests/EvidencePairTests.swift)を含む14件、Python 5件、v1 適合10件・通信11件、有限検査2,508要求・972状態、旧OSS比較455要求が成功。既存の Lean 8定理を確認し破壊例2件を棄却。新しい世代照合と永続ストアの形式証明は含まない。

検証領域 `v-43d9fd8cf69a4659`。集計先 `/Volumes/Satechi/Codex/Research/tokigraph-resume-20261231-f69a4659/results/`。本比較は `final.json`、現行版の再検査は `current.json`、別ストアは `replica.json`、旧条件の回帰は `legacy-oss.json`。初回の `resume.json` は版違いの正常な拒否と古い経路数の集計名が重なっており採用しない。最終版では `rejected_stale` と `stale` に分け、保存直前だけ確認する対照を加えた。実端末間の同期、CoreData、Suisui統合、本番での長期運用はこの試験の対象外。

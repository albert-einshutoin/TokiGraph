# E13　修正前の検証報告を使い回さないための来歴照合

2026-12-31、日本時間。[設計](design.md#修正後の成果物と検証記録) · [ロードマップ](roadmap.md#e13修正前の成果物の誤採用防止) · [再現手順](#再現手順)

**判断**　最新の修正対象すべてについて、実際に検証した版と生成元が一致し、修正の完了後にその検証を開始したことを求める。計画が継続していることや、読める報告があることだけでは確認できない。[内部関数](../Sources/TokiGraph/EvidenceQuery.swift)は来歴の照合を担当する。成功・失敗の採点は EvalFolio に残す。

## 反例と現行仕様

修正 A の完了が順序3、並行修正 B の完了が5、検証開始が4、検証終了が8なら、結果が出たときには修正が終わっていても、検証開始時に B が完了していない。別の反例では修正が両方とも完了してから検証を開始しても、実際に読んだ A は同名の旧版だった。順序の比較だけではこの違いは分からない。

修正前の実 CLI へ同じ `R → T → verify.md` の可視経路を2回渡した。ホスト側で異なる修正履歴を想定し、v1 に表現できない部分を除いた入力は要求ID以外同じとした。いずれも complete、同一の1経路と出典が返った。[v1 の契約](contract.md)の通りで、v1 自身が合格を出した事実はない。complete をそのまま検証済みの条件にする利用方法で誤採用が生じる。公開操作や有効時・観測時の比較は変えない。

## 固定版の調査

以下のファイルと試験を読み取った。両製品のワークフローの起動、試験スイートの実行、モデル呼出しは行っていない。固定版で確認できた仕組みと、後述の代理判定を区別する。

### Noodle

対象は [poteto/noodle の指定版](https://github.com/poteto/noodle/commit/82d2921c52370f23f29086de81ccfb600939c037)。

- [スケジューリングの説明](https://github.com/poteto/noodle/blob/82d2921c52370f23f29086de81ccfb600939c037/docs/concepts/scheduling.md#L7-L14)は計画の提案、検査、実行、直列マージを区別する。[グループ](https://github.com/poteto/noodle/blob/82d2921c52370f23f29086de81ccfb600939c037/docs/concepts/scheduling.md#L107-L110)は同一グループの並行処理と次のグループへ進む条件を説明している。この順序から特定の報告が読んだ入力版は確定できない。
- [consumeOrdersNext と mergeAmendedActiveOrder](https://github.com/poteto/noodle/blob/82d2921c52370f23f29086de81ccfb600939c037/loop/orders.go#L328-L425)は同一注文IDを処理するとき、失敗済みの注文を新しいものに置き換えられる。進行中の変更では完了部分を保持する。現在の段階の定義が新案にあれば現在の段階を残し、その先を新案にする。定義の比較は状態欄を除いて行う。[試験](https://github.com/poteto/noodle/blob/82d2921c52370f23f29086de81ccfb600939c037/loop/orders_test.go#L260-L465)では失敗後の差替え、未着手部分だけの変更、プロンプト変更による現在段階のやり直し、再読込みの重複を扱う。
- [recoverAdoptedSessions](https://github.com/poteto/noodle/blob/82d2921c52370f23f29086de81ccfb600939c037/loop/reconcile.go#L96-L148) は再捕捉した実行を注文に対応付ける。[残存した実行状態の処理](https://github.com/poteto/noodle/blob/82d2921c52370f23f29086de81ccfb600939c037/loop/reconcile.go#L198-L234) は再捕捉されなかった実行を待機に戻す。[マージ復旧](https://github.com/poteto/noodle/blob/82d2921c52370f23f29086de81ccfb600939c037/loop/reconcile.go#L400-L443) は記録欠落・実行継続・統合済み・再投入・ブランチ欠落を区別する。[試験](https://github.com/poteto/noodle/blob/82d2921c52370f23f29086de81ccfb600939c037/loop/loop_merge_reconcile_test.go#L608-L738)も記録不足の失敗と再捕捉後の実行継続を分ける。
- **限定採用**　再開時に正本を読み、残せる処理と失効した根拠を分ける。実行制御はホストの責務。マージの状態を検証記録の適格条件には使わない。検証の後にマージを待つ正当な報告もある。

### TAKT

対象は [nrslib/takt の指定版](https://github.com/nrslib/takt/commit/1157cb9112e3956f3ab793b12a7712fb8cc0a02b)。

- [ガイド](https://github.com/nrslib/takt/blob/1157cb9112e3956f3ab793b12a7712fb8cc0a02b/docs/workflows.ja.md#L1076-L1082) が区別する生成元の実行順を、[ReportExecutionStore](https://github.com/nrslib/takt/blob/1157cb9112e3956f3ab793b12a7712fb8cc0a02b/src/core/workflow/report-execution-store.ts#L18-L61) の実行系列・開始順・完了順と照合した。[begin](https://github.com/nrslib/takt/blob/1157cb9112e3956f3ab793b12a7712fb8cc0a02b/src/core/workflow/report-execution-store.ts#L190-L212) と [finish](https://github.com/nrslib/takt/blob/1157cb9112e3956f3ab793b12a7712fb8cc0a02b/src/core/workflow/report-execution-store.ts#L266-L275) は同じ系列で順序を発行する。[親が同じ並行実行の試験](https://github.com/nrslib/takt/blob/1157cb9112e3956f3ab793b12a7712fb8cc0a02b/src/__tests__/it-report-input-contracts.test.ts#L1186-L1222)は、親の終了が6でも修正元の終了3と検証元の開始4を比較できることを確かめている。
- [current と history](https://github.com/nrslib/takt/blob/1157cb9112e3956f3ab793b12a7712fb8cc0a02b/src/core/workflow/report-execution-store.ts#L311-L355)は対象の完了実行と報告を生成した元の実行を分け、履歴では未完了も明示する。[宣言済み入力の解決](https://github.com/nrslib/takt/blob/1157cb9112e3956f3ab793b12a7712fb8cc0a02b/src/core/workflow/instruction/declared-report-inputs.ts#L80-L134) と [欠落試験](https://github.com/nrslib/takt/blob/1157cb9112e3956f3ab793b12a7712fb8cc0a02b/src/__tests__/it-report-input-contracts.test.ts#L521-L546) を確認した。最新の完了実行に報告がない場合に以前の報告を借りない。[同名の並行生成元](https://github.com/nrslib/takt/blob/1157cb9112e3956f3ab793b12a7712fb8cc0a02b/src/__tests__/it-report-input-contracts.test.ts#L608-L663)や[修正後の検証報告欠落](https://github.com/nrslib/takt/blob/1157cb9112e3956f3ab793b12a7712fb8cc0a02b/src/__tests__/it-review-remediation-routing.test.ts#L344-L370)にも試験がある。
- [通常の報告履歴](https://github.com/nrslib/takt/blob/1157cb9112e3956f3ab793b12a7712fb8cc0a02b/src/__tests__/phase-runner-report-history.test.ts#L136-L174)と[再開用の複製](https://github.com/nrslib/takt/blob/1157cb9112e3956f3ab793b12a7712fb8cc0a02b/src/core/workflow/run/resume-report-snapshot.ts#L577-L620)は役割が異なる。再開時はファイル、対象外項目、参照関係を記した一覧とコピーをまとめて公開する。[内容の照合値](https://github.com/nrslib/takt/blob/1157cb9112e3956f3ab793b12a7712fb8cc0a02b/src/core/workflow/run/resume-report-snapshot.ts#L445-L469)、[利用側ごとの参照](https://github.com/nrslib/takt/blob/1157cb9112e3956f3ab793b12a7712fb8cc0a02b/src/core/workflow/run/resume-report-reference-snapshot.ts#L179-L213)、[複製と公開失敗の試験](https://github.com/nrslib/takt/blob/1157cb9112e3956f3ab793b12a7712fb8cc0a02b/src/__tests__/resume-report-snapshot-unit.test.ts#L277-L465)も確認した。ガイドと実装は固定版と生成元の説明で整合する。履歴がない過去の報告本文を参照できる場合でも、実行記録があるとは限らない。
- **採用**　生成元の実行・版を固定し、系列をまたいで順序を比較せず、欠落は保留する。報告の保存や複製はホストが担う。ガイドの「順序を比較できる」を、すべての検証が修正後の全入力を読んだことの保証として扱わない。今回の照合では検証開始時の入力一覧も要求する。

## 同一条件での比較

[比較用Swift](../research/two-times/Provenance.swift)の合成24例に、適格6例と不適格18例を個別に指定した。対象は来歴が現在の成果物に対応するか。報告の結論の正しさや業務完結率は測らない。時刻は全例同じ、深さ2、可視2辺まで、件数1。v1 は実装の入力検査、探索、出力検査、再評価を通した。

| 比較した条件 | 不適格を残した件数 / 18 | 適格を落とした件数 / 6 |
| --- | ---: | ---: |
| 実 v1 で complete かつ1経路が見える | 16 | 0 |
| 上記に計画の継続・再捕捉後の統合条件を追加する代理判定 | 14 | 3 |
| 上記の v1 に固定報告と生成元の順序を追加する代理判定 | 9 | 0 |
| 実装した verifyProvenance | 0 | 0 |

2種類の代理判定は独立して同じ v1 候補を入力とする。**両製品の誤合格件数ではない。** Noodle の代理は同一注文、他の段階属性を固定し、計画に同じ段階が残り、復旧情報あり、再捕捉中の実行なし、統合済みを要求する。TAKT の代理は実行記録あり、同じ系列・固定報告の一致と、対象の全修正完了が検証開始より前であることを要求する。いずれも来歴に転用した場合を調べるためにこちらで定めた条件。実行基盤、権限管理や評価器全体の再現は含まない。

計画の代理では統合待ち等の3例を落とした。順序の代理では入力不足・余分な入力・同名異版・生成試行違い・撤回後再付与・原本版変更・取消・二重宣言・自己検証の9例が残った。新しい照合では一致6、stale 11、uncertain 4、invalid 2、denied 1だった。

別の有限検査では2生成元の異なる完了順を1〜5から選び、検証開始を1〜6とした。版違い、対象欠落、系列差替え、閲覧世代変更の有無を直積にして20×6×16＝1,920状態。変更がなく検証開始が両修正完了より後の40状態だけを適格とした。判定差0件。無限のイベント列やホストの真正性を証明するものではない。

## 呼出条件

`try EvidenceQuery.verifyProvenance(recorded, current: current)` の両引数は `EvidenceQuery.Provenance?`。通信せず、記録も書き込まない。呼出例の変数はホストが供給する。

```swift
let actual = EvidenceQuery.Provenance(
    snapshot: snapshotAtVerification, lineageId: recordedLineage,
    inputs: inputsActuallyRead, startedOrder: originalCheckStart, report: originalReport)
try EvidenceQuery.verifyProvenance(actual, current: independentlyResolved)
```

- **recorded** は検証開始時に確定した実入力と元の実行の記録。終了時にその実行が生成した固定報告と結ぶ。**current** は利用直前の現在権限、必要な修正の全件、現在の採用対象となる検証実行の開始順・報告を別の正本から組み立てる。過去の入力を現在値で置き換えたり、同じ記録を両引数に流用したりしない。
- `snapshot` は [E12 の6項目](design.md#分割中の更新と再開)。両方とも同じ業務・原本・閲覧範囲を参照できること。`lineageId` は同じ順序を比較できる実行系列の世代。計画の差替えで旧試行を破棄したら再利用しない。再付与時には閲覧世代を変更する。取消・未完了・部分観測・報告欠落で全情報を確定できなければ該当する引数を nil として保留する。現在権限の失効時はホストが持出し自体を止める。
- `inputs` は1〜1,024件の `EvidenceQuery.ArtifactVersion(artifactId:versionId:producerId:completedOrder:)`。生成元を区別できる安定した対象ID、固定版ID、元の生成試行ID、その完了順。対象IDは一覧内で一意。複数出力を作った同じ試行は同じ完了順を持つ。配列順は問わない。上限は内部照合の費用を v1 の辺数と同程度に抑えるための値で、超過時の部分照合はしない。
- `report` は同じ型で、検証報告の対象ID・固定版・検証試行ID・完了順を表す。`startedOrder` はその試行の開始順。報告の対象IDと試行IDはどちらも入力側の対応するIDから分ける。開始順と完了順は正の整数で、ホストが同じ系列の生成元に対して発行する。識別子は1〜256バイトの空白を含まない印字可能ASCII。v1 の `targetId` や `evidenceRef` を単独で固定版や実行IDとみなさない。
- 正常終了は来歴の一致のみ。記録不足・空集合は uncertain、不正な識別子・順序や重複は invalid、件数超過は limit、範囲・業務・閲覧世代・始点の変更は denied、版・生成試行・系列・入力集合の差や検証の先行は stale。いずれも失敗時は当該記録での採用を止める。検証を実行し直すかはホストが判断する。
- 検証結果の本文、署名、実際の読取り、権限確認、取消状態、記録保存はホストの責務。正本そのものが古い場合や同一の誤った記録を両側に渡した場合は、純粋関数だけでは検出できない。実際に利用する瞬間までホスト側で再確認する。過去の記録に不足項目があれば推測しない。

## 再現手順

macOS arm64、Apple Swift 6.4.4、開発用Python 3.12.13。旧条件の追加比較には NetworkX 3.7、SQLite 3.50.4、既存規則の検査には Lean 4.37.1 を使用した。比較用コード自体は Swift と標準ライブラリ・Foundation のみで動作する。以下の回帰検査まで再現するには、事前に [開発依存](../requirements-dev.txt) と NetworkX を利用できる python3、Lean を PATH に設定する。

```zsh
df -h /Volumes/Satechi
V=$(~/.local/bin/verify-tmp new) || exit 1
~/.local/bin/verify-tmp run "$V" /bin/zsh -eu <<'ZSH'
set -o pipefail
J="$VERIFY_TMP/target"
R="/Volumes/Satechi/Codex/Research/tokigraph-provenance-${VERIFY_TMP:t}/results"
export HOME="$VERIFY_TMP/home" XDG_CACHE_HOME="$VERIFY_TMP/cache"
export DEVELOPER_DIR=/Applications/Xcode.app/Contents/Developer
export SDKROOT="$DEVELOPER_DIR/Platforms/MacOSX.platform/Developer/SDKs/MacOSX.sdk"
export CLANG_MODULE_CACHE_PATH="$J/clang" SWIFT_MODULECACHE_PATH="$J/swift" SWIFTPM_MODULECACHE_OVERRIDE="$J/swift"
mkdir -p "$HOME" "$XDG_CACHE_HOME" "$R"
P=research/two-times
swift test -j 1 --scratch-path "$J/spm" --filter ProvenanceTests
swiftc -swift-version 6 -j 1 -O -whole-module-optimization -parse-as-library \
  Sources/TokiGraph/{ProductWire,EvidenceQueryContract,EvidenceQuery}.swift \
  "$P/Provenance.swift" -o "$J/provenance"
"$J/provenance" > "$R/compare.json"
make contract test verify evidence
python3 -B script/package_cli.py "$J/spm/release/tokigraph"
python3 -B research/shared/check_rules.py
python3 -B "$P/build_history.py" "$J/after"
python3 -B "$P/build_probe.py" "$J/worker"
python3 -B "$P/resume.py" "$J" "$(mktemp -d "$VERIFY_TMP/tmp/job.XXXXXXXX")" "$R/current.json" --current-only
python3 -B "$P/replica.py" "$J" "$(mktemp -d "$VERIFY_TMP/tmp/job.XXXXXXXX")" "$R/replica.json"
python3 -B "$P/compare_oss.py" "$J/spm/release/tokigraph" "$R/legacy-oss.json"
ZSH
```

比較表は `compare.json` の各 case について expected が matched の行とそれ以外を分け、candidate・plan・order の true、または provenance の matched が一致しなかった行を集計した。CLIの反例は [fixtures.py](../research/two-times/fixtures.py) の `query([edge("p","R","T","thread"),edge("report","T","verify.md")])` を `frame(q, FIRST, key)` で包み、key を verified と later-fix に変えて release CLI に渡し、出力の output 部分だけを比較する。

[新規4試験](../Tests/TokiGraphTests/ProvenanceTests.swift)を含む Swift 19件、Python 5件、適合10・通信11件、2,508要求と972状態、配布内容8項目、旧OSS比較455要求が成功した。[E12 の復旧試験](resume-study.md)も現行版で再確認した。Lean は既存8定理の確認と破壊例2件の棄却で、今回の来歴関数自体は形式証明していない。

今回の検証領域は `v-b86ae3b01f7d4b08`。集計は `/Volumes/Satechi/Codex/Research/tokigraph-provenance-20261231-1f7d4b08/results/`。旧 CLI の結果は `v1.json`、比較と有限検査は `compare.json`、回帰は `current.json`・`replica.json`・`legacy-oss.json`。`manifest.json` に再集計と照合値を保存した。固定対象の変更は `EvidenceQuery.swift` のみ。変更前の SHA-256 は `db2187c5b5ea1d2c398b462a06015ce30ed590c9b4b4f6ee6f93d677b35ae842`、変更後は `f186d103a6a3fcec823b9c861a17e39e19cad430939bfe9e3d4dd286d32ebff0`。Suisuiへの取込、実運用での誤合格率、実行費用、他製品の採点結果は未測定。

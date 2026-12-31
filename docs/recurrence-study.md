# E14　同じ原因の再発と重複観測

2026-12-31（日本時間）。[設計](design.md#同じ原因の発生と観測の重複) · [ロードマップ](roadmap.md#e14同じ原因の再発と重複観測) · [試験](../Tests/TokiGraphTests/OccurrenceTests.swift) · [比較コード](../research/two-times/Recurrence.swift)

## 記事で確認したことと採否

| 一次資料 | 公開された事例 | TokiGraph の判断 |
| --- | --- | --- |
| [LayerX、内製の動機と構成](https://tech.layerx.co.jp/entry/why-we-built-our-background-agent) | クラウド上でエージェントの処理と実行環境を別に管理し、利用者自身のアカウントで社内情報にアクセスする | 利用者ごとの現在権限を守る。実行環境、外部接続、認証の管理はホストに残す |
| [アラート巡回](https://tech.layerx.co.jp/entry/haro-alert-loop) | 継続するアラートから重複した修正PRを作成。未完のPR、直近14日間に閉じたPR、本文や変更ファイルを確認する手順を追加。学びを2回以上観測すると手順に反映し、担当変更等は人に提案する | 同一原因の根拠を確認できる構造を採用。14日や2回という閾値は業務依存。調査結果・再発数を許可、既存操作の有無、改善ルールの自動適用に使わない |
| [探索的テスト](https://tech.layerx.co.jp/entry/haro-et-agent) | 47シナリオ、9ラウンド、約10時間で見つけた22件を5原因に整理。画面操作と計画・裏取りを分け、未確認事項を次に引き継ぐ | 原因ごとに根拠を残し、未知を成功扱いしない。モデル選択、原因の確定、再実行計画、採点は担当外 |

この3記事では、観測と発生を対応付ける内部ID、訂正時の二時点照合、閲覧撤回後の再集計仕様は確認できなかった。上述の件数は LayerX の報告。以下は合成データによる TokiGraph 単体の計測で、haro の本体や社内データは利用していない。

## 誤集計の再現

修正前の main `7e13cc40342e565730b8d2afb2f8a5e1a63972ac` と変更後の release CLI に同じ5入力を渡した。1回の発生 A を2資料で観測し、同じ原因の別の発生 B は後で判明したと仮定する。[v1](contract.md)が返す単位は経路。発生との対応はホスト側の正解である。

| 例 | v1 の経路数 | 網羅性 | 発生として読める数 |
| --- | ---: | --- | --- |
| B を知る前 | 2 | complete | 1 |
| B を知った後 | 3 | complete | 2 |
| B の閲覧撤回後に再投影 | 2 | complete | 1 |
| B の辺自体がない | 2 | complete | 1 |
| 3訪問で打切り | 2 | partial | 保留 |

変更前後の output は全件一致した。撤回と辺の不存在は出典を含めて同じ応答。残る1件は見える範囲に限られる。撤回による減少を事象の解消と扱ったり、最初と後の件数を足したりしない。

### 同一入力での比較

同じ可視性、源データ、出典、上限、ホスト確定済みの対応を使い、原因 C、対象版1について数える。各方式の再発判定を「発生数が2以上」にそろえた。これは比較用の定義で、製品は件数に基づく判定をしない。

- 既知の発生 A を示す親を1本または2本、文書を1本または2本とした。追加の文書は A の再観測、別の発生 B、別の対象版で同名の発生、別の原因で同名の発生の4種。事実の有効開始と観測開始をそれぞれ境界の前・境界ちょうどで照会し、追加辺の可視性を2通りに変えた。2×2×4×2×2×2＝128条件。再発が正解の4条件は B が有効・観測済み・可視の場合で、残り124条件は1件。
- 訪問枠は親数×（1＋可視の子の本数）、返却枠は適合する経路数。探索深さ2。時点不一致の可視辺にも訪問を課す。v1 の実装を通し、経路を数える利用例、記事のチケット集約を参考に原因と版ごとに1件とする代理規則、今回の実装を比較した。前二者の誤りは再発数として利用した場合のもの。代理規則は haro の失敗件数を示さない。

| 数え方 | 過大 / 128 | 過小 / 128 | 誤った再発 / 124 | 見逃し / 4 |
| --- | ---: | ---: | ---: | ---: |
| v1 の経路数 | 97 | 0 | 94 | 0 |
| 原因と版ごとに1件とする代理 | 0 | 4 | 0 | 4 |
| 同じ原因・対象版の異なる発生ID | 0 | 0 | 0 | 0 |

- 全312経路について、各発生に属する辺IDと出典の組・順序を照合した。不可視の親とその先の可視文書、可視親からの不可視文書を追加した128組で、v1 応答と新しい結果の差は0組。秘匿の検査対象は正当な入力の返却内容。実行時間、メモリ使用量、権限外の情報をホストが可視の出典に混ぜた場合は対象外。
- 各条件で網羅性不明、訪問枠を1減、必要な対応を欠落、返却前の再付与、返却前の原本変更を別々に注入。640件すべてで件数を返さず、想定した失敗種別と一致した。単体試験は観測の訂正、期間終端、始点違い、再読込み失敗と新しい許可範囲での再開も含む。
- これは条件を列挙した反例検査。実際の再発の頻度、原因同定の精度、PR の抑止率や業務の成功率は推定できない。

## 呼出条件

[EvidenceQuery.swift](../Sources/TokiGraph/EvidenceQuery.swift) の組込専用関数を使う。次の例はホストが許可した文書辺 a と b が同じ発生を裏付け、c が別の発生を裏付ける場合。入力と対応表は同一の正本から用意する。

```swift
let a = EvidenceQuery.Occurrence(causeId: "C", versionId: "1", occurrenceId: "A")
let b = EvidenceQuery.Occurrence(causeId: "C", versionId: "1", occurrenceId: "B")
let groups = try EvidenceQuery.occurrences(
    input, byDocumentEdge: ["a": a, "b": a, "c": b],
    snapshot: authorizedSnapshot, currentSnapshot: readCurrentSnapshot)
let count = groups.keys.filter { $0.causeId == "C" && $0.versionId == "1" }.count
```

1. ホストが現在の許可範囲を確定する。入力、対応表、原因情報、出典の各値に閲覧許可が必要。許可外を除き、範囲不明なら unknown、権限不明なら呼ばない。正本から現在値を読む関数は [E12 の6項目](design.md#分割中の更新と再開)を返す。閲覧世代は利用者に結び付け、再付与でも変える。評価前と返却前に読み直し、利用時の再確認はホストも行う。
2. 原因の同一性、対象の版、独立した発生の区切りはホストが確定する。各IDは1〜256バイトの空白なし印字可能ASCII。対象版は比較するサービスや成果物等の版。原本版 `sourceRevision` は辺と発生の対応を含む一貫した版。対応表は **文書辺のID** がキー。同一の辺を経由する複数の親は同じ発生を指す。訂正で対応が変われば別の辺IDを割り当て、旧辺の観測期間を閉じ、原本版を更新する。対応が未確定の可視経路は保留する。別版の表を現在の版として渡す誤りや原本の誤分類は検出できない。
3. 発生履歴を比較する場合は、発生したという事実が後にも有効な辺をホストが用意する。解消時に閉じる稼働中の事象だけを渡した場合、過去の通算再発数は得られない。時点別に同じ現在権限・原本版から評価し、比較の途中で更新があれば両結果を破棄する。時刻だけから因果順を決めない。
4. 1回の v1 の上限（1,024辺、64経路）と探索順を維持する。重複をまとめるのは探索後。グループ内は v1 の経路順を保ち、辞書のキー順は規定しない。空は許可された範囲に根拠がないことだけを示す。欠落・打切りは uncertain、使用するIDの不正は invalid、権限・始点の不一致は denied、版違いは stale。現在値取得の失敗も伝播させる。ホストが未検証として記録し、失効した結果を再利用しない。分割結果の集約や v1 の交換先での実行は今回の対象外。

## 接続方式

[現行の配布先](../Package.swift)は Swift と CLI。追加の照合は Swift 内の値と現在値を読む処理だけで完結する。以前の[同一プロセスでの二時点試験](apply-study.md#本体と交換の費用)の tiny では、型付き単独2回の中央値0.029 ms、符号化と上限確認を含む単独2回0.077 ms、検証と再評価を含む交換2回0.359 ms。既存経路で変換・検査の比重を示す値で、今回の関数、N-API、C ABI の速度には換算しない。

- **N-API は見送り**。[Node-API](https://nodejs.org/api/n-api.html) の ABI 安定性には Node.js 利用者がいる場合に価値がある。本製品に Node.js を必須とする呼出先はない。文字列・配列・エラー変換とバッファの寿命管理、対応環境ごとの配布が加わる。
- **C ABI は見送り**。他言語から一括呼出しできる一方、[Swift の C 相互運用ガイド](https://www.swift.org/documentation/cxx-interop/safe-interop/)に沿った長さ・寿命の保証、所有と解放、現在権限の再読込み、異常終了時の影響範囲を検査する必要がある。現在の型付き呼出しでは不要。
- どちらも今回の単体では実測していない。共通計測は Suisui 側が担当する。実際のホストの需要と予算超過が確認されたら、同じ検査を残した変換込み p95、CPU、メモリと破損入力・取消時の挙動を比較する。未確認の速度改善を理由に境界検査を減らさない。

## 再現手順

macOS arm64、Apple Swift 6.4.4、Python 3.12.13 と[開発依存](../requirements-dev.txt)。リポジトリのルートで1ジョブ実行する。新規の集計先を使う。

```zsh
df -h /Volumes/Satechi
V=$(~/.local/bin/verify-tmp new) || exit 1
~/.local/bin/verify-tmp run "$V" /bin/zsh -eu <<'ZSH'
set -o pipefail
J="$VERIFY_TMP/target"
R="/Volumes/Satechi/Codex/Research/tokigraph-recurrence-${VERIFY_TMP:t}/results"
export HOME="$VERIFY_TMP/home" XDG_CACHE_HOME="$VERIFY_TMP/cache"
export DEVELOPER_DIR=/Applications/Xcode.app/Contents/Developer
export SDKROOT="$DEVELOPER_DIR/Platforms/MacOSX.platform/Developer/SDKs/MacOSX.sdk"
export CLANG_MODULE_CACHE_PATH="$J/clang" SWIFT_MODULECACHE_PATH="$J/swift" SWIFTPM_MODULECACHE_OVERRIDE="$J/swift"
mkdir -p "$HOME" "$XDG_CACHE_HOME" "$R"
make ci PYTHON=python3 JOBS=1 > "$VERIFY_LOGS/full.log" 2>&1
swiftc -swift-version 6 -j 1 -O -whole-module-optimization -parse-as-library \
  Sources/TokiGraph/{ProductWire,EvidenceQueryContract,EvidenceQuery}.swift \
  research/two-times/Recurrence.swift -o "$J/recurrence"
"$J/recurrence" | tee "$R/recurrence.json"
ZSH
```

CLI 5例は[共通の生成関数](../research/two-times/fixtures.py)で再生可能。`p=edge("p","R","T","thread")`、`a=edge("a","T","M1")`、`b=edge("b","T","M2")`、`c=edge("c","T","M3",knownFrom=CUT)` を使用。`frame(query([p,a,b,c]), FIRST, "multi")`、次に LAST で late。残り3例は LAST、maxEdges=3 で順に c.visible を false、c を除去、全件可視にする。同じ生成条件で release CLI の output を比較する。

今回の `make ci` は Swift 25件（追加6件）、Python 5件、適合10件、通信11件、有限検査2,508要求と972状態、配布物8項目を通過。探索自体は変更していない。実行領域 `v-45b366a57dc74ab1`、集計先 `/Volumes/Satechi/Codex/Research/tokigraph-recurrence-v-45b366a57dc74ab1/results/`。変更前CLIの応答は `before.json`、比較は `recurrence.json`、照合値は `manifest.json`。取込対象で変わるのは EvidenceQuery.swift のみ。Suisui の取込と統合試験は別に検査する。

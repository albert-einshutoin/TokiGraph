# E8　二つの時刻から更新の因果は分かるか

[設計判断](design.md#事実の時刻と更新の因果) · [採否と次の検査](roadmap.md#因果権限探索予算の判定) · [現行契約](contract.md#現行-v1-の読み方) · [再現手順](#再現手順)

2026-12-31 日本時間。**v1 で再現できるのは、指定された時点・版・可視範囲・上限での経路と根拠まで**。同じ資料を指す2本の辺が同じ秒から有効でも、一方が他方を訂正したのか、独立した通知なのかは分からない。資料の経路、更新の依存関係、処理時間を測るトレースの親子関係は、それぞれ別の主張を裏付ける。

## 原典と適用範囲

Suisui の共通調査を仮説として、指定8資料を [Swift カーネル](../Sources/TokiGraph/EvidenceQuery.swift)、[入力・出力の型](../Sources/TokiGraph/EvidenceQueryContract.swift)、[通信検査](../Sources/TokiGraph/ProductWire.swift) と照合した。以下の A01〜A08 は設計書・ロードマップと共通。論文の性能値を単体の測定値に含めない。

### A01

[Where Does Exactly-Once Live? v1](https://arxiv.org/abs/2609.29095v1) の [Proposition 1 と遅延確定の実験](https://arxiv.org/pdf/2609.29095v1#page=11) は、処理中の遅延に上限がないと読み戻しだけで重複と取りこぼしを同時に防げない条件を扱う。ここで採用するのは、観測で区別できない状態を同一の業務結論に結びつけない原則。今回の空回答対照は受信の根拠を扱う。書込みの冪等性や接続先の確定は検証していない。

### A02

[How Amazon Web Services Uses Formal Methods](https://www.amazon.science/publications/how-amazon-web-services-uses-formal-methods)（2015）の [抽象化の段階と障害・復旧の交錯例](https://cdn.amazon.science/67/f9/92733d574c11ba1a11bd08bfb8ae/how-amazon-web-services-uses-formal-methods.pdf#page=5) を参考に、処理順を誤った方式を明示し、正しい方式と同じ有限状態で比較した。今回は Python の列挙。TLA+・TLC の実行や無限状態の証明はしていない。[従来の Lean 検査](apply-study.md#索引と言語) も今回の因果モデルを証明するものではない。

### A03

[Can Agent Benchmarks Support Their Scores? v1](https://arxiv.org/abs/2605.10448v1) の [事前に固定する証拠と三値の集計](https://arxiv.org/pdf/2605.10448v1#page=4) を、特定の資料経路を支持する証拠の集計だけに転用した。入力の coverage は観測と探索の範囲を表す。個別の主張を支持できるかは、出典とその主張に依存する。TokiGraph の出力に評価ラベルは加えない。

### A04

[τ-bench v1](https://arxiv.org/abs/2406.12045v1) の [最終状態の照合と pass^k](https://arxiv.org/pdf/2406.12045v1#page=4) から、期待する状態を先に定め、複数回すべての一致を確認する考え方を採用した。ここで変えるのは入力順。確率的な独立試行ではないので、順列の全件一致を pass^k の推定値として扱わない。

### A05

[Lamport, Time, Clocks, and the Ordering of Events in a Distributed System](https://www.microsoft.com/en-us/research/wp-content/uploads/2014/03/time-clocks.pdf#page=3)（1978）の Clock Condition は、事象間に先行関係があれば論理時計が増加するという片方向の条件。逆は一般に成立しない。TokiGraph の有効時・観測時は論理時計の条件も課していない。因果の先行関係が分かっても、業務上の取消しや訂正の意味は別途確認を要する。

### A06

[Loom v1](https://arxiv.org/abs/2612.15709v1) が扱うのは [ワークフローのクリティカルパスと KV 転送期限](https://arxiv.org/pdf/2612.15709v1#page=2)。TokiGraph の辺は処理を実行する順番を表さない。訪問上限のある v1 の探索順は回答を左右する。ネットワーク制御は採用せず、分散処理の性能も測定していない。

### A07

[Google Dapper](https://research.google/pubs/dapper-a-large-scale-distributed-systems-tracing-infrastructure/)（2010）の共通ライブラリでの計測、標本抽出、[span と parent ID](https://static.googleusercontent.com/media/research.google.com/en//archive/papers/dapper-2010-1.pdf#page=3) を確認した。計測用の親が欠けても、元の資料や更新の不存在は導けない。ホストで計測を検討する際も、不可視の親を相関IDや件数に含めない。今回の模擬親参照は Dapper の実行結果ではない。

### A08

[SkillsBench v4](https://arxiv.org/abs/2602.12670v4) の [同じ課題に対する対比較](https://arxiv.org/pdf/2602.12670v4#page=9) に限って参考にした。正解と探索条件を固定し、不可視辺の有無だけを変えた。モデル・技能の品質評価は担当外で、原論文の改善幅を照会の改善幅に置き換えない。

## 現行 CLI の観測

各実行で2,508要求。入力は合成データ、v1 の JSON Lines で1プロセスに順番に渡した。要求文脈を固定し、復号後の回答を比較した。JSON のキー順、応答時間、メモリ、実際の権限変更は比較対象外。

### 順序逆転と同秒更新

- 水曜14:58有効、15:04初観測の資料辺を含む入力と、資料辺がない入力は、有効時・観測時とも15:00では両方とも complete で経路0件。観測時だけ15:04ちょうど、15:05に進めると前者で1件。旧辺の観測終了と新辺の観測開始を同じ時刻にするとその時刻には新辺のみが残った。有効終了ちょうどの辺も除外された。
- 親 a と、同じ資料 D を指す異なる出典 x、y を用意した。y を先に観測した場合はまず ay のみ、x の観測後は ax、ay の順。同じ秒に観測した場合は3辺の全6順列で ax、ay の順で一致し、上限1では ax と result_limit。これは辺ID順を使った結果。受信順で最後の資料辺だけを残してから照会する模擬方式は6順列すべてで根拠を1件失い、残る出典も x と y に分かれた。
- 各辺の有効開始と観測開始を14:58、15:00、15:04の3値から独立に選び、3⁴＝81設定で順方向と逆方向の計162要求を実行。有効時・観測時を15:05に固定するとすべて ax、ay だった。実際の同時書き込みや時計同期は行っていない。

**模擬した依存関係**　81設定の各々に、ホストだけが知る x→y、y→x、比較不能の3通りを仮定した。同じ v1 入力に区別のための情報はない。時計の大小をそのまま順序とする規則を、先行関係あり162通りと、比較不能81通りに分けて採点した。同値は推定を保留した。下表は構成した反例の内訳で、実利用の誤判定率ではない。

| 模擬規則 | 正順 | 逆順 | 先行ありで同値 | 比較不能に順序を付与 | 比較不能で同値 |
| --- | ---: | ---: | ---: | ---: | ---: |
| 有効開始 | 54 | 54 | 54 | 54 | 27 |
| 観測開始 | 54 | 54 | 54 | 54 | 27 |
| 有効開始、次に観測開始 | 72 | 72 | 18 | 72 | 9 |

### 可視性と探索予算

可視辺 a＝R→A、b＝R→B、c＝A→D、d＝B→D と、可視だが起点から届かない H→ORPHAN を固定した。根では a、b の順に訪問し、後入れ先出しで B、A を調べる。経路を資料IDだけで比較せず、辺IDと順序付きの出典、原本版、網羅性、理由まで手で定めた期待値と照合した。

| 訪問上限 | 入力 complete のときの期待結果 |
| --- | --- |
| 1、2 | 経路なし、edge_limit |
| 3 | bd、edge_limit |
| 4、件数1 | bd、result_limit |
| 4、件数2 | bd、ac の順に完走 |

- 訪問上限4種 × 件数上限2種 × 元の網羅性3種 × 4辺の24順列＝576基準。元が partial または unknown なら source_incomplete を維持した。各基準に①不可視の親 R→H、②不可視の A・B からの資料辺、③両方を追加した。**実回答差は0/1,728組**。深さ1も別に照合した。親が不可視ならそれだけを通る子は返らず、別の許可済み親が同じスレッドに届けばその経路は残った。
- **故障注入は模擬**。同じ順列・同じ上限で、不可視辺も先に訪問数を消費する規則にすると768/1,728組で回答が変わった。うち720組は経路欠落、48組は経路が同じで回答が変わった。最小例の一つは予算3で a、b、d を訪問できる状態に不可視の親を先頭追加する場合。誤方式では d に届かない。
- **成立条件**。coverage や sourceRevision まで変えれば回答も変わった。さらに不可視の親の出典 ref-0 を可視辺 c の evidenceRef に入れると ref-0 が返った。可視欄の内容を承認できるのはホスト。不可視辺の重複IDと不正期間は invalid、全1,025辺は limit、未定義の parentEventId は invalid だった。不正入力と上限超過を正当な投影の比較には含めない。

**証拠の読み方**　主張を「宣言された閲覧範囲内に、資料 D と経路 bd、出典 ref-b・ref-d がある」に固定した。24設定で順列を重複計上せず、d が不可視で ac だけを完走する対照を1件加えた。回答に一致する根拠があれば支持12件、complete で不在なら反証1件、未完で不在なら不明12件。証拠から許される成立割合は12/25〜24/25。恣意的に構成した25条件での例示で、信頼区間や製品成功率ではない。許可範囲外を含めた資料の未着、削除、実行結果には適用しない。

## 因果参照の有限モデル

**v1 にはない仮説**。公開可能な P と C の間に中間イベント H、K を置いた。直接参照候補は PH、PK、HK、HC、KC。各参照の不在・不可視・可視と、中間2イベントそれぞれの可視性を変え、3⁵×2²＝972通りを列挙した。実際の因果の真偽や時刻は生成せず、与えた依存関係のうち何を裏付け付きで開示できるかだけを比較した。

| 開示規則 | 観測した結果 |
| --- | --- |
| 現在の可視イベントと可視参照に限定してからたどる | 109通りで可視の P→C がある。全972通りで明示した3通りの経路の有無と一致 |
| 全体で到達可能性を計算してから P と C だけに絞る | 595通りで可視経路がないのに前後関係を提示。可視イベントと参照が同じ41群中24群で非公開部分により回答が変化 |
| C の直接親を無条件に示す | 729通りで非公開の直接参照を少なくとも1本含む |

P→H→C だけがあり H が非公開なら、P と C が見えるだけでは経路を開示できない。別に可視の P→K→C があればその根拠は示せる。根拠のない前後関係は不明にとどめる。欠落と非公開を区別する応答も設けない。このモデルに循環、複数組織での実認可、失効との競合、処理時間による差は含めていない。

## 再現手順

単体ルートで実行。macOS arm64、Xcode の SDK 27.3、Apple Swift 6.4.4、Python 3.13.5（標準ライブラリ）。[既存生成器](../research/two-times/compare.py) を使用。デバッグ用 CLI だけを単一ジョブでビルドした。処理速度は評価していない。カーネルの SHA-256 先頭は `fa3e90ddc34db48d`、適合例は `65ab810d88e7a3e1`。

run-id は `tokigraph-causal-20261231-c9d440f1`、検証領域は `v-d2e104d8c9d440f1`。集計は `/Volumes/Satechi/Codex/Research/tokigraph-causal-20261231-c9d440f1/results/` に保存した。初回の results.json に続き、誤った予算処理と可視経路の独立照合を加えて再実行した。上表は controls/results.json の集計。各実行を足し合わせていない。再実行時は新しい領域を使う。

```zsh
V=$(~/.local/bin/verify-tmp new) || exit 1
~/.local/bin/verify-tmp run "$V" /bin/zsh -eu <<'ZSH'
set -o pipefail
J="$VERIFY_TMP/target"
R="/Volumes/Satechi/Codex/Research/tokigraph-causal-${VERIFY_TMP:t}/results"
export HOME="$VERIFY_TMP/home" XDG_CACHE_HOME="$VERIFY_TMP/cache"
mkdir -p "$HOME" "$XDG_CACHE_HOME"
export DEVELOPER_DIR=/Applications/Xcode.app/Contents/Developer
export SDKROOT="$DEVELOPER_DIR/Platforms/MacOSX.platform/Developer/SDKs/MacOSX.sdk"
export CLANG_MODULE_CACHE_PATH="$J/clang" SWIFT_MODULECACHE_PATH="$J/swift" SWIFTPM_MODULECACHE_OVERRIDE="$J/swift"
swift build -c release --product tokigraph -j 1 --scratch-path "$J/spm" 2>&1 | tee "$VERIFY_LOGS/build.log"
mkdir -p "$R"
python3 -B research/two-times/check_evidence.py "$J/spm/release/tokigraph" "$R/results.json" 2>&1 | tee "$VERIFY_LOGS/controls.log"
ZSH
```

初回の文書内コードを[実行可能な検査](../research/two-times/check_evidence.py)に移した。現行の `make evidence` は release CLI で同じ入力と負の対照を照合し、集計だけを表示する。上の手順では新規ファイルに集計とハッシュを保存する。照会と有限モデルの結果を混ぜず、期待件数・反例数の変化も失敗にする。比較用の[合成入力](../research/two-times/fixtures.py)は以前の生成器から分離した。

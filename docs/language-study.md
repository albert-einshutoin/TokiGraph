# TokiGraph の実装言語と二時点探索の比較

現行の用途別判断は [E7 本体適用と再検査](apply-study.md) と [ロードマップ](roadmap.md#言語と探索方式の切替条件) を参照。以下の保留・未実測は当時の判断。

[設計](design.md#担当と連携) · [ロードマップ](roadmap.md#言語と探索方式の切替条件) · [既存の比較](references.md#e3-sqlite) · [再現手順](#再現手順)

2026-12-30 日本時間、調査識別子 `suisui-lang-20261230-1244`。合成データだけを使用。以下は E5 時点の記録。後続の [E6](shared-study.md) で前処理の共有、Bend 2 と MoonBit の実行、Lean 4 による予算と順序の検査を行った。

**判断**　Swift を v1 の参照実装・配布に維持する。変更候補の第一は、同じ許可済みの辺集合に対する二時点で前処理を共有する方法。Rust と C++ は探索部分の比較に残す。全体を移植する根拠は得られなかった。

- 1,024辺・64スレッドで、Swift の数値試作は走査32.833 μs、隣接索引を作って2回読むと8.209 μs。1,024辺・1スレッドでは1.375 μsと3.125 μsで逆転した。いずれも中央値。辺数だけで方式を選ばない。
- 同じ64スレッドで索引作成込みの中央値は C++ 7.208 μs、Rust 7.417 μs。現在の Swift 公開APIは2回で26.710 ms、型付きの探索単独は0.654 ms。別々の計測であり、数値試作の差をAPI全体の短縮量に換算しない。
- 通常の結合に返却上限を加えただけでは深さ2の216照会中20件で完全と誤判定した。訪問順を残す結合を比較に採用する。

## 言語ごとの採否

下記は今回の用途に限った判断。採用候補はすべて[共通の切替・撤回条件](roadmap.md#言語と探索方式の切替条件)にも従う。ソースの読解と手元の実行を分けた。

| 候補 | 今回の判断と一次資料 | 再検討または撤回の条件 |
| --- | --- | --- |
| Swift | **参照・配布を継続**。[現行探索と交換検証](../Sources/TokiGraph/EvidenceQuery.swift) は同一の評価を使える。[Package.swift](../Package.swift) の macOS 14 以上、Swift 6 のライブラリと CLI を維持する。[Array の容量確保・追加](https://github.com/swiftlang/swift/blob/swift-6.2-RELEASE/stdlib/public/core/Array.swift#L1082-L1222) は実装上の参考。読解版6.2と実測版6.4.4は異なる | 同じ検査を通る別実装が全体費用を継続的に下げたら再審査。現行版にも正確性の停止条件を適用 |
| Rust | **数値試作を採用、配布は保留**。[1.96.0 の Vec](https://github.com/rust-lang/rust/blob/ac68faa20c58cbccd01ee7208bf3b6e93a7d7f96/library/alloc/src/vec/mod.rs#L1003-L1026) で安全な添字処理を使い、試作に unsafe は不要だった。[macOS 対象](https://doc.rust-lang.org/stable/rustc/platform-support/apple-darwin.html) はある。[FFI](https://doc.rust-lang.org/nomicon/ffi.html) にはバッファの所有権と異常終了の扱いが加わる | まず独立CLIで完全なv1、変換、再照合を測る。静的リンクは寿命・解放・パニック境界と配布先ごとの再構築を検証できる場合だけ。異常終了を呼出側へ伝播する構成は見送る |
| C++ | **比較試作を採用、配布は保留**。幅広い入力で索引作成込みの中央値が小さかった。[libc++ 21 の at](https://github.com/llvm/llvm-project/blob/llvmorg-21.1.0/libcxx/include/__vector/vector.h#L413-L421) と [Swift との相互運用](https://www.swift.org/documentation/cxx-interop/) を参照。コンテナのコピー・参照寿命と例外の境界が増える。Apple 配布版とのソース同一性は未確認 | 独立CLIで全体の改善を確認してから、所有権を固定した連携を測る。検査器の違反、未処理例外、移植先での結果差があれば撤回 |
| Zig | **運用保留、未実測**。[0.15.2 の ArrayList](https://github.com/ziglang/zig/blob/0.15.2/lib/std/array_list.zig#L893-L907) はアロケータと確保失敗を明示する。[ReleaseSafe と ReleaseFast の検査差](https://ziglang.org/documentation/0.15.2/) がある | 固定版の ReleaseSafe で同じ試験を行い、容量上限・確保失敗を含めてメモリ削減が再現するときに検討。検査無効化を前提にしない |
| C | **新規の手書き探索を見送り**。小さな ABI は利点。自前で長さ、領域、整数演算、解放を管理する別経路を増やす便益が未確認。[Clang ASan](https://clang.llvm.org/docs/AddressSanitizer.html)・[UBSan](https://clang.llvm.org/docs/UndefinedBehaviorSanitizer.html) は動的検査。C単体は未実測。C実装の SQLite を使った値は SQL の比較 | 既存のCホストや厳しい配布サイズ制約が具体化し、境界検査込みで改善した場合だけ再評価。未定義動作や所有権不明なら停止 |
| Python と SQLite | **実験・独立照合に採用**。標準ライブラリで時刻と辺IDを変換し、[SQLite 結合の実行計画](https://www.sqlite.org/eqp.html) と [ORDER BY](https://www.sqlite.org/lang_select.html#orderby) を明示できる。Python変換の負担も別計測した | 本番での Python 依存追加は見送り。SQLite は版固定・索引再利用時に訪問上限と変換込みの利点を確認する。完全性や順序が揃わなければ照合用に限定 |

### Blood

**運用候補として評価し、現時点の配布は見送り。有限モデル検査は保留。** 対象は [anomalyco/blood](https://github.com/anomalyco/blood/tree/1147dfd94b430f32570260d816b2a4e47ca49df1) と [blood-lang.org](https://blood-lang.org/) の Blood。指定時の表記 Bloodm はこの候補を指す。同名の別処理系の説明や計測値は含めていない。

[固定版 README](https://github.com/anomalyco/blood/blob/1147dfd94b430f32570260d816b2a4e47ca49df1/README.md#L20-L65) ではネイティブと WebAssembly が対象。JSON生成とテスト時のサービス差し替えは、端末内で単体を検査する候補になる。一方、開発環境の記載は Apple Silicon・macOS 15 以上。現行配布条件の macOS 14 での成果物動作は未確認。1.0前の互換性保証がなく、[所有権検査に既知の不足](https://github.com/anomalyco/blood/blob/1147dfd94b430f32570260d816b2a4e47ca49df1/.github/SECURITY.md#L25-L30) がある。固定処理系を事前に用意し、ビルド中の自動取得を生じさせない再現性も必要。

**Blood の配布条件を確認した別試験（2026-12-30）**　Suisui で [v0.0.26 の設定](https://github.com/anomalyco/blood/blob/v0.0.26/docs/blood-defaults.md#macos-version)を検証した。macOS arm64 静的ライブラリの全21オブジェクトで、14.0 指定時の `minos` は15.0、14.4 指定時は14.4。現行の14.0下限を満たさない。旧 OS での動作は未検証。対象は Yomikaji の判断関数で、TokiGraph の性能は測っていない。訪問順と探索予算を保つかは別に検証する。 記録は Satechi の `Codex/Research/suisui-languages-20261230-zZAmpLd3/results/targets.txt`。

- **運用の再評価**　既知の不足への対応、保守する版の互換性方針、最低対象OSでのオフライン再構築を確認してから、隔離CLIで重複キー・整数表現・サイズ境界・失敗後の次行を含む v1 を検証する。全体の費用が下がり、版更新時の回帰を追えることを要求。互換性の破綻、未解決のメモリ問題、取得必須なら停止。
- **検査の再評価**　[Spec.try_explore](https://github.com/anomalyco/blood/blob/1147dfd94b430f32570260d816b2a4e47ca49df1/pkg/verify/space.blood#L183-L217) で小さな権限集合と訪問残数をモデル化できるかを試す。[判定型](https://github.com/anomalyco/blood/blob/1147dfd94b430f32570260d816b2a4e47ca49df1/pkg/verify/README.md#L25-L32) の Bounded・Sampled・Unknown を証明成功に数えない。処理系は未導入で、速度・証明とも未検証。

### Bend 2

**配布は見送り、順序と予算の証明候補として保留。** [旧 Bend2 の移転先](https://github.com/HigherOrderCO/Bend2) が指す [bendlang/bend の固定版](https://github.com/bendlang/bend/blob/6dda2093ab084e21529e1906b3d0e55b8b5ebe50/README.md#L221-L256) を確認した。旧 Bend 1 や HVM の結果を転用しない。固定版では JSON ライブラリがなく、文字列と数値の表現に制約がある。並列実行で分岐ごとに独立した上限を使えば、先に訪れた辺に予算を渡す規則が崩れる。

[Lean 上の Book.check](https://github.com/bendlang/bend/blob/6dda2093ab084e21529e1906b3d0e55b8b5ebe50/bend2/bendtt.lean#L1444-L1464) と `--verdict` の検査対象を区別する。E5 では処理系、Lean、GPU とも未実行。[E6](shared-study.md#証明の範囲) で逐次JSの差分試験と独立の Lean モデル検査を実施した。同じ可視辺から同じ順序の訪問列が得られること、構文解析・変換・バックエンドや実際の権限判定は未証明。

## 探索と完全性

[契約](contract.md#現行-v1-の読み方) と [評価関数](../Sources/TokiGraph/EvidenceQuery.swift#L10-L60) を基準にした。成否、経路順、資料ID、辺ID、出典、網羅性、理由が一致することを優先する。

1. **順序**　すべての辺でIDの一意性と期間を検査してから不可視辺を除く。可視辺のID昇順で起点を訪問し、スレッドは後入れ先出し、各スレッド内の辺はID昇順。型や期間が合わない可視辺も訪問を消費する。件数上限ちょうどでは打ち切らず、次の該当経路を見たときに打ち切る。入力が部分・不明なら元の理由を保つ。
2. **走査と索引**　各始点で可視辺配列を走査する方式と、[圧縮行形式（CSR）](https://www.boost.org/doc/libs/1_85_0/libs/graph/doc/compressed_sparse_row.html) で始点別に行番号を並べる方式を比較した。[Boost の件数集計と配置](https://github.com/boostorg/graph/blob/boost-1.85.0/include/boost/graph/detail/compressed_sparse_row_struct.hpp#L130-L151) を参考にした。Boost は未導入。昇順の入力を前から詰めれば各始点の順序が保たれる。索引の構築は頂点数＋辺数に比例し、検索時は該当始点の列だけを読む。走査が別の始点を読み飛ばす費用は論理上の訪問数には出ない。
3. **結合**　有効な行だけを結合すると、訪問済みの不一致行を数えられない。[通常の結合](../research/two-times/compare.py) に順序・返却上限・次の1件の検査を加えた[対照](../research/two-times/audit.py)では、深さ2の216照会で応答差148件、経路差144件、誤った完全判定20件。[訪問順を残す結合](../research/two-times/visits.py) は起点の行と該当スレッドの全候補を `UNION ALL` で並べ、訪問上限＋1行までを順番に判定する。深さ1を含む432照会で差0件。SQL 内部の整列や中間行生成量はこの上限で保証されない。共有スレッドが多い場合の費用も未測定。
4. **反例**　起点からの最初の5辺に別種の辺と有効終了済みの辺を混ぜる。予算5では有効な資料が存在しても次の訪問で打切りとなる。同じスレッドへの別辺も残す。資料IDで重複排除すると432照会中48件で返せた経路を失う。集合だけの比較では交換検証を満たさない。

### 試験範囲

- 配布の[適合例10件](../contracts/v1/cases.json)は Swift CLI で一致。正常7件と、深さ2種×訪問上限6種×返却上限3種×網羅性3種×不可視辺有無2種の216組、性能用6組を合わせ、**229組・458時点分**で各言語の走査・CSRの結果が一致した。適合例は両時点に同じ時刻を指定した。不可視辺あり・なしの108組で応答差0件。数値試作の走査とCSRは内部でも直接照合した。
- 有効終了と開始が等しい辺や重複IDを含む不正3件と、追加の1,025辺は Swift と共通変換で拒否。試作本体は正規化済みの試験入力だけを扱う。公開用の復号器は持たない。重複キー、無効なUTF-8、通信障害などの通信試験一式は今回の測定に含まない。
- [実装内の再照合試験](../research/two-times/stages.swift) では性能用12応答に対して、経路の末尾削除、出典差替え、旧 `restricted` への変更、複数経路の逆順化を適用し、計44件を `denied` として拒否した。交換ポート全体の試験は別。C++ の ASan・UBSan 有効版で229組を照合し、診断なし、通常版と出力一致。試作に実データ・外部サービス・永続ストアは使っていない。実権限の競合や時間差による推測は未検証。

## 計測結果

Swift 6.4.4、rustc 1.96.0、Apple Clang 21.0.0、Python 3.13.5、SQLite 3.54.0、macOS 27.0 arm64。1ジョブずつ実行した。ほかの製品が並行作業中で、CPU占有・温度・電力は固定していない。短い実測を対象に、表は **p50 / p95**（昇順で切上げ順位）。個別の分位点は加算しない。初回起動、配布先の差、100万辺の索引性能は評価外。

### 入力

有効時を15:00に固定、観測時は15:00と15:05。性能用は全辺可視・入力完全、深さ2、訪問1,024、返却64。各スレッドの先頭資料は両時点で有効、次は14:58有効・15:04初観測、以降は15:00に有効終了。資料IDをスレッド間で共有し、出典は別々にした。入力は生成順の逆。正当な不可視辺と打切り理由の組合せは別の正確性試験で扱う。

| 略称 | 総辺数 | スレッド数 | 各スレッドの資料辺 | 起点から届かない辺 | 結果件数（前→後） |
| --- | ---: | ---: | ---: | ---: | --- |
| tiny | 8 | 1 | 2 | 5 | 1→2 |
| sparse | 256 | 1 | 8 | 247 | 1→2 |
| hub | 256 | 1 | 255 | 0 | 1→2 |
| wide | 256 | 32 | 7 | 0 | 32→64 |
| sparse-max | 1,024 | 1 | 8 | 1,015 | 1→2 |
| wide-max | 1,024 | 64 | 15 | 0 | 64→64、後だけ `partial/result_limit` |

### 同じ数値表現での言語差と方式差

単位 μs、1回は二時点の組。各言語3バッチ、各条件で12組予熱後80組、計240組。言語の開始順をバッチごとに回し、走査と索引の先後も交替した。両時点の探索結果を毎回照合した。CSRは組ごとに一度作り、二時点で同じものを使う。合計は各組の作成と探索を足してから集計。最終列は3バッチ別の合計中央値の最小〜最大。

[Swift](../research/two-times/pair.swift)・[Rust](../research/two-times/pair.rs)・[C++](../research/two-times/pair.cpp) に同じID順の行を渡した。頂点と時刻は整数に変換し、半開区間を判定する。行番号から2辺・2出典を再構成する。開始前の正規化、テキスト転送・復号、終了後の行番号からの復元や照合はこの表に含まない。配列確保・解放の時点と境界検査は処理系ごとに異なる。1 μs 未満は時計の分解能と呼び出し費の影響が大きい。

| 入力 | 言語 | 走査 | CSR作成 | CSR探索 | CSR合計 | 合計の中央値幅 |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| tiny | Swift | 0.250 / 0.292 | 0.167 / 0.209 | 0.292 / 0.375 | 0.459 / 0.542 | 0.459–0.500 |
|  | Rust | 0.208 / 0.209 | 0.083 / 0.125 | 0.208 / 0.250 | 0.250 / 0.333 | 0.250–0.250 |
|  | C++ | 0.250 / 0.292 | 0.083 / 0.125 | 0.209 / 0.250 | 0.292 / 0.375 | 0.250–0.333 |
| sparse | Swift | 0.584 / 0.667 | 0.833 / 0.875 | 0.333 / 0.375 | 1.166 / 1.209 | 1.166–1.167 |
|  | Rust | 0.750 / 0.834 | 0.833 / 0.917 | 0.209 / 0.375 | 1.083 / 1.417 | 1.042–1.083 |
|  | C++ | 1.041 / 1.083 | 0.417 / 0.459 | 0.208 / 0.250 | 0.625 / 0.708 | 0.625–0.666 |
| hub | Swift | 0.959 / 1.084 | 1.250 / 1.291 | 1.084 / 1.167 | 2.333 / 2.417 | 2.333–2.334 |
|  | Rust | 1.083 / 2.000 | 1.500 / 2.000 | 0.875 / 1.917 | 2.375 / 4.000 | 2.375–2.375 |
|  | C++ | 1.334 / 2.375 | 1.084 / 1.292 | 0.875 / 1.917 | 1.959 / 3.209 | 1.958–2.000 |
| wide | Swift | 7.500 / 8.583 | 1.166 / 1.292 | 1.917 / 2.250 | 3.083 / 3.500 | 3.042–3.125 |
|  | Rust | 11.250 / 26.709 | 1.083 / 1.333 | 1.750 / 4.250 | 2.792 / 5.625 | 2.792–2.792 |
|  | C++ | 15.375 / 22.000 | 1.042 / 1.084 | 1.584 / 1.916 | 2.625 / 2.916 | 2.584–2.667 |
| sparse-max | Swift | 1.375 / 1.875 | 2.792 / 3.292 | 0.333 / 0.459 | 3.125 / 3.792 | 3.084–3.166 |
|  | Rust | 2.334 / 4.583 | 3.167 / 6.125 | 0.250 / 0.542 | 3.417 / 6.625 | 3.375–3.583 |
|  | C++ | 3.375 / 3.500 | 1.334 / 1.459 | 0.250 / 0.292 | 1.584 / 1.750 | 1.583–1.625 |
| wide-max | Swift | 32.833 / 60.084 | 4.250 / 8.041 | 3.958 / 9.584 | 8.209 / 17.666 | 8.167–8.334 |
|  | Rust | 57.959 / 118.375 | 4.000 / 6.333 | 3.459 / 8.666 | 7.417 / 14.625 | 7.375–7.542 |
|  | C++ | 81.375 / 126.208 | 3.916 / 4.583 | 3.333 / 8.333 | 7.208 / 12.959 | 7.125–7.250 |

**解釈**　tiny と hub は3言語とも走査の中央値が低く、wide と wide-max は CSR 作成込みが低い。sparse 系では言語によって逆転する。起点候補数、共有できる照会回数、到達しない辺数が重要。自動で方式を切り替える固定閾値は設けない。入力を数値化する費用を含め、実際の分布で再測定する。

### v1 と変換費

単位 ms、1回は二時点の組。CLI は常駐プロセスで、事前作成した2要求を順に送り、応答JSONの読取・復号までを測定した。Swift の組み込み計測は別ビルドで、公開関数と各処理を独立に呼んだ。各3組予熱後24組。入力検査は型付きの `validateInput`、探索は `evaluate`、交換検査は `verify` の再計算。公開関数とCLI通常経路は交換検査を行わない。組み込みAPIの時間から各列を引いて通信費を推定しない。

最終列は Python で全辺を整列し、ID重複と期間を検査し、可視辺を選択し、頂点・時刻を連番化する時間（12組予熱後80組）。試作の数値配列への変換例で、Swift連携費の見積もりには使わない。

| 入力 | 要求バイト合計 | CLI往復 | Product.respond | 入力検査 | 探索 | 交換検査 | Python変換 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| tiny | 3370 | 0.344 / 0.523 | 0.256 / 0.319 | 0.029 / 0.037 | 0.006 / 0.008 | 0.005 / 0.007 | 0.008 / 0.008 |
| sparse | 90054 | 8.248 / 9.873 | 5.940 / 6.975 | 0.696 / 0.835 | 0.121 / 0.138 | 0.107 / 0.131 | 0.218 / 0.384 |
| hub | 111268 | 9.720 / 11.496 | 6.932 / 7.420 | 1.096 / 1.340 | 0.097 / 0.162 | 0.088 / 0.146 | 0.230 / 0.400 |
| wide | 104002 | 9.792 / 11.207 | 6.564 / 7.521 | 0.879 / 1.031 | 0.197 / 0.255 | 0.193 / 0.280 | 0.227 / 0.342 |
| sparse-max | 358952 | 30.252 / 34.645 | 22.677 / 24.040 | 2.710 / 2.954 | 0.444 / 0.550 | 0.421 / 0.519 | 0.878 / 1.129 |
| wide-max | 429226 | 36.819 / 40.028 | 26.710 / 27.763 | 3.813 / 4.118 | 0.654 / 0.764 | 0.643 / 0.778 | 0.944 / 1.281 |

### SQLite の結合

単位 μs、12組予熱後80組。各回でメモリDBの作成・全辺投入・始点と関係型の索引作成を測り、同じDBで二時点を検索。どちらも数値化後。通常版は全行取得まで、訪問順版は Python での予算・停止理由の判定まで含む。[E3](references.md#e3-sqlite) と入力・取得順・タイマー範囲が異なる。通常版の数値をそのまま v1 と同等な方式の性能には使えない。

| 入力 | 通常版作成 | 通常版検索 | 訪問順版作成 | 訪問順版検索 |
| --- | ---: | ---: | ---: | ---: |
| tiny | 39.250 / 98.166 | 13.709 / 28.375 | 40.000 / 45.083 | 47.000 / 56.291 |
| sparse | 184.583 / 339.125 | 17.583 / 48.416 | 173.833 / 229.208 | 54.417 / 111.958 |
| hub | 203.041 / 460.583 | 43.584 / 120.417 | 178.833 / 230.541 | 239.250 / 305.666 |
| wide | 195.458 / 282.584 | 71.584 / 121.209 | 179.667 / 216.375 | 280.000 / 329.291 |
| sparse-max | 635.125 / 805.500 | 25.625 / 58.041 | 608.208 / 749.125 | 57.958 / 108.917 |
| wide-max | 685.000 / 909.791 | 189.917 / 254.792 | 617.959 / 703.708 | 995.708 / 1074.584 |

### 配布と資源

| プログラム | 実行ファイル bytes | 実行時最大RSS bytes | ビルド実時間 s |
| --- | ---: | ---: | ---: |
| 現行 Swift CLI | 267800 | 12713984 | 17.90＋0.34 |
| Swift 数値試作 | 78824 | 4194304 | 1.00 |
| Rust 数値試作 | 487592 | 2637824 | 1.37 |
| C++ 数値試作 | 38352 | 2211840 | 0.69 |

`/usr/bin/time -l` で子プロセスを観測し、数値試作は3回の最大値。CLI は別の処理範囲。ビルドは各1回、Swift の試作は既存のモジュールキャッシュを使用した。実行ファイルはランタイム、署名、同梱ライブラリを加えた配布物の容量ではない。計測プロセスのブロック出力は0。書込みが決して起きないことの証明には使わない。製品から各試作への依存はない。

## 再現手順

記録は `/Volumes/Satechi/Codex/Research/suisui-lang-20261230-1244-tokigraph-85884958/results/`。専用検証領域は `/Volumes/Satechi/Codex/Verify/v-5df9283685884958`。引き続き参照する実測データを検証領域から分離した。前提はリポジトリのルート、Satechi、`verify-tmp`、上記処理系。処理系やパッケージの取得はない。入力と試作の版が異なれば別測定にする。

| 記録 | SHA-256 先頭16桁 | 内訳 |
| --- | --- | --- |
| `measurements.json` | `d70da32a7d8d36cf` | 版、ファイルハッシュ、CLI・変換・通常結合・各試作の時間列（ns）、応答差と資源 |
| `audit.json` | `ede9424db774a0d7` | 通常結合の誤り、入力検査・探索・交換検査・公開関数の順の時間列（ns） |
| `visits.json` | `e837e56cfbed71bb` | 訪問順結合の一致数、作成・検索の時間列（ns） |
| `resources.json` | `b2e5209cbb01975a` | 試作全ファイルのハッシュ、ビルド・実行ログ、検査付きC++の照合数 |

測定時の SHA-256 先頭は `EvidenceQuery.swift` が `7118972b7c1d9b75`、`ProductWire.swift` が `565d29ef23ef25ed`、適合例が `65ab810d88e7a3e1`、スキーマが `899d5740b37ccbb4`。次は再実行用のコマンド。新規結果フォルダを使い、再実行時は新たな検証単位を作る。試作は固定入力の生成器専用で、外部データを渡さない。

```sh
V=$(~/.local/bin/verify-tmp new) || exit 1
printf '%s\n' "$V"
~/.local/bin/verify-tmp run "$V" /bin/zsh -eu <<'SH'
set -o pipefail
J=$(mktemp -d "$VERIFY_TMP/tmp/job.XXXXXXXX")
D=research/two-times
R=/Volumes/Satechi/Codex/Research/suisui-lang-20261230-1244-tokigraph-${VERIFY_TMP##*-}/results
L=$VERIFY_LOGS
{
  sw_vers
  uname -m
  swiftc --version
  rustc --version --verbose
  clang++ --version
  python3 -B -c 'import sys,sqlite3; print(sys.version,sqlite3.sqlite_version)'
  shasum -a 256 Sources/TokiGraph/*.swift Sources/TokiGraphCLI/*.swift contracts/v1/*.json
} > "$L/versions.log"
opts=(-swift-version 6 -O -j 1 -module-cache-path "$J/cache")
/usr/bin/time -l swiftc "${opts[@]}" -module-name TokiGraph -emit-module -emit-module-path "$J/TokiGraph.swiftmodule" -emit-library -static -o "$J/libTokiGraph.a" Sources/TokiGraph/*.swift 2>"$L/swift-build.log"
/usr/bin/time -l swiftc "${opts[@]}" -I "$J" -L "$J" -lTokiGraph Sources/TokiGraphCLI/main.swift -o "$J/tokigraph" 2>>"$L/swift-build.log"
/usr/bin/time -l swiftc "${opts[@]}" "$D/pair.swift" -o "$J/swift" 2>"$L/swift-pair.log"
/usr/bin/time -l rustc -C codegen-units=1 -C opt-level=3 --edition 2021 "$D/pair.rs" -o "$J/rust" 2>"$L/rust.log"
/usr/bin/time -l clang++ -O3 -std=c++20 -Wall -Wextra -Werror "$D/pair.cpp" -o "$J/cpp" 2>"$L/cpp.log"
python3 -B "$D/compare.py" "$J" "$R" | tee "$L/compare.log"
swiftc "${opts[@]}" -parse-as-library Sources/TokiGraph/*.swift "$D/stages.swift" -o "$J/stages"
python3 -B "$D/audit.py" "$J" "$R" | tee "$L/audit.log"
python3 -B "$D/visits.py" "$J" "$R" | tee "$L/visits.log"
clang++ -std=c++20 -O1 -fsanitize=address,undefined -fno-sanitize-recover=all -fno-omit-frame-pointer research/two-times/pair.cpp -o "$J/checked-cpp"
python3 -B - "$J" "$R" <<'PY'
import sys,subprocess,json,hashlib,os
from pathlib import Path
sys.path.insert(0,'research/two-times')
from compare import BIN, matrix,graphs,CASES,LAST,normalize,encode,LOGS
good=[(c['input'],c['input']['knownAt']) for c in CASES if 'error' not in c]
inputs=good+[(q,LAST) for q in matrix()]+[(q,LAST) for _,q in graphs()]
payload=''.join(encode(normalize(q,k),0) for q,k in inputs).encode()
def run(name):
    p=subprocess.run([BIN/name],input=payload,timeout=10,check=True,capture_output=True)
    assert not p.stderr,p.stderr[:200]
    return p.stdout
assert run("checked-cpp")==run("cpp")
print('sanitized pairs:',len(inputs))
summary=dict(sanitized_pairs=len(inputs), build={p.name:p.read_text().splitlines() for p in LOGS.glob("*.log") if p.stem in ("swift-build","swift-pair","cpp","rust")},process={p.name:p.read_text().splitlines() for p in LOGS.glob("*.time")},digests={str(p):hashlib.sha256(p.read_bytes()).hexdigest() for p in Path("research/two-times").iterdir() if p.is_file()})
with (Path(sys.argv[2])/"resources.json").open("x") as f:json.dump(summary,f,indent=2)
PY
SH
```

上記では [compare.py](../research/two-times/compare.py) が試験用の整数列を生成する。保存した時間列と [audit.py](../research/two-times/audit.py)・[visits.py](../research/two-times/visits.py) の判定を確認する。全プロセス終了後、専用領域にソース、秘密、継続利用するものがなく全体を退避できる場合のみ `~/.local/bin/verify-tmp finish "$V"` を実行する。

# E7　二時点照会の本体適用と再検査

[設計](design.md#担当と連携) · [採否と再開条件](roadmap.md#言語と探索方式の切替条件) · [前回の共有試作](shared-study.md) · [再検査](#再検査)

2026-12-30 日本時間、`suisui-apply-20261230-1707`。TokiGraph 単体の合成入力だけを使用した。**Swift の型付き二時点照会を本体に採用**。同一スナップショットの前処理だけを共有する。辞書索引を維持し、公開操作と他言語の本番依存は増やさない。

## 実装範囲

[EvidenceQuery.swift](../Sources/TokiGraph/EvidenceQuery.swift) の内部関数は `static func evaluatePair(_ input: Input, knownAt second: String) throws -> (Output, Output)`。同一モジュール内で呼び出す。第二の入力オブジェクトを外から受け取らず、最初の入力の観測時だけを差し替える。結果の順番は呼出側の指定順で、逆順も同時刻も許す。入力、追加時刻、両方の出力を検査する。

1. `validateInput` で元の入力全体を検査し、追加時刻を同じ UTC 秒の検査に通す。
2. `visibleIndex` で辺ID順に整列し、不可視辺も重複・期間の検査対象とする。辞書には可視辺だけを入れる。構築は関数内の1回。要求をまたぐ共有は行わない。
3. 単独照会と同じ `walk` を各観測時に実行する。経路スタック、訪問数、件数、網羅性は各回で初期化する。型・期間・循環で不適格な可視辺も訪問に含める。開始を含み終了を除く。
4. 両出力が型検査に通ったときだけ組を返す。入力不正や上限違反を空回答に変換しない。探索打切りや網羅性不明は各回答に保持する。

**境界**　内部関数はホストの主体・業務・範囲・権限世代・版の確認、要求ID、入出力バイト上限、公開直前の再確認を代替しない。ホストは同一の許可済み入力を用意し、途中で変更があれば両結果を破棄する。外部の利用者は引き続き [v1](contract.md) を2回使用する。交換は [ProductPort](../Sources/TokiGraph/ProductWire.swift) で応答を個別に再評価する。Suisui の取込・実権限・外部通信は今回の検査外。

## 一致と拒否

- [XCTest](../Tests/TokiGraphTests/EvidencePairTests.swift) と既存公開API試験の計6件を実行した。同時刻、逆順、訂正境界と出典の交代、終了済みの有効期間、同一資料への複数経路、ちょうど予算内と次の1辺、不可視辺、入力不正、部分・不明を検査。交換応答で別時点へのすり替え、順序変更、出典変更、偽の打切りの4件をすべて拒否した。release ビルド、[verify.py](../verify.py) の適合例10件・通信検査11件が成功。
- [生成・照合](../research/shared/run.py) は有効な適合例7組、条件の直積216組、境界9組、乱数種1707の192組（半数が観測時逆順）、性能用9組の **433組・866照会**。Swift CLI と独立列挙を照合した。内部関数、単独照会、サイズ検査を加えた両方式、公開関数、実際の交換ポートが同じ回答を返した。Swift・Rust・C++ の数値走査と順序保存 CSR、MoonBit・Bend 2 の走査も有効出力に差がなかった。数値版は辺番号から対象・経路・出典を復元し、入力の網羅性と版をホストで反映する。
- 独立列挙で完走313、深さ268、訪問上限227、結果上限58。うち358件の打切りでは入力が partial / unknown のため、元の理由を優先した。数値化前の不正な7組は Swift の内部関数と v1 で拒否した。数値版には渡していない。
- [模擬ホスト](../research/shared/Share.swift) では範囲・仕事・要求版・原本版・権限世代の5項目を処理開始時、入力符号化後、二時点評価後、応答符号化後で各1項目変更し、20件すべて拒否した。実際の競合時の原子性を保証する検査ではない。

## 本体と交換の費用

表は修正後の `checked/` の結果。各列は二時点1組の **中央値 / p95、ms**。各負荷で3回予熱後20回、6方式の開始順を巡回した。分位点は昇順の切上げ順位。軽量な数値版は別表。プロセス間通信と実際の権限取得は含まない。

- 型付きの2列は、各入力と出力を検査して単独評価を2回行う場合と、内部関数1回を比べる。
- 上限付きの2列は双方で同じ2要求と2応答を符号化し、バイト上限、文脈、模擬ホストの再確認を計上する。外から届いた別々の要求を合成する機能はない。
- 公開列は生成済み JSON に `Product.respond` を2回呼ぶ。交換列は `ProductPort(exchange: { Product.respond($0) })` を2回使い、送信前の検査、応答復号・再評価まで含める。全方式で結果を読み戻して照合する。交換列は現行経路の費用であり、二時点の一括交換を実装した値ではない。

| 負荷 | 型付き単独×2 | 型付き共有 | 上限付き単独×2 | 上限付き共有 | 公開×2 | 交換×2 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| tiny | 0.029 / 0.039 | 0.015 / 0.017 | 0.077 / 0.118 | 0.064 / 0.084 | 0.244 / 0.381 | 0.359 / 0.478 |
| sparse | 0.775 / 0.840 | 0.392 / 0.536 | 1.773 / 2.053 | 1.333 / 1.502 | 5.809 / 6.226 | 7.591 / 8.109 |
| hub | 1.077 / 1.242 | 0.521 / 0.595 | 2.073 / 2.318 | 1.625 / 1.945 | 6.714 / 6.975 | 8.901 / 9.280 |
| wide | 1.109 / 1.376 | 0.541 / 0.674 | 2.237 / 2.460 | 1.657 / 2.007 | 6.630 / 7.176 | 9.583 / 10.672 |
| sparse-max | 3.169 / 3.423 | 1.553 / 1.746 | 6.908 / 7.309 | 5.336 / 5.687 | 23.131 / 24.215 | 30.414 / 31.500 |
| wide-max | 4.736 / 5.455 | 2.423 / 3.098 | 8.995 / 10.802 | 6.610 / 7.875 | 27.532 / 31.734 | 37.921 / 44.122 |
| early | 5.190 / 9.044 | 2.394 / 4.057 | 9.235 / 14.940 | 6.787 / 12.133 | 30.349 / 49.592 | 40.541 / 59.671 |
| hidden | 4.711 / 5.609 | 2.534 / 3.006 | 9.410 / 11.777 | 6.979 / 8.992 | 29.448 / 33.680 | 38.634 / 43.226 |
| parallel | 4.665 / 5.198 | 2.332 / 2.885 | 9.006 / 10.124 | 6.693 / 8.197 | 28.187 / 30.631 | 36.575 / 42.416 |

従来の [6負荷](shared-study.md#比較の前提) に、wide-max と同じ1,024辺で訪問4の early、可視576辺の hidden、64本の親辺すべてが同じスレッドに向く parallel を追加。初回の wide-max は上限付き単独12.341 ms、共有8.782 ms、修正後は8.995 ms、6.610 ms（中央値）。2回とも9負荷で共有の中央値が低かった。並行負荷やキャッシュを制御していない。異なる試行間の差を仕様改善の効果と見なさない。

## 索引と言語

左の数値3列は二時点1組の **走査 / 共有 CSR の中央値、μs**。右の2列は **全走査の中央値 / p95、μs**。Swift 数値版は既存の単発試作で予熱12・採用80。Rust・C++ は予熱12・採用30のバッチ。MoonBit と Bend 2 は同じ Node で順序を交替し、3プロセスで各予熱12・採用32バッチ。tiny は256組、wide-max は4組、その他の可視1,024辺は16組、残りは32組。バッチ標本は経過時間を組数で割ったもの。全方式で数値変換前の型検査・出典復元は別。異なる計時方法の処理系ランキングには使わない。

| 負荷 | 可視辺 | Swift 数値 | Rust | C++ | MoonBit Wasm GC | Bend 2 JS |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| tiny | 8 | 0.500 / 0.958 | 0.130 / 0.185 | 0.116 / 0.151 | 0.153 / 0.313 | 0.347 / 0.823 |
| sparse | 256 | 0.583 / 1.125 | 0.681 / 0.964 | 0.697 / 0.547 | 0.824 / 1.637 | 3.544 / 6.478 |
| hub | 256 | 0.958 / 2.333 | 0.995 / 2.289 | 1.150 / 1.893 | 2.021 / 3.255 | 4.207 / 6.602 |
| wide | 256 | 7.708 / 3.125 | 11.822 / 2.729 | 11.387 / 2.482 | 14.533 / 19.431 | 59.688 / 74.962 |
| sparse-max | 1024 | 1.375 / 3.167 | 2.255 / 3.505 | 2.463 / 1.609 | 2.792 / 4.667 | 13.831 / 21.568 |
| wide-max | 1024 | 32.959 / 8.083 | 57.959 / 7.125 | 59.021 / 6.896 | 73.750 / 110.209 | 360.844 / 478.552 |
| early | 1024 | 0.750 / 4.417 | 1.104 / 4.724 | 1.099 / 4.005 | 1.318 / 1.958 | 6.469 / 9.615 |
| hidden | 576 | 26.041 / 5.459 | 52.214 / 5.232 | 44.930 / 4.668 | 57.594 / 66.401 | 255.122 / 302.565 |
| parallel | 1024 | 30.000 / 8.125 | 56.802 / 7.260 | 56.794 / 6.833 | 73.083 / 83.560 | 356.690 / 394.354 |

- **辞書を維持**。多分岐と同一スレッドの反復では CSR が有効だが、同じ辺数の early では3言語とも走査が速い。辞書との比較には整数化と出典復元まで必要で、CSR による全体改善は未確認。全走査・CSR は比較用に継続し、移植と自動切替は今回見送る。
- **MoonBit** は Wasm GC の差分試験専用。インスタンスごとの分離、配列上限のトラップ、空回答の初期化を確認した。初回は1経路の後で空入力を実行すると件数0でも `read(3)` が以前の辺番号1を返した。通常の呼出側は件数分だけ読んでいた。[読出し関数](../research/shared/pair.mbt) を修正し、現在の範囲外は負値を返す。[回帰検査](../research/shared/measure.mjs) で負添字と残存欄の両方を拒否した。領域の物理消去、外部入力の受入れや処理中断は対象外。実行環境と転送を含む運用採用は見送る。
- **Bend 2** は [探索定義](../research/shared/Pair.bend) の逐次JS差分試験と `--verdict` の定義再検査に採用。固定版の [CLI](https://github.com/bendlang/bend/blob/6dda2093ab084e21529e1906b3d0e55b8b5ebe50/bend2/main.ts) と BendTT で `ALL PROOFS CHECK` を確認した。業務規則を表す命題や JS 翻訳後の同値性を証明した結果ではない。多分岐の費用もあり本番は見送る。旧 Bend、HVM、GPU の数値は用いていない。
- **Lean 4** を規則検査に採用。[既存5定理](shared-study.md#証明の範囲) に、可視辺グループが元の順序での走査に等しい `stable_groups`、可視辺列が同じならグループも等しい `projected`、同一グループから2組の適格条件で探索した結果が走査と一致する `shared_pair` を追加した。[検査](../research/shared/check_rules.py) は8定理の `#print axioms` を照合する。依存は標準の propext、Classical.choice、Quot.sound の範囲。未訪問辺がある予算0を完走とする変更と、順序を反転する変更を棄却した。入力はID順、辺の適格性は述語として与える。具体的な辞書・CSRの内部配置、時刻解析、ホストの認可、実装への翻訳は未証明。

## 有限試験

[Blood](../research/finite/visits.blood) と [Zig](../research/finite/visits.zig) で不可視・不一致・該当・深さ制限の4事象を長さ4で列挙した。各256通りに初期訪問予算0〜4と結果上限0〜4を掛け、停止理由・残予算・経路数を [先に不可視を除き接頭部分を調べる Python](../research/finite/check.py) と照合した。各6,400件で差0。完走729、深さ2,681、訪問2,424、結果566。予算0と件数0は途中状態の試験であり、v1 の合法入力を拡張しない。経路の順序や実グラフの探索全体の検証は含まない。

- **Blood** は anomalyco/blood 0.0.26 をオフライン実行した。[配布対象の設定](https://raw.githubusercontent.com/anomalyco/blood/v0.0.26/docs/blood-defaults.md#macos-version) は14.4未満の指定を既定15.0に戻す。既存の [別製品の静的ライブラリ測定](language-study.md#blood) とも整合する。今回のスクリプト実行で最低OSは測っていない。現行の macOS 14.0 を保つため本体利用は見送る。[verify の探索・判定](https://raw.githubusercontent.com/anomalyco/blood/v0.0.26/pkg/verify/README.md) も、今回の有限範囲は既存の検査で覆え、別の検査依存を持つ理由がないため追加しない。`Spec.try_explore` は未実行。
- **Zig** は0.15.2 の [ReleaseSafe](https://ziglang.org/documentation/0.15.2/#ReleaseSafe) を使用。生成物の `minos` は14.0だった。旧OS上の実行、探索全体のメモリ削減や割当失敗は未測定。現時点で本体・定常検査に追加しない。C は手書き探索や ABI の要求がなく、新規実装を見送った。

## 再検査

初回の測定と修正後の結果を同じ run-id `suisui-apply-20261230-1707-tokigraph-a5ce4a0e` に分けて保存した。`/Volumes/Satechi/Codex/Research/suisui-apply-20261230-1707-tokigraph-a5ce4a0e/results/` 直下は初回の measurements.json・batch.json、有限試験 finite.json、検査記録 checks.json。`checked/` が修正後の measurements.json・batch.json で、本表の標本、実装指紋、処理系の版、証明記録を含む。一時領域は `v-9f86fef1a5ce4a0e`。検証後の再実行では新しい領域を使う。

今回の環境は arm64 macOS、Xcode の SDK 27.3、Swift 6.4.4、Apple clang 21、Rust 1.96.0、Python 3.13.5、Node 24.22.1。verify.py は Python 3.12 と既存の jsonschema 4.25.1、rfc3339-validator 0.1.4 で検査した。初期の Command Line Tools の SDK 照会と既定 Python の import は失敗したため、検証プロセスだけ Xcode の SDK と既存の互換ライブラリを指定した。恒久設定・依存には追加していない。

製品ルートから実行する。Swift 単体・release・[公開適合試験](../verify.py) には [開発用 Python 依存](../requirements-dev.txt) を備えた環境を使う。Lean 規則だけを再確認する場合は下記の `check_rules.py` を選び、全比較ではそれを内包する `reproduce.zsh` を使う。T は [前回と同じ構成](shared-study.md#再現手順) の読み取り専用ツール木に、準備済みの bendtt（Lean 4.34.0 製）を加える。証明は Lean 4.37.1、MoonBit は v1.0.0-rc3+59b6157b9、Bend 2 は 2.0.41、Bun は1.5.0。処理系の取得は行わない。

```zsh
V=$(~/.local/bin/verify-tmp new) || exit 1
R="/Volumes/Satechi/Codex/Research/tokigraph-apply-${V:t}/results"
~/.local/bin/verify-tmp run "$V" swift test -j 1 --scratch-path "$V/target/spm"
~/.local/bin/verify-tmp run "$V" swift build -j 1 -c release --scratch-path "$V/target/spm"
~/.local/bin/verify-tmp run "$V" python3 -B verify.py "$V/target/spm/release/tokigraph"
# 規則だけを実行する場合
~/.local/bin/verify-tmp run "$V" env HOME="$V/home" PATH="$T/lean/bin:$PATH" python3 -B research/shared/check_rules.py
# 全比較を実行する場合
~/.local/bin/verify-tmp run "$V" /bin/zsh research/shared/reproduce.zsh "$T" "$R"
```

有限列挙を別途照合する場合は BLOOD、ZIG に準備済みの実行ファイルの絶対パスを設定し、直前の全比較で新設した R を使う。継続的な製品試験には追加しない。

```zsh
~/.local/bin/verify-tmp run "$V" /bin/zsh -eu -c '
  export HOME="$VERIFY_TMP/home" BLOOD_JOBS=1 MACOSX_DEPLOYMENT_TARGET=14.0
  J="$VERIFY_TMP/target"
  export BLOOD_HOME="$J/blood-home" ZIG_LOCAL_CACHE_DIR="$J/local-zig" ZIG_GLOBAL_CACHE_DIR="$J/global-zig"
  D="$PWD/research/finite"
  cd "$J"
  "$1" --db "$J/blood-store" run --offline "$D/visits.blood" > "$VERIFY_LOGS/blood.out"
  "$2" build-exe -j1 -O ReleaseSafe -target aarch64-macos.14.0 "$D/visits.zig" -femit-bin="$J/visits-zig"
  "$J/visits-zig" > "$VERIFY_LOGS/zig.out"
  otool -l "$J/visits-zig" | grep minos
  python3 -B "$D/check.py" "$3"
' finite "$BLOOD" "$ZIG" "$R"
```

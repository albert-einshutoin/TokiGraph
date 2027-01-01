# E18 判断の版と失効時の再点検

2027-01-02。対象は単体の[判断履歴照会](design.md#判断の置換と失効の影響)と[受入条件](roadmap.md#e18-判断の置換と失効の影響)。Cookout と Skills は指定版の文書、ソース、試験を読んだ。両製品の起動、投稿、再配送、スキル実行は行っていない。実行したのは TokiGraph、NetworkX、SQLite と合成入力の比較処理。

## 読み取った規則と採否

| 一次資料 | 観察と判断 |
| --- | --- |
| Cookout 489f2fe の [Ack と Nudge](https://github.com/mattpocock/cookout/blob/489f2febaf3f68b7a5fc38ccff5100c1286306d7/docs/learn.md#ack)、[起床と再配送](https://github.com/mattpocock/cookout/blob/489f2febaf3f68b7a5fc38ccff5100c1286306d7/docs/learn.md#waking-agents) | 既読位置が進んでも、停滞通知は別に残る。最初の静穏期間3日と次の7日は会話向け。状態の分離を採用する。期限や担当者を持たないグラフに通知日数は持ち込まない。 |
| [wake-waiting.ts](https://github.com/mattpocock/cookout/blob/489f2febaf3f68b7a5fc38ccff5100c1286306d7/app/modules/cli/lib/server/wake-waiting.ts#L63-L119)、[wake-given.ts](https://github.com/mattpocock/cookout/blob/489f2febaf3f68b7a5fc38ccff5100c1286306d7/app/modules/cli/lib/server/wake-given.ts#L32-L89)、[wake-queue.ts](https://github.com/mattpocock/cookout/blob/489f2febaf3f68b7a5fc38ccff5100c1286306d7/app/modules/cli/lib/server/wake-queue.ts#L40-L59)、[待ち行列の試験](https://github.com/mattpocock/cookout/blob/489f2febaf3f68b7a5fc38ccff5100c1286306d7/app/modules/cli/tests/server/runner-queue.test.ts#L103-L178) | メッセージIDで実行中・待機中の重複を除き、処理直前と実行後に未読を照合する。照合不能時に元の項目を維持する箇所がある。未確認項目を残す発想は採用するが、未確認を判断の確定に使わない。受信イベントと判断版は別の識別子。 |
| [再配送の状態遷移](https://github.com/mattpocock/cookout/blob/489f2febaf3f68b7a5fc38ccff5100c1286306d7/app/modules/cli/lib/server/wake-waiting.ts#L160-L176)、[起床要求](https://github.com/mattpocock/cookout/blob/489f2febaf3f68b7a5fc38ccff5100c1286306d7/app/modules/cli/lib/server/wake-queue.ts#L193-L201)、[失敗後の再配送試験](https://github.com/mattpocock/cookout/blob/489f2febaf3f68b7a5fc38ccff5100c1286306d7/app/modules/cli/tests/server/runner-redeliver.test.ts#L64-L110) | 未読の通常起床は2回が上限。説明では再配送で新しい起床を1回とするが、実装は対象の回数を忘れて再度待機列に入れる。試験は修復後の3回目を確認しており、再失敗時も通算3回とは言えない。重複抑止の責任はホストに残す。 |
| [Cookout Decisions #101](https://github.com/mattpocock/cookout-decisions/issues/101) | 以前の用語の一部だけを置換する。スレッド内、投稿者の種別、対象者を限定して呼び合いを防ぐ。判断全体や別の対象へ置換を広げず、適用範囲を明示する。 |
| [Skills #1622](https://github.com/mattpocock/skills/pull/1622) の [decisions.md](https://github.com/mattpocock/skills/blob/6e4d39b9e546c4ab7fd0f1ffb6906f97707a45af/skills/engineering/setup-matt-pocock-skills/decisions.md) と [REVIEW-POLICY.md](https://github.com/mattpocock/skills/blob/6e4d39b9e546c4ab7fd0f1ffb6906f97707a45af/skills/engineering/setup-matt-pocock-skills/REVIEW-POLICY.md) | 試行版 6e4d39b。原本に理由、却下案、判断者、実装、レビュー、置換先との関係を記録する。置換と版の明示を採用。実装状態、レビュー状態、業務操作の承認は独立させる。PR本文の規模は15ファイルだが、取得した同じ先頭コミットの変更一覧は33ファイル。 |
| [decision-review](https://github.com/mattpocock/skills/blob/6e4d39b9e546c4ab7fd0f1ffb6906f97707a45af/skills/in-progress/decision-review/SKILL.md) | 更新時刻を収集の起点に使い、最新の判断へ折り畳んで表示する。暗黙の矛盾もまとめ、返信で指摘のなかった項目をレビュー済みにできる。要約や収集位置から失効・同意を推定する方式は見送る。並行判断や未対応事項を誤って消し得る。 |

## 反例と再現範囲

変更前の `PathIndex.paths` に、全辺可視・同一時刻・深さ4・訪問と出力各64で A からの有向辺を渡した。A→B→A は B まで、A→B→D と A→C→D の合流は D への証拠が1経路、A から F までの5段は E までだった。最短路の仕様どおりで、置換の完走や閉路の否定には使えない。

新処理は可視版の入次数を置換と依存の両方から数え、親をすべて確認できた版から取り除く。未解決の親、循環、またはそれらに依存する版は残る。起点から置換だけ、依存だけを別々に逆引きし、どちらかの経路に未解決の版があれば全回答を保留する。無関係な循環では保留しない。可視範囲の索引化に使う辺数は両関係の合計で制限する。不可視行は入力上限と形式検査の対象だが、探索には含めない。

[単体試験](../Tests/TokiGraphTests/DecisionImpactTests.swift)では、版違い、分岐・合流、両関係が重なる場合、不可視と欠落、混合した循環、無関係な循環、上限、重複、失効後の再付与、1,024判断版の連鎖を扱う。判断版ごとの関係は完全な一時点の投影を前提とし、資料本文からの抽出や版を更新しないホストの誤りは検出できない。

## 有限比較

[Swift の呼出し](../research/two-times/DecisionProbe.swift)と[比較処理](../research/two-times/compare_decisions.py)を同じ入力で実行した。A1・A2 は同一判断の異版、ほかは B1・C1。起点は A1。4版の前から後への6組と、先頭3版の自己辺を除く有向6組を別々に列挙。各組に「関係なし・置換・依存」を割り当て、各729件。全版可視、完全な投影、上限6辺。後者は循環を含み、前者と重なる入力もある。

NetworkX 3.7 の `descendants`、`ancestors`、`is_directed_acyclic_graph` で到達先と関連祖先の循環を別計算した。全1,458件で後継末端、影響先、単独候補、保留に差はなく、616件が保留。前半729件で依存を直接参照だけに限定すると144件で再点検対象を取りこぼした。

前半で明示的な後継がある513件を対象に、末端が唯一で失効元に依存しない場合にだけ1件提示できるという条件で比較した。「最新」は到着順の大きい方、逆順は小さい方を、置換で到達可能な全後継から選ぶ仮想規則。Cookout や Skills の成績ではない。

| 選び方 | 提示 | 誤候補 / 提示 | 保留 |
| --- | ---: | ---: | ---: |
| 最新順 | 513 | 244 / 513 | 0 |
| 逆順 | 513 | 332 / 513 | 0 |
| 末端が1件なら提示 | 375 | 106 / 375 | 138 |
| 末端が1件で失効元に依存しない | 269 | 0 / 269 | 244 |

分岐だけを調べた初回は最新順で138件、逆順で285件の誤候補。次に、A2 が A1 に依存し、B1 が A1 を置換して A2 に依存する反例を加えた。末端は B1 だけだが再点検が必要。この条件で再集計した上表を採用し、単独候補の出力にも反映した。合成の候補提示率は269/513（52.4%）。業務上の正しさや再利用の実績は測っていない。

実運用の再質問率、再利用率、誤適用率、介入時間はすべて未観測。ホストで同じ範囲と版の判断機会を追跡し、既回答の機会に対する再質問、適用可能な機会に対する再利用、結果を照合できた適用に対する誤適用を別集計する。人の介入は開始・終了の両方が記録された分だけ時間を測る。各分母、未照合・欠測数を併記し、分母が空なら率を出さない。

## 一括判定の追試

B が A に、C が A と D に、D が C に依存し、E は独立する。単一照会は変更前後とも A で `uncertain`。一括判定は失効なしで C・D、A の失効時に A・B・C・D を返した。単一照会を繰り返して失敗した起点だけを保留する処理では B が漏れる。

同じ1,458ケースに4版の失効集合全16通りを掛けた。NetworkX は `simple_cycles` で閉路を列挙し、両関係での閉路からの到達先と、依存関係だけでの失効元からの到達先をそれぞれ元の版を含めて集めた。一方 Swift は入次数を減らしながら失効を伝播させ、最後まで解決されない版も保留する。23,328ケースで集合の差は0件。欠落・不可視・権限変更・予算の境界は別に [Swift 試験](../Tests/TokiGraphTests/DecisionImpactTests.swift)で検査した。

## 保存と再読込の順序

置換の分岐と依存、失効と循環、明示的な合流の3履歴を使い、それぞれ判断版4件の順序24通りと関係4件の順序24通りを組み合わせた。1,728件の合成投影を JSON Lines で一時領域に保存し、独立した2つのプロセスで読み直した。各投影について単一照会と16通りの失効集合を NetworkX と照合し、差は0件。不可視親を含む5判断版の全120順列、参照の順序を反転した分岐と合流も単体試験で照合した。

この検査はプロセスの再生成と試験用データの保存・読込を扱う。Suisui の永続ストアや実端末の再起動を再現した結果ではない。そこではホストが保存した版・権限・網羅性の再確認も必要。

## 再検査

Swift 6.4.4、Python 3.12、NetworkX 3.7、SQLite 3.50.4、Lean 4.37.1。リポジトリ直下で、[検証用領域](../AGENTS.md#単体の開発と検証)の `verify-tmp run` 内から実行する。`R` は新しい研究結果ディレクトリ。NetworkX と Lean は追加の検証だけで使う。

```zsh
J="$VERIFY_TMP/target"
swift test -j 1 --scratch-path "$J/spm" --filter DecisionImpactTests
swiftc -parse-as-library -j 1 -whole-module-optimization -swift-version 6 \
  Sources/TokiGraph/{ProductWire,EvidenceQuery,EvidenceQueryContract}.swift \
  research/two-times/DecisionProbe.swift -o "$J/decisions"
python3 -B research/two-times/compare_decisions.py "$J/decisions" "$R/rechecks.json"
python3 -B research/two-times/check_recovery.py "$J/decisions"
python3 -B research/shared/check_rules.py
make ci JOBS=1
python3 -B research/two-times/compare_oss.py "$J/spm/release/tokigraph" "$R/e9.json"
python3 -B research/two-times/visits.py "$J/spm/release" "$R"
```

単体検証は Swift 52件（初回47件に一括判定4件と順序確認1件を追加）、Python 5件、契約10件、通信11件、CLI 2,508要求、配布8項目を通過。[既存の対比較](oss-study.md)も455要求と二時点216組が一致。[Lean の再検査](apply-study.md)は既存の探索規則8定理と破壊例2件であり、今回の判断関係についての証明ではない。

研究記録は `tokigraph-decisions-v-ea2fc79910f94627/results/`。変更前の `path-index.json`、分岐のみの `e18.json`、依存を加味した比較の `e18-dependency.json`、候補出力まで確認した `e18-final.json` を分けて保存した。

一括判定の追試は `tokigraph-rechecks-v-732c8b1cefa84e56/results/` の `before.log`、`after-final.log`、`rechecks.json`、`verification.json` に記録した。

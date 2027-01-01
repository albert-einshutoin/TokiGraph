# TokiGraph の調査と検証

[概要](../README.md) · [v1 契約](contract.md) · [設計](design.md) · [ロードマップ](roadmap.md)

**調査日 2026-12-30（日本時間）**　水曜14:58に受信した資料を15:04に初めて観測した。15:00の判断を後から説明するには、有効時を固定して観測時だけを変える。さらに、現在読める出典だけで両方を再現する必要がある。

既存の外部資料11件を掲載順に R01〜R11、既存の統合例を R12 とした。旧稿の資料・論文・仕様は同じ製品名でも別に扱う。採否は着想や比較方法に対する設計判断。履歴・可視性の比較は [E0](#e0-前回の差分比較)〜[E4](#e4-再現方法) に分けた。未計測の優位性は仮説とする。

**E5　言語と二時点探索**　[候補ごとの一次資料と採否](language-study.md#言語ごとの採否)、[実測表](language-study.md#計測結果)、[再現手順・保存先](language-study.md#再現手順) を参照。修正後の Swift を基準に、Swift・Rust・C++ の数値試作で走査と隣接索引を比較した。E3 は上限なしの2段結合。E5 は訪問予算を数える前に条件外の行を落とすと判定が変わることも検証した。Blood は anomalyco/blood、Bend 2 は移転後の bendlang/bend を調査した。

**E6　前処理の共有と形式検査**　[同一入力の二時点比較](shared-study.md)、[処理系の一次資料](shared-study.md#処理系の一次資料)、[再現手順](shared-study.md#再現手順)。Swift の検査・索引共有、Rust・C++ の順序保存 CSR、MoonBit と Bend 2 の探索、Lean 4 の訪問列モデルを検証した。E5 の未実行範囲を更新し、数値試作の一致と証明の範囲を分けた。

**E7　本体への適用**　[内部二時点照会と交換を含む再検査](apply-study.md) に今回の採否と一次資料を集約した。Swift・Rust・C++ の数値 CSR、MoonBit の出力境界、BendTT、Lean の8定理と破壊例、Blood と Zig の有限列挙を含む。E5・E6 の未実測・保留は各試験時点の記録。

**E8　事実の時刻と更新の因果**　[指定8資料と有限反例](causality-study.md)。上限・同秒の複数出典・順序逆転・不可視経路の検査を `make ci` に組み込んだ。

**E9　単体CLIとOSSの実測**　[NetworkX 3.7、SQLite 3.50.4 と Graphiti の適用範囲](oss-study.md)。R01・R02 の全経路検査を訪問予算付きの照合に拡張した。R03 は機能差の確認に限る。旧計測と今回の版・入力・所要時間は合算しない。

**E10　公開グラフでの同条件比較**　[Stanford SNAP AS-733 と一次資料、観測数、実測、再現手順](as-study.md)。NetworkX・SQLite・変更前後の Swift を同じ検証境界に置いた。R01〜R03・R06 の公表成績と、TokiGraph の実測を分けて扱う。

**E11　長期履歴と分割照会**　[公開AS網5時点、BPI Challenge 2012、復旧試験、費用と再現手順](history-study.md)。実際の終了記録と、同じ上限で3方式が返せた根拠を別に測定した。

**E12　分割中の更新と障害復旧**　[SQLite の分離・WAL・トランザクションの一次資料と再生試験](resume-study.md)。開いたままの読取接続、保存直後の中断、別ストアへの更新の逆転を検査した。

**E13　修正と検証の来歴**　[Noodle・TAKT の固定版ソースと試験、24例の比較、有限検査と再現手順](provenance-study.md)。実行の継続、報告の固定、現在の検証対象との一致を分けた。

**E14　同じ原因の再発と重複観測**　[LayerX の haro 3記事、128条件の比較、権限の反例と接続方式](recurrence-study.md)。記事由来の代理規則と単体で実行した機能を区別する。

**E15　履歴の復元、最短路と索引**　[SQLite・NetworkX の資料、二時点照合、100万辺の順逆索引と復旧](index-study.md)。固定2段の全経路と、深さを限った最短路の正解を分けた。

## 実装から選ぶ

### R01 SQLite

**採用（最初の比較基準）**　[SQLite](https://github.com/sqlite/sqlite)（[public domain](https://www.sqlite.org/copyright.html)）の自己結合なら、2本の辺それぞれに可視性・期間・関係型を明示できる。[3.54.0 の select.c](https://github.com/sqlite/sqlite/blob/version-3.54.0/src/select.c#L2704-L2770) の再帰処理は中間行も扱う。固定2段では結合から始め、再帰の追加費用を [E3](#e3-sqlite) で測った。実行計画は索引次第で変わる。実データに近い偏りで権限照合を含めた p95 と更新費用を下げられる場合に限り、永続索引を採用する。

### R02 NetworkX

**採用（独立した正解表）**　[NetworkX](https://github.com/networkx/networkx)（[BSD-3-Clause](https://github.com/networkx/networkx/blob/networkx-3.5/LICENSE.txt)）の [all_simple_paths](https://networkx.org/documentation/stable/reference/algorithms/generated/networkx.algorithms.simple_paths.all_simple_paths.html) は並行辺を頂点列だけで区別できない。[3.5 の all_simple_edge_paths と内部のスタック探索](https://github.com/networkx/networkx/blob/networkx-3.5/networkx/algorithms/simple_paths.py#L261-L402) は多重グラフの辺キーを保持し、経路内の再訪を防ぐ。小規模では2段まで列挙して辺と出典を照合する。密なグラフでは経路数が膨らむため、本番の全列挙は不採用。探索を絞っても完全回答の欠落を0件にするのが比較条件。[E1](#e1-不可視辺の影響)

### R03 Graphiti

**限定採用（期間と出典の設計）**　[Graphiti](https://github.com/getzep/graphiti) v0.20.0（Apache-2.0）の [resolve_edge_contradictions](https://github.com/getzep/graphiti/blob/v0.20.0/graphiti_core/utils/maintenance/edge_operations.py#L347-L378) は重ならない候補を除き、条件に合う旧辺の有効終了と失効記録を別に扱う。[edge_search](https://github.com/getzep/graphiti/blob/v0.20.0/graphiti_core/search/search.py#L185-L305) は順位を統合して上限で切る。候補生成には有用だが、上位にないことを撤回の根拠にはできない。推定した矛盾で原本を閉じる方式は採らない。将来は同じ確定辺・現在権限・上限で、訂正時の旧版混入と別経路の取りこぼしを測る。抽出・埋め込みの時間は分離。今回は固定タグの読解のみ。

### R04 Oxigraph

**保留**　[Oxigraph](https://github.com/oxigraph/oxigraph) v0.5.0（MIT / Apache-2.0）の [on_store と execute](https://github.com/oxigraph/oxigraph/blob/v0.5.0/lib/oxigraph/src/sparql/mod.rs#L580-L690) はストアのスナップショットに SPARQL を結び付ける。関係型が増えたときの表現力は利点。読取版だけでは各辺の二期間・出典・現在権限は確定しない。辺IDを持つ表現に変換し、並行辺が消えないことを確認してから、変換込みの p95、容量、更新費用を R01 と比べる。未実行。

### R05 GraphRAG

**不採用（個別の受領照会）**　[Microsoft GraphRAG](https://github.com/microsoft/graphrag) v2.7.0（MIT）の [GlobalSearch.search](https://github.com/microsoft/graphrag/blob/v2.7.0/graphrag/query/structured_search/global_search/search.py#L135-L207) はコミュニティの要約を分割して並列処理し、回答を統合する。全体の傾向には向く。個別経路とその欠落理由を列挙する保証には使えない。再検討時は同名資料の別版が混ざる例で、要約の評点と原本参照の完全一致を別集計する。未実行。

## 論文と仕様

### R06 Zep

**限定採用**　[Zep 論文（2025、§2.2.3）](https://arxiv.org/pdf/2501.13956) のエピソードから事実へ戻れる構造と、現実の時間・システムの時間の区別を使う。会話の正答率から権限撤回後の出典精度は分からない。旧日程と新日程を同じ資料IDに結び、両時点で返る辺・根拠と未来情報の混入を採点する。著者の評価と R03 の読解、商用版の仕様は別の証拠。

### R07 LongMemEval

**採用（評価軸）**　[LongMemEval（2024）](https://arxiv.org/abs/2410.10813) から時間推論、知識更新、回答保留を分けて測る。対話の正答だけなら全件保留や誤った出典を見落とす。確認可能な問題での正しい経路の回収率と、観測不足時の誤断定率を併記する。ベンチマーク本体は未実行。

### R08 From Local to Global

**不採用（単体の主指標）**　[Edge ら（2024）](https://arxiv.org/abs/2404.16130) の大域的な質問に対する網羅性・多様性は、横断要約の評価には有用。個々の許可経路を過不足なく返す能力と混同しない。要約が同じでも一つの出典だけが差し替わる例で差分の検出を要求する。R05 と用途を揃える。

### R09 Martin Fowler

**採用**　[Fowler の Bitemporal History](https://martinfowler.com/articles/bitemporal-history.html) は給与の遡及訂正を使い、出来事の履歴と各観測者が記録した履歴、支払後の補正を分ける。単一の時刻で済む処理に履歴管理の複雑さを持ち込まない。TokiGraph では遅着で当時の根拠が変わるため二軸が必要。観測者・範囲を固定し、遡及訂正が元の判断を上書きしないか [E0](#e0-前回の差分比較) で調べる。補正の要否はホストが決める。[本人の新着記事と RSS](https://martinfowler.com/) を追う。

### R10 PROV-DM

**限定採用**　[W3C PROV-DM §5.2.2](https://www.w3.org/TR/prov-dm/#term-revision) は改訂を派生関係として表す。原本の版と直接の根拠を保持し、訂正と呼ぶには明示された対応を必要とする。全語彙の実装は保留。同じ資料への出典交代と一時的な併存が同じ端点差を作る場合に、訂正を断定しないことを試す。v1 の `sourceRevision` は照会対象の版で、辺ごとの原本版・改訂関係を自動的に証明しない。

### R11 SQLite WITH

**限定採用（可変長の比較候補）**　[WITH 句仕様 §3](https://www.sqlite.org/lang_with.html#recursive_common_table_expressions) と [generateWithRecursiveQuery](https://github.com/sqlite/sqlite/blob/version-3.54.0/src/select.c#L2704-L2770) ではキューから行を取り出して展開する。再帰表の行数上限、訪問辺数、最終返却数は別物。頂点だけの重複排除で並行する根拠を落とさない。深さ、訪問、返却の各上限を独立に変え、[E2](#e2-再照会と差分) の押し出しを消滅とみなさないことを試す。

### R12 Suisui

**限定採用（境界の反例）**　[固定版 1f0d6f8c の一般質問検索](https://github.com/albert-einshutoin/Suisui/blob/1f0d6f8ce79211064861bae2649fecd482508f12/Sources/SuisuiCore/Knowledge/WorkspaceQuestionRetriever.swift#L91-L105) は検索失敗時に空配列で会話を続ける。会話の継続には役立つが、業務の未着判断への流用は不採用。観測不能、アクセス拒否、打切り、完全な空回答で、いずれも自動催促に進まないかをホスト側で試す。過去の参照先であり、現行ホストの動作保証には使わない。

## 基礎研究と人物

| ID・一次資料 | 取り入れる点と検証 |
| --- | --- |
| H1 [Snodgrass・Ahn、1985](https://www2.cs.arizona.edu/~rts/pubs/SIGMOD85.pdf) | **採用**。有効時・トランザクション時・利用者定義の時を区別する。ホストが知った時刻とDBに投入した時刻はずれ得る。翌日一括取込でも `knownAt` を取込時刻で置き換えず、14:58/15:04 の正解を維持する |
| H2 [Green・Karvounarakis・Tannen、2007](https://web.cs.ucdavis.edu/~green/papers/pods07.pdf) | **限定採用**。結合で必要な根拠と、同じ結果への複数の導出を区別する。例えば `t×b + t×c` から `t×b` が外れても D は残る。順序付きの辺と出典で照合し、単純な資料ID差より多くの出典変更を捉える。一般の差演算やアクセス制御までこの代数で保証しない |
| H3 [Pang ら、Zanzibar、2019 §2](https://www.usenix.org/system/files/atc19-pang.pdf) | **限定採用**。権限変更と対象更新の順序を守る。分散基盤の導入は見送る。比較中または公開直前に権限が変われば結果を破棄する試験を設ける。v1 に権限版の証明はない |
| H4 [Martin Kleppmann の索引を派生ビューとみる考え](https://martin.kleppmann.com/2015/03/04/turning-the-database-inside-out.html)・[本人の論文、講演、記事](https://martin.kleppmann.com/) | **限定採用**。索引は許可された原本から再構築できる形にする。履歴の無期限保存は採らない。更新中断と消去の後に、差分適用と全再構築の出典集合が一致するかを測る。R09 と合わせて追跡する |

## 商用製品と障害

以下の商用機能は公開仕様だけを照合した。運用環境、内部実装、料金、性能は未確認。

| ID・一次資料 | 採否・比較条件 |
| --- | --- |
| C1 [IBM Db2 12.1](https://www.ibm.com/docs/en/db2/12.1.x?topic=bt-querying) | **限定採用**。業務時とシステム時を同時に指定できる点を比較基準にする。システム時から観測者の知識を復元できるとは限らない。H1 の一括取込で両辺の経路と出典を照合する。DB依存の追加は保留 |
| C2 [SQL Server のシステム時](https://learn.microsoft.com/en-us/sql/relational-databases/tables/temporal-tables?view=sql-server-ver17)・[履歴表の制約](https://learn.microsoft.com/en-us/sql/relational-databases/tables/temporal/considerations-limitations?view=sql-server-ver17) | **単独利用は不採用**。履歴を自動で持てるが、期間開始はトランザクションの開始時刻に基づき、履歴表の自動作成時に行セキュリティ述語は複製されない。履歴照会にも現在権限を適用し、旧出典の漏出0件で比べる |
| C3 [Zep v2 検索仕様](https://help.getzep.com/v2/searching-the-graph)・[現行検索ガイド](https://help.getzep.com/searching-the-graph) | **候補生成に限定**。v2 は有効・失効・記録日時のフィルターと件数上限を提供する。順位付き検索の空回答は全経路の不在を示さない。版を揃えて上位から外れた別出典の回収率と保留率を比較する。クラウド接続は前提にしない |
| F1 [PostgreSQL の公式報告 CVE-2024-10976](https://www.postgresql.org/support/security/CVE-2024-10976/)・[修正記録](https://www.postgresql.org/message-id/E1tAVuL-001Jhz-OZ%40gemulon.postgresql.org) | **回帰条件に採用**。問い合わせ計画に行セキュリティのロール依存性が十分伝わらず、利用者変更時に誤った行が対象になり得た。TokiGraph でも版ラベルだけで既存結果を再利用しない。実害件数を示す資料ではない |
| F2 [GitHub のセッション混線事故の事後報告](https://github.blog/security/vulnerability-research/how-we-found-and-fixed-a-rare-race-condition-in-our-session-handling/) | **統合試験に採用**。要求間で再利用した環境と非同期処理が競合し、別利用者のセッション情報が応答に入った。照会ごとに主体・範囲を分離し、二人の応答順を交差させても他方の出典を表示しないか確認する |

## 新しい研究

2026年の以下のプレプリントは著者の報告。数値の再現と独立評価は未実施。評価設計だけを取り入れる。

- **N1　限定採用**　[SodaMem](https://arxiv.org/abs/2608.08055) は根拠の原文範囲と更新関係を保持する。引用位置の照合を将来試す。同一モデルによる採点や複数試行の最良値を出典の正解とせず、原本版・範囲の手作業の正解表で比べる。
- **N2　採用**　[Cognoscenti](https://arxiv.org/abs/2612.32428) は他者に見せないことと、本人が自分の情報を取り戻せることを分けて測る。権限を追加した本人の取りこぼしと撤回した相手への漏れを別集計する。権限の正解はホストが用意する。
- **N3　限定採用**　[Memory Consolidation Flattens the Temporal Shape of User Facts](https://arxiv.org/abs/2609.36457) は要約によって一時性の手掛かりが失われ得ると報告する。効果は読取モデルにより異なる。暫定の担当と常任の担当を混ぜた例で、原典への逆引きと意味の検証を別採点する。TokiGraph は要約から有効期間を推定しない。

## E0 前回の差分比較

**修正前の記録**　2026-12-30、同一端末、Swift 6.4.4、最適化あり。v1 の適合例6件が一致。実験用に同じ検証済みの辺集合で現行の評価処理を2回呼ぶ専用案を一時的に用意した。比較側は現行 CLI を2回呼び、両側が完全な組だけ経路の差を計算した。専用APIは製品に存在しない。

- 有効時15:00、観測時15:00と15:05。14:58有効・15:04初観測の辺は後者だけに現れた。時刻は日本時間。配布例 `late-arrival` の文書辺は15:00有効・15:05初観測で、数値が異なる。
- 遅着、終了境界、出典交代、別経路、不可視、観測不足、各上限など24組。両方式の判定は24組一致（確定11、保留13）。返却25経路の辺IDと出典参照は NetworkX と一致。単純差では件数と訪問の上限で各1件の誤除外。原文の内容は未検証。
- 二時点の往復と差分処理の p95 は、2辺・各500回で通常2回 0.2173 ms、専用案 0.1353 ms。128辺・各200回で 6.7967 ms、3.3402 ms。CLI を常駐させ20回ずつ予熱、順序を交替。要求は事前に符号化。128辺は有効終了済みの126辺を追加。専用案は転送・入力検証をまとめ、探索は2回。計算量や本番速度の優位は未確定。
- 前回の一時プログラムと生の時間列は残っていない。ここでは当時の集計を引用する。完全な再現は未確認。再測定時は同じ入力生成条件で、権限確認を含む時間と通信量も保存する。

## E1 不可視辺の影響

**今回の実測**　修正前の Swift CLI と、同じ辺を読む SQLite の自己結合・再帰CTE、NetworkX の多重グラフを比較した。後三者は上限なしの正解表用で、打切り順序の実装ではない。72照会で三者の全経路が一致。Swift が返した延べ117経路はすべて正解表に含まれ、`complete` の6照会は全件一致した。重複ID・空期間は不可視辺でも2件とも `invalid`。

| 同一の可視辺・入力網羅性・時刻・上限で比較 | 応答本体が異なる組 | 返却経路が異なる組 | `restricted` の照会 |
| --- | ---: | ---: | ---: |
| 修正前の単体に不可視辺も渡す | 34/54 | 3/54 | 33/72 |
| 事前除外を模擬して修正前の単体に渡す | 0/54 | 0/54 | 0/72 |
| 修正後の単体に不可視辺も渡す | 0/54 | 0/54 | 0/72 |

修正前は関係型が異なる不可視辺も訪問数に数えたため、理由だけを隠しても経路が変わった。修正後の単体CLIで元の72入力を再実行すると、事前除外した対照群と全応答が一致した。延べ120経路の辺・出典参照は正解表に含まれ、完全回答12件は全経路が一致。入力1,025辺と1 MiB超の要求も別に試し、それぞれ業務エラーと通信エラーの `limit` を確認した。

Suisui の境界テストでは網羅性3種と訪問上限3種を組み合わせ、不可視辺を送らないことも確認した。実際の権限判定、処理時間やメッセージ長からの推測、版の生成過程、出典原文の正しさは検証していない。

## E2 再照会と差分

**追加の反例**　同じ Swift CLI を使用。権限は架空の可視集合を差し替えて模擬した。

| 入力 | 観測結果と設計判断 |
| --- | --- |
| 資料 D の根拠が b,c から c,d に変化。旧時点から全辺が有効で、権限だけが変わる | 同じ版ラベルで両方 `complete` でも、保存済み応答との単純差では b が外れ d が追加されたように見える。b の旧出典も露出する。現在権限で両時点を引けば c,d が各2件、差は0。旧結果から b を消すだけだと c の1件になり、新たに読める d を失う |
| 同じケースで上限1件 | 旧先頭 b を除くと0件、再照会は c の1件。元の探索が打ち切られていると旧応答内の絞り込みでは回復できない |
| 継続中の c の前に遅着の a が入る | 上限1では `complete → partial` となり c が押し出された。上限8では c が残る。部分探索は除外の証明に使わない |
| f は15:01に観測され15:04に記録が閉じる | 15:00、15:02、15:05の経路数は 1、2、1。端点の差は0でも途中に変化がある。全更新の監査には別の履歴が必要 |

前回は旧出典の観測終了を15:04に固定し、新出典の観測開始だけを15:04から15:02へ動かした。15:00と15:05の回答は同じでも、15:03には旧出典だけの場合と新旧両方の場合がある。端点だけから交代の理由や正確な発生時刻は復元できない。

## E3 SQLite

**実測**　SQLite 3.54.0（端末の source ID は `8fa8248e…aapl`、R01 の公開ソースとのバイナリ同一性は未確認）。メモリDBで同一の許可済み二時点を1組とした。時間は μs、各欄は p50 / p95。各条件・方式500組すべてで時点別の正解と一致。

| 辺数 | 自動索引 | 手動索引 | 固定2段の自己結合 | 再帰CTE |
| ---: | --- | --- | ---: | ---: |
| 8 | OFF | なし | 9.83 / 22.17 | 28.04 / 71.58 |
| 8 | ON | なし | 25.04 / 55.00 | 41.08 / 82.67 |
| 8 | ON | (s,r) | 17.71 / 22.46 | 44.50 / 81.12 |
| 64 | OFF | なし | 71.17 / 192.33 | 771.17 / 2277.25 |
| 64 | ON | なし | 203.38 / 283.00 | 247.38 / 359.38 |
| 64 | ON | (s,r) | 55.67 / 153.08 | 91.42 / 287.33 |

手動索引ありでは両方式とも `SEARCH edges USING INDEX sr` を確認。8辺の自己結合では自動索引だけの55.00 μsから22.46 μsへ短縮したが、自動索引OFF・手動索引なしの22.17 μsとは近い。固定2段の次の基準は自己結合とし、索引構成は規模・偏り別に選ぶ。計測は Python からの実行と全行取得・整列まで。取込、権限判定、CLI、出典原文解決、差分計算は含めない。E0 と直接比較しない。

## E4 再現方法

**記録**　macOS arm64、Apple Swift 6.4.4、Python 3.13.5、NetworkX 3.5。検証領域 `/Volumes/Satechi/Codex/Verify/v-97a6e18d546841cc`。継続利用する実測データは Satechi の `/Volumes/Satechi/Codex/Research/tokigraph-bitemporal-20261230-546841cc/results/` に保存。以下はファイル名と SHA-256 の先頭16桁。架空の入力・応答と数値だけを含み、実装の写しは含めない。

| ファイル | 内容 | SHA-256 先頭 |
| --- | --- | --- |
| `initial.json` | コンパイル前後で照合した版、修正前の適合例6件・72照会・反例・不正入力、独立正解表 | `9752f77b0b838d34` |
| `projection.json` | 事前除外後の72照会、上限の反例4照会、自動索引OFFの時間列 | `0f5f39907516a532` |
| `query-plans.json` | 実行計画と自動索引ONの時間列 | `57d36436172a69d7` |

**修正後の記録**　2026-12-30 の固定値先頭は `22974e583774d42f`。再測定結果は `/Volumes/Satechi/Codex/Research/tokigraph-visibility-20261230-eaee8974/results/replay.json`（SHA-256 先頭 `352d7211f1c1ae26`）。下記は修正前の入力・独立正解表と、事前除外した対照群を使って現行版を再検査する。

1. 単体ルートで `Sources/TokiGraph/EvidenceQuery.swift`（`7118972b7c1d9b75`）、適合例10件（`65ab810d88e7a3e1`）、スキーマ（`899d5740b37ccbb4`）の SHA-256 先頭を確認する。修正前の各版は `initial.json` の `versions` に保存した。
2. 固定時刻は2026-12-23の日本時間。起点 R、辺 t は R→T、他は T→資料。基本集合は `b,c,d→D`、`a→L`、循環 `z→R`。全辺14:58有効、観測開始は基本15:00、a,d は15:04、b の観測終了は15:04。各出典は `ref-辺ID`。有効時15:00、観測時15:00/15:04/15:05。各時点で不可視辺なしと、R→H の thread、T→H の15:04初観測の document、R→H の document を1本ずつ足した場合を比較する（ID 0,1,2）。
3. 基本条件は深さ2・訪問32・返却8・完全。そこから返却1、訪問3、深さ1、入力 partial、入力 unknown のどれか一つを変え、基本を含め6条件。3時点×4入力×6条件で72照会、基準と各変種で54組。比較対象は `output` 全体。模擬では可視辺だけを渡し、網羅性を変更しない。
4. NetworkX は可視かつ二期間内の辺で `MultiDiGraph` を作り、辺IDをキーに `all_simple_edge_paths(cutoff=2)` から thread→document を選ぶ。SQLite は下記の二方式。資料ID、順序付きの2辺ID、同順の2出典を整列して比較。完全なら全件一致、部分・不明なら返却した各行の正しさと重複なしを要求する。
5. E3 は `edges(id TEXT PRIMARY KEY,s,d,r,ref,vf,vt,kf,kt,vis)`、`temp_store=MEMORY`。R→T の1辺と T→D0…D(n−2) を用い、全辺可視。t は15:00有効、資料は14:58有効、観測開始は t と偶数資料が15:00、奇数資料が15:04。終了なし。自動索引OFF、ON、ON＋`CREATE INDEX sr ON edges(s,r)` の順で各8・64辺。各方式で15:00/15:05の2回を実行し、4/7件または32/63件を得る。20組予熱し順序を交替、`perf_counter_ns` で測定、昇順で250番目と475番目を採用する。保存した時間列は各辺数の自己結合、再帰CTEの順。実行計画は別途、各設定で `EXPLAIN QUERY PLAN` を実行して採取した。

```sh
set -eu
V=$(~/.local/bin/verify-tmp new) || exit 1
printf '%s\n' "$V"
J=$(~/.local/bin/verify-tmp run "$V" mktemp -d "$V/tmp/job.XXXXXXXX")
R=/Volumes/Satechi/Codex/Research/tokigraph-bitemporal-20261230-546841cc/results
~/.local/bin/verify-tmp run "$V" swiftc -swift-version 6 -O -module-cache-path "$J/cache" -module-name TokiGraph -emit-module -emit-module-path "$J/TokiGraph.swiftmodule" -emit-library -static -o "$J/libTokiGraph.a" Sources/TokiGraph/*.swift
~/.local/bin/verify-tmp run "$V" swiftc -swift-version 6 -O -module-cache-path "$J/cache" -I "$J" -L "$J" -lTokiGraph Sources/TokiGraphCLI/main.swift -o "$J/tokigraph"
~/.local/bin/verify-tmp run "$V" python3 -B - "$R" "$J/tokigraph" <<'PY'
import json, pathlib, subprocess, sys
root = pathlib.Path(sys.argv[1])
before = json.loads((root / "initial.json").read_text())
cases = before["answers"][:72]
requests = [before["calls"][a["frame"]]["request"] for a in cases]
expected = json.loads((root / "projection.json").read_text())["calls"][:72]
data = "".join(json.dumps(q) + "\n" for q in requests)
p = subprocess.run([sys.argv[2]], input=data, text=True, capture_output=True, check=True, timeout=30)
results = list(map(json.loads, p.stdout.splitlines()))
assert len(results) == len(cases) == len(expected) == 72
base, pairs, complete, paths = {}, 0, 0, 0
for q, a, r, ref in zip(requests, cases, results, expected, strict=True):
    edges = [e for e in q["input"]["edges"] if e["visible"]]
    assert dict(q, input=dict(q["input"], edges=edges)) == ref["request"]
    assert r == ref["response"]
    out = r["output"]
    assert out.get("reason") != "restricted"
    key = a["profile"], a["t"]
    if a["h"] == 0:
        base[key] = out
    else:
        assert out == base[key]
        pairs += 1
    actual = [[b["targetId"], *b["edgeIds"], *b["evidenceRefs"]] for b in out["bindings"]]
    assert all(path in a["full_set"] for path in actual)
    paths += len(actual)
    if out["coverage"] == "complete":
        assert sorted(actual) == sorted(a["full_set"])
        complete += 1
assert (pairs, complete, paths) == (54, 12, 120)
print(len(results), pairs, complete, paths)
PY
```

終了後はプロセスの終了と専用領域全体の退避可否を確認し、条件を満たしたときだけ `~/.local/bin/verify-tmp finish "$V"` を実行する。

**照合に使った SQL**　各方式で共通の先頭行に、結合または再帰の一方を続ける。時刻は UTC 秒の文字列、`:v` は有効時、`:k` は観測時。正当な架空入力だけを対象とする。

```sql
WITH RECURSIVE active AS (
  SELECT * FROM edges WHERE vis=1 AND vf<=:v AND (vt IS NULL OR vt>:v)
    AND kf<=:k AND (kt IS NULL OR kt>:k)
)
```

```sql
SELECT b.d,a.id,b.id,a.ref,b.ref FROM active a JOIN active b ON a.d=b.s
WHERE a.s='R' AND a.r='thread' AND b.r='document' AND a.d!='R' AND b.d NOT IN ('R',a.d)
```

```sql
,walk(n,d,e1,e2,r1,r2) AS (
  SELECT 0,'R',NULL,NULL,NULL,NULL
  UNION ALL
  SELECT w.n+1,a.d,coalesce(w.e1,a.id),a.id,coalesce(w.r1,a.ref),a.ref
  FROM walk w JOIN active a ON w.d=a.s
  WHERE w.n<2 AND a.r=CASE w.n WHEN 0 THEN 'thread' ELSE 'document' END
    AND a.d NOT IN ('R',w.d)
)
SELECT d,e1,e2,r1,r2 FROM walk WHERE n=2
```

**反証条件**　完全回答で1経路でも欠落、時点外・権限外の出典、上限による誤除外、同一の許可入力で不可視辺だけによる応答差があれば採用を止める。[次の比較と再評価](roadmap.md#再評価) でも、単体とホストの両方で検査する。

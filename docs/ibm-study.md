# E20 出典・権限・必要な文脈

この記録は公開資料の読解と合成データの単体検証。Suisui の実運用や330シナリオの評価結果ではない。

## 講演と動画

| 資料 | 確認範囲と判断 |
| --- | --- |
| [講演動画](https://youtu.be/hUCn9ZnXujQ)、[講演録](https://ai.engineer/talks/hUCn9ZnXujQ-build-coding-agent-harness-from-empty-loop)、[講師の実装解説](https://tej.as/blog/how-to-build-a-coding-agent-harness) | 公開講演録と講師の文章を確認。26:26は予算・権限、42:19は工程、45:50はローカルモデル。グラフの上限と権限照合を維持し、道具実行・承認・モデルはホストに残す。 |
| [Ui3NfHhkhZI](https://youtu.be/Ui3NfHhkhZI) | 02:31の段階読込、04:07の別文脈の委任、10:08〜12:00の組合せ比較。必要な経路の抽出を採用。スキル読込と委任はホストが担当する。 |
| [NdrSPm6NCdk](https://youtu.be/NdrSPm6NCdk) | 18:30の採点器の偏りと21:11の人との校正。自動判定と人の判定を分け、照合不能を欠測にする方針を採用。人による校正や採点は評価側が担当する。 |
| [BwXremQ-i6I](https://youtu.be/BwXremQ-i6I) | 04:35〜07:32の誤情報・注意分散・ツール混同・矛盾。時点、出典、可視性と網羅性の検査を採用。出典があるだけで内容が真とは判定しない。 |
| [oWVmQDqZ7tw](https://youtu.be/oWVmQDqZ7tw) | 28:51の重大反例保持、1:00:04の経路評価。権限撤回と出典欠落の反例を回帰試験に維持。実操作の経路評価はホスト・評価側が担当する。 |
| [iZX6d0OdZys](https://youtu.be/iZX6d0OdZys) | 03:56のツール実行記録。グラフの出典・経路を返すが、実際の実行記録の保存と評価はホストの責任。 |
| [Ons1Fv3IE4U](https://youtu.be/Ons1Fv3IE4U)、[ZVPlLaehjLk](https://youtu.be/ZVPlLaehjLk) | MCPと業務連携、フレームワーク選定。言語非依存の既存契約とホスト境界を維持し、MCPやフレームワークの本体依存は見送る。 |

動画本体は全8本ともこの環境で取得できなかった。追加の章立ては親担当が照合した公式概要からの引継ぎであり、全編視聴や音声の直接確認を意味しない。ここでの採否は概要と既存の単体試験に基づき、動画の効果は未実測。全編や実運用データを確認できた際に再評価する。

## 研究・実験

| 一次資料 | 観察と本製品での採否 |
| --- | --- |
| [工程レベルの継続評価](https://arxiv.org/abs/2610.01833) | 240試行の研究。数値上の最終検査に合格した175試行中162に別の逸脱を検出したとの報告。結果だけでなく経路・出典・権限の検査を採用。この割合を本製品に転用しない。 |
| [ST-WebAgentBench](https://arxiv.org/abs/2410.06703) | v7 は222課題で規則遵守下の完了を測る。成果が一致しても規則違反を通さない方針を採用。実操作の可否と業務完了はホスト・評価側が判定。 |
| [CUGA Governance](https://arxiv.org/abs/2605.20874)、[企業ポリシー執行](https://research.ibm.com/publications/towards-enforcing-company-policy-adherence-in-agentic-workflows)、[OpenAPI契約](https://developer.ibm.com/tutorials/agent-harness-engineering-openapi-tool-contracts/) | 実行段階の制約と入力契約を重視。型・範囲・版と認可の検査を維持し、業務ポリシーや実行承認の実装は持ち込まない。 |
| [計画遵守](https://arxiv.org/abs/2604.12147) | v3 は21,120のプログラミング軌跡を分析。出力の正しさと経路を別評価する方針の参考。グラフ経路から実行順の遵守を推定しない。 |
| [異種データの文脈取得](https://d3ccyth396mz21.cloudfront.net/publications/efficient-context-retrieval-for-data-centric-agents-over-heterogeneous-sources) | IBM公開の別配信先にある概要を確認。100件の質問で属性補強や候補選別を比較した研究。版と出典の明示を採用し、意味検索・LLM再順位付けはホストの候補生成側に残す。原URLは取得不可。 |
| [MAP](https://proceedings.mlr.press/v306/pan26a.html) | 20事例の聞取りと86人の調査。運用上の時間・費用・品質を別測定する。報告値をTokiGraphの運用実績としない。 |
| [ITBench記事](https://research.ibm.com/blog/it-agent-benchmark)、[ITBench論文](https://arxiv.org/abs/2502.05352)、[AssetOps記事](https://research.ibm.com/blog/asset-ops-benchmark)、[AssetOpsBench論文](https://arxiv.org/abs/2506.03828) | ITBench論文v1はSRE・セキュリティ・費用管理の94シナリオ、AssetOpsBench論文v4は140件超の質問と模擬IoT環境を提示。領域別の経路・根拠を評価する方針を採用し、データと実行環境はホスト・評価側が担う。AssetOps記事本体は取得できず、両ベンチの実行やTokiGraphの性能比較は未実施。 |

## 運用資料

| 資料 | 対応 |
| --- | --- |
| IBM IBVの[投資対効果](https://www.ibm.com/thought-leadership/institute-business-value/jp-ja/report/agentic-ai-profits)、[拡張](https://www.ibm.com/thought-leadership/institute-business-value/report/scale-agentic-ai)、[企業運用](https://www.ibm.com/thought-leadership/institute-business-value/report/agentic-ai-enterprise-operations) | 調査ページの範囲を確認。TokiGraph単体の完結率や投資効果は導けない。実業務での測定はホストに残す。 |
| [IBMの評価](https://www.ibm.com/jp-ja/think/topics/ai-agent-evaluation)、[実行ハーネス](https://www.ibm.com/think/insights/beyond-conversational-ai-why-forward-deployed-engineers-need-harness-for-real-execution)、[評価ワークフロー](https://developer.ibm.com/learningpaths/watsonx-orchestrate-agentops/agent-evaluation-workflows/) | 中間操作と結果を分けて評価。TokiGraphは正規化された経路と出典を返し、操作追跡と成果採点は担当しない。 |
| [CUGA](https://research.ibm.com/blog/cuga-agent-framework)、[BeeAI](https://research.ibm.com/blog/ai-agent-reliability-beeai) | 道具・ルール・工程制約の分担を参考にする。フレームワークや追加依存の採用は見送る。 |

## 反例と比較

### 権限撤回と失敗

出典集約の探索上限、出典割当の欠落、出典IDの不正の3件。入力と実行中の権限変更を同じにして比較した。変更前は3件とも現在権限を1回しか読まず、探索に由来する `uncertain` または `invalid` を返した。共通の `Snapshot.read` を使う変更後は3件とも2回読み、権限撤回の `denied` を返す。権限が変わらない場合は元のエラーを維持する。入力自体の型とスナップショットの検証は探索開始前に行う。

### 選別と取得量

[合成の単体試験](../Tests/TokiGraphTests/OccurrenceTests.swift)は7辺のうち、起点からの現在有効で可視な1経路だけを根拠とし、2辺・2出典を返した。未来の観測、不可視の親子、別起点は返らない。全7辺を無差別に渡す仮想方式なら正解2辺に対して候補7辺となり、不可視の出典まで含む。これは安全条件を揃えた性能比較ではなく、無差別取得の反例。小例での正解2辺の再現は2/2、取得された根拠の適合は2/2。意味検索の再現率やトークン削減率ではない。

別に [NetworkX と SQLite の既存ドライバ](oss-study.md)を同じ455要求で再実行し、両方式ともSwiftと455件一致。正常451要求のうち、全経路を取った後に件数だけ制限する比較案は145件で経路が異なった。二時点の別検査216組も一致。型・通信検証が比較側と異なる制約は残る。上限や不完全性を無視した順位だけの採用は見送り、完全性と経路を同時に検証できた場合に再検討する。実運用の取得量・費用・速度と利用先の正解率は未測定。

## 再現と限界

`swift test -j 1 --filter OccurrenceTests`、`make ci JOBS=1`、`python3 -B research/two-times/compare_oss.py <release-cli> <new-results-file>`、`python3 -B research/two-times/visits.py <release-directory> <new-results-directory>`。このMacでは `verify-tmp run` で実行する。検査ログは研究領域 `tokigraph-ibm-v-947023507997430b/results/`。探索規則は変えず、失敗時の認可再確認を共通化した。変更前の失敗試験を `before.log`、変更後を `occurrence.log` として分離する。

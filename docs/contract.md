# TokiGraph の v1 契約

[概要](../README.md) · [JSON Schema](../contracts/v1/schema.json) · [適合例](../contracts/v1/cases.json)

依頼からスレッドを経て資料に至る2段の関係を、有効時と観測時で照合します。永続索引は構築しません。

| 操作 | 入力と結果 | 失敗・状態の扱い |
| --- | --- | --- |
| `graph/query/v1` | 要求→スレッド→文書を有効時と観測時の両方で照合。辺と出典を返す | 不可視経路を返さず、欠落や探索打切りの理由を保持。端点と版はホストが用意。永続グラフは構築しない |

## 現行 v1 の読み方

ホストが現在の権限と原本版を確定し、`request_documents` の起点、辺、`sourceRevision`、入力の `coverage` を渡す。各辺の有効期間と観測期間がそれぞれ `validAt` と `knownAt` を含むときだけ候補になる。終了省略は継続中。各経路の `edgeIds` と `evidenceRefs` は依頼側から同順の2要素。同じ資料に複数の経路があり得る。出典の参照先や資料の受領はホストが確認する。

[入力上限](../contracts/v1/schema.json) は辺1,024件、`maxDepth` は1〜2、`maxEdges` は1〜1,024、`limit` は1〜64。入力の辺数と探索中の訪問数は別の制限。型に合っても ID の重複や終了が開始以下の期間は `invalid` になる。

| 条件 | [現行 Swift](../Sources/TokiGraph/EvidenceQuery.swift) の結果 |
| --- | --- |
| 入力が `complete` で探索を完了し、制限に遭遇しない | `complete`。ホストが宣言した閲覧可能範囲・版に限る。空でも未着は推定しない |
| 原本観測が `partial` または `unknown` | `source_incomplete`。探索打切りだけでは入力の網羅性を上げず、理由も置き換えない |
| 深さ・訪問辺数・返却数で続行不能 | それまで `complete` なら `partial` と `depth`、`edge_limit`、`result_limit` のいずれか。返却数が上限と等しいだけでは打切りにならない |
| 正当な入力の不可視辺 | 索引に入れず、訪問数にも加えない。可視辺だけの照会と同じ経路・順序・網羅性・理由を返す。[revoked、visible-budget](../contracts/v1/cases.json) を参照 |

**探索順と上限**　全辺でIDの一意性と期間を検査し、起点と各スレッドの可視辺をそれぞれ辺ID昇順で訪問する。索引に載せない到達不能辺も入力検査の対象になる。起点から候補を積み、後に積んだスレッドから調べる。可視辺は関係型や時刻の照合前に訪問数を消費する。重複ID・不正期間・入力上限違反は不可視辺を含めて拒否する。[比較結果](references.md#e1-不可視辺の影響)

**ホストの接続方針**　信頼境界内で入力を検証し、許可された同一範囲を作ってからポートに渡す。不可視辺は先に除く。網羅性を証明できない場合は、不可視辺の有無に依存せず `unknown` を渡す。権限自体が確定しなければ渡さない。旧応答の再利用、原本の欠落を空集合に変換する処理、異なる権限での結果比較を避ける。

**互換性**　旧版の `restricted` はスキーマに残すが、応答には使わない。旧版の `revoked` が返した `unknown/restricted` は、現在の許可範囲を完全に観測済みなら `complete` と空の経路になる。観測の網羅性が不明な場合は `unknown/source_incomplete`。交換応答は同じ入力と上限で再計算し、経路・順序・出典・網羅性・理由が矛盾すれば拒否する。ホストは版固定と適合例を併用する。[二時点の差分](design.md#二時点の比較) は v1 の外で扱う。

## 呼び出し

- UTF-8 JSON Lines。1行にオブジェクト1個。標準入力を閉じずに次の要求を送れる。JSON文字列内の改行はエスケープする。応答順は受領順。
- 要求の `schema` は該当ファイルの `$defs.Request.properties.schema.const`。ほかに `requestId, scopeRef, workId, revision, input` が必須。同じ業務を複数製品が扱うため、照合には操作名も含める。IDは権限を付与しない。
- 通常の応答は要求の `requestId, scopeRef, workId` と要求の版を示す `expectedRevision` を返し、`output` または `error` を含む。応答の `schema` は常に `graph/query/v1`。未対応の操作を正しく復号できた場合にもこのIDで `error.code=unsupported` を返す。`transportError` の応答は識別子を含まない。要求と異なる範囲・業務は拒否する。古い版は採用せず、ホストが再観測する。
- JSON Schema Draft 2020-12のローカル参照のみ。未知項目、重複キー、明示的なnull、末尾カンマは禁止。整数は小数点・指数なし。IDは空白を除く表示可能ASCII 1〜256文字。UTCは秒単位の `YYYY-MM-DDTHH:mm:ssZ`。期間は半開区間。対象欄の文字数と原文位置はUnicodeスカラー単位。
- LFを除き1メッセージ1 MiB、最大深さ16。型付き入力にもUTF-8 JSONに変換したサイズの上限を適用する。操作別の件数上限を優先する。列挙結果が0件でも網羅性を仮定しない。
- `error.code` は invalid（入力不正）、denied（範囲・権限不一致）、unsupported（未対応）、stale（古い版）、limit（上限）、unavailable（一時利用不能）、cancelled（取消）、uncertain（照合要）。`reason` は機密を含まない理由コード。要求を安全に復号・照合できない場合の `transportError` は invalid または limit のみ。呼び出し失敗時に別実装を自動実行しない。
- 追加フィールドも厳格な読取側と調整する。互換性を壊す変更は次の版に分離する。ホストは交換先の版、上限、動作場所を採用前に照合し、信頼したローカルの処理先に限って資料を渡す。

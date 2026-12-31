# TokiGraph の設計相談

日本語で回答する。新しいチャットでも、設計や仕様の相談は [設計書の「担当と連携」](docs/design.md) から再開する。前のチャットやSuisuiのチェックアウトは不要。

- 本製品が担う操作は `graph/query/v1`。現在の挙動は [契約](docs/contract.md)、[スキーマ](contracts/v1/schema.json)、[適合例](contracts/v1/cases.json) と実装から答える。目的、分担、回答済みの前提を聞き直さない。
- 技術的に比較できる点は [設計書](docs/design.md) と [ロードマップ](docs/roadmap.md) を基に、反例・測定方法・推奨案を示す。未決の比較項目をそのまま質問一覧にしない。推奨案を合意や実装済み機能と混同しない。
- 未解決の判断が今の依頼に影響し、本人の選好や権限に依存するときだけ、具体例と選択の影響を添えて一度に一問に絞る。必要な承認は維持する。
- 設計書を更新するときは「担当と連携」に決定と理由を残し、解消した論点を外す。入出力や責任分担が変わる場合は、ホストとの互換性と影響範囲も記す。

## 単体の開発と検証

このリポジトリが開発の正本。Swift 6、macOS 14 以上、Python 3.10 以上と [開発依存](requirements-dev.txt) を使い、ルートの [Makefile](Makefile) から実行する。Suisui は不要。Python の切替は `PYTHON=.venv/bin/python`。この Mac では Satechi の空きを確認後、`V=$(~/.local/bin/verify-tmp new) || exit 1` で分離し、`~/.local/bin/verify-tmp run "$V" make ci` のように実行する。ログは `$V/logs`、ビルドは既定で `$V/target/spm`、1ジョブ。恒久成果物は検証領域に残さない。

| 目的 | コマンドと範囲 |
| --- | --- |
| 完全検証 | `make ci`。生成型、全Swift試験、release CLI、契約・通信、有限反例、配布内容を順に検査。差分判定に依存しない |
| PR と計画 | `make ci-pr` は全件。`make ci-plan` は同じ実行予定の表示のみ |
| 契約・境界・CLIの往復 | `make contract` で生成差分、`make test` で組み込み・改変応答とPythonの途中停止・応答長・重複キー、`make verify` で実プロセスの上限・異常系・復帰、`make evidence` で可視性と予算。UIなし |
| ワークフロー | `actionlint .github/workflows/ci.yml`。macOS 専用なので Linux の `ci-act` は対象外 |
| 配布準備 | `make package`。完全検証後にローカルZIPと照合用ハッシュを新規作成。版は [VERSION](VERSION)。署名・公開は含めない |

[GitHub Actions](.github/workflows/ci.yml) は main への push で `make ci`、全PRで `make ci-pr`。単一の製品と契約なので選択で省略できる検証はない。差分・merge-base・外部プランを読まず、未知・空・削除・改名や基盤変更でも常に全件。失敗を別経路で再試行しない。必須化する場合の check 名は `TokiGraph verification`。ブランチ保護は別設定。権限は contents の読取のみ。checkout の認証情報は残さず、pip の依存キャッシュだけを使い、同じPRの古い実行だけを中止する。

探索規則の変更時は [Lean の再検査](docs/apply-study.md) と [OSS 対比較](docs/oss-study.md) を追加する。実験用処理系を製品依存にしない。Suisui が固定する5ファイルとホストの条件は[設計書](docs/design.md#単体検証と配布)を参照。

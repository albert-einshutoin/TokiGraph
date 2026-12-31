# TokiGraph

Trace a request through a thread to a document at a given valid time and observation time.

The caller provides an authorized snapshot of edges. Queries return evidence and coverage without building a persistent index.

**Graph** · Swift 6 · macOS 14+ · [MIT](LICENSE)

依頼からスレッドを経て資料に至る2段の関係を、有効時と観測時で照合します。永続索引は構築しません。

[契約](docs/contract.md) · [設計書](docs/design.md) · [ロードマップ](docs/roadmap.md) · [参考資料](docs/references.md)

## 責任範囲

| Graph · `graph/query/v1` | 分担 |
| --- | --- |
| やること | 許可済みの関係を入力し、有効時点と観測時点を分けて依頼から資料への経路、出典、探索範囲を返します。成果物の版と生成順も照合できます。 |
| やらないこと | アクセス権の決定、原文の取得、永続グラフの運用、事実の意味付けや検証結果の採点は行いません。 |

後日訂正された資料について、当時見えていた経路と現在の経路を区別します。検証の合否は別に判定します。

[入出力契約](docs/contract.md) · [設計と連携](docs/design.md) · [開発計画](docs/roadmap.md)

## Run the example

```sh
swift build -c release --product tokigraph -j 1
.build/release/tokigraph < examples/request.jsonl
```

The CLI reads one UTF-8 JSON object per line and writes one reply per request.
The [example](examples/request.jsonl) uses the first of 10 [contract cases](contracts/v1/cases.json).
The result is under `output`. Handle `error` and `transportError` before accepting a result.

For a valid snapshot, hidden edges do not consume traversal budget or change
bindings, coverage or reason. Input size, unique IDs and time intervals are checked
across **all** edges. The host must still authorize and filter before dispatch.
Use `unknown` if completeness within the allowed scope is uncertain. An empty
`complete` result says nothing about documents outside that scope.

不可視辺を含む全入力を検証し、可視辺だけを探索します。旧版の
`restricted` は返しません。ホストは送信前に権限を確認し、許可範囲内での
網羅性を判断できないときは `unknown` を指定してください。

## Embed in Swift

Use Swift 6 and the macOS 14+ SDK from Xcode. In a sibling package, add
`.package(path: "../TokiGraph")` to the package dependencies and
`.product(name: "TokiGraph", package: "TokiGraph")` to the target dependencies.
A host can run the CLI instead. Both entry points work without a Suisui checkout.

```swift
import Foundation
import TokiGraph

func respond(to request: Data) -> Data {
    TokiGraph.Product.respond(request)
}
```

The API takes **one** JSON request without a line delimiter. The stable operation ID is
`graph/query/v1`. The [v1 schema](contracts/v1/schema.json) defines the wire format.
Check the request, scope and work IDs and the expected revision before using a result.
A decoded but unsupported operation returns the operation ID above with an `unsupported`
error. A transport error has no identifiers. The host owns authorization,
storage and effects. This package uses only Swift and Foundation at runtime.

## Development

From the source root, use a Swift 6 toolchain with XCTest, Make, and Python 3.10+
with the [development dependencies](requirements-dev.txt). SwiftPM has no external
package dependencies. The verifier needs RFC 3339 support. The verifier, benchmark and
finite CLI checks reject duplicate response keys at every level. Each exchange
has a five-second deadline through the final LF. The response limit is 1 MiB
excluding LF.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements-dev.txt
make ci-plan
make ci PYTHON=.venv/bin/python
```

`make ci` checks generated types, runs Swift tests, builds the release CLI, checks
v1 and transport errors, runs the [finite evidence checks](docs/causality-study.md)
and verifies an in-memory CLI archive. `make ci-pr` runs the same checks for every PR.
`make evidence` runs the evidence checks alone after building the CLI.
See [AGENTS.md](AGENTS.md) for the local and hosted entry points. SwiftPM uses
`.build` by default or `$VERIFY_TMP/target/spm` inside verify-tmp. Override
`SCRATCH_PATH` for another isolated build. The default job count is one.

Use `python3 -B script/products/contracts.py --write` only after an intentional schema
change. Review the generated Swift types alongside the fixtures. A breaking change
requires a new operation version. For optional research, see the
[NetworkX and SQLite comparison](docs/oss-study.md). `python3 bench.py .build/release/tokigraph`
measures repeated replies to the first fixture only.

## Local distribution

[VERSION](VERSION) identifies the package build separately from the wire ID
`graph/query/v1`. A `-dev.N` suffix marks a development build. No published tag is implied.
Run `make package PYTHON=.venv/bin/python` for full verification and a macOS CLI ZIP
plus a SHA-256 sidecar under the scratch directory's `dist/`. Set `DIST` to a new
folder for another build of the same version. Existing artifacts are never overwritten.

The archive contains a single architecture, the CLI, version, license, this README,
contract notes, schema, cases and example. Development links refer to the source tree.
In the output folder, check the exact archive and run it in a new directory, for example
with the arm64 development build below.

```sh
archive=tokigraph-0.1.0-dev.1-macos-arm64.zip
shasum -a 256 -c "$archive.sha256" &&
  mkdir tokigraph-example &&
  unzip -q "$archive" -d tokigraph-example &&
  (cd tokigraph-example && ./tokigraph < examples/request.jsonl)
```

Use only trusted local builds. The checksum checks integrity. There is no Developer ID
signing, notarization, upload or automatic update step.

## Origin

Extracted from the Suisui working tree on 2026-12-29 (base `1f0d6f8c`, including local changes).
This package contains one v1 operation. The design notes and roadmap describe additional goals.

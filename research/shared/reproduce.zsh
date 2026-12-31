#!/bin/zsh
# Run through verify-tmp from the TokiGraph root. The tool tree is read-only.
set -eu
set -o pipefail
: "${VERIFY_TMP:?use verify-tmp run}" "${VERIFY_LOGS:?missing log directory}"
T=${1:?prepared tool tree required}
R=${2:?new results directory required}
[[ ! -e "$R" ]] || { echo "result already exists" >&2; exit 1; }
RUSTC=${RUSTC:-$(rustup which rustc)}
export MOON_HOME="$T/moon" PATH="$T/lean/bin:$T/moon/bin:$T/bun/bin:$PATH"
export HOME="$VERIFY_TMP/home" XDG_CACHE_HOME="$VERIFY_TMP/cache" BUN_INSTALL_CACHE_DIR="$VERIFY_TMP/bun-cache"
export CLANG_MODULE_CACHE_PATH="$VERIFY_TMP/target/clang" SWIFT_MODULECACHE_PATH="$VERIFY_TMP/target/swift"
export BEND_NO_TELEMETRY=1 DO_NOT_TRACK=1 BUN_CONFIG_NO_INSTALL=1 BENDTT="$T/bendtt"
export RAYON_NUM_THREADS=1 BUN_JSC_useConcurrentJIT=false
D="$PWD/research/shared"
J="$VERIFY_TMP/target"
L="$VERIFY_LOGS"
bend2() { bun --no-env-file --no-install "$T/bend/bend2/main.ts" "$@"; }
mkdir -p "$HOME" "$XDG_CACHE_HOME" "$BUN_INSTALL_CACHE_DIR"
{
  lean --version
  moonc -v
  bend2 version
  bun --version
  node --version
  swiftc --version
  clang++ --version
  "$RUSTC" --version
  python3 --version
} > "$L/versions.log" 2>&1

python3 -B "$D/check_rules.py"
bend2 "$D/Pair.bend" --verdict 2>&1 | tee "$L/bend-verdict.log"
grep -Fxq "ALL PROOFS CHECK" "$L/bend-verdict.log"
opts=(-swift-version 6 -O -j 1 -module-cache-path "$J/cache")
swiftc "${opts[@]}" -module-name TokiGraph -emit-module -emit-module-path "$J/TokiGraph.swiftmodule" -emit-library -static -o "$J/libTokiGraph.a" Sources/TokiGraph/*.swift
swiftc "${opts[@]}" -I "$J" -L "$J" -lTokiGraph Sources/TokiGraphCLI/main.swift -o "$J/tokigraph"
swiftc "${opts[@]}" research/two-times/pair.swift -o "$J/swift-numeric"
"$RUSTC" -C codegen-units=1 -C opt-level=3 --edition 2021 research/two-times/pair.rs -o "$J/rust"
clang++ -O3 -std=c++20 research/two-times/pair.cpp -o "$J/cpp"
swiftc -swift-version 6 -O -j 1 -module-cache-path "$J/cache" -parse-as-library Sources/TokiGraph/*.swift "$D/Share.swift" -o "$J/share"
B="$MOON_HOME/lib/core/_build/wasm-gc/release/bundle"
moonc build-package "$D/pair.mbt" -i "$B/builtin/builtin.mi:builtin" -i "$B/prelude/prelude.mi:prelude" -pkg tg/pair -target wasm-gc -o "$J/pair.core"
moonc link-core "$B"/**/*.core "$J/pair.core" -main tg/pair -exported_functions put,walk,read -target wasm-gc -o "$J/pair.wasm"
bend2 "$D/Pair.bend" -o "$J/pair.mjs" 2>&1 | tee "$L/bend.log"
python3 -B "$D/run.py" "$J" "$R" 2>&1 | tee "$L/trial.log"
"$RUSTC" --edition 2021 -C codegen-units=1 -C opt-level=3 "$D/batch.rs" -o "$J/batch-rust"
clang++ -O3 -std=c++20 "$D/batch.cpp" -o "$J/batch-cpp"
python3 -B "$D/batch.py" "$J" "$R" 2>&1 | tee "$L/batch.log"

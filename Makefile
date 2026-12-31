PYTHON ?= python3
SCRATCH_PATH ?= $(if $(VERIFY_TMP),$(VERIFY_TMP)/target/spm,.build)
JOBS ?= 1
CLI = $(SCRATCH_PATH)/release/tokigraph
DIST ?= $(SCRATCH_PATH)/dist
export PYTHONDONTWRITEBYTECODE = 1

.PHONY: ci ci-pr ci-plan contract test release verify evidence package
ci: contract test verify evidence
	"$(PYTHON)" script/package_cli.py "$(CLI)"

# One package and one operation. No diff or selector can skip a required check.
ci-pr: ci

ci-plan:
	$(MAKE) -n ci

contract:
	"$(PYTHON)" script/products/contracts.py

test:
	swift test -j $(JOBS) --scratch-path "$(SCRATCH_PATH)"
	"$(PYTHON)" -m unittest script.test_cli_io

release:
	swift build -c release --product tokigraph -j $(JOBS) --scratch-path "$(SCRATCH_PATH)"

verify: release
	"$(PYTHON)" verify.py "$(CLI)"

evidence: release
	"$(PYTHON)" research/two-times/check_evidence.py "$(CLI)"

package: ci
	"$(PYTHON)" script/package_cli.py "$(CLI)" "$(DIST)"

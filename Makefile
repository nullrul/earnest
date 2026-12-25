SUBPROJECTS := packages/earnest

.PHONY: all build install lint test package clean lint-file lint-specs test-pre-pr-gate

all: install build lint test

build install lint test:
	@for dir in $(SUBPROJECTS); do \
		echo "=== $$dir: $@ ==="; \
		$(MAKE) -C $$dir $@; \
	done

lint: lint-specs
lint-specs:
	@scripts/lint-specs.sh

test: test-pre-pr-gate
test-pre-pr-gate:
	bash .claude/hooks/test-pre-pr-gate.sh

package:
	$(MAKE) -C packages/earnest package

clean:
	@for dir in $(SUBPROJECTS); do \
		$(MAKE) -C $$dir clean 2>/dev/null || true; \
	done

# LINT_FILE stays an env var: make would paste a make var into the recipe as shell text.
lint-file:
	@case "$$LINT_FILE" in \
		*.py) uv run --project packages/earnest ruff format --force-exclude -- "$$LINT_FILE" && uv run --project packages/earnest ruff check --force-exclude --fix -- "$$LINT_FILE" ;; \
		*.md) scripts/markdownlint.sh --fix -- "$$LINT_FILE" ;; \
		*.yml|*.yaml) yamllint -c .yamllint.yml -- "$$LINT_FILE" ;; \
		*.sh) bash -n -- "$$LINT_FILE" ;; \
		*) ;; \
	esac

%.build %.install %.lint %.test %.package:
	$(MAKE) -C $(firstword $(subst ., ,$*)) $(lastword $(subst ., ,$*))

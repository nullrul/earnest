#!/usr/bin/env bash
# The one home for the markdownlint-cli2 version and its two custom rules (link targets, plain IDs).
# Makefile, pre-commit and CI call this with markdownlint-cli2's own arguments. Needs Node >= 22.
exec pnpm dlx \
  --package markdownlint-cli2@0.24.2 \
  --package markdownlint-rule-relative-links@5.1.4 \
  --package markdownlint-rule-search-replace@1.2.0 \
  markdownlint-cli2 "$@"

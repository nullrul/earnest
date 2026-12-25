#!/usr/bin/env bash
# Needs Node >= 22.
exec pnpm dlx \
  --package markdownlint-cli2@0.24.2 \
  --package markdownlint-rule-relative-links@5.1.4 \
  --package markdownlint-rule-search-replace@1.2.0 \
  markdownlint-cli2 "$@"

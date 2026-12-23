#!/usr/bin/env sh
set -eu

# Lightweight guardrail: fail on common secret shapes in tracked/untracked
# non-ignored files. This is not a substitute for GitHub secret scanning.
files=$(git ls-files --cached --others --exclude-standard)
pattern='(ghp_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|sk-[A-Za-z0-9]{20,}|AKIA[0-9A-Z]{16}|BEGIN (RSA |OPENSSH |EC )?PRIVATE KEY|xox[baprs]-[A-Za-z0-9-]{10,})'

if printf '%s\n' "$files" | xargs grep -InE "$pattern" 2>/dev/null; then
  echo "Potential secret found. Remove it before committing." >&2
  exit 1
fi

echo "No common secret patterns found."

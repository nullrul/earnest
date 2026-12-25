#!/usr/bin/env bash
input=$(cat)
r=$(printf '%s' "$input" | jq -r '.tool_input.command // empty') || {
  echo "pre-PR gate: jq missing or input not JSON" >&2
  exit 2
}
r=${r//$'\\\n'/} # the shell deletes a line continuation: `c\<newline>d` runs cd
r=${r//\\/}        # the shell drops a backslash inside a word: `g\h` runs gh
c=${r//$'\n'/ }
c=${c//[\"\']/} # and quotes: `"gh" pr create`, `c''d`
gh='(^|[^A-Za-z0-9_-])gh[[:space:]]([^;&|]*[[:space:]])?'
pr='pr[[:space:]]+(create|new|ready)([^A-Za-z0-9_-]|$)'
pulls='pulls/?([^A-Za-z0-9_/-]|$)'
post='(-X|--method)[[:space:]=]*[Pp][Oo][Ss][Tt]|[[:space:]](-[fF]|--field|--raw-field|--input)'
[[ $c =~ ${gh}${pr} ]] || [[ $c =~ ${gh}api[[:space:]] && $c =~ $pulls && $c =~ $post ]] || exit 0

block() {
  echo "Pre-PR review required ($1): run the /pre-pr-review skill (code-review, ponytail:ponytail-review, simplify, security-review on the branch diff), fix or answer findings, commit, then retry." >&2
  exit 2
}
cwd=$(printf '%s' "$input" | jq -r '.cwd // empty')
cwd=${cwd:-${CLAUDE_PROJECT_DIR:-$PWD}}
dirs=("$cwd")
[[ $c == *CDPATH* ]] && block "command sets CDPATH"
# Also change directory: `env -C<dir>`, `env --chd=` (getopt abbreviation), `uv run --directory`, `GIT_DIR=`.
[[ $c =~ (^|[[:space:]])(-C|--c|--dir)|GIT_(DIR|WORK_TREE)= ]] &&
  block "command changes directory without cd; cd to a literal path"
nl=$'\n'
cd_re='(^|[^A-Za-z0-9_.-])(cd|pushd|chdir)["'"'"']?([[:blank:]]+("([^"]*)"|'"'([^']*)'"'|([^[:space:];&|()<>]+))|[[:blank:]]*([;&|()<>'"$nl"']|$))'
end_re="^[[:blank:]]*([;&|()<>$nl]|\$)"
s=$r
scanned_cds=0
while [[ $s =~ $cd_re ]]; do
  m=("${BASH_REMATCH[@]}")
  scanned_cds=$((scanned_cds + 1))
  s=${s#*"${m[0]}"}
  p=${m[5]}${m[6]}${m[7]}
  if [ -n "${m[4]}" ]; then
    # zsh `cd OLD NEW` and `cd "a"b` go elsewhere than the captured word.
    [[ $s =~ $end_re ]] || block "cd target followed by more text"
  else
    p=$HOME
  fi
  # shellcheck disable=SC2088
  [ -n "${m[7]}" ] && case $p in "~") p=$HOME ;; "~/"*) p=$HOME/${p#"~/"} ;; esac
  [[ $p == /* ]] || block "relative cd; use a literal absolute path"
  dirs+=("$p")
done
cd_word_re='(^|[^A-Za-z0-9_.-])(cd|pushd|chdir)([^A-Za-z0-9_.-]|$)'
count_cd_words() {
  local s=$1 n=0
  while [[ $s =~ $cd_word_re ]]; do
    s=${s#*"${BASH_REMATCH[0]}"}
    n=$((n + 1))
  done
  echo "$n"
}
[ $scanned_cds -ge "$(count_cd_words "$c")" ] || block "cd spelled with quotes; write it plainly"
one_line=${r//$'\n'/ }
[ "$(count_cd_words "${one_line//[\"\']/x}")" = "$(count_cd_words "$c")" ] || block "cd keyword touches a quote; write it plainly"
for d in "${dirs[@]}"; do
  gd=$(git -C "$d" rev-parse --absolute-git-dir 2>/dev/null) ||
    block "$d is not a git checkout; cd to a literal path"
  sha=$(git -C "$d" rev-parse --verify -q HEAD)
  [ -n "$sha" ] && [ "$(cat "$gd/pre-pr-review" 2>/dev/null)" = "$sha" ] ||
    block "no review marker for HEAD ${sha:-<no commits>} in $d"
done

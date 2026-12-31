#!/bin/bash
# install_kit.sh product|planning TARGET_DIR [--tools claude,codex,gemini,local] [--ci gitlab|none]
#                [--update-tools] [--dry-run] [--link-agent-docs]
#
# Copies the kit into a repository:
#   product   a product repository (the code you ship)
#   planning  the planning repository that coordinates lanes across products
# Never overwrites a file that already exists, so running it twice is safe and your edits stay.
# --update-tools refreshes tools/ and .agents/skills/ only (the kit owns those; you own the rest).
# --ci gitlab adds the weekly scheduled pipeline (Business GitLab products).
# --ci none (the default) adds no CI file (personal GitHub products).
set -euo pipefail
KIT=$(cd "$(dirname "$0")" && pwd)
usage(){ sed -n '2,12p' "$0" | sed 's/^# \{0,1\}//'; exit 2; }
[ $# -ge 2 ] || usage
kind=$1 target=$2; shift 2
tools="claude,codex" ci=none update=0 dry=0 link_docs=0
while [ $# -gt 0 ]; do
  case $1 in
    --tools) tools=$2; shift 2 ;;
    --ci) ci=$2; shift 2 ;;
    --update-tools) update=1; shift ;;
    --link-agent-docs) link_docs=1; shift ;;
    --dry-run) dry=1; shift ;;
    *) usage ;;
  esac
done
case $kind in product|planning) ;; *) usage ;; esac
case $ci in gitlab|none) ;; *) echo "--ci must be gitlab or none" >&2; exit 2 ;; esac
[ -d "$target" ] || { echo "target folder does not exist: $target" >&2; exit 2; }
git -C "$target" rev-parse --git-dir >/dev/null 2>&1 || echo "note: $target is not a git repository yet (run git init)"

agent_docs=(issue-tracker.md triage-labels.md domain.md)
for doc in "${agent_docs[@]}"; do
  [ -s "$KIT/docs/agents/$doc" ] || { echo "Missing kit file: docs/agents/$doc" >&2; exit 1; }
done
rules="$target/AGENTS.md"
if [ -L "$rules" ] && { [ "$link_docs" = 1 ] || [ ! -e "$rules" ]; }; then
  echo "Refusing to write through an AGENTS.md symlink" >&2; exit 1
fi
if [ ! -e "$rules" ]; then link_docs=1; fi

# Check every listing before writing to the target. A process substitution in
# the copy loop would hide find/sort failures, even with pipefail enabled.
lists=$(mktemp -d)
trap 'rm -rf -- "$lists"' EXIT
list_tree(){
  local src=$1
  local skip=(-type d -name __pycache__ -o -type d -name "${lists##*/}")
  if [ "$src" = "$KIT/scripts" ] || [ "$src" = "$KIT/skills" ]; then
    # A linked worktree can have a regular .git file.
    skip+=(-o -name .git -o -type d \( -name node_modules -o -name .venv -o -name .ruff_cache -o -name .pytest_cache \))
  fi
  local rel=${src#"$KIT"/}
  mkdir -p "$lists/$(dirname "$rel")"
  if ! find "$src" \( "${skip[@]}" \) -prune -o -type f -print0 | sort -z > "$lists/$rel"; then
    echo "Cannot enumerate $src" >&2
    exit 1
  fi
}
list_tree "$KIT/scripts"
list_tree "$KIT/skills"
if [ "$kind" = product ]; then
  list_tree "$KIT/templates/product-repo/docs"
  list_tree "$KIT/templates/product-repo/tests"
else
  list_tree "$KIT/templates/planning-repo"
fi
list_tree "$KIT/templates/packets"

copied=0 kept=0
put(){ # put SRC DEST [force]
  local src=$1 dest=$2 force=${3:-0}
  if [ -e "$dest" ] && [ "$force" != 1 ]; then echo "kept     ${dest#"$target"/} (already exists)"; kept=$((kept + 1)); return; fi
  if [ $dry = 1 ]; then echo "would copy ${dest#"$target"/}"; return; fi
  mkdir -p "$(dirname "$dest")"
  cp -p "$src" "$dest"
  echo "copied   ${dest#"$target"/}"; copied=$((copied + 1))
}
put_tree(){ # put_tree SRC_DIR DEST_DIR [force]
  local src=$1 dest=$2 force=${3:-0} f
  while IFS= read -r -d '' f; do
    put "$f" "$dest/${f#"$src"/}" "$force"
  done < "$lists/${src#"$KIT"/}"
}

# kit-owned: scripts and skills
put_tree "$KIT/scripts" "$target/tools" "$update"
put_tree "$KIT/skills" "$target/.agents/skills" "$update"
# Only the kit's own files: a project's tools/ folder may hold files of its own, and changing their
# mode shows them as modified in git.
if [ $dry = 0 ]; then
  for f in "$KIT"/scripts/*.sh "$KIT"/scripts/*.py; do
    [ -f "$target/tools/$(basename "$f")" ] && chmod +x "$target/tools/$(basename "$f")"
  done
fi

# owner-owned: templates (never overwritten)
if [ "$kind" = product ]; then
  src="$KIT/templates/product-repo"
  for f in AGENTS.md CLAUDE.md STATE.md LOG.md; do put "$src/$f" "$target/$f"; done
  put "$src/gitignore" "$target/.gitignore"
  put_tree "$src/docs" "$target/docs"
  put_tree "$src/tests" "$target/tests"
else
  src="$KIT/templates/planning-repo"
  put_tree "$src" "$target"
fi
# Shared project defaults. A project can change trackers without losing edits on refresh.
for doc in "${agent_docs[@]}"; do
  put "$KIT/docs/agents/$doc" "$target/docs/agents/$doc"
done
if ! grep -Fq '<!-- kit:agent-docs -->' "$rules" 2>/dev/null; then
  if [ "$link_docs" = 0 ]; then
    echo "note     review existing AGENTS.md and use --link-agent-docs to append tracker guidance"
  elif [ "$dry" = 1 ]; then
    echo "would append agent guidance to AGENTS.md"
  else
    printf '%s\n' '' '<!-- kit:agent-docs -->' '## Engineering skills' \
      'Before using to-spec or to-tickets, read docs/agents/issue-tracker.md and docs/agents/triage-labels.md.' \
      'They supply the configured tracker and label mapping. Use the mapped ready-for-agent status by default.' \
      'For domain terminology and architecture decisions, follow docs/agents/domain.md.' >> "$rules"
    echo "linked   AGENTS.md to docs/agents/"
  fi
fi
put_tree "$KIT/templates/packets" "$target/docs/templates"
if [ ! -e "$target/decisions/register.jsonl" ] && [ $dry = 0 ]; then
  mkdir -p "$target/decisions"; : > "$target/decisions/register.jsonl"; echo "created  decisions/register.jsonl"
fi

# tool adapters
IFS=, read -r -a picked <<< "$tools"
for t in "${picked[@]}"; do
  case $t in
    claude)
      put "$KIT/adapters/claude-code/settings.json" "$target/.claude/settings.json"
      if [ ! -e "$target/.claude/skills" ] && [ $dry = 0 ]; then
        mkdir -p "$target/.claude"; ln -s ../.agents/skills "$target/.claude/skills"; echo "linked   .claude/skills -> ../.agents/skills"
      fi ;;
    codex) put "$KIT/adapters/codex/config.toml" "$target/.codex/config.toml" ;;
    gemini) put "$KIT/adapters/gemini/settings.json" "$target/.gemini/settings.json" ;;
    local) echo "local: nothing to copy; read $KIT/adapters/local/README.md" ;;
    *) echo "unknown tool: $t (use claude, codex, gemini, local)" >&2; exit 2 ;;
  esac
done
[ "$ci" = gitlab ] && put "$KIT/ci/gitlab-ci.yml" "$target/.gitlab-ci.yml"

echo
# A kept .gitignore may not know about the kit's output folders
if [ -f "$target/.gitignore" ] && ! grep -qE '^/?results/?$' "$target/.gitignore"; then
  echo "note     .gitignore does not ignore results/ (gate logs, several MB): add a line '/results/'"
fi
echo "$copied copied, $kept kept. Next steps: $KIT/guides/01-setup.md"
if [ "$kind" = product ]; then
  echo "  1. Fill in the EDIT lines in AGENTS.md (priorities, nonnegotiables, models, map)."
  echo "  2. python3 tools/neutrality_scan.py add YOUR_HOSTNAME YOUR_USERNAME ...   (stored as hashes)"
  echo "  3. python3 -I tools/run_hook_tests.py tools/block_bash_patterns.py"
else
  echo "  1. Fill in PROJECTS.md and lanes/lanes.conf, and the EDIT lines in AGENTS.md."
  echo "  2. bash tools/preflight.sh"
fi

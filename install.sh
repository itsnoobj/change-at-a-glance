#!/usr/bin/env bash
# Install the `vchange` CLI and the agent skill by symlinks into this repo.
#   ./install.sh              install (safe to run again)
#   ./install.sh --uninstall  remove only what this script created
# Never overwrites a path it did not create; prints a warning instead.
set -euo pipefail

REPO="$(cd "$(dirname "$0")" && pwd -P)"
SKILL="$REPO/skill"
BIN="$HOME/.local/bin"
MARK="<!-- written by change-at-a-glance/install.sh -->"
MODE="${1:-install}"

say()  { printf '%s\n' "$*"; }
warn() { printf 'warning: %s\n' "$*" >&2; }

# link SRC DST: create DST -> SRC unless something else is already there.
link() {
  local src="$1" dst="$2"
  if [ -L "$dst" ]; then
    local cur; cur="$(readlink "$dst")"
    if [ "$cur" = "$src" ]; then say "ok      $dst -> $src"; return; fi
    case "$cur" in
      "$REPO"/*) ln -sfn "$src" "$dst"; say "updated $dst -> $src"; return ;;
    esac
    warn "$dst is a symlink to $cur (not this repo); skipped"; return
  fi
  if [ -e "$dst" ]; then warn "$dst exists and is not a symlink; skipped"; return; fi
  mkdir -p "$(dirname "$dst")"
  ln -s "$src" "$dst"
  say "linked  $dst -> $src"
}

# unlink DST: remove DST only if it is a symlink into this repo.
unlink_ours() {
  local dst="$1"
  if [ -L "$dst" ]; then
    case "$(readlink "$dst")" in
      "$REPO"/*) rm "$dst"; say "removed $dst"; return ;;
    esac
    warn "$dst points outside this repo; left alone"
  fi
}

kiro_file() {
  cat <<EOF
---
inclusion: always
---
$MARK
For change diagrams (visualize a diff, branch, PR or MR; the architecture or history of a change), follow $SKILL/SKILL.md.
EOF
}

install() {
  link "$SKILL/scripts/vchange" "$BIN/vchange"
  case ":$PATH:" in
    *":$BIN:"*) ;;
    *) warn "$BIN is not on PATH; add: export PATH=\"$BIN:\$PATH\"" ;;
  esac
  if [ -d "$HOME/.claude" ]; then link "$SKILL" "$HOME/.claude/skills/vchange"; else say "skip    Claude Code (no ~/.claude)"; fi
  if [ -d "$HOME/.codex" ];  then link "$SKILL" "$HOME/.codex/skills/vchange";  else say "skip    Codex (no ~/.codex)"; fi
  if [ -d "$HOME/.kiro" ]; then
    # ~/.kiro/skills/<name> makes the skill callable as /change-at-a-glance.
    link "$SKILL" "$HOME/.kiro/skills/change-at-a-glance"
    local f="$HOME/.kiro/steering/vchange.md"
    if [ -e "$f" ] && ! grep -qF "$MARK" "$f"; then
      warn "$f exists and was not written by this script; skipped"
    else
      mkdir -p "$(dirname "$f")"
      kiro_file > "$f"
      say "wrote   $f"
    fi
  else
    say "skip    Kiro (no ~/.kiro)"
  fi
}

uninstall() {
  unlink_ours "$BIN/vchange"
  unlink_ours "$HOME/.claude/skills/vchange"
  unlink_ours "$HOME/.codex/skills/vchange"
  unlink_ours "$HOME/.kiro/skills/change-at-a-glance"
  local f="$HOME/.kiro/steering/vchange.md"
  if [ -f "$f" ] && [ ! -L "$f" ] && grep -qF "$MARK" "$f"; then rm "$f"; say "removed $f"; fi
}

case "$MODE" in
  install) install ;;
  --uninstall|uninstall) uninstall ;;
  *) say "usage: $0 [--uninstall]"; exit 2 ;;
esac

#!/usr/bin/env bash
# Install the `vchange` CLI and the agent skill by symlinks into this repo.
#   ./install.sh              install (safe to run again)
#   ./install.sh --uninstall  remove only what this script created
# Never overwrites a path it did not create; prints a warning instead.
set -euo pipefail

REPO="$(cd "$(dirname "$0")" && pwd -P)"
SKILL="$REPO/skill"
BIN="$HOME/.local/bin"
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

# unlink_ours DST: remove DST only if it is a symlink into this repo.
unlink_ours() {
  local dst="$1"
  if [ -L "$dst" ]; then
    case "$(readlink "$dst")" in
      "$REPO"/*) rm "$dst"; say "removed $dst"; return ;;
    esac
    warn "$dst points outside this repo; left alone"
  fi
}

install() {
  link "$SKILL/scripts/vchange" "$BIN/vchange"
  case ":$PATH:" in
    *":$BIN:"*) ;;
    *) warn "$BIN is not on PATH; add: export PATH=\"$BIN:\$PATH\"" ;;
  esac
  if [ -d "$HOME/.claude" ]; then link "$SKILL" "$HOME/.claude/skills/vchange"; else say "skip    Claude Code (no ~/.claude)"; fi
  if [ -d "$HOME/.codex" ];  then link "$SKILL" "$HOME/.codex/skills/vchange";  else say "skip    Codex (no ~/.codex)"; fi
}

uninstall() {
  unlink_ours "$BIN/vchange"
  unlink_ours "$HOME/.claude/skills/vchange"
  unlink_ours "$HOME/.codex/skills/vchange"
}

case "$MODE" in
  install) install ;;
  --uninstall|uninstall) uninstall ;;
  *) say "usage: $0 [--uninstall]"; exit 2 ;;
esac

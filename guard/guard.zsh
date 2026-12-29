# Sourced by Claude Code before every shell command (guard.py adds it to CLAUDE_ENV_FILE).
[ -n "$ZSH_VERSION" ] && setopt no_nomatch  # a pattern with no match is passed on as typed, as in bash, instead of dropping the command
for _d in "$HOME/.local/bin" "$HOME/bin" "$HOME/.claude/bin" "$HOME/.cargo/bin" "$HOME/go/bin" /opt/homebrew/bin /usr/local/bin "$PAPERCUTS_BIN"; do
  # added at the end, so nothing that works today changes; $PAPERCUTS_BIN holds a `timeout`, used only when there is no other
  [ -d "$_d" ] && case ":$PATH:" in *":$_d:"*) ;; *) export PATH="$PATH:$_d" ;; esac
done
unset _d

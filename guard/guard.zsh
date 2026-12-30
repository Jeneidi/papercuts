# Sourced by Claude Code before every shell command (guard.py adds it to CLAUDE_ENV_FILE).
for _d in "$HOME/.local/bin" "$HOME/bin" "$HOME/.claude/bin" "$HOME/.cargo/bin" "$HOME/go/bin" /opt/homebrew/bin /usr/local/bin "$PAPERCUTS_BIN"; do
  # added at the end, so nothing that works today changes; $PAPERCUTS_BIN holds a `timeout`, used only when there is no other
  [ -d "$_d" ] && case ":$PATH:" in *":$_d:"*) ;; *) export PATH="$PATH:$_d" ;; esac
done
unset _d
[ -n "$ZSH_VERSION" ] || return 0

setopt no_nomatch no_equals  # a pattern with no match, or a word like ===, is passed on as typed, as in bash, instead of dropping the command

# The rest reads the text of the command that is about to run, and does nothing unless it finds one of these forms.
_pc=${${ZSH_EXECUTION_STRING//\'\\\'\'/\'}//\'\"\'\"\'/\'}  # it stands in eval '...', where each quote of its own is written '\'' or '"'"'

# Options of the Linux (GNU) tools that the Mac's own refuse. Each function changes only these options and leaves the rest to the Mac's tool.
if [[ $_pc == *head*' -'(n|0|-lines)* ]] && (( ! $+functions[head] )); then
  function head {  # -n -5 is all but the last 5 lines, -0 is none
    local n a; local -a rest
    for a; do
      if [[ $n == next ]]; then n=$a; continue; fi
      case $a in
        (-n|--lines) n=next ;;
        (-n?*) n=${a#-n} ;;
        (--lines=*) n=${a#*=} ;;
        (-0) n=0 ;;
        (*) rest+=("$a") ;;
      esac
    done
    if [[ $n != (0|-<->) || $#rest -gt 1 || $rest[1] == -?* ]]; then command head "$@"
    elif (( n == 0 )); then [[ $n == 0 ]] || command cat "$rest[@]"
    else command cat "$rest[@]" | LC_ALL=C command awk -v n=${n#-} 'NR > n { print b[NR % n] } { b[NR % n] = $0 }'; return $pipestatus[1]
    fi
  }
fi
if [[ $_pc == *cat*' -'*[AET]* ]] && (( ! $+functions[cat] )); then
  function cat {  # -A shows tabs, line ends and control characters
    local -a w=("$@"); local i
    for (( i = 1; i <= $#w; i++ )); do
      case $w[i] in
        (--) break ;;
        (--*) ;;
        (-?*) w[i]=${${${w[i]//A/evt}//E/e}//T/t} ;;
      esac
    done
    command cat "$w[@]"
  }
fi
if [[ $_pc == *--time-style* ]] && (( ! $+functions[ls] )); then
  function ls {
    local a; local -a style rest
    for a; do
      case $a in
        (--time-style=+*) style=(-D "${a#*=+}") ;;
        (--time-style=full-iso) style=(-D '%F %T %z') ;;
        (--time-style=long-iso) style=(-D '%F %H:%M') ;;
        (--time-style=iso) style=(-D '%m-%d %H:%M') ;;
        (*) rest+=("$a") ;;
      esac
    done
    command ls "$style[@]" "$rest[@]"
  }
fi
if [[ $_pc == *sed*' -'(|[Enrsu])(|[Enrsu])(i|-in-place)' '* ]] && (( ! $+functions[sed] )); then
  function sed {  # -i 's/a/b/' file: the Mac's sed takes the script for the ending of a backup copy
    local -a w=("$@"); local i
    for (( i = 1; i < $#w; i++ )); do
      case $w[i] in
        (--in-place) w[i]=(-i ''); break ;;
        (-i|-[Enrsu]i|-[Enrsu][Enrsu]i)
          [[ -n $w[i+1] && $w[i+1] == (-*|<->[dpq]|*[^A-Za-z0-9._~-]*) ]] && w[i]=("$w[i]" '')
          break ;;
        (-e|-f) (( i++ )) ;;
        (-*) ;;
        (*) break ;;
      esac
    done
    command sed "$w[@]"
  }
fi

# AB="agent-browser --session s"; $AB open      bash splits $AB into words, zsh looks for one program with the whole text as its name.
# If the command keeps a command or options in a variable, a bare $AB is split here too. "$AB" stays whole, and so does a path with a space.
_rest=$_pc
_set='(^|[^A-Za-z0-9_$])([A-Za-z_][A-Za-z0-9_]*)=["'\'']([^"'\''[:space:]]+)[[:space:]]+([^"'\''[:space:]][^"'\''[:space:]]?)'
while [[ $_rest =~ $_set ]]; do
  _var=$match[2] _word=$match[3] _next=$match[4] _rest=${_rest[MEND+1,-1]}
  _use="[$]($_var|[{]${_var}[}])([[:space:];|&)']|$)"
  if [[ $_word == -[-A-Za-z]* ]]; then
    [[ $_pc =~ "\\[[^]]*$_use" ]] && continue  # [ $AB = x ] compares it, so it is text
  elif [[ $_next != -[-A-Za-z] && ! -x $_word ]] && { [[ $_word == */* ]] || ! whence -- $_word >/dev/null } || [[ ! $_pc =~ "(eval '|[;|&({\`"$'\n'"]|(do|then|else|if|while|!)[[:space:]])[[:space:]]*$_use" ]]; then
    continue  # a path with a space, or never used as a command
  fi
  alias -g "\$$_var=\${=$_var}" "\${$_var}=\${=$_var}"
done
unset _rest _set _use _var _word _next

# Claude Code switches glob qualifiers such as *.txt(N) off, because some of them run code: *(e:'command':). If the command holds only
# harmless ones, they go on again for this one command. guard.py decides that. The trap waits until Claude Code has set its own options.
if [[ $_pc =~ '[]*?/][^[:space:];|&()]*[(][]N./@DFrwxRWXUoOnLmacdMhkws^[0-9,+-]+[)]' ]] && print -r -- "$ZSH_EXECUTION_STRING" | python3 -I "${PAPERCUTS_BIN:h}/guard.py" qualifiers 2>/dev/null; then
  trap '[[ $ZSH_EVAL_CONTEXT == *eval* ]] && { setopt bare_glob_qual; trap - DEBUG }' DEBUG
fi
unset _pc

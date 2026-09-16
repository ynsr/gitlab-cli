"""Shell completion for gitlab-cli: `completion <shell>` prints an init
script for bash, zsh, or fish; `completion install` adds the eval line to
your rc file (idempotent marker-block edit with .bak backup).

Eval lines:
  bash/zsh:  eval "$(gitlab-cli completion bash)"
  fish:      gitlab-cli completion fish | source
"""

import os
import re
import sys
from pathlib import Path

_COMPLETION_COMMANDS = [
    "projects",
    "search",
    "create",
    "issue",
    "setup",
    "help",
    "completion",
]

_PROG = "gitlab-cli"
SUPPORTED_SHELLS = ("bash", "zsh", "fish")
RC_FILES = {
    "bash": "~/.bashrc",
    "zsh": "~/.zshrc",
    "fish": "~/.config/fish/config.fish",
}
START_MARKER = f"# >>> {_PROG} completions >>>"
END_MARKER = f"# <<< {_PROG} completions <<<"

_INSTALL_USAGE = f"""Usage: gitlab-cli completion install [shell] [--rcfile FILE] [--yes]

  gitlab-cli completion install              # detect shell from $SHELL
  gitlab-cli completion install bash         # explicit shell
  gitlab-cli completion install zsh --rcfile ~/.zshrc --yes

Adds an idempotent marker block to your rc file ({RC_FILES['bash']},
{RC_FILES['zsh']}, or {RC_FILES['fish']}) that loads completions on every shell
start. Keeps a .bak backup; re-running is a no-op.
"""


def detect_shell():
    """Best-effort shell name from $SHELL; None if unknown/unsupported."""
    shell = os.path.basename(os.environ.get("SHELL", "")).strip()
    return shell if shell in SUPPORTED_SHELLS else None


def eval_line(shell):
    """The rc line that loads the completion script for the given shell."""
    if shell == "fish":
        return f"{_PROG} completion fish | source"
    return f'eval "$({_PROG} completion {shell})"'


def install_snippet(shell):
    """Marker block written into the rc file. zsh needs compinit first."""
    lines = [START_MARKER]
    if shell == "zsh":
        lines.append(f"autoload -U compinit && compinit  # required for completion (added by {_PROG})")
    lines.append(eval_line(shell))
    lines.append(END_MARKER)
    return "\n".join(lines) + "\n"


def install_completion(shell, rcfile=None):
    """Idempotently ensure the marker block is in the rc file.

    Returns (rc path, changed). Atomic write (tmp + rename); keeps a .bak
    copy before the first modification. A stale block from an older version
    is replaced, not duplicated. Raises ValueError on unsupported shell.
    """
    if shell not in SUPPORTED_SHELLS:
        raise ValueError(f"unsupported shell {shell!r} (choose from: {', '.join(SUPPORTED_SHELLS)})")
    rc = Path(rcfile).expanduser() if rcfile else Path(RC_FILES[shell]).expanduser()
    snippet = install_snippet(shell)
    existing = rc.read_text(encoding="utf-8") if rc.is_file() else ""
    if snippet.strip() in existing:
        return rc, False
    pattern = re.compile(
        re.escape(START_MARKER) + r".*?" + re.escape(END_MARKER) + r"\n?",
        re.DOTALL,
    )
    if pattern.search(existing):
        updated = pattern.sub(snippet, existing)
    else:
        sep = "" if not existing or existing.endswith("\n") else "\n"
        updated = existing + (sep + "\n" if existing else "") + snippet
    rc.parent.mkdir(parents=True, exist_ok=True)
    if rc.is_file():
        import shutil
        shutil.copy2(rc, rc.parent / (rc.name + ".bak"))  # backup before overwrite
    tmp = rc.parent / (rc.name + ".tmp")
    tmp.write_text(updated, encoding="utf-8")
    tmp.replace(rc)
    return rc, True


def cmd_completion(shell):
    """Print a shell completion script for bash, zsh, or fish."""
    shell = shell.lower().strip()
    if shell == "bash":
        print(_bash_completion())
    elif shell == "zsh":
        print(_zsh_completion())
    elif shell == "fish":
        print(_fish_completion())
    else:
        print(f"Unknown shell: {shell}", file=sys.stderr)
        print("Supported shells: bash, zsh, fish", file=sys.stderr)
        sys.exit(1)


def cmd_completion_install(args):
    """Handle `completion install [shell] [--rcfile FILE] [--yes]`."""
    shell = None
    rcfile = None
    yes = False
    rest = []
    i = 0
    while i < len(args):
        a = args[i]
        if a in ("--help", "-h"):
            print(_INSTALL_USAGE.strip())
            return
        elif a == "--rcfile" and i + 1 < len(args):
            rcfile = args[i + 1]
            i += 2
        elif a in ("--yes", "--force"):
            yes = True
            i += 1
        elif a == "--":
            rest.extend(args[i + 1:])
            break
        else:
            rest.append(a)
            i += 1
    if len(rest) > 1:
        print(_INSTALL_USAGE.strip(), file=sys.stderr)
        sys.exit(1)
    resolved = (rest[0].lower().strip() if rest else None) or detect_shell()
    if resolved is None:
        print(
            f"Error: cannot detect shell from $SHELL={os.environ.get('SHELL', '')!r}; "
            "pass bash, zsh, or fish explicitly.",
            file=sys.stderr,
        )
        sys.exit(1)
    if not yes and sys.stdin.isatty():
        answer = input(f"Add {_PROG} completion to your {resolved} rc file? [y/N] ").strip().lower()
        if answer not in ("y", "yes"):
            print("Aborted — nothing written.", file=sys.stderr)
            sys.exit(1)
    try:
        rc, changed = install_completion(resolved, rcfile)
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        sys.exit(1)
    if changed:
        print(f"installed {_PROG} completion for {resolved} in {rc}", file=sys.stderr)
        print(f"restart your shell or run: source {rc}", file=sys.stderr)
    else:
        print(f"already installed in {rc}", file=sys.stderr)


def _bash_completion():
    """Generate bash completion script."""
    cmds = " ".join(_COMPLETION_COMMANDS)
    return f"""# bash completion for gitlab-cli
_gitlab_cli()
{{
    local cur prev words cword
    _init_completion -s || return

    # top-level commands
    if [[ $cword -eq 1 ]]; then
        if [[ "$cur" == -* ]]; then
            COMPREPLY=($(compgen -W "--help -h --version" -- "$cur"))
        else
            COMPREPLY=($(compgen -W "{cmds}" -- "$cur"))
        fi
        return
    fi

    # sub-commands / flags
    case "${{words[1]}}" in
        search)
            if [[ "$cur" == -* ]]; then
                COMPREPLY=($(compgen -W "--limit --saved --list-filters --format --timeout --retries --retry-delay --help -h" -- "$cur"))
            fi
            ;;
        issue)
            if [[ $cword -eq 2 ]]; then
                if [[ "$cur" == -* ]]; then
                    COMPREPLY=($(compgen -W "--help -h" -- "$cur"))
                fi
            elif [[ $cword -eq 3 ]]; then
                local subs="comments comment add-comment update close reopen edit-comment delete"
                COMPREPLY=($(compgen -W "$subs" -- "$cur"))
            elif [[ $cword -ge 4 ]]; then
                case "${{words[3]}}" in
                    comments)
                        COMPREPLY=($(compgen -W "--limit --page --desc --format --timeout --retries --retry-delay --help -h" -- "$cur"))
                        ;;
                    update)
                        COMPREPLY=($(compgen -W "--summary --description --assignee --timeout --retries --retry-delay --help -h" -- "$cur"))
                        ;;
                    comment)
                        if [[ "$cur" != -* ]]; then
                            # suggest numeric IDs; no dynamic lookup
                            COMPREPLY=()
                        else
                            COMPREPLY=($(compgen -W "--format --timeout --retries --retry-delay --help -h" -- "$cur"))
                        fi
                        ;;
                    add-comment)
                        COMPREPLY=($(compgen -W "--body --timeout --retries --retry-delay --help -h" -- "$cur"))
                        ;;
                    edit-comment)
                        COMPREPLY=($(compgen -W "--body --yes --dry-run --timeout --retries --retry-delay --help -h" -- "$cur"))
                        ;;
                    delete)
                        COMPREPLY=($(compgen -W "--yes --dry-run --timeout --retries --retry-delay --help -h" -- "$cur"))
                        ;;
                esac
            fi
            ;;
        create)
            if [[ "$cur" == -* ]]; then
                COMPREPLY=($(compgen -W "--project --summary --description --assignee --format --timeout --retries --retry-delay --help -h" -- "$cur"))
            fi
            ;;
        completion)
            if [[ $cword -eq 2 ]]; then
                COMPREPLY=($(compgen -W "bash zsh fish install" -- "$cur"))
            elif [[ "${{words[2]}}" == install && "$cur" == -* ]]; then
                COMPREPLY=($(compgen -W "--rcfile --yes --help -h" -- "$cur"))
            fi
            ;;
        *)
            if [[ "$cur" == -* ]]; then
                COMPREPLY=($(compgen -W "--help -h" -- "$cur"))
            fi
            ;;
    esac
}} && complete -F _gitlab_cli gitlab-cli
"""


def _zsh_completion():
    """Generate zsh completion script."""
    return """#compdef gitlab-cli

_gitlab_cli_commands() {
    local -a commands
    commands=(
        'projects:List accessible projects'
        'search:Search issues across projects'
        'create:Create a new issue'
        'issue:Show issue detail and work with issues'
        'setup:Configure GitLab credentials'
        'help:Print help text'
        'completion:Print or install a shell completion script'
    )
    _describe -t commands 'command' commands
}

_gitlab_cli_issue_sub() {
    local -a subs
    subs=(
        'comments:List paginated comments'
        'comment:Show full comment detail'
        'add-comment:Add a comment to an issue'
        'update:Update summary/description/assignee'
        'close:Close an issue'
        'reopen:Reopen an issue'
        'edit-comment:Edit a comment'
        'delete:Delete an issue'
    )
    _describe -t subcommands 'subcommand' subs
}

_gitlab_cli_completion_shells() {
    local -a shells
    shells=('bash:Bash shell' 'zsh:Zsh shell' 'fish:Fish shell' 'install:Install the eval line into your rc file')
    _describe -t shells 'shell' shells
}

_gitlab_cli() {
    local context state state_descr line
    typeset -A opt_args

    _arguments -C \\
        '(- *)'{-h,--help}'[Show help]' \\
        '--version[Show version]' \\
        '1:command:->cmds' \\
        '*::arg:->args'

    case "$state" in
        cmds)
            _gitlab_cli_commands
            ;;
        args)
            case "$words[1]" in
                search)
                    _arguments \\
                        '(-h --help)'{-h,--help}'[Show help]' \\
                        '--limit=[Max results]:number' \\
                        '--saved=[Saved filter]:filter' \\
                        '--list-filters[List saved filters]' \\
                        '--format=[Output format]:format:(table json)' \\
                        '--timeout=[Request timeout in seconds]:number' \\
                        '--retries=[Retry attempts]:number' \\
                        '--retry-delay=[Base retry delay in seconds]:number' \\
                        '*:key=value params'
                    ;;
                create)
                    _arguments \\
                        '(-h --help)'{-h,--help}'[Show help]' \\
                        '--project=[Project ref]:project' \\
                        '--summary=[Issue title]:text' \\
                        '--description=[Issue description]:text' \\
                        '--assignee=[Assignee username]:user' \\
                        '--format=[Output format]:format:(table json)' \\
                        '--timeout=[Request timeout in seconds]:number' \\
                        '--retries=[Retry attempts]:number' \\
                        '--retry-delay=[Base retry delay in seconds]:number'
                    ;;
                issue)
                    if [[ $CURRENT -eq 3 ]]; then
                        _arguments '(-h --help)'{-h,--help}'[Show help]'
                    elif [[ $CURRENT -eq 4 ]]; then
                        _arguments '(-h --help)'{-h,--help}'[Show help]'
                        _gitlab_cli_issue_sub
                    elif [[ $CURRENT -eq 5 ]]; then
                        # sub-args
                        case "$words[4]" in
                            comments)
                                _arguments \\
                                    '(-h --help)'{-h,--help}'[Show help]' \\
                                    '--limit=[Comments per page]:number' \\
                                    '--page=[Page number]:number' \\
                                    '--desc[Newest-first order]' \\
                                    '--format=[Output format]:format:(table json)' \\
                                    '--timeout=[Request timeout in seconds]:number' \\
                                    '--retries=[Retry attempts]:number' \\
                                    '--retry-delay=[Base retry delay in seconds]:number'
                                ;;
                            comment)
                                _arguments \\
                                    '(-h --help)'{-h,--help}'[Show help]' \\
                                    '--format=[Output format]:format:(table json)' \\
                                    '--timeout=[Request timeout in seconds]:number' \\
                                    '--retries=[Retry attempts]:number' \\
                                    '--retry-delay=[Base retry delay in seconds]:number' \\
                                    '*:comment ID'
                                ;;
                            add-comment)
                                _arguments \\
                                    '(-h --help)'{-h,--help}'[Show help]' \\
                                    '--body=[Comment body text]:text' \\
                                    '--timeout=[Request timeout in seconds]:number' \\
                                    '--retries=[Retry attempts]:number' \\
                                    '--retry-delay=[Base retry delay in seconds]:number'
                                ;;
                            update)
                                _arguments \\
                                    '(-h --help)'{-h,--help}'[Show help]' \\
                                    '--summary=[New title]:text' \\
                                    '--description=[New description]:text' \\
                                    '--assignee=[Assignee username]:user' \\
                                    '--timeout=[Request timeout in seconds]:number' \\
                                    '--retries=[Retry attempts]:number' \\
                                    '--retry-delay=[Base retry delay in seconds]:number'
                                ;;
                            edit-comment)
                                _arguments \\
                                    '(-h --help)'{-h,--help}'[Show help]' \\
                                    '--body=[New comment body]:text' \\
                                    '--yes[Confirm the overwrite]' \\
                                    '--dry-run[Preview without editing]' \\
                                    '--timeout=[Request timeout in seconds]:number' \\
                                    '--retries=[Retry attempts]:number' \\
                                    '--retry-delay=[Base retry delay in seconds]:number' \\
                                    '*:comment ID'
                                ;;
                            delete)
                                _arguments \\
                                    '(-h --help)'{-h,--help}'[Show help]' \\
                                    '--yes[Confirm permanent deletion]' \\
                                    '--dry-run[Preview without deleting]' \\
                                    '--timeout=[Request timeout in seconds]:number' \\
                                    '--retries=[Retry attempts]:number' \\
                                    '--retry-delay=[Base retry delay in seconds]:number'
                                ;;
                        esac
                    fi
                    ;;
                completion)
                    if [[ $words[3] == install ]]; then
                        _arguments \\
                            '(-h --help)'{-h,--help}'[Show help]' \\
                            '--rcfile=[Rc file to edit]:file:_files' \\
                            '--yes[Skip confirmation]'
                    else
                        _arguments '1:shell:->shells'
                    fi
                    ;;
                *)
                    _arguments '(-h --help)'{-h,--help}'[Show help]'
                    ;;
            esac
            ;;
        shells)
            _gitlab_cli_completion_shells
            ;;
    esac
}

_gitlab_cli
"""


def _fish_completion():
    """Generate fish completion script."""
    return """# fish completion for gitlab-cli
function __fish_gitlab_cli_needs_command
    set cmd (commandline -opc)
    if [ (count $cmd) -eq 1 ]
        return 0
    end
    return 1
end

function __fish_gitlab_cli_using_command
    set cmd (commandline -opc)
    if [ (count $cmd) -gt 1 ]
        if [ $argv[1] = $cmd[2] ]
            return 0
        end
    end
    return 1
end

function __fish_gitlab_cli_using_issue_sub
    # Flags for `gitlab-cli issue <project> <iid> <sub> ...` — sub is token 5.
    set cmd (commandline -opc)
    if [ (count $cmd) -gt 4 ]
        if [ $cmd[2] = issue ]
            if [ $argv[1] = $cmd[5] ]
                return 0
            end
        end
    end
    return 1
end

function __fish_gitlab_cli_using_completion_sub
    # Flags for `gitlab-cli completion <sub> ...` — sub is token 3.
    set cmd (commandline -opc)
    if [ (count $cmd) -gt 2 ]
        if [ $cmd[2] = completion ]
            if [ $argv[1] = $cmd[3] ]
                return 0
            end
        end
    end
    return 1
end

# top-level commands
complete -c gitlab-cli -f -n '__fish_gitlab_cli_needs_command' -a projects -d 'List accessible projects'
complete -c gitlab-cli -f -n '__fish_gitlab_cli_needs_command' -a search -d 'Search issues across projects'
complete -c gitlab-cli -f -n '__fish_gitlab_cli_needs_command' -a create -d 'Create a new issue'
complete -c gitlab-cli -f -n '__fish_gitlab_cli_needs_command' -a issue -d 'Show issue detail and work with issues'
complete -c gitlab-cli -f -n '__fish_gitlab_cli_needs_command' -a setup -d 'Configure GitLab credentials'
complete -c gitlab-cli -f -n '__fish_gitlab_cli_needs_command' -a help -d 'Print help text'
complete -c gitlab-cli -f -n '__fish_gitlab_cli_needs_command' -a completion -d 'Print or install a shell completion script'

# top-level flags
complete -c gitlab-cli -f -n '__fish_gitlab_cli_needs_command' -s h -l help -d 'Show help'
complete -c gitlab-cli -f -n '__fish_gitlab_cli_needs_command' -l version -d 'Show version'

# completion subcommand
complete -c gitlab-cli -f -n '__fish_gitlab_cli_using_command completion' -s h -l help -d 'Show help'
complete -c gitlab-cli -f -n '__fish_gitlab_cli_using_command completion' -a bash -d 'Bash completions'
complete -c gitlab-cli -f -n '__fish_gitlab_cli_using_command completion' -a zsh -d 'Zsh completions'
complete -c gitlab-cli -f -n '__fish_gitlab_cli_using_command completion' -a fish -d 'Fish completions'
complete -c gitlab-cli -f -n '__fish_gitlab_cli_using_command completion' -a install -d 'Install the eval line into your rc file'

# completion install flags
complete -c gitlab-cli -f -n '__fish_gitlab_cli_using_completion_sub install' -s h -l help -d 'Show help'
complete -c gitlab-cli -f -n '__fish_gitlab_cli_using_completion_sub install' -l rcfile -d 'Rc file to edit'
complete -c gitlab-cli -f -n '__fish_gitlab_cli_using_completion_sub install' -l yes -d 'Skip confirmation'

# search flags
complete -c gitlab-cli -f -n '__fish_gitlab_cli_using_command search' -s h -l help -d 'Show help'
complete -c gitlab-cli -f -n '__fish_gitlab_cli_using_command search' -l limit -d 'Max results'
complete -c gitlab-cli -f -n '__fish_gitlab_cli_using_command search' -l saved -d 'Saved filter (comma-separated)'
complete -c gitlab-cli -f -n '__fish_gitlab_cli_using_command search' -l list-filters -d 'List saved filters'
complete -c gitlab-cli -f -n '__fish_gitlab_cli_using_command search' -l format -d 'Output format' -xa 'table json'
complete -c gitlab-cli -f -n '__fish_gitlab_cli_using_command search' -l timeout -d 'Request timeout (seconds)'
complete -c gitlab-cli -f -n '__fish_gitlab_cli_using_command search' -l retries -d 'Retry attempts'
complete -c gitlab-cli -f -n '__fish_gitlab_cli_using_command search' -l retry-delay -d 'Base retry delay (seconds)'

# create flags
complete -c gitlab-cli -f -n '__fish_gitlab_cli_using_command create' -s h -l help -d 'Show help'
complete -c gitlab-cli -f -n '__fish_gitlab_cli_using_command create' -l project -d 'Project ref'
complete -c gitlab-cli -f -n '__fish_gitlab_cli_using_command create' -l summary -d 'Issue title'
complete -c gitlab-cli -f -n '__fish_gitlab_cli_using_command create' -l description -d 'Issue description'
complete -c gitlab-cli -f -n '__fish_gitlab_cli_using_command create' -l assignee -d 'Assignee username'
complete -c gitlab-cli -f -n '__fish_gitlab_cli_using_command create' -l format -d 'Output format' -xa 'table json'
complete -c gitlab-cli -f -n '__fish_gitlab_cli_using_command create' -l timeout -d 'Request timeout (seconds)'
complete -c gitlab-cli -f -n '__fish_gitlab_cli_using_command create' -l retries -d 'Retry attempts'
complete -c gitlab-cli -f -n '__fish_gitlab_cli_using_command create' -l retry-delay -d 'Base retry delay (seconds)'

# issue subcommands
complete -c gitlab-cli -f -n '__fish_gitlab_cli_using_command issue' -a comments -d 'List paginated comments'
complete -c gitlab-cli -f -n '__fish_gitlab_cli_using_command issue' -a 'comment' -d 'Show full comment detail'
complete -c gitlab-cli -f -n '__fish_gitlab_cli_using_command issue' -a 'add-comment' -d 'Add a comment'
complete -c gitlab-cli -f -n '__fish_gitlab_cli_using_command issue' -a 'update' -d 'Update summary/description/assignee'
complete -c gitlab-cli -f -n '__fish_gitlab_cli_using_command issue' -a 'close' -d 'Close an issue'
complete -c gitlab-cli -f -n '__fish_gitlab_cli_using_command issue' -a 'reopen' -d 'Reopen an issue'
complete -c gitlab-cli -f -n '__fish_gitlab_cli_using_command issue' -a 'edit-comment' -d 'Edit a comment'
complete -c gitlab-cli -f -n '__fish_gitlab_cli_using_command issue' -a 'delete' -d 'Delete an issue'
complete -c gitlab-cli -f -n '__fish_gitlab_cli_using_command issue' -s h -l help -d 'Show help'

# issue comments flags
complete -c gitlab-cli -f -n '__fish_gitlab_cli_using_issue_sub comments' -s h -l help -d 'Show help'
complete -c gitlab-cli -f -n '__fish_gitlab_cli_using_issue_sub comments' -l limit -d 'Comments per page'
complete -c gitlab-cli -f -n '__fish_gitlab_cli_using_issue_sub comments' -l page -d 'Page number'
complete -c gitlab-cli -f -n '__fish_gitlab_cli_using_issue_sub comments' -l desc -d 'Newest-first order'
complete -c gitlab-cli -f -n '__fish_gitlab_cli_using_issue_sub comments' -l format -d 'Output format' -xa 'table json'
complete -c gitlab-cli -f -n '__fish_gitlab_cli_using_issue_sub comments' -l timeout -d 'Request timeout (seconds)'
complete -c gitlab-cli -f -n '__fish_gitlab_cli_using_issue_sub comments' -l retries -d 'Retry attempts'
complete -c gitlab-cli -f -n '__fish_gitlab_cli_using_issue_sub comments' -l retry-delay -d 'Base retry delay (seconds)'

# issue comment flags
complete -c gitlab-cli -f -n '__fish_gitlab_cli_using_issue_sub comment' -s h -l help -d 'Show help'
complete -c gitlab-cli -f -n '__fish_gitlab_cli_using_issue_sub comment' -l format -d 'Output format' -xa 'table json'
complete -c gitlab-cli -f -n '__fish_gitlab_cli_using_issue_sub comment' -l timeout -d 'Request timeout (seconds)'
complete -c gitlab-cli -f -n '__fish_gitlab_cli_using_issue_sub comment' -l retries -d 'Retry attempts'
complete -c gitlab-cli -f -n '__fish_gitlab_cli_using_issue_sub comment' -l retry-delay -d 'Base retry delay (seconds)'

# issue add-comment flags
complete -c gitlab-cli -f -n '__fish_gitlab_cli_using_issue_sub add-comment' -s h -l help -d 'Show help'
complete -c gitlab-cli -f -n '__fish_gitlab_cli_using_issue_sub add-comment' -l body -d 'Comment body text'
complete -c gitlab-cli -f -n '__fish_gitlab_cli_using_issue_sub add-comment' -l timeout -d 'Request timeout (seconds)'
complete -c gitlab-cli -f -n '__fish_gitlab_cli_using_issue_sub add-comment' -l retries -d 'Retry attempts'
complete -c gitlab-cli -f -n '__fish_gitlab_cli_using_issue_sub add-comment' -l retry-delay -d 'Base retry delay (seconds)'

# issue update flags
complete -c gitlab-cli -f -n '__fish_gitlab_cli_using_issue_sub update' -s h -l help -d 'Show help'
complete -c gitlab-cli -f -n '__fish_gitlab_cli_using_issue_sub update' -l summary -d 'New title'
complete -c gitlab-cli -f -n '__fish_gitlab_cli_using_issue_sub update' -l description -d 'New description'
complete -c gitlab-cli -f -n '__fish_gitlab_cli_using_issue_sub update' -l assignee -d 'New assignee username'
complete -c gitlab-cli -f -n '__fish_gitlab_cli_using_issue_sub update' -l timeout -d 'Request timeout (seconds)'
complete -c gitlab-cli -f -n '__fish_gitlab_cli_using_issue_sub update' -l retries -d 'Retry attempts'
complete -c gitlab-cli -f -n '__fish_gitlab_cli_using_issue_sub update' -l retry-delay -d 'Base retry delay (seconds)'

# issue close/reopen flags
complete -c gitlab-cli -f -n '__fish_gitlab_cli_using_issue_sub close' -s h -l help -d 'Show help'
complete -c gitlab-cli -f -n '__fish_gitlab_cli_using_issue_sub close' -l timeout -d 'Request timeout (seconds)'
complete -c gitlab-cli -f -n '__fish_gitlab_cli_using_issue_sub close' -l retries -d 'Retry attempts'
complete -c gitlab-cli -f -n '__fish_gitlab_cli_using_issue_sub close' -l retry-delay -d 'Base retry delay (seconds)'
complete -c gitlab-cli -f -n '__fish_gitlab_cli_using_issue_sub reopen' -s h -l help -d 'Show help'
complete -c gitlab-cli -f -n '__fish_gitlab_cli_using_issue_sub reopen' -l timeout -d 'Request timeout (seconds)'
complete -c gitlab-cli -f -n '__fish_gitlab_cli_using_issue_sub reopen' -l retries -d 'Retry attempts'
complete -c gitlab-cli -f -n '__fish_gitlab_cli_using_issue_sub reopen' -l retry-delay -d 'Base retry delay (seconds)'

# issue edit-comment flags
complete -c gitlab-cli -f -n '__fish_gitlab_cli_using_issue_sub edit-comment' -s h -l help -d 'Show help'
complete -c gitlab-cli -f -n '__fish_gitlab_cli_using_issue_sub edit-comment' -l body -d 'New comment body text'
complete -c gitlab-cli -f -n '__fish_gitlab_cli_using_issue_sub edit-comment' -l yes -d 'Confirm the overwrite'
complete -c gitlab-cli -f -n '__fish_gitlab_cli_using_issue_sub edit-comment' -l dry-run -d 'Preview without editing'
complete -c gitlab-cli -f -n '__fish_gitlab_cli_using_issue_sub edit-comment' -l timeout -d 'Request timeout (seconds)'
complete -c gitlab-cli -f -n '__fish_gitlab_cli_using_issue_sub edit-comment' -l retries -d 'Retry attempts'
complete -c gitlab-cli -f -n '__fish_gitlab_cli_using_issue_sub edit-comment' -l retry-delay -d 'Base retry delay (seconds)'

# issue delete flags
complete -c gitlab-cli -f -n '__fish_gitlab_cli_using_issue_sub delete' -s h -l help -d 'Show help'
complete -c gitlab-cli -f -n '__fish_gitlab_cli_using_issue_sub delete' -l yes -d 'Confirm permanent deletion'
complete -c gitlab-cli -f -n '__fish_gitlab_cli_using_issue_sub delete' -l dry-run -d 'Preview without deleting'
complete -c gitlab-cli -f -n '__fish_gitlab_cli_using_issue_sub delete' -l timeout -d 'Request timeout (seconds)'
complete -c gitlab-cli -f -n '__fish_gitlab_cli_using_issue_sub delete' -l retries -d 'Retry attempts'
complete -c gitlab-cli -f -n '__fish_gitlab_cli_using_issue_sub delete' -l retry-delay -d 'Base retry delay (seconds)'
"""

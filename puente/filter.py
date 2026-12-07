"""Permission filter: decides, for every action Claude Code wants to take,
whether it runs on its own (ALLOW), is refused (DENY) or needs you (ASK).

The rule of thumb: reading and working inside the project's own folder runs
on its own; anything that deletes, installs, touches the system, goes outside
the folder, reaches the network or touches production is asked to you.
When in doubt, it ASKS. This module has no side effects and is fully testable.
"""
from __future__ import annotations

import glob
import os
import re
import shlex
import time
from dataclasses import dataclass

from .config import Config, Project
from .guard import is_secret_file, touches_secret

ALLOW, DENY, ASK = "allow", "deny", "ask"

READ_TOOLS = {"Read", "Glob", "Grep"}
WRITE_TOOLS = {"Write", "Edit", "NotebookEdit"}
HARMLESS_TOOLS = {"TodoWrite", "ToolSearch"}
WEB_TOOLS = {"WebSearch", "WebFetch"}
PATH_FIELDS = ("file_path", "path", "notebook_path")

# Commands that only LOOK. They run on their own (also in production), after
# the extra checks in _read_only_piece(). awk, sed and env are left out on
# purpose: they can run other programs from inside.
READ_ONLY = [
    "ls", "cat", "head", "tail", "wc", "pwd", "echo", "grep", "egrep", "fgrep", "find",
    "stat", "file", "du", "df", "diff", "sort", "uniq", "cut", "tr", "nl", "tac",
    "basename", "dirname", "realpath", "readlink", "date", "which", "md5sum", "sha256sum",
    "git status", "git diff", "git log", "git show", "git branch", "git ls-files",
    "php -l", "node --check",
    "unzip -l",
    "docker ps", "docker compose ps", "docker compose logs", "docker logs",
]
# Compared word by word (the words the shell really sees), longest first.
_READ_ONLY_WORDS = sorted((tuple(c.split()) for c in READ_ONLY), key=len, reverse=True)
# Allowed only exactly like this, with nothing after.
EXACT_ONLY = {("python3", "--version"), ("python", "--version"), ("node", "--version"),
              ("php", "--version"), ("git", "--version")}

# Not here on purpose, because they can run other programs while "only looking":
# tar (-I, --checkpoint-action=exec), python3 -m (imports a module of the same name
# from the current folder). sort and node --check are allowed only with safe options.

# Commands that write, but only inside the project folder (never in production),
# and only with these options: others can rename, link or write somewhere else
# (cp -t, cp --backup --suffix, cp -s, mkdir -m, touch -r).
WRITE_IN_FOLDER = {
    "mkdir": (set("pv"), {"--parents", "--verbose"}),
    "touch": (set("acm"), {"--no-create"}),
    "cp": (set("rRpfvnu"), {"--recursive", "--force", "--verbose", "--no-clobber", "--update"}),
}

# Folders whose content changes what programs do (git runs commands configured in
# .git/config; Claude Code reads .claude/). Writing there is always asked to you.
PROTECTED_DIRS = {".git", ".claude"}
PROTECTED_FILES = {".gitmodules", ".mcp.json"}

# sort: only options that cannot write files or run programs (--compress-program can).
SORT_SAFE_SHORT = set("bdfghinMRrsuVz")

# The moment Puente started. A script written after it is "new" and always asked,
# also in a later task (writing in one task and running it in the next one).
SERVER_STARTED = time.time()

FIND_DANGEROUS = {"-delete", "-exec", "-execdir", "-ok", "-okdir", "-fprint", "-fprint0",
                  "-fprintf", "-fls", "-files0-from"}
GIT_BRANCH_SAFE = {"-a", "-r", "-v", "-vv", "--all", "--remotes", "--verbose", "--list",
                   "--show-current"}
# Grep tool, in a folder with .env files: only these file types (ripgrep's "sh" and
# others include dot files).
GREP_SAFE_TYPES = {"py", "js", "ts", "php", "html", "css", "json", "md", "markdown", "go", "rust",
                   "java", "ruby", "c", "cpp", "yaml", "toml", "sql", "xml", "txt", "vue", "svelte",
                   "swift", "kotlin", "csharp", "lua", "sass", "less"}

RISK_HINTS = [
    (r"\b(rm|rmdir|shred|unlink|truncate)\b|-delete\b", "it deletes files"),
    (r"\b(mv)\b", "it moves or renames files"),
    (r"\b(sudo|su|chmod|chown|chgrp|systemctl|service|crontab|mount|umount|reboot|shutdown)\b",
     "it touches the system or permissions"),
    (r"\b(apt|apt-get|dnf|yum|pip|pip3|npm|pnpm|yarn|gem|cargo)\b", "it installs software"),
    (r"\b(curl|wget|ssh|scp|rsync|nc|ncat|ftp|sftp)\b", "it connects to other machines or to the internet"),
    (r"\b(mysql|mariadb|psql|mysqldump|pg_dump|sqlite3|mongo)\b", "it accesses a database"),
    (r"\bgit\s+(push|reset|clean|checkout|rebase|merge|commit)\b", "it changes the git history or publishes"),
    (r"\b(kill|pkill|killall)\b", "it stops running programs"),
    (r"\bdocker\b", "it controls containers"),
]

SECRET = "SECRET: "  # a problem that starts like this is denied, not asked


@dataclass(frozen=True)
class Decision:
    action: str
    reason: str
    no_review: bool = False  # True: only you can approve it (the AI reviewer is skipped)


def _abbrev(arg: str, full: str, minimum: int) -> bool:
    """GNU and git accept abbreviated long options (--outp = --output)."""
    name = arg.split("=", 1)[0]
    return len(name) >= minimum and full.startswith(name)


def _short(arg: str, letters: str) -> bool:
    """True if a short option (or a group like -rnf) carries one of these letters."""
    return arg.startswith("-") and not arg.startswith("--") and any(c in arg[1:] for c in letters)


def _resolve(path: str, base: str) -> str:
    raw = os.path.expanduser(str(path).strip().strip("'\""))
    if not os.path.isabs(raw):
        raw = os.path.join(base, raw)
    return os.path.realpath(raw)


def is_inside(path: str, root: str, base: str | None = None) -> bool:
    """True if path is root itself or inside it (no prefix confusion: /a/b2 is not inside /a/b)."""
    full = _resolve(path, base or root)
    root = os.path.realpath(root)
    return full == root or full.startswith(root + os.sep)


def _risk(command: str) -> str:
    for pattern, hint in RISK_HINTS:
        if re.search(pattern, command):
            return hint
    return "the filter does not recognise it as safe"


def scan_shell(command: str) -> tuple[str, str | None]:
    """Read the command the way the shell does, quote by quote.

    Returns (the command without the text inside single quotes, problem). The problem
    is anything that makes the shell see something different from what the filter
    reads: a backslash (it can hide a quote: echo \\" ; rm x ; echo \\"), braces
    (.{e,x}nv becomes .env), parentheses (a sub-shell) or control characters."""
    out, state, problem = [], None, None
    for ch in command:
        if state == "'":
            if ch == "'":
                state = None
                out.append(ch)
            continue  # literal for the shell: ignored
        if ch == "\\":
            problem = problem or "uses a backslash (it can hide quotes or file names)"
        elif ord(ch) < 32 and ch not in "\n\t":
            problem = problem or "has control characters"
        if state == '"':
            if ch == '"':
                state = None
            out.append(ch)
            continue
        if ch in ("'", '"'):
            state = ch
        elif ch in "{}":
            problem = problem or "uses braces (the shell turns them into other names)"
        elif ch in "()":
            problem = problem or "uses parentheses (a hidden sub-command)"
        out.append(ch)
    if state:
        problem = problem or "has unbalanced quotes"
    return "".join(out), problem


def split_outside_quotes(command: str) -> list[str] | None:
    """Split by &&, ||, ;, | and newlines, only outside quotes. None if quotes don't close.
    Backslashes are refused before this is called, so a quote is always a real quote."""
    pieces, current, quote, i = [], [], None, 0
    while i < len(command):
        ch = command[i]
        if quote:
            current.append(ch)
            if ch == quote:
                quote = None
            i += 1
            continue
        if ch in ("'", '"'):
            quote = ch
            current.append(ch)
            i += 1
            continue
        if command[i:i + 2] in ("&&", "||"):
            pieces.append("".join(current))
            current = []
            i += 2
            continue
        if ch in "|;\n":
            pieces.append("".join(current))
            current = []
            i += 1
            continue
        current.append(ch)
        i += 1
    if quote:
        return None
    pieces.append("".join(current))
    return [p.strip() for p in pieces if p.strip()]


def _alternatives(pattern: str) -> list[str]:
    """*.{ts,tsx} -> [*.ts, *.tsx]"""
    found = re.search(r"\{([^{}]*)\}", pattern)
    if not found:
        return [pattern]
    out: list[str] = []
    for option in found.group(1).split(","):
        out += _alternatives(pattern[:found.start()] + option + pattern[found.end():])
    return out[:200]


def glob_is_safe(pattern: str) -> bool:
    """True if a search filter can only reach normal files: *.py, src/**/*.test.js,
    *.{ts,tsx} or one exact file name. Wide ones (*, **, .e*, *nv) also reach .env files."""
    for alt in _alternatives(str(pattern).strip()):
        name = alt.replace("\\", "/").split("/")[-1]
        if alt.startswith("!") or ".env" in name.lower():
            return False
        if re.fullmatch(r"\*(\.[A-Za-z0-9_]+)+", name):
            continue
        if not name or any(c in name for c in "*?[]{}!"):
            return False
    return True


class PermissionFilter:
    def __init__(self, cfg: Config, project: Project, started: float | None = None):
        self.cfg = cfg
        self.project = project
        self.folder = os.path.realpath(project.path)
        self._has_secret_files: bool | None = None
        # When this task started: scripts written after it are "new" and always asked.
        self.started = SERVER_STARTED if started is None else started

    def _changed_during_task(self, path: str) -> bool:
        """True if the file was written or changed during this task. ctime is set by the
        system, so 'touch -d' or unzipping old dates cannot disguise a new file."""
        try:
            return max(os.path.getmtime(path), os.path.getctime(path)) >= self.started - 2
        except OSError:
            return True

    def _script_is_new(self, script: str) -> bool:
        """The script, or any .py next to it (it could import it), changed during this task."""
        path = _resolve(script, self.folder)
        if self._changed_during_task(path):
            return True
        folder = os.path.dirname(path)
        # Any .py next to it OR in a sub-folder: 'import json' finds a new json/__init__.py
        # next to the script before the real one.
        base_depth = folder.rstrip(os.sep).count(os.sep)
        try:
            for root, dirs, files in os.walk(folder):
                if root.count(os.sep) - base_depth >= 3:
                    dirs[:] = []
                dirs[:] = [d for d in dirs if d not in (".git", "node_modules", "venv", ".venv")]
                if any(f.endswith((".py", ".pth")) and self._changed_during_task(os.path.join(root, f))
                       for f in files):
                    return True
            return False
        except OSError:
            return True

    # --- helpers -------------------------------------------------------------
    def _forbidden(self, path: str) -> str | None:
        for root in self.cfg.forbidden_paths:
            if is_inside(path, root, self.folder):
                return root
        return None

    def _inside(self, path: str) -> bool:
        return is_inside(path, self.folder)

    def _readable_system(self, path: str) -> bool:
        return any(is_inside(path, r, self.folder) for r in self.cfg.readable_system_paths)

    def _protected(self, path: str) -> bool:
        """True if the path is (or really ends up, through a link) inside .git or .claude,
        in any letter case (.GIT is the same folder on macOS and Windows)."""
        raw = os.path.expanduser(str(path).strip().strip("'\""))
        if not os.path.isabs(raw):
            raw = os.path.join(self.folder, raw)
        for candidate in (os.path.normpath(raw), os.path.realpath(raw)):
            if candidate == self.folder or candidate.startswith(self.folder + os.sep):
                candidate = os.path.relpath(candidate, self.folder)
            parts = candidate.replace("\\", "/").lower().split("/")
            if any(part in PROTECTED_DIRS for part in parts) or parts[-1] in PROTECTED_FILES:
                return True
        return False

    def _is_git_repo(self) -> bool:
        """The project folder has its own, real .git. Without it, git looks for a
        repository in the folder itself (files HEAD, config, objects...), and Claude
        could write those files: a 'config' there runs commands on every git status."""
        dot_git = os.path.join(self.folder, ".git")
        return os.path.isfile(dot_git) or os.path.isfile(os.path.join(dot_git, "HEAD"))

    def _matches(self, pattern: str) -> list[str]:
        """What a wildcard really reaches now (dot files only if the pattern names the dot)."""
        # Also every parent piece (lin?/new.txt): the file may not exist yet, the folder does.
        pieces = pattern.replace("\\", "/").rstrip("/").split("/")
        found: list[str] = []
        try:
            for n in range(1, len(pieces) + 1):
                found += glob.glob(os.path.join(self.folder, "/".join(pieces[:n])))[:2000]
        except (OSError, ValueError, re.error):
            pass
        return found[:4000]

    def folder_has_secret_files(self) -> bool:
        """True if the project folder holds .env files (checked once, 4 levels deep)."""
        if self._has_secret_files is None:
            found = False
            base_depth = self.folder.rstrip(os.sep).count(os.sep)
            for root, dirs, files in os.walk(self.folder):
                if root.count(os.sep) - base_depth >= 4:
                    dirs[:] = []
                dirs[:] = [d for d in dirs if d not in (".git", "node_modules", "venv", ".venv")]
                if any(f == ".env" or f.startswith(".env.") and not f.endswith(
                        (".example", ".sample", ".dist", ".template")) or f.endswith(".env") for f in files):
                    found = True
                    break
            self._has_secret_files = found
        return self._has_secret_files

    def _path_args_ok(self, args: list[str], read_only: bool) -> str | None:
        """Every path-like argument must stay in the folder (or a readable system path when only reading)."""
        for arg in args:
            if arg.startswith("-"):
                if "=" in arg:
                    arg = arg.split("=", 1)[1]
                elif len(arg) > 3 and not arg.startswith("--") and ("/" in arg or "~" in arg or ".." in arg):
                    # date -f/etc/passwd, file -f../x: a path glued to an option is not checked
                    return f"an option with a path glued to it: {arg}"
                else:
                    continue
            if ".." in arg.split(os.sep) or arg.startswith(".."):
                return f"goes up out of the folder: {arg}"
            if arg.startswith("~"):
                return f"points to a home folder: {arg}"
            if any(c in arg for c in "*?["):
                if arg.startswith("/"):
                    return f"wildcard with an absolute path: {arg}"
                # The shell expands it; dot files are checked in guard. What it reaches
                # today is checked too: a link inside the folder can point anywhere.
                for match in self._matches(arg):
                    if is_secret_file(match, self.cfg.secret_paths):
                        return f"{SECRET}wildcard that reaches a secret file: {arg}"
                    if self._forbidden(match) or not (
                            self._inside(match) or read_only and self._readable_system(match)):
                        return f"wildcard that reaches outside the project folder: {arg}"
                continue
            # Every argument is resolved, also relative ones: a symlink inside the
            # folder can point anywhere (cat link/id_rsa), also to a secret file.
            if is_secret_file(arg, self.cfg.secret_paths, self.folder):
                return f"{SECRET}names a secret file: {arg}"
            if self._forbidden(arg):
                return f"touches a forbidden folder: {arg}"
            if self._inside(arg):
                continue
            if read_only and self._readable_system(arg):
                continue
            return f"points outside the project folder: {arg}"
        return None

    def _read_only_piece(self, piece: str) -> str | None:
        """None if this single command only looks; otherwise the reason it is not."""
        try:
            words = shlex.split(piece)
        except ValueError:
            return "unbalanced quotes"
        if not words:
            return "empty command"
        if tuple(words) in EXACT_ONLY:
            return None
        # Compared with the words the shell sees, exactly (LS or 'git -c x status' do not count).
        entry = next((e for e in _READ_ONLY_WORDS if tuple(words[:len(e)]) == e), None)
        if entry is None:
            return "not a read-only command"
        cmd, args = words[0], words[1:]
        if cmd == "find" and any(a.lower() in FIND_DANGEROUS for a in args):
            return "find with an option that deletes, runs or writes"
        if cmd == "sort":
            skip = False
            for a in args:
                if skip:
                    skip = False
                    continue
                if a in ("-k", "-t"):
                    skip = True
                    continue
                if a.startswith(("-k", "-t")) and not a.startswith("--"):
                    continue
                if a.startswith("-") and a != "-" and not (a[1:] and set(a[1:]) <= SORT_SAFE_SHORT):
                    return "sort with an option that could write a file or run a program"
        if cmd == "node" and (len(args) != 2 or args[1].startswith("-")):
            return "node --check with extra options (-r and --import run code)"
        if cmd == "php" and (len(args) != 2 or args[1].startswith("-")):
            return "php -l with extra options"
        if cmd == "unzip" and (len(args) != 2 or args[1].startswith("-")):
            return "unzip -l with extra options"
        if cmd == "uniq" and len([a for a in args if not a.startswith("-")]) > 1:
            return "uniq writing to a file"
        if cmd == "git":
            if not self._is_git_repo():
                return "git in a folder without its own .git (git could take the folder itself as a repository)"
            if any(_abbrev(a, "--output", 4) or _abbrev(a, "--ext-diff", 5)
                   or _abbrev(a, "--textconv", 4) or a.startswith("-c") for a in args):
                return "git writing to a file or running an external program"
            if args[:1] == ["branch"] and any(a not in GIT_BRANCH_SAFE for a in args[1:]):
                return "git branch doing more than listing branches"
        if cmd == "tail" and any(_short(a, "fF") or a.startswith(("--f", "--pid")) for a in args):
            return "tail -f never ends"
        if cmd == "docker" and "logs" in entry and any(_short(a, "f") or a.startswith("--follow") for a in args):
            return "docker logs -f never ends"
        if cmd == "date" and any(_short(a, "sf") or _abbrev(a, "--set", 3) or _abbrev(a, "--file", 3)
                                 for a in args):
            return "date changing the clock or reading a file"
        if cmd == "file" and any(_short(a, "fmC") or _abbrev(a, "--files-from", 3)
                                 or _abbrev(a, "--magic-file", 4) or _abbrev(a, "--compile", 4) for a in args):
            return "file reading a list of names or a magic file"
        # The first non-option argument of grep is the pattern, not a path.
        rest = list(args)
        if cmd in ("grep", "egrep", "fgrep"):
            cleaned, skip, pattern_done = [], False, False
            for a in rest:
                if skip:
                    skip = False
                    continue
                if _short(a, "f") or _abbrev(a, "--file", 3):
                    return "grep reading patterns from a file"
                if a in ("-e", "--regexp"):
                    skip, pattern_done = True, True
                    continue
                if not pattern_done and not a.startswith("-"):
                    pattern_done = True
                    continue
                cleaned.append(a)
            rest = cleaned
        if cmd == "echo":
            return None  # echo prints its arguments; '$' and redirections are blocked before
        problem = self._path_args_ok(rest, read_only=True)
        if problem:
            return problem
        if self.folder_has_secret_files():
            if cmd == "diff" and any(os.path.isdir(_resolve(a, self.folder)) for a in rest
                                     if not a.startswith("-")):
                return "diff of whole folders in a folder with .env files"
            if cmd == "git" and (any(_abbrev(a, "--no-index", 6) for a in args)
                                 or any(c in a for a in args[1:] for c in "*?[")):
                return "git comparing folders or using wildcards in a folder with .env files"
            if cmd in ("grep", "egrep", "fgrep") and any(
                    re.match(r"^-[a-zA-Z]*[rRd]", a) or _abbrev(a, "--recursive", 5)
                    or _abbrev(a, "--dereference-recursive", 5) or _abbrev(a, "--directories", 4)
                    for a in args):
                includes = [a for a in args if a.startswith("--include=")]
                if not includes or not all(glob_is_safe(a.split("=", 1)[1]) for a in includes):
                    return ("recursive search in a folder with .env files: repeat it with "
                            "--include=, for example grep -rn --include=*.py TEXT .")
            files = [a for a in rest if not a.startswith("-")]
            if cmd in ("cat", "head", "tail", "grep", "egrep", "fgrep") and \
                    any(ch in a for a in files for ch in "*?["):
                return "dumping files with a wildcard in a folder with .env files"
        return None

    # --- main decision -------------------------------------------------------
    def decide(self, tool: str, data: dict | None) -> Decision:
        data = data or {}

        if tool.startswith("mcp__"):
            return Decision(DENY, "Claude Code cannot call MCP tools from inside Puente")

        secret = touches_secret(tool, data, self.folder, self.cfg.secret_paths)
        if secret:
            return Decision(DENY, f"{secret}. Secret files are never read or touched. "
                                  "If you need to know which variables exist, read .env.example.")

        if tool in HARMLESS_TOOLS:
            return Decision(ALLOW, f"{tool} is harmless")

        if tool in WEB_TOOLS:
            # WebFetch can send what Claude read to any address (?data=...): always asked.
            if tool == "WebSearch" and self.cfg.allow_web_research and not self.project.production:
                return Decision(ALLOW, f"{tool}: public web search")
            return Decision(ASK, f"{tool}: web access is not allowed on its own here")

        if tool not in READ_TOOLS | WRITE_TOOLS | {"Bash"}:
            return Decision(ASK, f"Tool not allowed on its own: {tool}")

        if tool == "Glob":
            pattern = str(data.get("pattern", ""))
            if os.path.isabs(pattern) or pattern.startswith(("/", "\\", "~")) or ".." in pattern.replace("\\", "/").split("/"):
                return Decision(ASK, f"Glob pattern outside the project folder: {pattern}")

        for key in PATH_FIELDS:
            value = data.get(key)
            if not value:
                continue
            forbidden = self._forbidden(value)
            if forbidden and tool in WRITE_TOOLS:
                return Decision(DENY, f"{value} is inside a forbidden folder ({forbidden}): never written")
            if not self._inside(value):
                if tool in READ_TOOLS and self._readable_system(value):
                    continue
                return Decision(ASK, f"Points outside the project folder: {value}")

        if tool in READ_TOOLS:
            if tool == "Grep" and self.folder_has_secret_files():
                # The search tool also looks inside dot files: the filter must be narrow.
                pattern, kind = data.get("glob"), data.get("type")
                if not pattern and not kind:
                    return Decision(DENY, "Search without a file filter in a folder with .env files. "
                                          "Repeat it with glob (e.g. *.py) or type")
                if pattern and not glob_is_safe(pattern):
                    return Decision(DENY, f"Search filter too wide in a folder with .env files ({pattern}). "
                                          "Repeat it with an extension, e.g. glob *.py")
                if kind and str(kind).lower() not in GREP_SAFE_TYPES:
                    return Decision(DENY, f"File type '{kind}' can include dot files in a folder with "
                                          ".env files. Repeat it with glob, e.g. *.py")
            return Decision(ALLOW, f"{tool} inside the project")

        if tool in WRITE_TOOLS:
            target = next((data.get(k) for k in PATH_FIELDS if data.get(k)), "")
            if self._protected(target):
                return Decision(ASK, f"Writes in {target}: git or Claude Code read it and can run "
                                     "commands from it. Only you can approve it", no_review=True)
            if self.project.production:
                return Decision(ASK, "Production project: every change is asked")
            return Decision(ALLOW, f"{tool} inside the project")

        return self._decide_bash(str(data.get("command", "")).strip())

    def _decide_bash(self, command: str) -> Decision:
        if not command:
            return Decision(ASK, "Empty command")

        normal = " ".join(command.split())
        if normal in {" ".join(c.split()) for c in self.cfg.bash_whitelist}:
            return Decision(ALLOW, "Command in your whitelist")

        for forbidden in self.cfg.forbidden_paths:
            if forbidden in command:
                return Decision(DENY, f"The command touches a forbidden folder ({forbidden})")

        # Hidden execution, expansions and redirections are never automatic.
        # Text inside single quotes is literal for the shell, so it is ignored here
        # (grep 'foo$' or grep '->' are fine). The command is read quote by quote,
        # like the shell does: "it's" must not hide what comes after it.
        clean = command.replace("2>/dev/null", " ").replace("2>&1", " ")
        unquoted, problem = scan_shell(clean)
        if problem:
            return Decision(ASK, f"The command {problem}: {_risk(command)}")
        for token, why in (("`", "runs a hidden command"), ("$(", "runs a hidden command"),
                           ("<(", "runs a hidden command"), (">(", "runs a hidden command"),
                           ("$", "uses variables (could print secrets)"),
                           (">", "writes to a file"), ("<", "reads from a redirection")):
            if token in unquoted:
                return Decision(ASK, f"The command {why}: {_risk(command)}")
        if "&" in unquoted.replace("&&", ""):
            return Decision(ASK, "The command runs something in the background")

        pieces = split_outside_quotes(clean)
        if pieces is None:
            return Decision(ASK, "The command has unbalanced quotes")

        problems = [self._read_only_piece(p) for p in pieces]
        if all(p is None for p in problems):
            return Decision(ALLOW, "Only looks" + (" (chained)" if len(pieces) > 1 else ""))
        secret = next((p for p in problems if p and p.startswith(SECRET)), None)
        if secret:
            return Decision(DENY, f"The command {secret[len(SECRET):]}. Secret files are never read.")

        if len(pieces) > 1:
            return Decision(ASK, f"Chained command that does more than look: {_risk(command)}")

        if self.project.production:
            return Decision(ASK, f"Production project and the command is not read-only: {_risk(command)}")

        try:
            words = shlex.split(command)
        except ValueError:
            return Decision(ASK, "The command has unbalanced quotes")
        cmd = words[0] if words else ""

        if cmd in WRITE_IN_FOLDER:
            short_ok, long_ok = WRITE_IN_FOLDER[cmd]
            for a in words[1:]:
                if a.startswith("--") and a not in long_ok or \
                        a.startswith("-") and not a.startswith("--") and not (a[1:] and set(a[1:]) <= short_ok):
                    return Decision(ASK, f"{cmd} with an option the filter does not know as safe ({a})")
            targets = [a for a in words[1:] if not a.startswith("-")]
            reached = targets + [m for a in targets if any(c in a for c in "*?[") for m in self._matches(a)]
            # A wildcard only reaches dot folders (.git) when a piece of it starts with a dot.
            dotted = any(part.startswith(".") and any(c in part for c in "*?[")
                         for a in targets for part in a.replace("\\", "/").split("/"))
            if dotted or any(self._protected(a) for a in reached):
                return Decision(ASK, f"{cmd} in .git or .claude: only you can approve it", no_review=True)
            problem = self._path_args_ok(words[1:], read_only=False)
            if problem is None:
                return Decision(ALLOW, f"{cmd} inside the project")
            if problem.startswith(SECRET):
                return Decision(DENY, f"{cmd} {problem[len(SECRET):]}. Secret files are never touched.")
            return Decision(ASK, f"{cmd} {problem}")

        if cmd in ("python3", "python") and self.cfg.allow_python_scripts and len(words) >= 2:
            script = words[1]
            if script.endswith(".py") and not script.startswith("-") and self._inside(script) \
                    and ".." not in script and self._path_args_ok(words[2:], read_only=False) is None:
                if self._script_is_new(script):
                    return Decision(ASK, "Runs a script written or changed during this task (or next to "
                                         "one): only you can approve it", no_review=True)
                return Decision(ALLOW, "Runs an existing script of the project (allowed in your config)")

        return Decision(ASK, f"{problems[0]}: {_risk(command)}")

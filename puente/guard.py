"""Secret protection.

Two jobs:
1. Never let Claude Code read or touch secret files (.env, key folders).
2. Never store secrets in shared texts (project cards, mailbox messages):
   detect them by SHAPE (what a token or key looks like), not by words.
"""
from __future__ import annotations

import fnmatch
import os
import re
import shlex

ALLOWED_TEMPLATES = (".env.example", ".env.sample", ".env.dist", ".env.template")
_ENV_NAMES = (".env", ".env.local", ".env.production", ".env.prod", ".env.dev")


def _shell_words(command: str) -> list[str]:
    """The words the shell would really see: quotes removed (.e''nv -> .env)."""
    try:
        lexer = shlex.shlex(command, posix=True, punctuation_chars=True)
        lexer.whitespace_split = True
        lexer.commenters = ""  # for the shell, '#' inside a word (a#b) is not a comment
        return list(lexer)
    except ValueError:
        return []  # unbalanced quotes: the filter asks anyway


def names_env_file(command: str) -> bool:
    """True if a command points to a .env file, even with tricks: split quotes
    (.e''nv), wildcards (.e*, .en?, .en[v]) or --option=.env."""
    after_dashdash = False
    for word in _shell_words(command):
        if word.startswith("--exclude"):
            continue
        for part in word.split("="):
            name = os.path.basename(part)
            if not name or name in ALLOWED_TEMPLATES:
                continue
            if name == ".env" or name.startswith(".env.") or name.endswith(".env"):
                return True
            # In the shell, * ? and [] never reach dot files unless the pattern starts
            # with a dot (.e*, .*): 'ls *' does not touch .env.
            if name.startswith(".") and any(c in name for c in "*?[") \
                    and any(fnmatch.fnmatchcase(n, name) for n in _ENV_NAMES):
                return True
            # Option values (--include=*nv) and git paths (HEAD:*nv, '*nv' after --) are
            # matched by the program itself, not by the shell, and there '*' DOES reach
            # dot files. Plain words like 'ls *' are expanded by the shell: not affected.
            if (part != word or after_dashdash) and any(c in name for c in "*?[") \
                    and any(fnmatch.fnmatchcase(n, name) for n in _ENV_NAMES):
                return True
        if word == "--":
            after_dashdash = True
    return False


def _in_paths(path: str, roots: list[str], base: str | None = None) -> bool:
    raw = str(path).strip().strip("'\"")
    if not raw:
        return False
    if not os.path.isabs(raw) and base:
        raw = os.path.join(base, raw)
    full = os.path.normpath(os.path.expanduser(raw))
    return any(full == r or full.startswith(r + os.sep) for r in roots)


def _spellings(path: str) -> list[str]:
    """The same folder written as /home/me/.ssh, ~/.ssh, $HOME/.ssh or ${HOME}/.ssh."""
    out = [path]
    home = os.path.expanduser("~")
    if home and path.startswith(home + os.sep):
        rest = path[len(home):]
        out += ["~" + rest, "$HOME" + rest, "${HOME}" + rest]
    return out


def mentions_secret_path(text: str, secret_paths: list[str]) -> bool:
    """True if a path or a command names one of the secret folders (any spelling)."""
    low = str(text).lower().replace("\\", "/")
    return any(s.lower().replace("\\", "/") in low for p in secret_paths for s in _spellings(p))


def is_secret_file(path: str, secret_paths: list[str], base: str | None = None) -> bool:
    """A real .env file (not a template) or anything inside a secret folder."""
    if _in_paths(path, secret_paths, base) or mentions_secret_path(path, secret_paths):
        return True
    if re.search(r"/proc/[^/]+/environ", str(path).replace("\\", "/")):
        return True  # environment variables of a process (API keys)
    real = os.path.realpath(os.path.join(base or "", os.path.expanduser(str(path).strip().strip("'\""))))
    if real != str(path) and is_secret_file(real, secret_paths):
        return True  # a symlink with an innocent name pointing to a secret
    name = os.path.basename(str(path).strip().strip("'\""))
    if name in ALLOWED_TEMPLATES:
        return False
    return name == ".env" or name.startswith(".env.") or name.endswith(".env")


def touches_secret(tool: str, data: dict, folder: str, secret_paths: list[str]) -> str | None:
    """Return the reason if the action reads or touches a secret file, else None."""
    data = data or {}
    if tool in ("Read", "Write", "Edit", "NotebookEdit"):
        for key in ("file_path", "notebook_path", "path"):
            value = data.get(key)
            if value and is_secret_file(value, secret_paths, folder):
                return f"Attempt to open {value}"

    if tool in ("Grep", "Glob"):
        target = data.get("path") or folder
        if is_secret_file(target, secret_paths, folder):
            return f"Search inside {target}"
        pattern = str(data.get("glob") or data.get("pattern") or "")
        if tool == "Grep" and "env" in str(data.get("glob") or "").lower():
            return f"Search that includes .env files (glob: {pattern})"

    if tool == "Bash":
        command = str(data.get("command", ""))
        if mentions_secret_path(command, secret_paths):
            return "Command that names a secret folder"
        cleaned = command
        for template in ALLOWED_TEMPLATES:
            cleaned = cleaned.replace(template, "")
        if ".env" in cleaned or "*env" in cleaned or ".en?" in cleaned or names_env_file(command):
            return "Command that names a .env file"
        if re.search(r"\b(printenv|env)\b\s*($|[|;&>])", command):
            return "Command that prints environment variables"
        if re.search(r"/proc/[^\s]*/environ", command):
            return "Command that reads environment variables of a process"
    return None


# --- Detecting secrets in text, by shape --------------------------------------

_DNI_LETTERS = "TRWAGMYFPDXBNJZSQVHLCKEtrwagmyfpdxbnjzsqvhlcke"

_PATTERNS = [
    ("a Spanish ID number (DNI)", re.compile(r"(?<![A-Za-z0-9.])\d{8}[\s-]?[" + _DNI_LETTERS + r"](?![A-Za-z0-9])")),
    ("a Spanish foreigner ID (NIE)", re.compile(r"(?<![A-Za-z0-9])[XYZxyz][\s.-]?\d{7}[\s.-]?[" + _DNI_LETTERS + r"](?![A-Za-z0-9])")),
    ("a private key", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
    ("an Anthropic or OpenAI key", re.compile(r"\bsk-(?:ant-)?[A-Za-z0-9_\-]{16,}")),
    ("a GitHub token", re.compile(r"\bgh[pousr]_[A-Za-z0-9]{20,}")),
    ("an AWS key", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("a Google API key", re.compile(r"\bAIza[0-9A-Za-z_\-]{30,}")),
    ("a Google token", re.compile(r"\bya29\.[0-9A-Za-z_\-]{20,}|(?<![A-Za-z0-9])1//[0-9A-Za-z_\-]{20,}")),
    ("a Slack token", re.compile(r"\bxox[abprs]-[A-Za-z0-9\-]{10,}")),
    ("a Telegram bot token", re.compile(r"(?<![A-Za-z0-9])\d{8,10}:[A-Za-z0-9_\-]{30,}")),
    ("a JWT token", re.compile(r"\beyJ[A-Za-z0-9_\-]{8,}\.[A-Za-z0-9_\-]{8,}\.[A-Za-z0-9_\-]{8,}")),
    ("a user and password inside a URL", re.compile(r"[A-Za-z][A-Za-z0-9+.\-]*://[^\s/:@]+:[^\s/@]+@")),
]

# "password=...", "DB_PASSWORD: ...", "**Contraseña:** ..."
_ASSIGNMENT = re.compile(
    r"(?i)[A-Za-z0-9_]*(?:password|passwd|pwd|pass|contrase(?:ñ|n)a|clave|secret|secreto|token|api[_\-]?key|apikey)"
    r"[A-Za-z0-9_]*\s*[*_]*\s*[:=]\s*[*_]*\s*[\"'`]?([^\s\"'`]+)"
)
_FILENAME = re.compile(r"(?i)^[\w.\-]+\.(txt|env|json|conf|cfg|ini|pub|pem|key|md|yml|yaml|php|py|sh|js|ts|log|sql)$")
_WORD = re.compile(r"(?i)^[a-zñáéíóúü]+(?:-[a-zñáéíóúü]+)*[.,;:]?$")


def _value_looks_secret(value: str) -> bool:
    v = value.strip("*_.,;:()[]")
    if len(v) < 6:
        return False
    if v.startswith(("/", "~", "./", "../", "$", "%", "<", "http://", "https://")) or "\\" in v:
        return False  # a path, a variable or an address: says WHERE it is, not the value
    if _FILENAME.match(v):
        return False
    if "xxx" in v.lower() or "***" in v or "..." in v:
        return False  # placeholder
    if _WORD.match(v) and not re.search(r"[A-ZÑÁÉÍÓÚ]", v[1:]):
        return False  # a normal word
    return True


def _long_token(text: str) -> str | None:
    for chunk in re.findall(r"[A-Za-z0-9_\-+/=]{20,}", text):
        for part in re.split(r"[-_/]", chunk):
            letters = sum(c.isalpha() for c in part)
            digits = sum(c.isdigit() for c in part)
            if len(part) >= 20 and letters >= 4 and digits >= 2:
                return chunk
    return None


def _mask(text: str) -> str:
    text = text.strip()
    return (text[:3] + "…") if len(text) > 3 else "…"


def _valid_document(kind: str, found: str) -> bool:
    """DNI/NIE only count if the control letter is right (avoids false alarms)."""
    if "DNI" not in kind and "NIE" not in kind:
        return True
    clean = re.sub(r"[\s.\-]", "", found).upper()
    if "NIE" in kind:
        clean = {"X": "0", "Y": "1", "Z": "2"}.get(clean[:1], "") + clean[1:]
    digits, letter = clean[:-1], clean[-1:]
    if not digits.isdigit():
        return False
    return "TRWAGMYFPDXBNJZSQVHLCKE"[int(digits) % 23] == letter


def find_secrets(text: str) -> list[tuple[int, str, str]]:
    """Return a list of (line number, what it looks like, masked sample)."""
    found = []
    for n, line in enumerate(str(text).splitlines(), start=1):
        for kind, pattern in _PATTERNS:
            match = next((m for m in pattern.finditer(line) if _valid_document(kind, m.group(0))), None)
            if match:
                found.append((n, kind, _mask(match.group(0))))
        for m in _ASSIGNMENT.finditer(line):
            if _value_looks_secret(m.group(1)):
                found.append((n, "a password or key written in clear", _mask(m.group(1))))
        token = _long_token(line)
        if token:
            found.append((n, "a long string that looks like a token or key", _mask(token)))
    seen, unique = set(), []
    for item in found:
        if (item[0], item[1]) not in seen:
            seen.add((item[0], item[1]))
            unique.append(item)
    return unique


def hide_secret_lines(text: str) -> str:
    """Replace every line that seems to hold a secret, so that it is never stored or passed on."""
    bad = {n for n, _, _ in find_secrets(text)}
    if not bad:
        return str(text)
    return "\n".join("[line hidden: it seemed to contain a secret]" if n in bad else line
                     for n, line in enumerate(str(text).splitlines(), start=1))

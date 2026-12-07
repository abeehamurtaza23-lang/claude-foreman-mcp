"""Configuration loading.

Everything that is specific to YOUR installation lives in a TOML file
(see config.example.toml). Secrets (API key, Telegram token) are read from
environment variables or from files that only your user can read; they are
never written in the TOML itself.
"""
from __future__ import annotations

import os
import stat
import tomllib
from dataclasses import dataclass, field
from pathlib import Path


class ConfigError(Exception):
    """The configuration is missing something or is not safe to run."""


@dataclass(frozen=True)
class Project:
    name: str
    path: str
    production: bool = False
    description: str = ""


@dataclass(frozen=True)
class SearchSite:
    """One place where files are searched (read only). kind: local | ssh | rclone."""
    name: str
    kind: str
    description: str = ""
    path: str = ""            # local: absolute folder. ssh: absolute folder on the remote machine
    host: str = ""            # ssh
    user: str = ""            # ssh
    port: int = 22            # ssh
    key_file: str = ""        # ssh: private key (chmod 600)
    remote: str = ""          # rclone: "myremote:" or "myremote:Some/Folder"
    rclone_config: str = ""   # rclone: optional path of rclone.conf
    rclone_bin: str = "rclone"
    types: tuple[str, ...] = ("documents", "photos")
    extensions: tuple[str, ...] = ()
    exclude_dirs: tuple[str, ...] = ()
    refresh_minutes: int = 120
    max_files: int = 500000
    timeout: int = 300
    semantic: bool = False    # local sites only: also index what the documents SAY


@dataclass(frozen=True)
class Semantic:
    """Optional search by meaning. Off unless [semantic] enabled = true."""
    enabled: bool = False
    provider: str = "fastembed"      # fastembed | sentence-transformers | http
    model: str = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
    url: str = ""                    # http provider: an OpenAI-compatible /v1/embeddings endpoint
    api_key_env: str = ""            # http provider: NAME of the environment variable with the key
    api_key: str = field(default="", repr=False)  # filled by load() from that variable; never printed
    query_prompt: str = ""           # sentence-transformers: prompt_name for queries (optional)
    chunk_chars: int = 500
    overlap_chars: int = 100
    max_file_mb: int = 20
    max_chunks_per_file: int = 150
    min_score: float = 0.0


@dataclass
class Config:
    # Server
    host: str = "127.0.0.1"
    port: int = 8090
    api_key: str = ""
    language: str = "en"
    timezone: str = "UTC"
    data_dir: str = "~/.local/share/puente"

    # Telegram (optional, but without it risky actions can only be approved from the chat)
    telegram_token: str = ""
    telegram_chat_id: str = ""
    approval_timeout: int = 1800

    # Projects
    projects: dict[str, Project] = field(default_factory=dict)

    # Permission filter
    forbidden_paths: list[str] = field(default_factory=list)
    secret_paths: list[str] = field(default_factory=list)
    readable_system_paths: list[str] = field(default_factory=list)
    bash_whitelist: list[str] = field(default_factory=list)
    allow_python_scripts: bool = False
    allow_web_research: bool = True
    desktop_key_minutes: int = 20

    # Claude
    claude_cli: str = ""
    model: str = ""
    max_turns: int = 120

    # Optional AI reviewer (decides harmless actions without bothering you)
    reviewer_enabled: bool = False
    reviewer_model: str = ""
    reviewer_timeout: int = 60

    # Background tasks between projects
    max_parallel_tasks: int = 1
    task_timeout: int = 3600

    # Search in all your places (read only)
    search_sites: dict[str, SearchSite] = field(default_factory=dict)
    search_max_results: int = 25
    semantic: Semantic = field(default_factory=Semantic)

    @property
    def data_path(self) -> Path:
        return Path(os.path.expanduser(self.data_dir))

    @property
    def telegram_enabled(self) -> bool:
        return bool(self.telegram_token and self.telegram_chat_id)


def _read_secret(env_name: str, file_value: str, what: str) -> str:
    """Read a secret from an environment variable or from a private file."""
    value = os.environ.get(env_name, "").strip()
    if value:
        return value
    if not file_value:
        return ""
    path = Path(os.path.expanduser(file_value))
    if not path.is_file():
        raise ConfigError(f"{what}: file not found: {path}")
    mode = path.stat().st_mode
    if mode & (stat.S_IRWXG | stat.S_IRWXO):
        raise ConfigError(f"{what}: {path} can be read by other users. Run: chmod 600 {path}")
    return path.read_text(encoding="utf-8").strip()


def _norm(path: str) -> str:
    return os.path.normpath(os.path.expanduser(str(path)))


def load(path: str | None = None) -> Config:
    """Load and validate the configuration file."""
    path = path or os.environ.get("PUENTE_CONFIG") or "config.toml"
    file = Path(os.path.expanduser(path))
    if not file.is_file():
        raise ConfigError(f"Configuration file not found: {file} (copy config.example.toml)")
    with file.open("rb") as fh:
        raw = tomllib.load(fh)

    srv = raw.get("server", {})
    tg = raw.get("telegram", {})
    flt = raw.get("filter", {})
    cl = raw.get("claude", {})
    rev = raw.get("reviewer", {})
    tasks = raw.get("tasks", {})
    search = raw.get("search", {})

    cfg = Config(
        host=srv.get("host", "127.0.0.1"),
        port=int(srv.get("port", 8090)),
        language=srv.get("language", "en"),
        timezone=srv.get("timezone", "UTC"),
        data_dir=srv.get("data_dir", "~/.local/share/puente"),
        approval_timeout=int(tg.get("approval_timeout", 1800)),
        forbidden_paths=[_norm(p) for p in flt.get("forbidden_paths", [])],
        secret_paths=[_norm(p) for p in flt.get("secret_paths", [])],
        readable_system_paths=[_norm(p) for p in flt.get("readable_system_paths", [])],
        bash_whitelist=list(flt.get("bash_whitelist", [])),
        allow_python_scripts=bool(flt.get("allow_python_scripts", False)),
        allow_web_research=bool(flt.get("allow_web_research", True)),
        desktop_key_minutes=int(flt.get("desktop_key_minutes", 20)),
        claude_cli=cl.get("cli_path", ""),
        model=cl.get("model", ""),
        max_turns=int(cl.get("max_turns", 120)),
        reviewer_enabled=bool(rev.get("enabled", False)),
        reviewer_model=rev.get("model", ""),
        reviewer_timeout=int(rev.get("timeout", 60)),
        max_parallel_tasks=max(1, int(tasks.get("max_parallel", 1))),
        task_timeout=int(tasks.get("timeout", 3600)),
        search_max_results=int(search.get("max_results", 25)),
    )
    sem = raw.get("semantic", {})
    try:
        cfg.semantic = Semantic(
            enabled=bool(sem.get("enabled", False)),
            provider=str(sem.get("provider", "fastembed")),
            model=str(sem.get("model", Semantic.model)),
            url=str(sem.get("url", "")),
            api_key_env=str(sem.get("api_key_env", "")),
            api_key=os.environ.get(str(sem.get("api_key_env", "")), "").strip() if sem.get("api_key_env") else "",
            query_prompt=str(sem.get("query_prompt", "")),
            chunk_chars=int(sem.get("chunk_chars", 500)),
            overlap_chars=int(sem.get("overlap_chars", 100)),
            max_file_mb=int(sem.get("max_file_mb", 20)),
            max_chunks_per_file=int(sem.get("max_chunks_per_file", 150)),
            min_score=float(sem.get("min_score", 0.0)),
        )
    except (TypeError, ValueError):
        raise ConfigError("[semantic]: numbers expected in chunk_chars, overlap_chars, max_file_mb, "
                          "max_chunks_per_file and min_score")

    cfg.api_key = _read_secret("PUENTE_API_KEY", srv.get("api_key_file", ""), "API key")
    cfg.telegram_token = _read_secret("PUENTE_TELEGRAM_TOKEN", tg.get("token_file", ""), "Telegram token")
    cfg.telegram_chat_id = str(os.environ.get("PUENTE_TELEGRAM_CHAT_ID", tg.get("chat_id", ""))).strip()
    # Claude Code is started as a child of this process and inherits its environment:
    # remove Puente's own secrets so no command can print them.
    for name in ("PUENTE_API_KEY", "PUENTE_TELEGRAM_TOKEN", cfg.semantic.api_key_env):
        if name:
            os.environ.pop(name, None)
    # Puente protects itself even if the lists above forget it: its key files and its
    # data are never read, and its own code and configuration are never written.
    for own in (srv.get("api_key_file", ""), tg.get("token_file", ""), cfg.data_dir):
        if own and _norm(own) not in cfg.secret_paths:
            cfg.secret_paths.append(_norm(own))
    for own in (os.path.dirname(os.path.dirname(os.path.abspath(__file__))), str(file.resolve())):
        if own not in cfg.forbidden_paths:
            cfg.forbidden_paths.append(own)

    for item in raw.get("projects", []):
        name = str(item.get("name", "")).strip().lower()
        if not name or not name.replace("-", "").replace("_", "").isalnum():
            raise ConfigError(f"Invalid project name: {item.get('name')!r} (use letters, digits, - or _)")
        if name in cfg.projects:
            raise ConfigError(f"Duplicated project name: {name}")
        folder = _norm(item.get("path", ""))
        if not os.path.isabs(folder):
            raise ConfigError(f"Project {name}: path must be absolute")
        cfg.projects[name] = Project(name=name, path=folder,
                                     production=bool(item.get("production", False)),
                                     description=str(item.get("description", "")))

    from .search import parse_site  # imported here: search.py imports this module
    for item in search.get("sites", []):
        site = parse_site(item)
        if site.name in cfg.search_sites:
            raise ConfigError(f"Duplicated search site: {site.name}")
        cfg.search_sites[site.name] = site
        # The SSH key and the rclone configuration open the user's NAS and cloud drives:
        # Claude Code must never read them, even if secret_paths forgets them.
        own = []
        if site.kind == "ssh":
            own.append(site.key_file)
        elif site.kind == "rclone":
            own.append(site.rclone_config or os.environ.get("RCLONE_CONFIG", "") or "~/.config/rclone")
        for item_path in own:
            if _norm(item_path) not in cfg.secret_paths:
                cfg.secret_paths.append(_norm(item_path))

    validate(cfg)
    return cfg


def validate(cfg: Config) -> None:
    """Refuse to start with an unsafe configuration."""
    if len(cfg.api_key) < 32:
        raise ConfigError("The API key must have at least 32 characters. "
                          "Generate one with: python3 -c \"import secrets; print(secrets.token_urlsafe(32))\"")
    if cfg.language not in ("en", "es"):
        raise ConfigError("server.language must be 'en' or 'es'")
    try:
        from zoneinfo import ZoneInfo
        ZoneInfo(cfg.timezone)
    except Exception:
        raise ConfigError(f"Unknown server.timezone: {cfg.timezone} (e.g. Europe/Madrid)")
    if bool(cfg.telegram_token) != bool(cfg.telegram_chat_id):
        raise ConfigError("Telegram needs both the token and the chat_id (or neither)")
    if not cfg.projects:
        raise ConfigError("Add at least one [[projects]] entry")
    for project in cfg.projects.values():
        for forbidden in cfg.forbidden_paths + cfg.secret_paths:
            if project.path == forbidden or project.path.startswith(forbidden + os.sep):
                raise ConfigError(f"Project {project.name} is inside a forbidden/secret path: {forbidden}")
    if not 1 <= cfg.search_max_results <= 200:
        raise ConfigError("search.max_results must be between 1 and 200")
    for site in cfg.search_sites.values():
        if site.kind == "local":
            for forbidden in cfg.forbidden_paths + cfg.secret_paths:
                if site.path == forbidden or site.path.startswith(forbidden + os.sep):
                    raise ConfigError(f"Search site {site.name} is inside a forbidden/secret path: {forbidden}")
    sem = cfg.semantic
    if sem.enabled:
        if sem.provider not in ("fastembed", "sentence-transformers", "http"):
            raise ConfigError("semantic.provider must be 'fastembed', 'sentence-transformers' or 'http'")
        if not (100 <= sem.chunk_chars <= 4000 and 0 <= sem.overlap_chars < sem.chunk_chars // 2):
            raise ConfigError("semantic: chunk_chars 100-4000 and overlap_chars below half of it")
        if not (1 <= sem.max_file_mb <= 200 and 1 <= sem.max_chunks_per_file <= 2000 and 0 <= sem.min_score < 1):
            raise ConfigError("semantic: max_file_mb 1-200, max_chunks_per_file 1-2000, min_score 0-1")
        if sem.provider == "http":
            import urllib.parse
            u = urllib.parse.urlparse(sem.url)
            local = (u.hostname or "") in ("127.0.0.1", "localhost", "::1")
            if u.scheme not in ("http", "https") or not u.hostname or (u.scheme == "http" and not local):
                raise ConfigError("semantic.url must be https://... (plain http only for localhost)")
            if sem.api_key_env and not sem.api_key_env.replace("_", "").isalnum():
                raise ConfigError("semantic.api_key_env is the NAME of an environment variable")
        if not any(s.semantic for s in cfg.search_sites.values()):
            raise ConfigError("semantic is enabled but no search site has semantic = true")
    for site in cfg.search_sites.values():
        if site.semantic and (site.kind != "local" or not sem.enabled):
            raise ConfigError(f"Search site {site.name}: semantic = true needs a 'local' site and [semantic] enabled")
    if cfg.host not in ("127.0.0.1", "localhost", "::1"):
        print("WARNING: Puente is listening on a public interface. Put it behind HTTPS "
              "(e.g. nginx + Let's Encrypt) and never expose it without the API key.", flush=True)

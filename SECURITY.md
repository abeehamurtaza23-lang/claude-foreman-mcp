# Security

Puente lets an AI run commands on your server. Read this before installing it.

## What Puente does

- **API key on every request.** Without the key (header `x-api-key` or
  `Authorization: Bearer`), the server answers 401. Minimum 32 characters,
  compared in constant time.
- **Permission filter.** Every action Claude Code wants to take is checked:
  read-only work and edits inside the project folder run on their own; anything
  risky (deleting, production changes, commands with hidden execution, paths
  outside the project, opening web addresses) is denied or asked to you.
- **The filter also sees "harmless" actions.** Claude Code approves by itself
  the commands it considers read-only (`cat`, `grep`, `echo`...). A hook that
  runs before every action sends those through the same filter.
- **Commands are read the way the shell reads them.** Anything that lets the
  shell see something different from what the filter reads is always asked:
  backslashes, braces (`.{e,x}nv`), parentheses, `$`, backticks and
  redirections. Read-only commands run on their own only with options known to
  be safe (no `date -f`, `file -f`, `grep -f`, `cp -t`, `cp --backup`...).
- **git only in a real repository.** `git status`, `git diff` and the others
  run on their own only if the project has its own `.git`. Without it, git
  would accept the folder itself as a repository, and Claude could write the
  `config` file git runs commands from.
- **Puente protects itself.** Its key files and data folder are added to
  `secret_paths`, and its own code and configuration file to
  `forbidden_paths`, even if your configuration forgets them.
- **No settings from disk.** Claude Code is started without loading `.claude/`
  settings, hooks or `CLAUDE.md` from the project, and writing in `.git/` or
  `.claude/` is always asked to you (git and Claude Code can run commands
  configured there).
- **Secrets are blocked by name.** `.env` files (also written with tricks such
  as `.e''nv`, `.e*` or `--include=*nv`), the folders in `secret_paths` (also
  written as `~/...` or `$HOME/...`) and commands that dump the environment are
  blocked, and text that looks like a key is refused on the shared board and in
  the mailbox. Puente removes its own key and Telegram token from the
  environment before starting Claude Code.
- **New scripts are always asked.** If you allow running the project's python
  scripts, a script written or changed since Puente started (or a module next
  to it) is asked to you, and the AI reviewer cannot approve it.
- **On Telegram you approve the real command.** The message always shows the
  exact command or file, not only Claude's own description of it.
- **Telegram approvals only from you.** The bot ignores every chat and every
  person except the private chat id you configure.

## What Puente does NOT protect

- **It is not a sandbox.** Commands run with the permissions of the Linux user
  that runs Puente. Use a dedicated, unprivileged user, never root, and give it
  access only to the folders it needs. Keep the extra walls of the systemd unit
  in `deploy/`.
- **The filter is a safety net, not a guarantee.** Shell commands can be
  written in many ways; a determined or confused model may find one the filter
  does not recognise. Keep backups of everything Puente can touch.
- **The real protection for secrets is file permissions.** The `.env` check
  works by name. If a secret must never be read, make the file unreadable for
  the Puente user (`chown` / `chmod`); do not rely only on the filter.
- **What you approve runs as it is.** The `.env` check is reliable only for
  what runs on its own. While an `authorize_changes` window is open, or when
  you answer YES on Telegram, the approved command can read anything the Linux
  user can read (for example with a small script). Read the command before
  saying yes and keep the window short.
- **Secrets already saved in git.** If a `.env` was ever committed,
  `git log -p` shows it. Remove it from the history or rotate those keys.
- **Projects served live.** In a project that is not marked as production,
  Claude writes files on its own. If a web server publishes that folder (PHP,
  static files), a written file is live at once: mark it `production = true`.
- **Your whitelist.** A command in `bash_whitelist` that runs code of the
  project (`npm test`, `make`, a script) lets Claude run anything, because it
  can edit that code first. Whitelist only commands that do not run project
  files.
- **Container logs.** `docker logs` and `docker compose logs` run on their own
  and show the logs of any container the Puente user can see.
- **Approving from the chat depends on the chat.** Without Telegram,
  `authorize_changes` is called by your Claude chat when you say yes. Text that
  Claude reads (a web page, a file, the answer of a task) could try to make it
  call that tool on its own. In claude.ai, set `authorize_changes` to *needs
  approval* in the connector's tool permissions, never *always allow*. With
  Telegram configured, `authorize_changes` also asks you on the phone.
- **The AI reviewer can be fooled.** It is off by default. If you turn it on,
  it never decides deletions, network access or system changes, but it is
  still an AI judging another AI.
- **Anyone with your API key controls the bridge.** Keep it private, rotate it
  if you suspect it leaked.

## The search tools (new)

`search_files` and the optional `search_by_meaning` are **read only** and were
written with these rules. They have 65 tests (attacks included) and went through
**one independent AI security review**, which found and fixed seven problems
(none in the name search itself; most in the reading of documents). No human
audit has been done: treat them as the newest, least proven part.

- **Only names are listed.** The index holds name, size and date. The optional
  semantic index holds numbers (vectors) and names, never the text.
- **The question is plain text.** Split into words, compared in Python. It never
  reaches a shell, a glob, a regular expression or a command line.
- **Never listed or read:** `.env`, keys, certificates, password stores, hidden
  files and folders, your `forbidden_paths` and `secret_paths` (also when the
  site is reached through a symbolic link), and symbolic links themselves.
- **Odd names dropped** (control, invisible or reversing characters). Every name
  is shown quoted and marked as data, so a file name cannot give orders.
- **Semantic indexing reads documents.** Pieces of text that look like a key,
  token or password are never embedded. Documents are opened only as regular
  files inside the site (checked again at read time), with size limits, a limit of
  pieces per file, no XML parser and a refusal of zip bombs. Each document is
  read in a separate helper process with a time limit (90 seconds) and, on
  Linux, a memory limit: a file that hangs or bloats the reader is skipped and
  the index goes on. A PDF is parsed by the `pypdf` library; a malicious PDF
  could still try to attack that parser inside the helper process (which runs
  as the same user): do not point the semantic search at folders full of files
  from strangers, and keep `pypdf` up to date.
- **The keys of the search are protected from Claude Code.** The SSH key file
  of an `ssh` site and the rclone configuration of an `rclone` site are added
  to `secret_paths` by Puente itself, and the embedding API key is removed
  from the environment before Claude Code starts.
- **Memory.** A local embedding model needs about 1 GB of RAM, while indexing
  and also inside the server the first time `search_by_meaning` is used. On a
  small server, index on another machine or use the `http` provider.
- **SSH sites:** the remote command is fixed (`find ... -printf`), the folder is
  quoted, the host key must already be known, no agent or port forwarding, and
  the key file must be `chmod 600`. Host, user and port are validated so they
  cannot become ssh options. Remember that the key can do everything its user
  can do: **give it a read-only user** (on many NAS, a user with read-only
  permissions on that folder), and ideally restrict the key on the remote side.
- **rclone sites:** `rclone lsf` only lists. Use a remote created with the
  read-only scope (for Google Drive, `drive.readonly`). The credentials are
  yours and stay in your rclone configuration.
- **Embedding models:** `fastembed` and `sentence-transformers` run on your
  machine and download the model once. The `http` provider sends the text of
  your documents to the address you configure: use your own machine or a
  service you trust; plain `http` is only accepted for `localhost`, and
  redirects are refused (the text and the key go only to the address you wrote).
- **Chat output is still model input.** Names listed in an answer reach the
  chat model. A file name written by a stranger (a shared folder, a download)
  could try to instruct it; Puente marks names as data, but no marking is a
  guarantee. Do not include folders where strangers can create files.
- **What a name reveals.** Searching lists the names of your files to your own
  chat. If your chat provider should not see some folders, do not declare them.

## Your responsibilities

- Run it behind HTTPS (see `deploy/nginx.md`) and keep port 8090 closed to the outside.
- Store secrets with `chmod 600`; Puente refuses secret files other users can
  read. Do not put keys in `Environment=` lines of the systemd unit: any local
  user can read them with `systemctl show`.
- Mark production folders with `production = true`.
- Use your own Anthropic credentials (see README). Puente never asks for,
  stores or forwards Claude account credentials. If you use an
  `ANTHROPIC_API_KEY`, the commands Claude Code runs can see it: give it a
  spending limit.

## Reporting a vulnerability

Please open a private security advisory in this repository
("Security" tab, "Report a vulnerability") instead of a public issue. We will answer as soon as we can, fix it, and
credit you in the release notes if you want to be named.

This software is provided "as is", without warranty of any kind (see LICENSE).

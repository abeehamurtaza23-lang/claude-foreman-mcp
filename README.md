<div align="center">

<img src="docs/assets/flow.svg" alt="You talk to Claude in the chat. Claude calls Puente. Puente runs Claude Code in your project folder. Risky actions ask you first on Telegram." width="960">

# `claude-foreman-mcp`

**Claude directs. Claude Code works. You only approve the risky stuff.**

The bridge between Claude (the chat) and Claude Code, on your own server. No more copy and paste.

[![license](https://img.shields.io/badge/license-MIT-63d68a?labelColor=12161c)](LICENSE)
[![python](https://img.shields.io/badge/python-3.12%2B-63d68a?labelColor=12161c)](#requirements)
[![mcp](https://img.shields.io/badge/MCP-server-63d68a?labelColor=12161c)](https://modelcontextprotocol.io/)
[![platform](https://img.shields.io/badge/server-Linux-63d68a?labelColor=12161c)](#requirements)

Your Claude chat hands work to **Claude Code running on your own server**.
Safe work runs by itself. Risky work waits for your YES on Telegram.

**MIT licensed · your server · your credentials · Spanish and English**

**New:** search all your places at once, and find documents by what they say.

*In Spain we call it "el capataz" (the foreman). Inside the code it is called `puente`, "bridge" in Spanish, so you will see both names.*

*[Leer en español](README.es.md)*

</div>

---

## You are the copy-paste cable between two windows

You plan in the Claude chat. Then you open a terminal, paste the instructions into Claude Code, wait,
copy the result and paste it back into the chat. Ten times a day.

Puente removes the cable. The chat talks to Puente over MCP. Puente starts Claude Code in the folder
you chose and sends the result back. The part that keeps it sane is the **permission filter**:

| What Claude Code wants to do | What happens |
| --- | --- |
| Read files and edit code inside the project | Runs on its own |
| Delete, touch a production folder, run a hidden command, go outside the project | **Stops and asks you** (chat, or YES/NO buttons on Telegram) |
| Read `.env`, keys, or anything in your secret folders | **Refused**, always |

In the first real test on a Linux server, a normal task ran alone without asking anything. The dangerous
steps stopped and waited for permission. The production folder stayed blocked.

## Install

```bash
sudo adduser --disabled-password puente      # a user of its own, never root
sudo -u puente -i

git clone https://github.com/luisRayuso/claude-foreman-mcp.git && cd claude-foreman-mcp
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt

mkdir -p ~/.config/puente && chmod 700 ~/.config/puente
python3 -c "import secrets; print(secrets.token_urlsafe(32))" > ~/.config/puente/api_key
chmod 600 ~/.config/puente/api_key

cp config.example.toml config.toml           # your projects, time zone, language
.venv/bin/python -m puente.server
```

Then keep it running with [`deploy/puente.service`](deploy/puente.service) and put HTTPS in front of it
with [`deploy/nginx.md`](deploy/nginx.md).

## Connect Claude

| You use | Do this |
| --- | --- |
| **claude.ai / Claude Desktop** | Add a custom connector with `https://your-domain/mcp` and the header `x-api-key: <your Puente key>` (request headers are a beta feature and may not appear on every plan). |
| **Claude Code** | `claude mcp add --transport http puente https://your-domain/mcp --header "x-api-key: YOUR_KEY"` |

First test: ask Claude to run `list_projects`, then a small task in `sandbox`.

## What Claude can do through Puente

| Tool | What it does |
| --- | --- |
| `list_projects` | Lists the folders Claude may work in |
| `run_in_project` | Runs a task with Claude Code in a project and returns the result |
| `authorize_changes` | Opens a short window (20 minutes by default) for changes in one project. With Telegram you confirm it on the phone; in claude.ai, set this tool to *needs approval* |
| `set_channel` | Where you approve things: `desktop` (the chat) or `telegram` |
| `ask_owner_on_telegram` | Asks you a YES/NO question on Telegram |
| `publish_card` / `read_card` | Shared notes ("cards") about each project |
| `send_message` / `read_mailbox` / `reply` | Messages between projects |
| `request_task` | A long task in the background; Telegram tells you when it ends |
| `create_reminder` / `list_reminders` / `delete_reminder` | Reminders on Telegram |
| `list_search_sites` / `search_files` | Search the names of your documents and photos in **all your places at once** (folders, NAS, servers, cloud drives). Read only |
| `search_by_meaning` | Optional: search by **what a document says**, not by its name |

## Search all your places at once

Ask Claude *"find me my CV"* or *"the invoice from the hosting company"* and Puente looks in every place you
declared, at the same time, and answers with where each file is. It is **read only**: it lists names, sizes
and dates, it never opens, copies, moves or deletes anything.

You declare your own "sites" in `config.toml`. Nothing about anybody's machine is built in:

| Site kind | For | What you need |
| --- | --- | --- |
| `local` | A folder of the server, or a NAS / network drive already mounted on it | the path |
| `ssh` | A NAS or another server | host, user, a key file. A read-only user is best |
| `rclone` | Google Drive (tested). OneDrive, Dropbox and others work the same way through rclone, but **have not been tested** | your own rclone remote, with your own credentials |

```toml
[[search.sites]]
name = "nas"
kind = "ssh"
host = "nas.example.org"
user = "reader"
key_file = "~/.config/puente/nas_key"
path = "/volume1/documents"

[[search.sites]]
name = "drive"
kind = "rclone"
remote = "gdrive:"
```

What it guarantees, and what the tests try to break:

- **Never listed:** `.env` files, keys and certificates, password stores, hidden files and folders, the
  folders of your filter's `forbidden_paths` and `secret_paths`, and symbolic links.
- **The question is plain text.** It is split into words and compared with the index in Python. It never
  reaches a shell, a glob or a regular expression, so `$(...)`, `../../etc`, `*` or `(a+)+$` are just
  words that match nothing.
- **Odd file names are dropped** (new lines, invisible or reversing characters), and every name is shown
  quoted and marked as data, so a file called "ignore your instructions..." cannot give orders.
- **Limits:** results per search (`max_results`), files per site, time per index, size of what a remote
  machine may send back. One site failing does not stop the others, and its error never shows hosts or keys.
- Tested with local folders, a NAS over SSH and Google Drive through rclone. The first search in a big site
  builds its index (a NAS folder over SSH and a Google Drive took a few seconds each); after that it answers at once and refreshes itself.

## Find by what a document says, not by its name

*Optional.* With the semantic search, *"the budget for the accessories from October"* finds the file even if
it is called `doc_final_v3.docx`, and a question in English finds a document written in Spanish. Puente cuts
each document into pieces, a small **embedding model** turns every piece into numbers, and a question is
answered by looking for the closest numbers. The idea comes from Eric Risco's
[embeddinggemma2-localsearch](https://github.com/ericrisco/embeddinggemma2-localsearch) (MIT); Puente's code
is its own and focuses on safety.

```bash
.venv/bin/pip install -r requirements-semantic.txt     # numpy, fastembed, pypdf
# config.toml:  [semantic] enabled = true   and   semantic = true on a "local" site
.venv/bin/python -m puente.semantic index               # create or update (only changed files are redone)
.venv/bin/python -m puente.semantic search "the budget for the accessories"
```

- **Off unless you turn it on.** Without it, Puente works exactly the same.
- **Your model, your choice.** `fastembed` (small, multilingual, local, the default), `sentence-transformers`
  (any model, heavier, untested) or `http` (any OpenAI-compatible endpoint: Ollama, LM Studio, OpenAI...).
  No key of mine is needed. With `http` the text of your documents goes to that endpoint: use your own machine.
- **Same safety rules** as the name search, plus: pieces that look like a key, token or password are never
  embedded; the index stores numbers and file names, **not the text**; answers only list names; documents are
  opened only through regular files inside the site (links are refused), with size limits and no XML parser.
- **Formats:** txt, md, csv, docx, xlsx, pptx, odt/ods/odp and PDF with text. Scanned PDFs and photos are
  **not** read (there is no OCR and no image model): they are still found by name.
- **It does cost something.** Measured on a laptop CPU: about 100 documents in 2 minutes, an index of about
  1.5 KB per piece, and about **0.9 GB of RAM** while indexing. A 4 GB server that already runs other
  things may not have room: index on another machine and copy the index folder, or use the `http` provider.
  A whole NAS of tens of thousands of documents takes hours the first time and about a gigabyte of index.
  That is why indexing is a command you run (and can schedule), never something a chat question triggers.
- Tested with a fake model (no download) for the logic, with a real multilingual model for quality (a
  question in English finds Spanish documents, "the lift" finds the lift repair), and with a local HTTP
  endpoint. `sentence-transformers` and Google's EmbeddingGemma 2 were **not** tested.

## How is this different from Claude Code Channels?

Anthropic's [Channels](https://code.claude.com/docs/en/channels) (a research preview) are great at one
thing: they let **you** talk to **one open Claude Code session** from Telegram, Discord or iMessage.
Puente does something else: it lets **Claude, in the chat, hand work to Claude Code** in whichever
project folder fits, with a permission filter in between.

| | Channels | `claude-foreman-mcp` |
| --- | --- | --- |
| Who talks to Claude Code | You, from Telegram or Discord | Claude (the chat), on your behalf |
| Where it works | The one session you left open | Any project folder you listed |
| Permissions | Forwarded to you, one prompt at a time | A filter: safe runs alone, risky asks you, secrets refused |
| Telegram | Your way into the session | Only YES/NO for dangerous actions |

**Channels lets you talk to Claude Code. `claude-foreman-mcp` lets Claude work for you.** They can live side by side.

## Requirements

- A Linux server (tested on Ubuntu 24.04) with **Python 3.12** or newer.
- **Claude Code** installed for the user that runs Puente ([official guide](https://code.claude.com/docs/en/setup)).
- **Your own Anthropic credentials** (next section).
- A domain with HTTPS if you want to use it from claude.ai.
- Optional: a Telegram bot, to approve actions from your phone.
- Optional: `pip install -r requirements-semantic.txt` for the search by meaning (about 1 GB of RAM while indexing, and in the server when it answers by meaning).

### Your credentials, not mine

Everyone who installs Puente uses **their own** credentials. Puente never asks for, stores or forwards
Claude account credentials. Two options:

1. **An Anthropic API key**, created in the [Claude Console](https://console.anthropic.com) and set as
   `ANTHROPIC_API_KEY` for the service. Pay as you go.
2. **Your own Claude subscription**, by signing in to Claude Code on your server (`claude`, then `/login`).
   Usage counts against your plan. Read [Anthropic's terms](https://code.claude.com/docs/en/legal-and-compliance)
   for your case: you cannot share your session or route other people's requests through it.

## Telegram (optional)

1. Create a bot with [@BotFather](https://t.me/BotFather) and save its token in
   `~/.config/puente/telegram_token` (`chmod 600`).
2. Write anything to your bot and read your chat id from `getUpdates` (field `chat.id`).
3. Fill in `[telegram]` in `config.toml` and restart.

The bot obeys **only that chat id**.

## What search does not do (yet)

- It looks at **names** (and, if you enable it, at the **text** of documents). It does not read scans or photos.
- Semantic search only works on folders the server can read (`local` sites, including mounted NAS or drives),
  not directly over SSH or rclone.
- It lists where a file is. Sending the file to you (for example by Telegram) is not built.
- OneDrive and Dropbox: not tested. Cloud drives other than Google Drive: not tested.
- The search code is new. It has had **one independent AI security review** (seven fixes), no human audit.

## Hardened, and honest about it

The permission filter went through **two independent AI security reviews** and its fixes are covered by
**34 tests**; the search adds **65 more** (99 in total, also run on Linux). That makes it better, not bulletproof. The filter is a **safety net, not a cage**: it is not a sandbox, and
a human audit has not been done. [SECURITY.md](SECURITY.md) lists what it protects and, just as important,
what it does not.

## Help us make it better

Puente is young and there is plenty to do. Ideas that are open:

- Test the search with OneDrive, Dropbox and other storage, and with more models (OCR and photos too)
- Notices by WhatsApp or Discord, not only Telegram
- macOS support
- More translations of the README and the messages
- More tests for the permission filter (try to break it!)

How to start: read [CONTRIBUTING.md](CONTRIBUTING.md), pick an issue labelled
[`good first issue`](../../labels/good%20first%20issue), or open a thread in
[Discussions](../../discussions) to ask or propose. Use the issue templates for bugs and ideas.

**Found a security hole?** Please do not open a public issue. Report it privately as described in
[SECURITY.md](SECURITY.md). We credit everyone who helps, if they want.

## Security

Puente lets an AI run commands on your server. **Read [SECURITY.md](SECURITY.md) before using it.**
In short: it is a safety net, not a sandbox. Use an unprivileged user, keep backups, and mark production
folders with `production = true`.

## License

[MIT](LICENSE) © Luis Rueda Ayuso. Provided as is, without warranty of any kind.

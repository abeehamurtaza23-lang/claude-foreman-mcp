# Contributing to Claude Foreman (claude-foreman-mcp)

Thanks for wanting to help. Small fixes and big ideas are both welcome.
*(Gracias por querer ayudar. Se aceptan issues y PR en español o en inglés.)*

## Ways to help

- Try Puente and tell us what confused you (README, install, messages).
- Pick an issue labelled `good first issue`.
- Try to break the permission filter, then tell us how (see "Security" below first).
- Translate the README or the messages (`puente/messages.py`).
- Work on one of the open ideas in the README: OneDrive/Dropbox, WhatsApp/Discord notices, macOS.

## Before you code

1. Open an issue or a thread in Discussions for anything bigger than a small fix, so we agree first.
2. Keep one change per pull request.

## Run the tests

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python -m unittest discover tests
```

Every change to the permission filter (`puente/filter.py`, `puente/guard.py`) needs a test.
Deny by default: when in doubt, the filter must **ask**, never allow.

## Rules for contributions

- Never put real keys, tokens, chat ids, domains or personal data in code, tests, issues or screenshots.
  Use `example.com` and `/home/you`.
- New features that touch security must update [SECURITY.md](SECURITY.md).
- By contributing you agree your work is released under the [MIT license](LICENSE).

## Security

Found a way around the filter, or a leaked secret? **Do not open a public issue.** Use a private security
advisory as described in [SECURITY.md](SECURITY.md). We will credit you if you want.

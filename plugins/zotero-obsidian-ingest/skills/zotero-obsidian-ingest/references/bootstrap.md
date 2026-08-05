# Bootstrap on a new machine

Use this reference only when the user asks to install or migrate the complete
Zotero → Obsidian toolchain. It is not part of an ordinary ingest operation.

## 1. Install the pinned CLI

Install the public personal CLI fork at the immutable tested commit
`92957b291024d364f2017343dc0f46df0fd740df`:

```bash
uv tool install --force \
  --from "git+https://github.com/BolongLin/zotero-cli-cc.git@92957b291024d364f2017343dc0f46df0fd740df" \
  zotero-cli-cc
```

Do not install an unpinned `main` branch or silently fall back to the PyPI
release. The CLI must expose the `ingest` capability contract.

## 2. Install the Skill

For Claude Code, add the public marketplace and install the plugin:

```text
/plugin marketplace add BolongLin/claude-skills
/plugin install zotero-obsidian-ingest@claude-skills
```

For Codex or another client using the Skills installer:

```bash
npx skills add BolongLin/claude-skills --skill=zotero-obsidian-ingest -g -y
```

If the Skill is already active, skip this installation step. Do not install it
again as a side effect of an ordinary ingest request.

## 3. Configure user-local services

Install Zotero Desktop and Obsidian separately. Open the intended Obsidian
Vault once so its registry entry exists. Configure Zotero credentials through
`zot config init` and the platform Keychain where supported. Never put a
Zotero API key, library ID, Vault snapshot, PDF, or `zotero.sqlite` in this
repository.

The Zotero Bridge and Obsidian plugins are optional. If the local bridge is
unavailable, the ingest CLI uses the configured stable linked-file directory;
cloud upload remains disabled unless the user explicitly enables it.

## 4. Verify before the first write

Run these commands and inspect the JSON semantically:

```bash
command -v zot
zot --version
zot --json capabilities
zot --json ingest doctor --vault llm-wiki
zot --json ingest plan arXiv:2501.01234 --vault llm-wiki --report-mode none
```

The plan command is non-mutating apart from its local manifest. Do not run
`apply` until the complete manifest has been reviewed and explicitly approved.

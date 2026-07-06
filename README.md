# claude-skills

Personal Claude Code plugin marketplace — a collection of skills I use, packaged as installable Claude Code plugins.

## Use it

Add this repo as a plugin marketplace (in any Claude Code session):

    /plugin marketplace add BolongLin/claude-skills

Install a specific skill:

    /plugin install cloudflare-public-access@claude-skills

After install, just ask Claude in plain language (e.g. "expose port 8080 to the public internet via cloudflare, auto-stop in 2 hours") and it'll use the skill.

## Included

| Plugin | What it does |
|---|---|
| `cloudflare-public-access` | Expose any local TCP port (HTTP/WebSocket) to the public internet via a Cloudflare Tunnel — no firewall/security-group changes. With security policies (shared-secret URL, Cloudflare Access login, IP allowlist, auth proxy, SSH fallback) and time-limited auto-stop. |

## Layout — adding a new skill

Each skill is its own plugin under `plugins/<plugin-name>/`:

    plugins/<plugin-name>/
    ├── .claude-plugin/plugin.json      # required: { "name": "..." }
    └── skills/<skill-name>/SKILL.md    # + any sibling asset files

Add a matching entry to `.claude-plugin/marketplace.json` → `plugins[]` for each new plugin. Commit + push; users get updates automatically (versions track the git commit SHA).

## License

MIT

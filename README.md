# claude-skills

Personal Claude Code plugin marketplace — a collection of skills I use, packaged as installable Claude Code plugins.

## Use it

Add this repo as a plugin marketplace (in any Claude Code session):

    /plugin marketplace add BolongLin/claude-skills

Install a specific skill:

    /plugin install cloudflare-public-access@claude-skills

    /plugin install zotero-obsidian-ingest@claude-skills

    /plugin install bento-to-pptx@claude-skills

After install, just ask Claude in plain language (e.g. "expose port 8080 to the public internet via cloudflare, auto-stop in 2 hours") and it'll use the skill.

## Included

| Plugin | What it does |
|---|---|
| `cloudflare-public-access` | Expose any local TCP port (HTTP/WebSocket) to the public internet via a Cloudflare Tunnel — no firewall/security-group changes. With security policies (shared-secret URL, Cloudflare Access login, IP allowlist, auth proxy, SSH fallback) and time-limited auto-stop. |
| `zotero-obsidian-ingest` | Plan and verify paper ingestion into a personal Zotero library and topic-structured Obsidian notes. Uses an explicit plan/apply boundary, deterministic deduplication, resumable manifests, and local-first PDF attachments. |
| `bento-to-pptx` | Convert a bento/slides deck (`*.bento.html`) into an element-level editable native PowerPoint — real text boxes, autoshapes, connectors, tables, native chart objects and speaker notes, not screenshots. Pairs bento's id-based morph into PowerPoint Morph via the `!!` shape-name convention; PDF falls out for free via LibreOffice. |

## Layout — adding a new skill

Each skill is its own plugin under `plugins/<plugin-name>/`:

    plugins/<plugin-name>/
    ├── .claude-plugin/plugin.json      # required: { "name": "..." }
    └── skills/<skill-name>/SKILL.md    # + any sibling asset files

Add a matching entry to `.claude-plugin/marketplace.json` → `plugins[]` for each new plugin. Keep the SemVer in `plugin.json` and `marketplace.json` identical, then commit and push.

## License

MIT

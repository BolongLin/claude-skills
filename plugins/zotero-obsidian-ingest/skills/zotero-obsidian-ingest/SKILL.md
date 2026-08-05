---
name: zotero-obsidian-ingest
description: Plan and execute deliberate research ingestion from a local PDF, DOI, arXiv ID or URL, resolved paper title, scholarly URL, or trusted source list into a personal Zotero library and an Obsidian literature note. Use when the user explicitly asks to ingest, save, import, or batch-archive research into both Zotero and Obsidian, attach a paper locally, deduplicate a paper, or generate its research report. Do not use for generic Zotero search/citation tasks or generic Obsidian organization.
---

# Zotero to Obsidian research ingest

Use the installed `zot` command as the deterministic authority for planning,
deduplication, writes, resumability, and verification. Treat Zotero as the
bibliographic record and Obsidian as the analysis layer.

## First-machine setup

When `zot` is missing, too old, or lacks the `capabilities.ingest` contract,
read [references/bootstrap.md](references/bootstrap.md). Installation is an
explicit setup action; never install software, plugins, or credentials as a
side effect of an ordinary ingest request.

## Non-negotiable safety boundary

- Default to `plan`; planning may write only a local manifest.
- Run `apply` only after the user explicitly approves the displayed manifest.
- Treat an explicit request for unattended/batch auto-archive as pre-approval
  only for `zot ingest batch --policy-profile trusted-local` safe items.
- Never infer `--allow-cloud-upload`. Add it only when the user explicitly asks
  for Zotero cloud attachment upload.
- Never write `zotero.sqlite`, create a top-level Collection, delete partial
  work, install a plugin, change sync settings, or open Obsidian automatically.
- Support only a personal library in ingest v1. Stop on a group-library target.

## 1. Discover the installed contract

Run `zot` from `PATH`; do not hard-code a source checkout:

```bash
command -v zot
zot --version
zot --json capabilities
zot --json ingest doctor --vault llm-wiki
```

Require all `capabilities.ingest` entries. If they are absent, stop and explain
that the installed CLI must be upgraded; do not reconstruct the pipeline in the
Skill.

Interpret `doctor` semantically:

- `write_credentials: blocked`: stop before `apply`; never print secrets.
- `obsidian_vault: blocked`: stop and report the missing vault/path.
- `zotero_local_api: warning`: Zotero Desktop is unavailable; Web API metadata
  writes can continue, but desktop-only integration cannot.
- `local_bridge: warning`: continue with the stable `linked_file` fallback.
- `cloud_upload.enabled: false`: expected default, not an error.
- `legacy_plaintext` warning: ingestion may continue; recommend Keychain
  migration separately without exposing the key.

The bridge and Obsidian Zotero plugins are optional. Do not install them as a
side effect.

## 2. Resolve the scholarly identity

Prefer a canonical local PDF, DOI, or arXiv ID/URL.

- For a title, research authoritative sources first and pass the resolved DOI
  or arXiv ID to `zot ingest plan`. Ask the user if author/year evidence leaves
  more than one plausible work.
- For a PDF, inspect it with the PDF skill when needed. The CLI records its
  SHA-256 and extracts a DOI when available; an identity-less PDF must remain
  `needs_review`.
- For a blog or landing page, inspect its visible author/date/claims and
  outbound canonical paper link with the browser skill when available.
  Represent the scholarly work once. If the page is only another entry point,
  ingest the paper only and cite the page in the report. If it is independent
  commentary, identify it as a separate related-source proposal; raw webpage
  mutation remains `needs_review` in ingest v1 and must not be silently applied
  through an unrelated command.

Never choose identity from title similarity alone when DOI/arXiv, authors, or
year conflict.

## 3. Prepare the report mode

- Interactive ingestion defaults to `full`. Read
  [references/report-template.md](references/report-template.md), research the
  source, and save a body-only Markdown draft for `--report-draft`. The CLI owns
  frontmatter and generated markers. `--report-draft` accepts exactly one
  source.
- Use `stub` when the user asks only to archive now and analyze later.
- Batch defaults to `stub`; do not fabricate 25 full reports from abstracts.
- Use `none` only when the user explicitly does not want an Obsidian note.

Keep claims evidence-backed. Cite PDF pages/figures/tables when available, and
separate paper evidence, blog interpretation, and agent assessment.

## 4. Create and present a plan

For one or more safe sources:

```bash
zot --json ingest plan SOURCE \
  --vault llm-wiki \
  --note-dir sources \
  --collection-root "Z Other Subjects/AI Research" \
  --report-mode stub
```

For a full report, add `--report-mode full --report-draft /absolute/body.md`.

Present the manifest ID and, for every item, its `create|reuse|needs_review`
action, resolved title/identity, Collection path, managed tags, attachment mode,
and note path. Point out all `needs_review` reasons. Do not apply a manifest
whose overall status is `needs_review`.

Collection policy:

- Use existing `Z Other Subjects/AI Research` by default.
- Allow the CLI to create a discovered topic below that approved root.
- Require user review before choosing a different/new top-level Collection.
- Preserve user tags; the CLI manages only namespaced `source/`, `topic/`,
  `workflow/`, and `artifact/` tags.

Obsidian path policy:

- Map the same topic to `NOTE_DIR/AI Research/<topic>/<title>.md`; with the
  defaults this is `sources/AI Research/<topic>/<title>.md`.
- Treat `note.migration_from` in the plan as an explicit managed-note move.
  Require exactly one matching frontmatter `zotero_key`, an unchanged hash,
  managed markers, and an unused target path.
- Stop on duplicate keys, unmarked notes, key conflicts, changed hashes, or an
  occupied target. Do not fall back to title-only migration or overwrite.

## 5. Cross the mutation boundary

After explicit approval of the exact manifest:

```bash
zot --json ingest apply MANIFEST_ID
```

Only when separately approved for cloud attachment storage:

```bash
zot --json ingest apply MANIFEST_ID --allow-cloud-upload
```

Local PDF policy is managed bridge first, then a copied stable linked file.
Never link directly to Downloads, Desktop, or a temporary directory.

## 6. Verify and handle failure

`apply` already performs strict verification. Run the independent public check
before reporting completion:

```bash
zot --json ingest verify MANIFEST_ID
```

Treat nonzero exit, `verification.ok: false`, missing semantic fields, or
`status: verification_failed` as failure even if some writes succeeded.

On failure:

- Stop immediately and retain the single mutable manifest.
- Report completed steps, persisted keys, and `last_error`.
- Do not roll back, delete, or repeat completed work.
- After fixing the cause, ask for explicit permission to continue and run
  `zot --json ingest resume MANIFEST_ID`.
- Repeat `--allow-cloud-upload` on `resume` only when cloud upload remains
  explicitly approved.

## 7. Explicit batch auto-archive

Use batch auto-apply only when the user explicitly asks for automatic,
unattended, or batch archiving:

```bash
zot --json ingest batch /absolute/sources.txt \
  --vault llm-wiki \
  --collection-root "Z Other Subjects/AI Research" \
  --report-mode stub \
  --policy-profile trusted-local
```

For an ordinary batch review, add `--plan-only`. Under `trusted-local`, exact
arXiv/DOI and DOI-bearing local PDFs may proceed; ambiguous titles, raw
webpages, identity-less PDFs, unmarked notes, and conflicts remain
`needs_review` without blocking safe items. No other profile is valid in v1.

## Completion report

Return the manifest ID/status, created versus reused count, Zotero keys,
Collection paths, note migrations, attachment modes, clickable absolute note
paths, verification result, and any fallbacks or review queue. State that the
same workflow is reusable through `$zotero-obsidian-ingest`.

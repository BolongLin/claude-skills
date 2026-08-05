# Research report body contract

Pass only the Markdown body to `zot ingest plan --report-draft`. The CLI owns
frontmatter, the Zotero key, identity fields, and generated markers.

```markdown
> [!summary] One-sentence conclusion
> State the paper's contribution without hype.

## Research question

## Method and experimental design

## Key findings

Use a table when several exact mappings, thresholds, or comparisons matter.

## Evidence and page references

Tie important claims to PDF page numbers, figures, or tables.

## Relationship to secondary sources

Separate independent commentary from what the paper demonstrates directly.

## Limitations and reading cautions

## Assessment

## Follow-up questions

## Related concepts
```

Quality rules:

- Prefer precise numbers and experimental conditions over generic summaries.
- State uncertainty when metadata is unresolved.
- Never fabricate a DOI, arXiv ID, venue, key, page number, or metric.
- Do not include YAML frontmatter or `zotero-ingest:generated` markers.

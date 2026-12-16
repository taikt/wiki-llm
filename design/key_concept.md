## User query flow
User query
  │
  ├─ [Always loaded] baseline: hot.md + index.md + overview.md
  │   └─ index.md lets the LLM know the wiki structure, NOT for choosing pages
  │
  ├─ LLM Call 1 (nhanh, ~300 tokens, non-streaming)
  │   Input: filesystem catalog — scan TẤT CẢ .md files (path | title)
  │   Output: ["wiki/rag/naive-rag.md", "wiki/sub/page.md"]
  │   Fallback: BM25 if the LLM fails
  │
  ├─ Load content of the selected pages
  │
  └─ LLM Call 2 (streaming)
      Input: baseline content + page content + history + query
      Output: the answer




## Ingesting a updated file
**No need to create a new file.** The flow works as follows:

```
Edit the source file content
       ↓
Re-ingest (right-click → Ingest)
       ↓
Cache check: old hash ≠ new hash → pipeline re-runs
       ↓
The LLM creates new wiki pages from the new content
       ↓
_write_page: overwrites wiki content, ONLY keeps the sources[] history
```

**Wiki content is actually updated** — `_write_page` completely overwrites the wiki page content with the new LLM output. The only part merged is `sources:` in the frontmatter (to keep the history of which files contributed to that page).

---

**In summary, 3 cases:**

| Scenario | Result |
|---|---|
| Edit file content → Ingest | ✅ Hash changes → wiki updates |
| File unchanged → Ingest | ⚠️ `Skipped — unchanged` |
| File unchanged but force update wanted | Click the **Force** button in the toast |

**Practical note**: if you add a single character to the source file and save → the hash changes → a normal ingest is enough; no need to create a new version file or rename it.
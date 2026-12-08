# aasb-agent

An experiment in tagging climate statements against the
[AASB S2](https://www.aasb.gov.au/) climate-related disclosure standard with **narrowly scoped
agents instead of one large extraction prompt**.

The argument, from `latex_source/multi_agent.tex`: errors in a prior single-prompt extraction
clustered by *task type* (enumerated values, counts, null handling, classification), not by report
section. So the work is decomposed — each agent is specified as a Cockburn narrative use case
before its prompt is written, and a harness (not a model) controls sequencing. This is agent
decomposition, not agent autonomy.

## Status: pilot

A slice of the full design, per UC-1 §12 — one pillar (metrics and targets), one theme agent
(UC-7's seven `MT.*` themes), three annual reports. The remaining pillar and theme agents, the
cross-agent review agent (UC-10) and the full metrics set exist on paper only; see the "Later"
section of `docs/design-notes.md`.

## Pipeline

```
locate agent → freeze_source → theme agent (skill) → verify_lines → citation retry [→ review agent]
```

- **The harness calls the tools, the model never does.** `freeze_source` and `verify_lines` are
  conceptually MCP *resources* (app-controlled); they are registered as `@mcp.tool` only because
  the SDK's typed-argument mechanics fit their structured arguments. Flagged and explained in
  `mcp_server.py` and `docs/design-notes.md`.
- **The theme agent gets exactly one tool**, `read_skill_reference`, so it can pull
  `references/extensions.md` in on demand rather than having it always inlined.
- **Citations are checked, not trusted.** `verify_lines` compares each proposal's cited start/end
  line text against the frozen source; a failure bounces back to the agent once with the actual
  text (UC-1 extension 8a).
- **Reflection is a different vantage point, not self-critique.** `--reflect` runs an independent
  pass over the first agent's proposals and coverage outcomes with a different model.

The MCP server runs in-process — `harness.py` imports `mcp` from `mcp_server.py` and calls
`mcp.call_tool` directly; there is no separate server process to start.

## Layout

| Path | What |
|---|---|
| `harness.py` | The pipeline: stage sequencing, prompt composition, verification, retry, reflection, run recording |
| `mcp_server.py` | `freeze_source`, `verify_lines`, `extract_headings`, `record_run` as tools; the theme taxonomy as a resource |
| `skills/uc1-locate-extract/` | Locate agent — picks the climate section's page bounds from report headings |
| `skills/uc7-emissions-targets/` | The one theme agent built so far — UC-7's seven metrics-and-targets themes |
| `skills/review-tagging/` | Reflection pass over a theme agent's output |
| `skills/_shared/coverage_rubric.md` | Single source of truth for coverage outcomes; skills must not restate it |
| `taxonomy/` | `aasb_s2_taxonomy_explained.json` (AASB S2 paragraph-chunked with explanations); `aasb_s2_taxonomy_themes.json` (27-theme / 5-pillar split, read-only reference) |
| `data/` | Pilot reports as paired `.md`/`.json` page-keyed transcriptions |
| `eval/gold_standard.csv` | Hand-marked outcomes — 21 rows (7 themes × 3 reports) with citing lines, quote, rationale and human assessment |
| `runs/` | Run records keyed `{report_id}-{first_page}-{last_page}-{hash_prefix}.json` |
| `usecases/` | UC-1 and UC-7 as Cockburn narrative use cases (the specs the skills implement) |
| `latex_source/` | Progress reports and the originating concept note, `multi_agent.tex` |
| `docs/design-notes.md` | **The authoritative design document** — read this before changing anything |
| `uml/` | Full-pipeline sequence diagram (PlantUML) |

## Running it

Python 3.15, with `mcp` pinned below 2.0 — the current major renamed `FastMCP` to `MCPServer`.

```bash
python -m venv .venv && . .venv/bin/activate
pip install "mcp<2" openai pydantic

export AZURE_HUMAN_ENDPOINT=...   # Azure OpenAI endpoint
export AZURE_HUMAN_KEY=...        # never committed; read from the environment only

python harness.py TPG                 # auto-locate the climate section
python harness.py TPG 24 30           # or give explicit page bounds
python harness.py WDS --reflect       # add the independent reflection pass
python harness.py TLX --skill uc7-emissions-targets
```

Every run writes `runs/{source_id}.json` — proposals, verification results, citation corrections,
coverage outcomes, and (with `--reflect`) findings and final outcomes.

Models: `gpt-6-luna` tags, `Kimi-K2.6-2` locates and reflects.

## Where it got to

Citation accuracy — the share of proposals whose line citations verified against the frozen source
— is 100% across all three reports with `gpt-6-luna` and retry enabled (three runs each; see
`docs/design-notes.md` for the table and for `gpt-4.1-mini`'s 0–33% baseline on the same reports).

Proposal counts differ run to run: that's the model's own granularity choice, not a defect. A
5-run sweep carries roughly 1.4pp of standard deviation, so a single sweep cannot resolve changes
smaller than about 4pp.

## Data provenance

`data/` holds the FY2025 annual reports of TPG Telecom, Telix Pharmaceuticals and Woodside Energy —
publicly filed documents, transcribed to page-keyed `.md` and `.json`. They are pilot inputs, not
CSIRO material, and carry no confidentiality restriction; they are included so runs are
reproducible. Nothing in this repo is advice about any of these companies.

`taxonomy/aasb_s2_taxonomy_themes.json` is reference material from Jamie Cattell's parallel
`climate_segmentation` pipeline, kept read-only for comparison — the theme definitions the agent
actually loads live in `skills/uc7-emissions-targets/references/themes.json`.

## Scope note

This project deliberately stays within the frame of the three Coursera courses it is built on
(MCP, Agent Skills and prompting). Departures from them — the Azure/OpenAI tagging call, the
`@mcp.tool` override, SEP-2640 skills-over-MCP — are flagged explicitly where they occur rather
than adopted silently.

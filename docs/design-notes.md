# Design notes: agentic tagging pipeline (demo + experiment)

Working notes from design discussion, 2026-11-22. Grounded in `usecases/uc1_tag_climate_statement.pdf`
and `usecases/uc7_emissions_targets_measurement.pdf`. See `uml/uc1_pipeline_sequence.puml` for the
full-pipeline sequence diagram (that diagram shows the whole design — the pilot below is a slice of
it).

## Goal

Demonstrate that an agentic approach — one narrow sub-agent plus a verification step — de-risks the
tagging task compared to a single bulk model pass. Not aiming for agent autonomy: a harness controls
sequencing, the agent doesn't plan or coordinate anything.

## Origin

UC-1 and UC-7 descend from Andrew's own concept note, `latex_source/multi_agent.tex`
("A Multi-Agent Approach to Climate Disclosure Extraction," 14 August 2026) — written before the
Coursera courses, so the terminology below (MCP primitives, Skill anatomy, RECIPE) postdates it, but
the core idea it argues for — replace one large extraction prompt with multiple narrowly scoped
agents, each specified as a Cockburn narrative use case before its prompt is written — is unchanged
and is what this whole design still rests on.

The note's evidence: errors in the prior single-prompt extraction clustered by **task type**
(enumerated values, counts, null handling, classification), not by report section — narrative and
figure extraction were comparatively reliable regardless of topic. That's the actual argument for
decomposing into agents at all.

It also raised a fork this design resolved without saying so explicitly: agent boundaries could
follow the **AASB S2 pillar structure** (governance/strategy/risk/metrics-and-targets — what UC-1
through UC-9 actually use) or the **task-type** the evidence pointed to (exact value / list /
classification / narrative extraction). The note argued task-type was stronger on the evidence but
less intuitive to document and cuts across both the standard and the schema; pillar won out for UC-1
onward because it matches how reports are written and keeps the spec legible to an accounting
audience. Worth remembering if a theme agent's errors turn out to cluster by extraction task rather
than by theme — that would be the note's predicted failure mode re-surfacing.

The note is also the origin of two UC-7 structural pieces already in use: the cross-agent-dependency
field (UC-7 §9/Table 2) and the known-edge-cases-in-extensions field (UC-7 §8), both proposed here as
additions to the standard use-case template, before UC-7 existed.

## MCP primitives used here

Per the `mcp` course (module 4): MCP has three primitives, each controlled by a different part of the
app — **tools** are model-controlled (the model itself decides to call one), **resources** are
app-controlled (your own code decides when to fetch one), **prompts** are user-controlled (a
predefined workflow a person triggers). In this design, the harness — not any model — decides when to
freeze the source, verify a citation, or build a packet, so those are **resources**, not tools. The
analyst starting a run (UC-1 step 1) is a **prompt** — a predefined workflow the user triggers. There
is no model-controlled tool call in the current design; a theme agent returns proposals, it doesn't
itself decide to invoke anything mid-reasoning. Worth revisiting only if a later agent design actually
needs the model to decide, on its own, to call something.

**Flagged departure from the `mcp` course's mechanics, not just its terminology.** The course's actual
`@mcp.resource` pattern (module 3, `docs://documents/{doc_id}`) is a simple URI-keyed lookup with at
most one scalar path param — it doesn't fit `freeze_source`'s list of pages or `verify_lines`'
list of citation ranges. The course's `@mcp.tool` pattern (module 2) has exactly the typed-argument
mechanics these two need. So `mcp_server.py` registers both as `@mcp.tool`, even though by the
primitives rule just above they're conceptually resources, not tools — a deliberate, explicit
override of the mechanical SDK choice, not the control-model reasoning, with the harness (never the
model) as the only intended caller. Also pinned `mcp<2` in the venv: the current SDK major version
renamed `FastMCP` to `MCPServer`, which isn't what the course teaches.

## Pilot scope — build this first

Matches UC-1 §12. Deliberately small: one report, one pillar, one theme agent, no review agent yet.

- **Reports**: all three — TPG Telecom, Telix Pharmaceuticals (TLX), Woodside (WDS). Matches UC-1
  §12's pilot scope.
- **Pillar**: metrics and targets only.
- **Agent**: one skill, `uc7-emissions-targets`, covering UC-7's seven themes.
- **No review agent, no other pillar/theme agents yet.** Those exist only on paper (see "Later" below)
  until this slice works end to end.

### MCP resources to build first

Just the two that make the core demo point — "the agent's citations are independently checked, not
trusted". These are harness-controlled (the harness decides when to call them), so per the MCP
primitives above they're **resources**, not tools:

- `freeze_source(report_id, pages) → {source_id, hash, numbered_text}` — number lines, hash,
  lock as the one fixed source for the run. No persistence: the harness holds the returned
  `numbered_text` for the run and passes it on to `verify_lines` itself (nothing is cached to
  disk, since nothing else needs to find a snapshot by id independently yet). `report_id` is
  resolved to a data file by globbing `data/{report_id}-*.json` rather than a hardcoded full
  filename (which had `2025` baked in and would've silently stopped matching on the next annual
  report). There's no separate hardcoded allow-list of report ids either — an earlier pass added
  one (`KNOWN_REPORT_IDS`), but it was just a second, hand-maintained copy of the same fact
  `data/` already encodes, so it was removed: an unknown `report_id` is now whatever has no
  matching file in `data/`, and the error message lists the known ids by scanning the directory
  itself, not a literal in the code. The tool's own `report_id` argument description (shown to
  whatever calls it) is generated from that same scan too, so there's exactly one place — the
  contents of `data/` — that knows which report ids exist.
- `verify_lines(numbered_text, ranges) → [{start_line, end_line, verified, actual_start_text,
  actual_end_text}]` — checks a proposal's cited start/end line text against the source. Takes
  `numbered_text` directly rather than looking it up by `source_id`, matching `freeze_source`'s
  no-persistence design: the harness holds the snapshot from the run and passes it straight
  through. Only checks the start and end lines, per `SKILL.md`'s "never quote text beyond the
  first and last line of a passage" rule — a proposal never cites the lines in between, so
  there's nothing there to verify.

Both built directly in `mcp_server.py` as `@mcp.tool`s (see the flagged override above) — no
separate `resources/` module. An earlier pass split the logic into plain functions under
`resources/` with `mcp_server.py` as a thin decorator wrapper, for unit-testability outside the
MCP transport; collapsed back into one file since the course itself never splits a server this
way (module 2's `mcp_server.py` defines tool/resource logic directly in the decorated function),
and the split was judged redundant for two tools this size.

Add more resources later, only when a concrete step needs one (see "Later").

### The one skill to build first — built

Built at `skills/uc7-emissions-targets/`, matching the official Skill anatomy from the
`agent_skills` course (module 3) and written using the module 4 RECIPE framework (Request, Ideal
result, Concrete steps, Presentation, Examples):

```
skills/uc7-emissions-targets/
  SKILL.md               # frontmatter (name, description) + body: the 7 concrete steps and 4
                          # rules from UC-7 §7, the output schema (Presentation), the
                          # other-agents'-themes tagging rule, a reminder to search for itemised
                          # emissions tables (known failure mode, extension 2b), and a
                          # table-completeness check -- list every table by its starting line
                          # and confirm each one has a proposal (whole tables, not just itemised-
                          # emissions ones, were getting skipped when scanning for prose)
  references/
    extensions.md        # UC-7's extensions (2a-2h, 5a-5c, 6a) as worked input -> correct-tagging
                          # examples (Examples), looked up when a matching case comes up
    themes.json           # the seven owned themes -> scope -> AASB S2 refs, looked up per theme
```

Single request ("tag the metrics-and-targets packet"), so per the course's guidance for a
one-request skill everything needed lives directly in `SKILL.md` rather than a table-of-contents
style split. No `scripts/` or `assets/` — nothing here needs the agent to run code or fill in a
template. `cross_agent_refs.json` and per-agent versioning are still left out until cross-agent
handoff actually comes up.

### Reflection for the pilot

Just one layer for now: if `verify_lines` fails on a proposal, bounce it back to the agent once with
the actual line text, accept only if it then verifies (UC-1 extension 8a -- not UC-7; UC-7 only
has 7 main-scenario steps and extensions 2a-2h/5a-5c/6a, none numbered 8). This is self-correction
against ground truth, not self-critique, and it's cheap. Built in `harness.py` as
`retry_unverified_proposals`, run after `verify_proposals` and before the optional reflection pass.

Resolves open issue 2 (model deployment per agent): the tagging model is `gpt-6-luna`. Tested
against `gpt-4.1-mini` and `gpt-4.1` on all three pilot reports (TPG, TLX, WDS) -- citation-line
verification went from 0-33% (mini, noisy run to run) to 57% on one `gpt-4.1` run to 97% across all
three on `gpt-6-luna`, with retry closing the remaining gap to 100%. The retry loop stays in either
way: it's cheap and still catches whatever a model gets wrong, now a rare case rather than most of
them.

The independent review-agent pass (UC-10) — a second model reading everything back — is the "later"
layer. Skip it for the pilot; nothing to reconcile yet with only one theme agent running.

### Metrics for the pilot

Keep it to two numbers that tell the demo story, computed per report and then across all three:

1. **Did it find the right things?** Recall and precision against a hand-marked gold standard for
   each report's metrics-and-targets section.
2. **Did it stay honest?** Citation accuracy — what share of proposals' line citations verified
   against the source on the first try.

Everything else below (decomposition-vs-bulk comparison, cost/time breakdowns, repeatability) is a
"later" metric — worth having in the back pocket for the final report, not something to track while
getting the first agent running.

**Citation accuracy, final (`gpt-6-luna`, retry enabled, three runs each):**

| Report | Run 1 | Run 2 | Run 3 (table-completeness check added) |
|---|---|---|---|
| TPG | 27/27 (100%) | 20/20 (100%) | 25/25 (100%) |
| TLX | 12/12 (100%) | 10/10 (100%) | 15/15 (100%) |
| WDS | 45/45 (100%) | 32/32 (100%) | 34/34 (100%) |

Proposal counts differ run to run (the model's own granularity choice, not a bug). Before settling
on `gpt-6-luna` (see "Reflection for the pilot"), `gpt-4.1-mini` ran 0-33% across the same reports,
noisy run to run with no prompt change able to move it reliably.

Run 3 tests the table-completeness check added to `SKILL.md` ("list every table, confirm each has
a proposal") after reflection caught a whole metrics table skipped entirely on TLX (lines 454-463,
scored `not_disclosed` when a table was sitting right there). Re-run with the check in place, that
exact table showed up as a proposal and scored correctly. TPG and WDS were re-run alongside it as a
regression check -- citation accuracy held at 100% on both, and reflection's remaining findings on
all three were the same kind as before (missing cross-references, premature `disclosed` outcomes,
a mis-tagged evidence role), none of them tables. So the fix closed the gap it targeted without
opening a new one.

### Outcome vocabulary — `located`, not `disclosed`

The six coverage outcomes were named `disclosed`, `not_disclosed`, `partially_disclosed` and
`disclosed_by_cross_reference` through the pilot. UC-7 §7 rule 4 says the opposite: "The agent does
not judge whether the entity complies with AASB S2. A coverage outcome is a finding about what the
packet contains, not a compliance conclusion." UC-7's own outcome names are *located*, *not
located*, *partially located* and *located by cross-reference* — about the packet, where
"disclosed" is about the entity. Renamed to match the spec. The rubric, both skills, the harness
and the gold standard moved together; the test behind each name is unchanged, so this is a
vocabulary correction and not a change of behaviour.

What it does not fix: the outcome is still computed from the standard's essential sub-elements
marked present or absent, which assesses the disclosure against the requirement. UC-7's own test is
narrower — "a theme is reported as located only if at least one proposal supports it" — and is
countable from the proposals without any sub-element judgement. The sub-elements exist for a reason
(`harness.py` records it: before them a wrong outcome could not be attributed, and validation
caught twelve such cases on one theme) and they carry the detail a standard setter wants. But they
are a second deliverable sitting inside a field named `coverage`, and the review agent follows them:
three of its four findings on the three pilot reports are about essential statuses, not about
tagging. Deciding whether that belongs here or in its own output is open.

## Data available

All three reports in `data/` are in scope for the pilot, as paired `.md`/`.json` page-keyed
transcriptions:

- **TPG Telecom** — 156 pages, sustainability/climate section ~p.24–35.
- **Telix Pharmaceuticals (TLX)** — 370 pages, climate section ~p.20–41 (auditor's report on the
  *financial* report appears just before, around p.4 — a concrete case of UC-1 §8's "wrong statement
  boundary" risk).
- **Woodside (WDS)** — 304 pages, climate section nested under numbering 3.6.x, ~p.46–99.

---

## Joining Jamie's financials pipeline — agreed 2026-12-16

Jamie's pipeline (`govai__financials_split`, the split-first variant) now cuts every climate
statement out of a report into `work/{doc}/sections/climate_NN.md` and records it in
`sections.json`. Agreed with him by email and in conversation:

- each isolated climate statement can have bespoke processing;
- climate statements are rendered in the same viewer as the financial statements;
- the tags are applied at the end, to his assembled output, rather than inside his extraction.

**The join is free because both sides already address text the same way.** Each refers to a passage
by its line numbers in a frozen, hashed copy of the source. His `assemble.py` stores a climate
statement's marker-free `narrative_text` beside `span.start_anchor`, `span.end_anchor` and
`span.ranges`; this project's proposals are line ranges verified character for character against
its own frozen source. So a tag is a line range plus a label, and applying the tags at the end is
not a compromise but the natural place for them.

**The seam already exists in his code.** `pipeline/climate.py` holds a `PROCESSORS` list, empty on
purpose, whose members are called as `(source, statement, lines, out_dir)`. `source.cut(lines,
keep_markers=True)` is byte-for-byte the section file, and crucially its markers carry the frozen
source's ORIGINAL line numbers, so an anchor returned against a section verifies against
`source.md` like any other. Only statements with status `present` are offered. Our processor is one
function appended to that list; nothing in the financial stages changes.

**Two outputs, not one.** "Tagged chunks" names one thing and this project produces two, which
should land as two tables both keyed on the line range: a *proposal* (a located passage, with its
themes and `evidence_role`) and a *coverage record* (one per theme, built from several proposals,
saying what is present and what is missing). Flattening them loses the second, which is the one a
standard setter asks for, because it names what is absent and not only what is there.

### What Jamie is actually after, and the half this project does not cover

His pipeline recreates financial statements in a standardised form so entities can be compared:
the printed face is reconstructed faithfully from anchors (`v_statement_line`), and a closed
concept taxonomy (`config/concepts.json`, the `concept` pass) is laid over it as a join key, with
scale and period normalisation making figures comparable across reports. He wants the same for
climate disclosures, which are currently presented in bespoke ways that defeat comparison.

That goal splits the climate problem in two, and this project covers one half plus the index to the
other.

- **The narrative half** — Governance, Strategy, Risk management, and much of General: sixteen of
  the twenty-seven themes. There is no face to reconstruct; the text is prose and stays prose.
  Standardising it means indexing it against the structure of the standard, so the question
  "which entities address this requirement, and what did they say" becomes answerable. That is
  what the theme tagging does.

- **The quantitative half** — the eleven `MT.*` themes. This genuinely is a face in his sense:
  Scope 1, Scope 2, Scope 3 by category, intensity metrics, targets with baselines and target
  years. Comparison here means figures in comparable units, and **the tagging does not deliver
  that.** The Telix emissions proposal is the illustration:

  ```
  p2  lines 301-305  evidence_role: table  themes: MT.ghg_emissions, MT.ghg_methodology
      end_text: "| Total Scope1+2 Emissions(Baseline) | 7,155.46 | Global operations… |"
  ```

  The figure sits in the anchor text and nothing holds it as a value. A proposal says *where* a
  figure is, never *what* it is. For a coverage finding that is correct and sufficient; for
  cross-entity comparison it is not.

**His table reader is reusable as it stands.** Pass 2c takes a line range and returns the column
headings plus a row per line with a value per column, checking every `as_printed` value character
for character against the frozen source via `row_anchor`, and keeping a figure it cannot find
rather than dropping it. It is currently driven by pass 2b's per-note table list, but its unit is
only ever a line range inside a verified span — which is exactly what a proposal with
`evidence_role: table` is. There are 13 of those across the three pilot reports, from 2 to 19
lines each (TLX 4, TPG 2, WDS 7). They can feed that reader with no change to the anchor contract
on either side.

**Units are the same problem he has already solved.** Emissions are printed in tCO2-e, kt and Mt,
and an intensity metric is the direct analogue of the per-share failure already in his corpus,
where every per-share line is wrong because the scale was taken from a column heading or a
document-level declaration while the figure is printed in cents. His `value_base`, `scale_source`,
`scale_conflict` and `value_kind` machinery, and his posture of withholding a comparable figure
rather than correcting one (`comparable_block_reason`), transfer directly. Do not build a climate
version of any of it.

**One problem has no financial analogue.** Scope 2 is reported twice over, location-based and
market-based, and Scope 3 is fifteen categories of which any subset may be reported on differing
boundaries. The basis therefore has to be captured and carried beside the concept, and it has to be
part of the composite join key a comparison groups on — concept plus basis plus period.

This paragraph previously said the basis belongs *inside* the concept key, citing his handling of
current and non-current as the precedent. That was wrong, and wrong about him. His `CLAUDE.md` has
one paragraph saying current and non-current are carried in the concept key; his README, his
`concepts.json` comment and the shipped taxonomy all say the opposite, and the taxonomy settles it —
there is one `derivative_financial_instruments` concept with a null group, not four. His rule is
that the model is shown the section heading and asked only what kind of thing the line is, because
re-deriving verified structure as a judgement is a downgrade. The genuine difference for climate is
not that the basis belongs in the key; it is that **nothing upstream supplies it.** A balance sheet
prints current and non-current as a section heading that pass 1 has already captured. A climate
report prints the basis inside the row label and nowhere else, so capturing it is work the table
reader has to do.

**Next step:** a closed climate-metric taxonomy, the analogue of his `concepts.json`, drafted from
the eleven `MT.*` themes and the tables in the three pilot reports, with the table proposals routed
through pass 2c. The `PROCESSORS` function is step one of two, not the whole integration.

### Climate metric taxonomy — drafted 2026-12-16

Drafted at `taxonomy/climate_metrics.json`: 25 concepts across all eleven `MT.*` themes, mirroring
`concepts.json`'s shape (`key`/`label`/`group`/`role`/`seeds`/`evidence`) with `value_kind`,
`units` and `basis_fields` added. Seeds run over the same `normalise_label` his pipeline uses, so
a seed written here is checkable against his corpus without translation. Against the pilot corpus
they claim 15 of 28 grid row labels; the 13 unclaimed are four column headers and the nine
emission-factor publishers, an open set no seed should enumerate. Every row carrying a figure is
claimed.

**The concepts are closed by the standard; only the seeds are open.** An earlier version of this
paragraph said three reports is weak evidence and to expect misses on the fourth. That is true of
the seeds — printed wording is open-ended and a fourth report will certainly print a label no seed
matches — and false of the concepts. Each one carries the AASB S2 paragraphs that require it, so
the list is checked against the standard text rather than against the corpus, and a new report
cannot introduce a required row: it can only fill one or leave it missing. The exception is
`MT.other_metrics`, where D49/D50/D53 require entity-specific metrics without saying what they are;
those four concepts are marked `closure: open` and the corpus does drive them.

Three things the draft settled or found:

- **The basis is captured beside the concept, not folded into it** — `basis_fields` in the file,
  after the correction recorded above. `scope`, `scope2_basis`, `scope3_category`, `gross_net` and
  `consolidation` are read off the row label during extraction and travel with the value; they are
  part of the composite join key a comparison groups on, which is not the same as being part of the
  concept's identity. TPG's table is why they cannot be dropped: it prints location-based Scope 2,
  market-based Scope 2 and a market-based Scope 1+2 as three rows, two of which normalise to the
  same label. `consolidation` carries two distinct facts — the GHG Protocol approach (Woodside
  equity, Telix operational control) and S2 29(a)(iv)'s consolidated-group vs other-investee split.
- **`evidence_role: table` cannot route to pass 2c.** Only six of the thirteen table proposals are
  pipe-grid tables. One is a pie chart transcribed as detached percentages (TLX 310-328) and six
  are Woodside infographic panels — heading, explanatory paragraph, figure on its own line
  (WDS 955-1021). `evidence_role` records what a passage is *for*, not how it is laid out, so a
  layout classifier — the analogue of Jamie's `block_kinds` — has to sit between the proposals and
  the reader. This contradicts "his table reader is reusable as it stands" above: it is reusable,
  but for six proposals, not thirteen, and most of Woodside's headline metrics are in the other
  seven.
- **A concept can attach to a table rather than a row.** His concepts key off row labels, which
  works because a balance-sheet row label is a closed set. A methodology table's rows are source
  names, so `emission_factor_source` and `consolidation_approach` carry `applies_to: "table"`.
  Both have `value_kind: "none"` — real tables that yield no comparable figure and must not be
  routed anywhere expecting one.

Also recorded there, because it bites the quantitative half and not the narrative one: the
transcriptions split decimals across a space (`45. 6`, `0. 11%`, `71. 7` in WDS 973-1005), wrap
units in LaTeX with spaces inside the macro, and in WDS 30-33 substitute Chinese characters for
English words. A reader that strips whitespace turns `45. 6` into `456`. No figure is wrong in the
narrative anchors because the anchor text verifies either way — which is exactly why this did not
show up until figures became the unit.

Note the tension already recorded under "Related work from Jamie Cattell": his climate segmentation
pipeline fails OPEN on an unverified anchor, where his financials pipeline and this project both
fail closed. Routing our proposals into his financial machinery puts the two conventions in one
pipeline, and which one governs needs deciding rather than inheriting.

## Later — the full design, parked until the pilot works

Everything below is written down so it isn't lost, not because it needs building now.

### Full MCP resources list

All harness-controlled, so all resources, not tools (see "MCP primitives used here" above):

Source management: `get_source(source_id, line_start?, line_end?)`.

Verification: `check_range_bounds(source_id, ranges, container_ranges)` (extension 8b).

Packet assembly: `build_pillar_packet(source_id, accepted_ranges)` (UC-1 step 5),
`assemble_unassigned(source_id, all_accepted_ranges)` (extension 4b).

Coverage bookkeeping: `register_coverage_outcome(...)`, `register_cross_reference(...)` (extensions
7c, 6a), `check_coverage_consistency(run_id)` (extension 11a).

Run-level: `record_issue(...)`, `get_run_manifest(run_id)`.

If a later design has a theme agent decide for itself, mid-reasoning, to look something up (rather
than the harness deciding on its behalf), that one capability would be a genuine MCP **tool** instead
— worth flagging explicitly if it comes up, since it would be the first one in this design.

### Full skill structure (all nine theme agents, five pillar agents)

Same anatomy as the pilot skill (`SKILL.md` + `references/`), but every theme agent (UC-3 to UC-9)
gets its own folder, plus a `cross_agent_refs.json` in `references/` (which other themes to
tag-but-not-own when encountered) and worked examples for tricky extensions — either inline in
`references/extensions.md` or, if they get large, their own files under `references/` — once there's
more than one agent to keep straight. `assets/` comes into play only if an agent needs a reusable
template or lookup data (e.g. a pre-built output-schema skeleton); `scripts/` only if an agent needs
to run code rather than just reason over text — neither applies yet. Three version axes once this
matters: resource version (shared), skill version (per-agent), taxonomy version (shared config).

### Full reflection strategy

Two layers once there's more than one theme agent: the per-agent bounce-back (already in the pilot)
plus the independent end-of-run review agent (UC-10), which sees the full source plus all proposals
plus all coverage outcomes from every theme agent, and catches cross-theme overlaps and
disclosed/no-evidence inconsistencies. Headline metric once this exists: how often the review agent
changes an outcome or flags an inconsistency.

A working example of this same pattern, already built and run on real validation data, is Jamie's
`climate-extraction-accuracy-review` skill (2026-08-03) — built by Jamie off the back of a
conversation with Andrew, and the "accuracy review currently underway" that
`latex_source/multi_agent.tex` (see "Origin" above) names as the evidence base for this whole
decomposition. Its Stage 3 QC pass is a fresh-context subagent given the rubric, workbooks, reports and prompt, and
is explicitly instructed to check the source itself rather than defer to the review notes — the
same "different vantage point, not self-critique" principle UC-10 is built on. Its QC set is drawn
deterministically (seeded): every 0, every "genuinely debatable" row, plus a ~10% sample of Correct
rows weighted to the strictest tier. Worth reusing this sampling rule for UC-10 rather than having
the review agent re-check everything.

### Full metrics set

1. Did it find the right things? (recall/precision/theme-call accuracy vs. gold standard, all 27 themes)
2. Did it stay honest? (citation accuracy, rejected-proposal rate, no-line-left-behind check)
3. Does decomposition help? (staged pipeline vs. single bulk pass — the headline demo comparison)
4. Did reflection fix anything? (review agent's outcome-change and conflict-catch counts)
5. Is it practical? (time/cost per report by stage, retry rate, repeatability)

**Candidate scoring scale for (1) and (2), borrowed from Jamie's `climate-extraction-accuracy-review` skill:**
instead of inventing one, score each tagged passage/outcome 2 (correct) / 1 (acceptable, minor
deviation) / 0 (incorrect, error type mandatory) / N-A (not applicable, excluded from
denominators), with strictness tiered by field: tier 1 (exact match required — e.g. a line
citation or a theme id), tier 2 (a defensible alternative call is allowed, logged as "genuinely
debatable"), tier 3 (material faithfulness — no key point omitted or distorted, but **figures
inside a tier-3 narrative are still held to tier 1**). This gives UC-11 a reproducible,
non-binary way to score "did it find the right things" instead of plain match/no-match, and a
named place to put "we got the right answer but for an indefensible reason."

### Option: serve skills over the MCP server (SEP-2640)

MCP has an official extension, SEP-2640 ("Skills Extension", Final status), that lets an MCP server
serve Agent Skills over MCP itself — each skill file becomes a resource at a `skill://` URI, with
`skills/list` (includes a SHA-256 digest per file) and `skills/get` methods. The skill *format*
(SKILL.md + frontmatter) is unchanged and still comes from the open Agent Skills standard; this only
adds a transport so an MCP client can discover and fetch skill files from the same server that hosts
the resources. Anthropic's own position is that Skills and MCP stay complementary, not merged — this
isn't a reason to restructure the resources-vs-skills split, just a potential delivery mechanism.

Worth doing once there's more than one theme agent and the harness needs to pull a specific skill
version programmatically as part of an automated run — gives a protocol-level way to log which exact
skill version produced a given output (feeds the run manifest / repeatability guarantee), and lets a
skill be fetched without handing someone a folder. Not worth it for the pilot: one skill, used locally
through Claude Code, gets no benefit from remote discoverability, and SEP-2640 support in MCP
server/client libraries is still new.

### Related work from Jamie Cattell

Jamie is the client on this engagement; this pilot is Andrew's parallel exploration, not his
deliverable. Two of Jamie's artifacts are referenced above rather than duplicated:

- **`climate_segmentation`** (plan + swimlane diagram, 2026-10-09; updated zip re-shared
  2026-11-24, extracted for reading but not copied into this repo except as noted below) — a
  separate pipeline that segments a whole climate statement into heading-bounded blocks tagged
  against the **same 27-theme, 5-pillar AASB S2 taxonomy** this project uses (the seven `MT.*`
  theme ids match UC-7 exactly). Confirmed shared taxonomy; the common source for both is almost
  certainly `taxonomy/aasb_s2_taxonomy_explained.json` in this repo (the raw AASB S2 standard,
  paragraph-chunked with explanations — not itself a 27-theme artifact, it only covers the 4
  core-content pillars, no Appendix C/D "General" pillar chunks). Jamie's own taxonomy file proper,
  `config/s2_segment_themes.json` (v1.1, 9 October 2026) — his 27 themes with `s2` paragraph refs
  and free-text `cues`, plus a `block_kinds` classifier (disclosure/declaration/assurance/index/
  ancillary) this project has no equivalent of — is now copied in at
  `taxonomy/aasb_s2_taxonomy_themes.json`, read-only reference material, not a dependency
  `skills/uc7-emissions-targets/references/themes.json` loads from. Comparing the two caught two
  real errors in `themes.json`, fixed 2026-11-24 after checking both against the standard text
  itself (`AASB_Std_S2_ClimateDisclosure_2024.pdf`), not just taking Jamie's split on faith:
  - **`36(a)-(e)` belongs split across two themes, not all in `MT.carbon_credits`.** Para 36's own
    chapeau ties (a)-(d) — gases covered, scopes covered, gross/net basis, sectoral approach — back
    to the target disclosed under 33-35; only (e) is the carbon-credits mechanism. Moved (a)-(d),
    and their application guidance **B68-B69** ("Gross and net greenhouse gas emissions targets"),
    to `MT.targets`; `MT.carbon_credits` keeps `36(e)` and **B70-B71** ("Carbon credits"), the
    standard's own subheadings matching the split exactly.
  - **The B19-B63 application-guidance range for `MT.ghg_emissions`/`MT.ghg_methodology`/
    `MT.financed_emissions` had gaps**, found by tracing each B-paragraph's explicit
    "paragraph 29(a)(x) requires..." cross-reference: `B30-B31` (Scope 2 location-based +
    contractual instruments, tied to 29(a)(v)) belongs in `ghg_emissions`; `B19-B22` (CO2e
    aggregation/GWP conversion) and `B32-B36` (Scope 3 category scope) plus `29(a)(vi)(1)` itself
    belong in `ghg_methodology`; `B37` (the financed-emissions intro sentence) belongs in
    `financed_emissions`, not left unclaimed between the other two. Also moved `AusB67.1` (the
    metric used to set a target) from `MT.other_metrics` to `MT.targets`, matching Jamie's split.
  - Checked and left alone: `MT.other_metrics`'s `D49`/`D50`/`D53` and `MT.target_performance`'s
    `35` are both correct as cited — confirmed against AASB S2's own Appendix D, which reuses AASB
    S1's paragraph numbers rather than a separate `D1-D33` scheme (a different, literal `D1-D33`
    Appendix D belongs to AASB S1 itself and is concatenated later in the same source PDF — worth
    remembering if citing Appendix D paragraphs again, since the duplicate numbering is an easy trap).

  Also notable: Jamie's "fail open, not closed" rule for unverified anchors — the opposite of his
  own financials pipeline's convention, justified because a hidden passage risks a false "Not
  disclosed" — is a design choice worth weighing against this project's bounce-back-and-reject
  approach to failed citations.
- **`climate-extraction-accuracy-review`** (Agent Skill, 2026-08-03; `.skill` file in
  `~/Downloads`, extracted for reading but not copied into this repo) — built by Jamie off the back
  of a conversation with Andrew; scores structured extractions from climate reports against source
  text. It's also the "accuracy review currently underway" that `latex_source/multi_agent.tex` (see
  "Origin" above) names as the evidence base for the whole multi-agent decomposition — so this is
  the one Jamie artifact that isn't just parallel/related work, it directly fed Andrew's own concept
  note. Folded in above: its QC-sampling pattern (Full reflection strategy) and its 2/1/0/N-A tiered
  scoring scale (Full metrics set).

### Open questions

- Exact format of the pillar packet (UC-1 §13, open issue 1).
- ~~Model deployment per agent (open issue 2)~~ -- resolved, see "Reflection for the pilot": `gpt-6-luna`.
- Max line length and retry limit values (open issue 3).
- Sample size for analyst spot-checks of `not_located` outcomes (open issue 4).
- Whether UC-1 extension 8a's feedback loop is enabled beyond the pilot (open issue 5) -- built
  and always on for the pilot as of `retry_unverified_proposals`.
- When to bring in the other two reports (TLX, WDS) and the remaining pillar/theme agents.
- Whether the climate metric values land in Jamie's database beside the financial facts or in
  a separate store joined to it (see "Joining Jamie's financials pipeline").
- Which anchor convention governs once our proposals feed his pipeline: his climate
  segmentation fails open, his financials pipeline and this project fail closed.

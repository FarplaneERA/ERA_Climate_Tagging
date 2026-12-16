# Coverage rubric (shared by every theme agent)

The single source of truth for how a theme agent decides a theme's coverage outcome. Nothing here
is specific to one pillar or set of themes, and a skill must not restate these rules.

A skill's `themes.json` gives each theme's scope, its governing AASB S2 paragraph(s), and its
`essential` / `ancillary` sub-elements. This file says what to do with them.

**The names say `located`, not `disclosed`, and that is deliberate.** UC-7 §7 rule 4 is explicit:
"The agent does not judge whether the entity complies with AASB S2. A coverage outcome is a finding
about what the packet contains, not a compliance conclusion." The outcomes were named
`disclosed` / `not_disclosed` / `partially_disclosed` for a while, which made every outcome read as
a statement about the entity rather than about the packet. The names now match the rule. The test
each name applies is unchanged.

## The six outcomes

Decide in this order. The first four are settled before completeness is considered.

Outcomes 1 to 4 are judgements about the packet, and a theme agent reports which one applies.
Outcomes 5 and 6 follow mechanically from the essential sub-elements' statuses, so an agent reports
those statuses and the harness applies this rule to them.

1. **`not_applicable`** — the theme cannot apply to this entity at all: a structural exemption,
   not a missing disclosure. Ask whether the entity is in scope before reaching for
   `not_located`. Silence from an entity outside the theme's scope is not a gap.

2. **`not_located`** — the theme applies and nothing in the packet addresses it. Search tables,
   table notes and footnotes before setting it. Say in the note that the outcome rests on this
   packet alone.

3. **`ambiguous`** — the source itself cannot be resolved: a flattened graphic, merged cells whose
   grouping was lost, text that genuinely reads two ways. The test is that two careful readers
   would differ through no fault of either. Low confidence on a resolvable passage is not
   ambiguity. Rare.

4. **`located_by_cross_reference`** — the packet addresses the theme only by pointing elsewhere.
   The test: strike out the pointer — is the packet then silent on this theme? Only yes supports
   this outcome. The packet's own content that falls *short* of the essentials is still its own
   content, so it rules this outcome out and the answer is `partially_located`. Where the packet
   has both its own content and a pointer, use the ordinary outcome and record the pointer
   alongside it.

5. **`located`** — every `essential` sub-element is present, inapplicable, or excused by a relief.

6. **`partially_located`** — at least one `essential` sub-element is missing. Name it in the note.

## Essential and ancillary

AASB S2 states each theme's requirements as one undifferentiated "shall disclose" list, which read
item-by-item marks nearly every real disclosure incomplete. This test decides which sub-elements
carry the outcome.

**Essential** — without it, a reader cannot determine what is reported or targeted, its scope or
boundary, its magnitude, the relevant period, or the basis of measurement. Its absence is
`partially_located`.

**Ancillary** — it adds assurance, methodology, process, classification or explanatory detail
without materially changing the meaning or interpretability of the disclosure. Report it when
present and name it in the note when absent; it never changes the outcome, however many are
absent. Record the outcome the essentials alone support.

Each theme's split lives in its `themes.json`, set by applying this test to the governing
paragraph(s) — never by which omissions looked forgivable on the reports the skill was validated
against.

**Inapplicable is not missing.** An essential is in play only where it is meaningful for the thing
described; `themes.json` names the cases per theme. An essential the entity has *deferred* is
still missing: this carve-out is for sub-elements that cannot apply.

## Negative statements

A statement that something is *not* done is evidence: the packet addressed the question. What it
settles depends on whether the theme's sub-elements presuppose the thing exists.

- **The theme presupposes the thing exists, and it doesn't** — every sub-element describes that
  thing, so there is nothing to describe: `not_located`. An intention to do it later is not the
  thing.
- **"None" is the substantive answer, and it is settled** — the theme asks to what extent the
  entity does something and the packet has answered, not at all: `located`.
- **"None" for now, explicitly left open** — the extent is answered, but the entity may yet do the
  thing, so the remaining essentials are unanswered rather than inapplicable:
  `partially_located`, naming them.
- **About one sub-scope only, with real content elsewhere** — tag it; the theme is `located` on
  the content that is there.

## Reliefs, exemptions and cross-references

A relief excuses the *requirement* to report something. It does not turn an absence into a
disclosure. Three cases:

- **Relief claimed, nothing further said** — the excused sub-element is not a gap this period; the
  outcome rests on the remaining sub-elements. Tag the relief statement under whichever theme owns
  reliefs.
- **An essential available only by an external pointer** — a pointer to a figure the packet does
  not contain is not the same as nothing being missing: `partially_located`. Record the pointer.
- **An ancillary detail pointed to, essentials already on-packet** — outcome unaffected. An extra
  pointer to further detail never pulls it down.

**Precedence.** Where a packet matches more than one case, apply the **last** that fits, not the
first. So a relief claimed *and* a pointer to the excused figure is `partially_located`: the
packet has told the reader the number exists and withheld it. Only a relief with no pointer leaves
the outcome resting on the other sub-elements.

## Evidence filed under another theme

Themes share evidence. The packet states a fact once, filed under whichever theme it most belongs
to, and that fact may satisfy a *different* theme's essential. Judge completeness against the whole
packet, not only the passages you tagged to the theme. Before recording an essential as missing,
check whether another passage answers it; if one does, the element is present — say so and cite
where.

## Grounding

Every `located` or `partially_located` outcome must trace to at least one proposal quoting the
packet verbatim at the cited lines. `not_located` needs no proposal, but it means you searched
and found nothing — never the default for a theme you did not look hard for.

What you know about the entity from outside the packet is not evidence. Cite the packet or
report nothing.

A coverage outcome is a finding about what the packet contains, never a conclusion about whether
the entity complies with AASB S2.

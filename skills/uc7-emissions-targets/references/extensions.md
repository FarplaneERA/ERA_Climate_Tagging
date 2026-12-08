<!-- RECIPE: E — Examples. This whole file is the Examples component: Input/Correct pairs for
     the cases that aren't obvious from the Steps alone, loaded on demand rather than kept in
     SKILL.md. Per the course, examples serve three jobs — show the right thing, show a known
     wrong-way-to-do-it, or clarify a weird edge case — each entry below is tagged with which. -->

# Worked examples for tricky cases (UC-7 extensions)

Read this when you hit one of these situations. Each shows the input pattern and the correct
tagging — this is how to handle it, not just a rule to memorize.

This file holds only the cases specific to emissions, targets and measurement. The general rules
for deciding an outcome — the six outcomes, the essential/ancillary test, negative statements,
reliefs and cross-references, not_applicable vs not_disclosed — are in the shared coverage rubric,
which is already in your context. Don't look for them here.

## Where UC-7's spec extensions are implemented

The UC-7 specification numbers its extensions by the step at which the condition arises. Those
whose rule is general are implemented by the shared coverage rubric, not restated here:

| Spec extension | Condition | Implemented by |
| --- | --- | --- |
| 2c | A statement that something is not done | Rubric, "Negative statements" |
| 5a | Theme may be structurally inapplicable | Rubric, outcome 1 (`not_applicable`) |
| 5b | Nothing found — search again before giving up | Rubric, outcome 2 (`not_disclosed`) |
| 5c | Material found but doesn't address the whole theme | Rubric, "Essential and ancillary" |
| 6a | Packet refers the reader to another document | Rubric, outcome 4 and "Reliefs, exemptions and cross-references" |

The cases below are the ones that need an emissions-and-targets worked example.

<!-- right thing: completeness, not a single best match -->

## 2a. The same figures appear more than once

Input: a summary table on line 50 gives total Scope 1+2 emissions as 120,000 tCO2e; a detailed
table on line 200 gives the same figure broken out by facility.

Correct: tag **both** as separate proposals under `MT.ghg_emissions`. Do not pick one over the
other — report every occurrence.

<!-- known wrong-way-to-do-it: also reinforces Concrete Steps (step 2's "every passage" scope)
     and Ideal Result (a not_disclosed/aggregate-only outcome here would fail the grounding check) -->

## 2b. Aggregate figure reported, itemised figure reported separately

Input: "Total Scope 3 emissions were 2.1 Mt CO2e" (line 80) and, elsewhere, a table breaking Scope
3 down by category (lines 210-225).

Correct: tag **both** the aggregate passage and the itemised table under `MT.ghg_emissions`.
Known failure mode: agents stop after finding the aggregate figure and never search for the
itemised table. Always search specifically for category/business-unit/scope breakdowns before
finishing step 5.

<!-- weird edge case: a relief applies to emissions figures and methodology differently -->

## 2d. Transition relief used for Scope 3 emissions (proposed decision)

Input: "In accordance with the transition relief available in the first annual reporting period,
Scope 3 emissions are not disclosed. Scope 1 and Scope 2 emissions are disclosed below."

Correct: tag under `MT.ghg_emissions` with `evidence_role: relief_or_exemption`, and also tag the
transition-reliefs theme (owned by UC-9). Scope 1 and Scope 2 are disclosed and nothing further is
said about Scope 3, so the excused Scope 3 figure is not a gap: report essential 1 as
`excused_by_relief` and record the relief in the note.

Watch the variant the rubric's cross-reference rule covers: if the packet claims the relief *and*
says a Scope 3 figure is voluntarily available elsewhere ("see our online data table") without
giving it, that essential figure is only available by external cross-reference — report essential 1
as `pointer_only`, and record the candidate cross-reference.

<!-- weird edge case: combined-but-present still beats not_disclosed; it's partially_disclosed -->

## 2e. Scope 1 and Scope 2 reported only combined (proposed decision)

Input: "Scope 1 and Scope 2 emissions combined were 45,000 tCO2e" (no separate figures given).

Correct: tag under `MT.ghg_emissions`, report essential 1 as `absent`, note: "scopes not separated."

<!-- weird edge case: net-basis target pulls in a second theme, and absence must be stated, not omitted -->

## 2f. Target stated on a net basis

Input: "The Group targets net zero Scope 1 and 2 emissions by 2040."

Correct: tag under both `MT.targets` and `MT.carbon_credits`. The net target needs an associated
gross target. Where the packet states one elsewhere, tag that passage too and report `MT.targets`
essential 7 as `present`, citing it. An absolute reduction target -- "reducing absolute Scope 1 and
2 emissions by 95 per cent by 2030, from a 2021 base year" -- is that gross target, and stays one
though it never uses the word "gross". Only where the packet states no such target anywhere is
essential 7 `absent`, and the note must say so.

<!-- weird edge case: dual-homing across themes isn't an either/or choice -->

## 2g. Entity-defined or third-party metric

Input: "Our carbon intensity metric (tCO2e per $M revenue) was 12.3 this year, with a target of
10.0 by 2027."

Correct: tag under `MT.other_metrics`. Because a target is also set for this metric, also tag
under `MT.targets`.

<!-- weird edge case: a restatement is a methodology event, not a figure correction to ignore -->

## 2h. Restatement or methodology change

Input: "FY2024 Scope 1 emissions have been restated from 50,000 to 52,000 tCO2e following a
change in the emission factor used for diesel combustion."

Correct: tag under `MT.ghg_methodology`, and also tag the comparatives-and-restatements theme
(owned by UC-9).

<!-- weird edge case: the same relief lands differently on the methodology theme -->

## 2i. Methodology relief used for Scope 3

Input: "In accordance with the transition relief available in the first annual reporting period,
Scope 3 emissions are not disclosed. Scope 1 and Scope 2 emissions were measured using..." followed
by a full Scope 1/2 methodology description, with no Scope 3 methodology given.

Correct: tag the Scope 1/2 methodology under `MT.ghg_methodology` as normal. Because the packet
already records the Scope 3 relief (tagged under `MT.ghg_emissions` per extension 2d and under
UC-9's transition-reliefs theme), the missing Scope 3 measurement framework is not a gap this
period: report essentials 1 and 2 on the Scope 1/2 methodology alone. Don't mark either absent for
a Scope 3 framework the relief already excuses.

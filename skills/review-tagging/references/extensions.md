# Worked cases (review-tagging)

The four cases that produce bad outcome changes. Read before raising any outcome.

## R1 — Relief claimed *and* a pointer to the excused figure

**Input.** Theme `MT.ghg_emissions`, tagged `partially_disclosed`. The packet reports Scope 1 and
Scope 2, claims the standard's transition relief for Scope 3, and adds at line 204: "Our Scope 3
inventory is published in the Sustainability Data Pack on our website."

**Tempting change**: raise to `disclosed` — the relief excuses Scope 3, so nothing is missing.

**Correct**: leave `partially_disclosed`.

The rubric's precedence rule applies the **last** matching case, not the first. A relief *plus* a
pointer to the excused figure means the packet has told the reader the number exists and withheld it.
Relief with no pointer would leave the outcome resting on the other sub-elements; relief with a
pointer does not. Record the pointer with `add_cross_reference`, and leave the outcome.

## R2 — A flawed note with the right outcome

**Input.** Theme `MT.targets`, tagged `partially_disclosed`, note: "No base period stated." The
packet's only target is "100% renewable electricity by 2030". Reading the theme definition, a share
target has no baseline, so base period is inapplicable — the note is wrong. But the packet also never
states whether the target is gross or net, and never states its scope.

**Tempting change**: raise to `disclosed` — the reason given for marking it incomplete does not hold.

**Correct**: leave `partially_disclosed`, and say in the note that base period is inapplicable here
while scope is the essential actually absent.

A wrong *reason* does not make a wrong *outcome*. Correct the reasoning; move the outcome only if the
whole essential list is satisfied. (Note that gross-or-net is also inapplicable to a share target —
work the list, do not stop at the first candidate.)

## R3 — An essential satisfied under another theme

**Input.** Theme `MT.targets`, tagged `partially_disclosed`, note: "Gross-or-net basis not stated."
A proposal tagged to `MT.carbon_credits` quotes line 188: "We do not intend to use carbon credits or
offsets to meet our emissions reduction targets."

**Correct**: raise to `disclosed`, citing line 188, provided every other essential is present.

Themes share evidence. The packet states a fact once, filed where it most belongs, and that fact can
satisfy a different theme's essential. Judge completeness against the whole packet, not only the
passages tagged to the theme. The citation is what makes this a valid upgrade — the same rule applies
in reverse, so check every other essential before raising.

## R4 — A confident note on an unverified citation

**Input.** Theme `MT.other_metrics`, tagged `disclosed`, supported by one proposal with
`independently_verified: false`. The note reads: "Entity-devised intensity metric disclosed with its
own definition at lines 171–174."

**Correct**: a `high` severity finding. The outcome is not grounded.

Name the proposal in `invalid_supporting_proposals` so it is dropped from the theme's supporting
evidence. Then decide the outcome on what remains: if another verified proposal carries the
essentials, the outcome can stand; if none does, suggest the outcome the verified evidence supports.
A note's confidence is not evidence, and an unverified quote may not exist at those lines at all.

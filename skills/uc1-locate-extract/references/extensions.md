# Boundary cases (UC-1 locate)

Worked cases for the four ways a page range comes out wrong. The headings below are illustrative,
not transcribed from any one report.

## 1a — Climate folded inside a broader sustainability report

**Input**

```
page 40: Sustainability report | Our approach
page 41: Material topics | Safety
page 42: Biodiversity and land
page 43: Our people and communities
page 44: Climate-related disclosures | Governance
page 45: (no heading)
page 46: Strategy | Climate-related risks and opportunities
page 47: Metrics and targets
page 48: Directors' declaration — Climate statements
page 49: Independent Auditor's Review Report
```

**Correct**: `start_page` 44, `end_page` 47.

Pages 40–43 are the broader sustainability report. Safety, biodiversity and social topics are not
climate disclosure. Start at the climate subsection.

## 1b — Duplicate declaration and auditor headings

**Input**

```
page 4:  Directors' declaration
page 5:  Independent Auditor's Report
page 6:  Financial statements | Notes
...
page 24: Climate statements | Governance
page 25: (no heading)
page 30: Metrics and targets
page 31: Directors' declaration — Climate statements
page 32: Independent Auditor's Review Report — Sustainability disclosures
```

**Correct**: `start_page` 24, `end_page` 30.

The pair at pages 4–5 covers the financial statements and comes first in the report. Stopping at the
first "Directors' declaration" match ends the range before the climate section even begins. Pick the
pair that follows the climate content.

## 1c — Trailing pages with no heading

**Input**

```
page 68: Climate statements | Governance
page 80: Metrics and targets
page 81: (no heading)
page 82: (no heading)
page 83: Directors' declaration — Climate statements
```

**Correct**: `start_page` 68, `end_page` 82.

Pages 81 and 82 continue the metrics and targets section started on page 80 — in practice these are
the emissions and targets tables, which is exactly the content the metrics theme agent needs. Ending
at the last *headed* page (80) silently drops them, and the theme agent reports missing figures the
report in fact discloses. Ending at 82 is right; 83 is the attestation and is out of range.

## 1d — No dedicated climate section

**Input**

```
page 12: Our approach to sustainability
page 13: Material topics
page 14: Safety and wellbeing
page 15: Governance
page 16: Directors' declaration
page 17: Independent Auditor's Report
```

**Correct**: omit both page fields.

```json
{"note": "No climate-specific heading appears; the sustainability section at pages 12-15 names no climate subsection, and the only declaration and auditor headings cover the financial statements."}
```

Nothing here identifies climate disclosure. Returning pages 12–15 to avoid an empty answer passes a
non-climate section downstream as though it were the climate statements, and every theme agent then
reports gaps against the wrong text. A recorded failure and a person-supplied range is the correct
outcome.

"""Pilot harness: locate agent -> freeze_source -> theme-agent skill -> verify_lines ->
citation retry [-> review agent].

Per docs/design-notes.md, the harness (not the model) calls freeze_source and
verify_lines. The model only sees the skill's instructions plus the numbered
packet text, and gets exactly one tool: read_skill_reference, so it can pull
in references/extensions.md on demand ("when you get stuck on a tricky case"),
matching SKILL.md's own progressive-disclosure instruction instead of always
inlining that file. This is the course-faithful alternative to the newer
SEP-2640 (skills served as MCP resources) -- that extension postdates all
three Coursera courses this project stays within, so it's parked, not used.

An agent is defined by its skill, so each agent in this pipeline has one and the
harness composes a prompt per stage instead of reusing a single skill three ways:
skills/uc1-locate-extract/ (locate agent), the theme agent named by --skill
(skills/uc7-emissions-targets/ by default), and skills/review-tagging/ (review
agent). _build_skill_context takes the skill whose body to use plus, optionally,
the skill whose theme definitions apply -- the agent's own when tagging, the
reviewed agent's when reviewing, neither when locating, since the locate agent
assigns no coverage outcomes and so needs neither themes nor the rubric.

The tagging call itself goes to gpt-6-luna over an Azure OpenAI endpoint
(AZURE_HUMAN_ENDPOINT/AZURE_HUMAN_KEY), via the openai SDK's Chat Completions
tool-calling format -- not Claude, and not something any of the three
Coursera courses cover; a deliberate, confirmed departure, flagged here for
the same reason the FastMCP-version override is flagged in mcp_server.py.

--reflect runs a second, independent pass (Kimi-K2.6-2, same Azure endpoint)
over the first agent's own proposals and coverage outcomes -- "a different
vantage point, not self-critique", per design-notes.md's reflection strategy.
It's a scoped-down stand-in for the full review agent (UC-10): UC-10 proper
compares outcomes *across* every theme agent once more than one exists; this
checks one agent's output against the source in isolation, which is all that's
possible with only uc7-emissions-targets built so far. It takes skill_dir as a
parameter rather than hardcoding uc7-emissions-targets, so the same function
works for any theme agent's output once UC-3..UC-9 exist.

Pages are optional on the CLI. Omitting them runs UC-1's locate agent
(locate_climate_section below): a small model call over a report's page
headings that picks the climate section's start/end page, so page ranges
don't have to be hand-picked per report -- the earlier pilot runs that did
pick them by hand turned out to be badly under-bounded (missing most of the
section in two of three reports). The locate agent's own output is printed,
never applied silently, and --pages still overrides it.

Every run ends by calling record_run, so the full result (proposals,
coverage, and the reflection findings and final outcomes when --reflect is
passed) survives the harness process in runs/{source_id}.json -- until now
nothing outlasted the one stdout printout.
"""

import argparse
import json
import os
import re
import sys
import time
from pathlib import Path

import openai

from mcp_server import mcp

TAG_MODEL = "gpt-6-luna"
REFLECT_MODEL = "Kimi-K2.6-2"
LOCATE_MODEL = "Kimi-K2.6-2"
SKILLS_DIR = Path(__file__).resolve().parent / "skills"


# An agent is defined by its skill, so each agent here has its own skill directory and the harness
# composes one prompt per stage from it. The theme agent's skill is chosen on the CLI (--skill);
# these two are fixed because the pipeline has one of each.
LOCATE_SKILL_DIR = SKILLS_DIR / "uc1-locate-extract"
REVIEW_SKILL_DIR = SKILLS_DIR / "review-tagging"


async def locate_climate_section(
    report_id: str, client: openai.OpenAI, skill_dir: Path
) -> dict | None:
    """The locate agent of UC-1 (docs/design-notes.md's "supporting actor... that
    locates and transcribes the climate section"): a small model call over page
    headings only, so the harness doesn't need a human to hand-pick page numbers
    for every report. Its own output is fallible (UC-1's "wrong statement boundary"
    failure mode) -- the harness always prints what it decided, never applies it
    silently, and --pages still lets a person override it.

    Its instructions live in skills/uc1-locate-extract/, not in this file: it is an
    agent, so it has a skill. It is given no theme definitions and no coverage rubric
    because it assigns no outcomes, and it runs through the same tool loop as every
    other stage so that the one tool its skill tells it about, read_skill_reference,
    actually exists."""
    _, structured = await mcp.call_tool("extract_headings", {"report_id": report_id})
    headings_table = "\n".join(
        f"page {entry['page']}: " + (" | ".join(entry["headings"]) if entry["headings"] else "(no heading)")
        for entry in structured["result"]
    )
    return _run_tool_loop(
        client,
        LOCATE_MODEL,
        skill_dir,
        _build_skill_context(skill_dir),
        headings_table,
        temperature=0,
    )


def _create(client: openai.OpenAI, **kwargs):
    """One chat completion, with explicit backoff on a 429.

    The deployment enforces a tokens-per-minute limit, and the reflection call on the longest
    report is large enough to trip it on its own: it did so in three of five runs that were
    fully serialised, one process at a time, so this is payload size rather than request
    concurrency. The SDK's own retries back off on a scale of seconds and were exhausted,
    while a token bucket refills on the scale of a minute, so wait that long instead.
    Bounded, so a genuinely exhausted quota still fails loudly rather than hanging."""
    # 20/45/90 was not enough: the longest report's reflection call exhausted all three and
    # still hit the limit, losing the run. Its payload is the whole numbered packet plus every
    # proposal, so it can consume a minute's budget on its own and needs a minute's refill.
    delays = (60, 120, 240)
    for attempt, delay in enumerate((*delays, None), start=1):
        try:
            return client.chat.completions.create(**kwargs)
        except openai.RateLimitError:
            if delay is None:
                raise
            print(f"rate limited on {kwargs.get('model')}; waiting {delay}s "
                  f"before retry {attempt} of {len(delays)}.", flush=True)
            time.sleep(delay)


def _load_skill_body(skill_dir: Path) -> str:
    text = (skill_dir / "SKILL.md").read_text(encoding="utf-8")
    text = text.split("---", 2)[2]  # drop YAML frontmatter
    text = re.sub(r"<!--.*?-->\n?", "", text, flags=re.DOTALL)  # drop RECIPE annotations
    return text.strip()


def _known_reference_paths(skill_dir: Path) -> list[str]:
    references_dir = skill_dir / "references"
    return sorted(f"references/{p.name}" for p in references_dir.iterdir() if p.is_file())


def _read_skill_reference(skill_dir: Path, path: str) -> str:
    known = _known_reference_paths(skill_dir)
    if path not in known:
        raise ValueError(f"unknown reference path {path!r}; known: {known}")
    return (skill_dir / path).read_text(encoding="utf-8")


def _build_skill_context(skill_dir: Path, themes_from: Path | None = None) -> str:
    """Compose one stage's system prompt: the agent's own skill body, plus the shared
    references that stage's request actually needs.

    `themes_from` names the skill whose theme definitions apply -- the agent's own for a
    theme agent, the *reviewed* agent's for the reviewer, and None for the locate agent,
    which owns no themes. The coverage rubric travels with the theme definitions because
    that is all it is: the rules for what to do with a theme's essential/ancillary split.
    Supplying one without the other would be incoherent, so one argument governs both.

    Each stage therefore gets its own skill and nothing else's. Previously one theme
    agent's skill was reused as the system prompt for three different requests, which
    handed the reviewer and the citation-retry call a tagging output schema they were then
    told not to produce."""
    context = _load_skill_body(skill_dir)
    if themes_from is None:
        return context
    themes = (themes_from / "references" / "themes.json").read_text(encoding="utf-8")
    # The coverage rubric governs every theme's outcome on every run, so it is always in
    # context rather than read on demand, and is shared across skills rather than restated
    # in each.
    rubric = (SKILLS_DIR / "_shared" / "coverage_rubric.md").read_text(encoding="utf-8")
    return (
        context
        + "\n\n## Theme definitions (references/themes.json)\n\n```json\n"
        + themes
        + "\n```\n\n"
        + rubric
    )


def _read_reference_tool(skill_dir: Path) -> dict:
    return {
        "type": "function",
        "function": {
            "name": "read_skill_reference",
            "description": (
                "Read one of this skill's own reference files, when you get stuck on a "
                "tricky case per the skill's instructions. Not for anything else."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {
                        "type": "string",
                        "description": f"One of: {_known_reference_paths(skill_dir)}",
                    }
                },
                "required": ["path"],
            },
        },
    }


MAX_REFERENCE_READS = 4


def _run_tool_loop(
    client: openai.OpenAI,
    model: str,
    skill_dir: Path,
    system: str,
    user_content: str,
    temperature: float | None = None,
) -> dict | None:
    """Shared Chat Completions tool loop: one tool (read_skill_reference), scoped to
    skill_dir, used identically by every model-driven stage -- only the skill, the system
    prompt and the model differ between the roles."""
    tool = _read_reference_tool(skill_dir)
    messages = [
        {"role": "system", "content": system},
        {"role": "user", "content": user_content},
    ]

    reasoning_kwargs = {"reasoning_effort": "none"} if model == "gpt-6-luna" else {}
    if temperature is not None:
        reasoning_kwargs["temperature"] = temperature

    # Bounded rather than `while True`: every skill now instructs an on-demand reference
    # read, and a model that kept asking could not terminate. On the final turn the tool is
    # withheld, so the model has to answer instead of asking again. A run that reads its
    # references the intended once or twice never reaches the bound.
    for turn in range(MAX_REFERENCE_READS + 1):
        kwargs = dict(reasoning_kwargs)
        if turn < MAX_REFERENCE_READS:
            kwargs["tools"] = [tool]
        response = _create(client, model=model, messages=messages, **kwargs)
        message = response.choices[0].message

        if not message.tool_calls:
            return _parse_output(message.content or "")

        messages.append(message)
        for call in message.tool_calls:
            args = json.loads(call.function.arguments)
            try:
                content = _read_skill_reference(skill_dir, args["path"])
            except ValueError as e:
                content = f"error: {e}"
            messages.append({"role": "tool", "tool_call_id": call.id, "content": content})
    return None


def run_skill(numbered_text: str, client: openai.OpenAI, skill_dir: Path) -> dict | None:
    """The theme agent: its own skill, its own theme definitions, plus the shared rubric."""
    return _run_tool_loop(
        client,
        TAG_MODEL,
        skill_dir,
        _build_skill_context(skill_dir, themes_from=skill_dir),
        numbered_text,
    )


def reflect_on_output(
    numbered_text: str,
    output: dict,
    verified: list[dict],
    client: openai.OpenAI,
    skill_dir: Path,
) -> dict | None:
    """The review agent: its own skill (skills/review-tagging/), the *reviewed* agent's theme
    definitions, and the shared rubric. `skill_dir` is the theme agent whose output is under
    review, so this works for any theme agent's output once UC-3..UC-9 exist; the reviewer's
    own skill and references are fixed.

    It no longer inherits the theme agent's skill. That is what gave it UC-7's steps, UC-7's
    table self-check and UC-7's tagging output schema, directly contradicted by the findings
    schema it is actually required to return."""
    verified_by_id = {v["id"]: v["verified"] for v in verified}
    annotated_proposals = [
        {**p, "independently_verified": verified_by_id.get(p["id"])} for p in output["proposals"]
    ]
    system = _build_skill_context(REVIEW_SKILL_DIR, themes_from=skill_dir)
    user_content = (
        numbered_text
        + "\n\n## Proposals as tagged, with independent line-verification\n"
        + json.dumps(annotated_proposals, indent=2)
        + "\n\n## Coverage outcomes to review\n"
        + json.dumps(output["coverage"], indent=2)
    )
    return _run_tool_loop(client, REFLECT_MODEL, REVIEW_SKILL_DIR, system, user_content)


PROPOSAL_FIELDS = {"id", "start_line", "start_text", "end_line", "end_text", "themes", "evidence_role"}
# `essentials` is not required here: a theme that is out of scope or that the packet is silent
# on has no essentials to report, and compute_outcome only reads the list for `has_content`.
COVERAGE_FIELDS = {"theme", "packet_status", "note", "supporting_proposals"}

# The rubric's six outcomes are settled in order, and only the last two are mechanical. The
# theme agent reports the judgements it is actually in a position to make -- whether the entity
# is in scope, whether the packet is silent, whether the source cannot be resolved, whether the
# packet only points elsewhere, and the status of each essential sub-element -- and the harness
# applies the rubric to those. Before this the agent returned the outcome itself, so a wrong
# answer could not be attributed: a theme marked partially_disclosed might mean a sub-element
# was genuinely absent, or that the agent saw it and read the rule wrongly. Validation showed
# the latter 12 times on one theme whose essential is a disjunction.
PACKET_STATUS_OUTCOME = {
    "out_of_scope": "not_applicable",
    "silent": "not_disclosed",
    # The rubric's first negative-statement case: the sub-elements all describe a thing the
    # entity says it does not have, so there is nothing to describe. It reaches the same
    # outcome as `silent` by a different route and has to be sayable separately -- the packet
    # did address the theme, so `silent` would be false. Without it the only honest status left
    # was `has_content` with every essential absent, which computes to partially_disclosed:
    # TLX targets scored 2/5 that way while the tagger's own note had the case right.
    "subject_absent": "not_disclosed",
    "unresolvable": "ambiguous",
    "pointer_only": "disclosed_by_cross_reference",
}
# Statuses that do not make a theme incomplete. `inapplicable` is the rubric's "inapplicable is
# not missing" carve-out; `excused_by_relief` is a relief claimed with nothing further said.
# `pointer_only` is deliberately not here: per the rubric's precedence rule, a pointer to a
# figure the packet does not contain is partially_disclosed even when a relief also applies.
ESSENTIAL_SATISFIED = {"present", "inapplicable", "excused_by_relief"}
ESSENTIAL_STATUSES = ESSENTIAL_SATISFIED | {"absent", "pointer_only"}


def compute_outcome(entry: dict, themes: dict) -> tuple[str, list[int]]:
    """Apply the shared rubric to one theme's reported statuses -> (outcome, unmet essentials).

    Raises ValueError on a status the rubric does not define or an essential list that does not
    match themes.json, so a malformed judgement is re-asked rather than scored."""
    status = entry["packet_status"]
    expected = len(themes.get(entry["theme"], {}).get("essential", []))

    if status in PACKET_STATUS_OUTCOME:
        return PACKET_STATUS_OUTCOME[status], []
    if status != "has_content":
        raise ValueError(f"{entry['theme']}: unknown packet_status {status!r}")

    reported = {e["n"]: e["status"] for e in entry["essentials"]}
    if sorted(reported) != list(range(1, expected + 1)):
        raise ValueError(
            f"{entry['theme']}: essentials {sorted(reported)} do not cover 1..{expected}"
        )
    bad = {n: s for n, s in reported.items() if s not in ESSENTIAL_STATUSES}
    if bad:
        raise ValueError(f"{entry['theme']}: unknown essential status {bad}")

    unmet = sorted(n for n, s in reported.items() if s not in ESSENTIAL_SATISFIED)
    return ("partially_disclosed" if unmet else "disclosed"), unmet
FINDING_FIELDS = {"theme", "severity", "note"}


def _is_well_formed(output: dict) -> bool:
    if not isinstance(output.get("proposals"), list) or not isinstance(output.get("coverage"), list):
        return False
    return all(PROPOSAL_FIELDS <= p.keys() for p in output["proposals"]) and all(
        COVERAGE_FIELDS <= c.keys() for c in output["coverage"]
    )


def _is_well_formed_tagging(themes: dict):
    """_is_well_formed plus: every reported judgement has to be one the rubric can apply.

    A status the rubric does not define, or an essential list that does not match themes.json,
    now fails here and is re-asked, instead of reaching the record as an outcome nobody computed."""
    def check(output: dict) -> bool:
        if not _is_well_formed(output):
            missing = [sorted(COVERAGE_FIELDS - c.keys()) for c in output.get("coverage", [])
                       if not COVERAGE_FIELDS <= c.keys()]
            print(f"  rejected: coverage entries missing fields {missing}" if missing
                  else "  rejected: proposals/coverage missing or missing fields")
            return False
        try:
            for entry in output["coverage"]:
                compute_outcome(entry, themes)
        except (ValueError, KeyError, TypeError) as exc:
            print(f"  rejected: {type(exc).__name__}: {exc}")
            return False
        return True
    return check


def apply_computed_outcomes(output: dict, themes: dict) -> None:
    """Fill in each theme's outcome from its reported statuses, in place.

    `unmet_essentials` is recorded alongside so the record says which sub-element carried the
    outcome -- the attribution the single returned outcome used to hide."""
    for entry in output["coverage"]:
        entry["outcome"], unmet = compute_outcome(entry, themes)
        if unmet:
            entry["unmet_essentials"] = unmet


def _is_well_formed_reflection(output: dict) -> bool:
    return isinstance(output.get("findings"), list) and all(
        FINDING_FIELDS <= f.keys() for f in output["findings"]
    )


def _ask_until_well_formed(produce, is_well_formed, label: str, attempts: int = 2):
    """Re-ask a model call that came back unusable, up to `attempts` times.

    This is the other half of the reflection layer, alongside retry_unverified_proposals.
    That function repairs a *well-formed* response whose citations failed verify_lines: it has
    something concrete to feed back (the actual text at the claimed lines) and accepts a
    correction only if it reverifies. This function handles the case where there is nothing to
    feed back because no usable response arrived at all -- no JSON object in the text, or JSON
    missing fields the harness requires. Observed rate was roughly one call in three, and
    replaying a failing call with identical inputs returned clean output, so the condition is
    intermittent rather than a property of the packet; one plain re-ask is the proportionate
    response, and it is bounded so a persistently malformed call still records a failure."""
    for attempt in range(1, attempts + 1):
        output = produce()
        if output is not None and is_well_formed(output):
            if attempt > 1:
                print(f"{label}: unusable output on attempt(s) 1-{attempt - 1}; re-ask succeeded.")
            return output
        if attempt < attempts:
            print(f"{label}: unusable output on attempt {attempt} of {attempts}; re-asking.")
    return None


_INVALID_ESCAPE = re.compile(r'\\(?!["\\/u])')


def _parse_output(text: str) -> dict | None:
    text = text.strip()
    match = re.search(r"\{.*\}", text, flags=re.DOTALL)
    if not match:
        return None
    candidate = match.group(0)
    try:
        return json.loads(candidate)
    except json.JSONDecodeError:
        pass
    # The source text has LaTeX-style math markup for chemical formulas (e.g.
    # "$\mathrm{C O_{2}-e}$" for "CO2-e") on ~half of some reports' pages. Quoting
    # that verbatim, as the skill requires, produces a backslash that isn't a
    # valid JSON escape (\m, \$, ...) and breaks json.loads. Double any backslash
    # that isn't already starting a real JSON escape, then retry once.
    repaired = _INVALID_ESCAPE.sub(r"\\\\", candidate)
    try:
        return json.loads(repaired)
    except json.JSONDecodeError:
        return None


RETRY_SYSTEM_SUFFIX = """
## Your job right now

This call supersedes the output schema in the skill above. Return the corrections structure at the
end of this section -- not proposals, coverage or candidate cross-references.

Some of the proposals you returned did not verify: the text you quoted does not actually appear
at the start_line/end_line you cited in the packet below. Below each failing proposal is what is
actually written at its claimed start_line and end_line, so you can see exactly how your citation
was wrong.

For each one, re-find the same passage you meant to cite -- the theme(s) and evidence_role stay
the same, only the citation changes -- and report the correct start_line/start_text/end_line/
end_text. If you cannot find that passage anywhere in the packet after looking again, omit it
from corrections rather than guess at a line number.

Return exactly this structure (no extra top-level fields):
{
  "corrections": [
    {"id": "p3", "start_line": 118, "start_text": "<exact text now at that line>",
     "end_line": 121, "end_text": "<exact text now at that line>"}
  ]
}
"""


async def retry_unverified_proposals(
    numbered_text: str,
    proposals: list[dict],
    verified: list[dict],
    client: openai.OpenAI,
    skill_dir: Path,
) -> tuple[list[dict], list[dict]]:
    """UC-1 extension 8a (not UC-7 -- design-notes.md's citation to "UC-7 extension 8a" for this
    was itself mislabeled; UC-1's own tex has it verbatim: "the harness first returns the failure
    to the agent once, with the actual text of the cited lines, and accepts the corrected proposal
    only if it then verifies"). This is docs/design-notes.md's "reflection for the pilot" layer: if
    verify_lines fails a proposal, bounce it back to the tagger once with the actual text at its
    claimed lines, and accept the correction only if it then reverifies. Self-correction against
    ground truth, not self-critique -- distinct from (and runs before) the optional
    reflect_on_output pass, which judges substance rather than citations."""
    verified_by_id = {v["id"]: v for v in verified}
    failing = [p for p in proposals if not verified_by_id.get(p["id"], {}).get("verified", False)]
    if not failing:
        return proposals, verified

    annotated = [
        {
            "id": p["id"],
            "themes": p["themes"],
            "claimed_start_line": p["start_line"],
            "claimed_start_text": p["start_text"],
            "claimed_end_line": p["end_line"],
            "claimed_end_text": p["end_text"],
            "actual_text_at_claimed_start_line": verified_by_id[p["id"]].get("actual_start_text"),
            "actual_text_at_claimed_end_line": verified_by_id[p["id"]].get("actual_end_text"),
        }
        for p in failing
    ]
    # Still the theme agent's own skill and its own themes: re-finding a quote it meant to cite
    # is the same request, by the same agent, so the suffix stays a harness string rather than
    # becoming a skill of its own.
    system = _build_skill_context(skill_dir, themes_from=skill_dir) + RETRY_SYSTEM_SUFFIX
    user_content = (
        numbered_text
        + "\n\n## Unverified proposals -- find the real citation\n"
        + json.dumps(annotated, indent=2)
    )
    response = _ask_until_well_formed(
        lambda: _run_tool_loop(client, TAG_MODEL, skill_dir, system, user_content),
        lambda r: isinstance(r.get("corrections"), list),
        "CITATION RETRY",
    )
    if response is None:
        return proposals, verified

    corrections_by_id = {
        c["id"]: c
        for c in response["corrections"]
        if isinstance(c, dict) and {"id", "start_line", "start_text", "end_line", "end_text"} <= c.keys()
    }
    if not corrections_by_id:
        return proposals, verified

    recheck_ranges = [
        {
            "id": pid,
            "start_line": c["start_line"],
            "start_text": c["start_text"],
            "end_line": c["end_line"],
            "end_text": c["end_text"],
        }
        for pid, c in corrections_by_id.items()
    ]
    _, structured = await mcp.call_tool(
        "verify_lines", {"numbered_text": numbered_text, "ranges": recheck_ranges}
    )
    rechecked_by_id = {r["id"]: r for r in structured["result"]}

    final_proposals, final_verified = [], []
    for p in proposals:
        v = verified_by_id[p["id"]]
        correction = corrections_by_id.get(p["id"])
        recheck = rechecked_by_id.get(p["id"])
        if correction and recheck and recheck["verified"]:
            p = {
                **p,
                "start_line": correction["start_line"],
                "start_text": correction["start_text"],
                "end_line": correction["end_line"],
                "end_text": correction["end_text"],
            }
            v = recheck
        final_proposals.append(p)
        final_verified.append(v)
    return final_proposals, final_verified


async def verify_proposals(numbered_text: str, proposals: list[dict]) -> list[dict]:
    ranges = [
        {
            "id": p["id"],
            "start_line": p["start_line"],
            "start_text": p["start_text"],
            "end_line": p["end_line"],
            "end_text": p["end_text"],
        }
        for p in proposals
    ]
    _, structured = await mcp.call_tool(
        "verify_lines", {"numbered_text": numbered_text, "ranges": ranges}
    )
    return structured["result"]


def _load_themes(skill_dir: Path) -> dict:
    themes = json.loads((skill_dir / "references" / "themes.json").read_text(encoding="utf-8"))
    return {k: v for k, v in themes.items() if not k.startswith("_")}


def _unaccounted_essentials(theme: str, finding: dict, themes: dict) -> list[int]:
    """The essential sub-elements an upgrade to `disclosed` has not accounted for.

    The rubric lets a theme be `disclosed` only when every essential is present or
    inapplicable, so raising to it is a claim about the whole list. essential_evidence
    is where the reviewer makes that claim per item, and this is the check that it did.
    Only raising is gated: lowering has never once occurred, and per the UC-1 spec's
    rule an extension is specified after a failure is observed, not before."""
    essentials = themes.get(theme, {}).get("essential", [])
    accounted = {str(k) for k in (finding.get("essential_evidence") or {})}
    return [i for i in range(1, len(essentials) + 1) if str(i) not in accounted]


def apply_reflection(output: dict, reflection: dict, themes: dict) -> dict:
    """Reconcile reflection findings into final coverage/proposals/cross-references --
    the harness's stand-in for UML Stage 3's "final finding per theme". Only a
    finding's own structured fields are applied automatically (suggested_outcome,
    invalid_supporting_proposals, add_cross_reference, add_theme_tags); a finding
    that names a correction too open-ended to apply mechanically (e.g. "add a
    proposal for lines 38-47") is left for a person to act on, not guessed at here."""
    # dict(p) is shallow, so the themes list stayed shared with the caller's pre-reflection
    # proposals and add_theme_tags' append mutated both. That made runs/*.json record the
    # post-reflection tags as if the tagger had proposed them, and left main()'s added-tags
    # diff comparing a list against itself, so a retag was applied but never reported.
    coverage = {
        c["theme"]: {**c, "supporting_proposals": list(c.get("supporting_proposals", []))}
        for c in output["coverage"]
    }
    proposals = {p["id"]: {**p, "themes": list(p["themes"])} for p in output["proposals"]}
    cross_refs = list(output.get("candidate_cross_references", []))

    for f in reflection["findings"]:
        entry = coverage.get(f["theme"])
        if entry is None:
            continue

        suggested = f.get("suggested_outcome")
        invalid = f.get("invalid_supporting_proposals")

        # A note has to justify the outcome it sits next to. Appending the reviewer's
        # reasoning to the tagger's left the tagger's text leading an outcome it argued
        # against -- MT.targets came out `disclosed` while its note still read "the packet
        # does not state whether the GHG targets are gross or net". So when the outcome
        # actually changes, the reviewer's note replaces the tagger's and the tagger's is
        # kept under `superseded_note` for audit. When the outcome stands, the tagger's note
        # is still the live justification and the reviewer's is appended as before.
        changed = bool(suggested) and suggested != entry["outcome"]

        # The gate: an upgrade that has not accounted for every essential is recorded as a
        # recommendation for a person instead of being written into the answer. Without it the
        # review stage could raise an outcome on reasoning about one sub-element, which is how
        # it came to report `disclosed` for a theme whose remaining essentials it never named.
        if changed and suggested == "disclosed":
            gap = _unaccounted_essentials(f["theme"], f, themes)
            if gap:
                entry.setdefault("blocked_suggestions", []).append(
                    {"suggested_outcome": suggested, "unaccounted_essentials": gap,
                     "note": f["note"]}
                )
                changed = False

        if changed:
            entry.setdefault("superseded_note", entry["note"])
            entry.setdefault("outcome_changed_from", entry["outcome"])
            entry["note"] = f["note"]
            entry["outcome"] = suggested
            if f.get("essential_evidence"):
                entry["essential_evidence"] = f["essential_evidence"]
        elif invalid:
            entry["note"] = f"{entry['note']} [corrected by reflection: {f['note']}]"

        if invalid:
            entry["supporting_proposals"] = [
                p for p in entry.get("supporting_proposals", []) if p not in invalid
            ]

        add_ref = f.get("add_cross_reference")
        if add_ref:
            cross_refs.append({"theme": f["theme"], **add_ref})

        for addition in f.get("add_theme_tags", []):
            proposal = proposals.get(addition["proposal_id"])
            if proposal and addition["theme"] not in proposal["themes"]:
                proposal["themes"].append(addition["theme"])

    return {
        "coverage": list(coverage.values()),
        "proposals": list(proposals.values()),
        "candidate_cross_references": cross_refs,
    }


async def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("report_id")
    parser.add_argument("pages", type=int, nargs="*", help="omit to auto-locate the climate section")
    parser.add_argument("--skill", default="uc7-emissions-targets", help="skill folder under skills/")
    parser.add_argument("--reflect", action="store_true", help="also run the independent reflection pass")
    args = parser.parse_args()
    skill_dir = SKILLS_DIR / args.skill

    client = openai.OpenAI(
        base_url=os.environ["AZURE_HUMAN_ENDPOINT"],
        api_key=os.environ["AZURE_HUMAN_KEY"],
        # Without an explicit timeout the client waits indefinitely: one stalled request
        # blocked a run for 18 minutes against a ~3 minute norm. 300s is well clear of the
        # slowest legitimate call and turns a hang into an error the retry layer can see.
        timeout=300.0,
    )

    located = None
    if args.pages:
        pages = args.pages
    else:
        located = await locate_climate_section(args.report_id, client, LOCATE_SKILL_DIR)
        if located is None or "start_page" not in located or "end_page" not in located:
            print("LOCATE AGENT FAILURE: could not locate the climate section; pass --pages "
                  "explicitly. Omitting the page fields is the skill's own instruction when the "
                  "headings do not identify a climate section, so this may be the correct answer.")
            sys.exit(1)
        pages = list(range(located["start_page"], located["end_page"] + 1))
        print(f"Locate agent located pages {located['start_page']}-{located['end_page']}: {located['note']}")

    # FastMCP's call_tool() returns just the content list for a dict-returning tool,
    # but a (content_list, structured_result) tuple for a list-returning one (see
    # verify_proposals below) -- an asymmetry in the SDK, not something to "fix" here.
    snap_content = await mcp.call_tool(
        "freeze_source", {"report_id": args.report_id, "pages": pages}
    )
    snapshot = json.loads(snap_content[0].text)

    themes = _load_themes(skill_dir)
    output = _ask_until_well_formed(
        lambda: run_skill(snapshot["numbered_text"], client, skill_dir),
        _is_well_formed_tagging(themes),
        "SKILL",
    )

    if output is None:
        print("SKILL FAILURE: malformed output, and the re-ask was malformed too "
              "(recorded as a failure, per SKILL.md).")
        sys.exit(1)

    # The theme agent reported statuses; the rubric's outcome is computed here.
    apply_computed_outcomes(output, themes)

    proposals = output.get("proposals", [])
    verified = await verify_proposals(snapshot["numbered_text"], proposals) if proposals else []
    retry_candidates = {v["id"] for v in verified if not v["verified"]}
    if retry_candidates:
        proposals, verified = await retry_unverified_proposals(
            snapshot["numbered_text"], proposals, verified, client, skill_dir
        )
    verified_by_id = {v["id"]: v for v in verified}
    corrected_ids = sorted(retry_candidates & {p["id"] for p in proposals if verified_by_id[p["id"]]["verified"]})
    if corrected_ids:
        print(f"{len(corrected_ids)} proposal(s) corrected on retry: {corrected_ids}")

    print(f"source_id: {snapshot['source_id']}")
    print(f"\n{len(proposals)} proposal(s):")
    for p in proposals:
        v = verified_by_id.get(p["id"], {})
        print(f"  {p['id']} lines {p['start_line']}-{p['end_line']} "
              f"themes={p['themes']} verified={v.get('verified')}")

    print(f"\n{len(output.get('coverage', []))} coverage outcome(s):")
    for c in output.get("coverage", []):
        # The computed outcome is shown with what decided it, so a wrong answer can be
        # attributed to the status the agent reported rather than to the outcome alone.
        why = (f" [essential {c['unmet_essentials']} unmet]" if c.get("unmet_essentials")
               else f" [{c['packet_status']}]" if c["packet_status"] != "has_content" else "")
        print(f"  {c['theme']}: {c['outcome']}{why} -- {c['note']}")

    if args.reflect:
        proposals_by_id = {p["id"]: p for p in proposals}
        reflection = _ask_until_well_formed(
            lambda: reflect_on_output(snapshot["numbered_text"], output, verified, client, skill_dir),
            _is_well_formed_reflection,
            "REFLECTION",
        )
        if reflection is None:
            print("\nREFLECTION FAILURE: malformed output, and the re-ask was malformed too.")
            sys.exit(1)
        findings = reflection["findings"]
        print(f"\n{len(findings)} reflection finding(s):")
        for f in findings:
            ids = f.get("proposal_ids", [])
            print(f"  [{f['severity']}] {f['theme']}: {f['note']}" + (f" (proposals: {ids})" if ids else ""))

        final = apply_reflection(output, reflection, _load_themes(skill_dir))

        blocked = [(c["theme"], b) for c in final["coverage"]
                   for b in c.get("blocked_suggestions", [])]
        if blocked:
            print(f"\n{len(blocked)} suggested upgrade(s) NOT applied, for a person to decide:")
            for theme, b in blocked:
                print(f"  {theme} -> {b['suggested_outcome']}: no evidence given for essential "
                      f"{b['unaccounted_essentials']}. {b['note']}")

        print(f"\n{len(final['coverage'])} final coverage outcome(s) after reflection:")
        for c in final["coverage"]:
            # The change is named here rather than buried in the note, so a reader sees which
            # outcomes the review stage moved without diffing coverage against final_coverage.
            was = (f" [review changed from {c['outcome_changed_from']}]"
                   if "outcome_changed_from" in c else "")
            print(f"  {c['theme']}: {c['outcome']}{was} -- {c['note']} "
                  f"(supporting: {c.get('supporting_proposals', [])})")

        added_tags = [p for p in final["proposals"] if p["themes"] != proposals_by_id[p["id"]]["themes"]]
        if added_tags:
            print(f"\n{len(added_tags)} proposal(s) with tags added by reflection:")
            for p in added_tags:
                print(f"  {p['id']}: themes={p['themes']}")

        new_refs = final["candidate_cross_references"][len(output.get("candidate_cross_references", [])):]
        if new_refs:
            print(f"\n{len(new_refs)} cross-reference(s) added by reflection:")
            for r in new_refs:
                print(f"  {r['theme']} line {r['line']}: {r['refers_to']}")

    record = {
        "report_id": args.report_id,
        "pages": pages,
        "locate_agent": located,
        "source_id": snapshot["source_id"],
        "hash": snapshot["hash"],
        "skill": args.skill,
        # Three agents now contribute to a run, so the record names each one's skill. Without
        # this, runs/{source_id}.json credits the theme agent's skill alone and silently hides
        # that two others shaped the output.
        "locate_skill": LOCATE_SKILL_DIR.name if located is not None else None,
        "tag_model": TAG_MODEL,
        "proposals": proposals,
        "verified": verified,
        "citation_corrections": corrected_ids,
        "coverage": output.get("coverage", []),
    }
    if args.reflect:
        record["review_skill"] = REVIEW_SKILL_DIR.name
        record["reflect_model"] = REFLECT_MODEL
        record["reflection_findings"] = findings
        record["final_proposals"] = final["proposals"]
        record["final_coverage"] = final["coverage"]
        record["candidate_cross_references"] = final["candidate_cross_references"]
    else:
        record["candidate_cross_references"] = output.get("candidate_cross_references", [])

    record_content = await mcp.call_tool(
        "record_run", {"source_id": snapshot["source_id"], "result": record}
    )
    print(f"\nRecorded run to {json.loads(record_content[0].text)['path']}")


if __name__ == "__main__":
    import asyncio

    asyncio.run(main())

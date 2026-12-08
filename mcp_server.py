"""MCP server exposing freeze_source, verify_lines, extract_headings and
record_run as tools, and the AASB S2 theme taxonomy as resources.

Per docs/design-notes.md's MCP primitives split, freeze_source and
verify_lines are conceptually *resources* -- the harness decides when to call
them, the model never does. But the MCP SDK's @mcp.resource mechanics
(module 3) only fit simple, URI-keyed, argument-light lookups
(docs://documents/{doc_id}); these two need structured arguments (a list of
pages, a list of citation ranges), which is what @mcp.tool's typed-argument
mechanics (module 2) are built for.

This is a deliberate, documented override: wired up as @mcp.tool for its
argument-handling shape, with the harness (not the model) as the only
intended caller. See docs/design-notes.md for the full discussion.
extract_headings and record_run take the same structured-argument shape, for
the same reason -- record_run's `result` is an arbitrary nested dict, just as
far outside @mcp.resource's URI-keyed-lookup fit as the others.

The theme taxonomy (taxonomy/aasb_s2_taxonomy_themes.json), by contrast, is
exactly the plain URI-keyed lookup @mcp.resource is for -- no structured
arguments, so no override needed here.
"""

import hashlib
import json
from pathlib import Path

from pydantic import BaseModel, Field

from mcp.server.fastmcp import FastMCP

mcp = FastMCP("AASBAgentResources", log_level="ERROR")

DATA_DIR = Path(__file__).resolve().parent / "data"
TAXONOMY_PATH = Path(__file__).resolve().parent / "taxonomy" / "aasb_s2_taxonomy_themes.json"
RUNS_DIR = Path(__file__).resolve().parent / "runs"


def _load_taxonomy() -> dict:
    with open(TAXONOMY_PATH, encoding="utf-8") as f:
        return json.load(f)


def _themes_by_code() -> dict[str, dict]:
    return {t["code"]: t for t in _load_taxonomy()["themes"]}


@mcp.resource(
    "themes://all",
    name="all_themes",
    description="The full AASB S2 theme taxonomy: every pillar and theme.",
)
def all_themes() -> dict:
    return _load_taxonomy()


@mcp.resource(
    "themes://{code}",
    name="theme_by_code",
    description="One theme's definition by its code, e.g. themes://MT.ghg_emissions.",
)
def theme_by_code(code: str) -> dict:
    themes = _themes_by_code()
    if code not in themes:
        raise ValueError(f"unknown theme code {code!r}; known: {sorted(themes)}")
    return themes[code]


def _known_report_ids() -> list[str]:
    return sorted({p.name.split("-", 1)[0] for p in DATA_DIR.glob("*-*.json")})


def _report_file(report_id: str) -> Path:
    matches = sorted(DATA_DIR.glob(f"{report_id}-*.json"))
    if not matches:
        raise ValueError(f"unknown report_id {report_id!r}; known: {_known_report_ids()}")
    if len(matches) > 1:
        raise ValueError(f"ambiguous data files for report_id {report_id!r}: {matches}")
    return matches[0]


class LineRange(BaseModel):
    id: str | None = Field(default=None, description="Caller's id for this range, echoed back")
    start_line: int = Field(description="First line number of the cited passage")
    start_text: str = Field(description="Exact text the caller claims is at start_line")
    end_line: int = Field(description="Last line number of the cited passage")
    end_text: str = Field(description="Exact text the caller claims is at end_line")


@mcp.tool(
    name="freeze_source",
    description=(
        "Number every line across the requested pages of a report, hash the "
        "result, and return it as one fixed source for the run."
    ),
)
def freeze_source(
    report_id: str = Field(description=f"Report id: one of {_known_report_ids()}"),
    pages: list[int] = Field(description="Page numbers to include, any order"),
) -> dict:
    if not pages:
        raise ValueError("pages must be a non-empty list of page numbers")

    with open(_report_file(report_id), encoding="utf-8") as f:
        page_data = json.load(f)

    ordered_pages = sorted(set(pages))
    lines = []
    for page in ordered_pages:
        key = f"page_{page:04d}.png"
        if key not in page_data:
            raise ValueError(f"{report_id} has no {key}")
        lines.append(f"=== PAGE {page} ===")
        lines.extend(page_data[key].splitlines())

    numbered_text = "\n".join(f"{n}\t{line}" for n, line in enumerate(lines, start=1))
    digest = hashlib.sha256(numbered_text.encode("utf-8")).hexdigest()
    source_id = f"{report_id}-{ordered_pages[0]}-{ordered_pages[-1]}-{digest[:12]}"

    return {"source_id": source_id, "hash": digest, "numbered_text": numbered_text}


@mcp.tool(
    name="verify_lines",
    description=(
        "Check each cited range's start/end line text against a freeze_source's "
        "numbered_text. Returns verified=true only if both lines match exactly."
    ),
)
def verify_lines(
    numbered_text: str = Field(description="The numbered_text from freeze_source"),
    ranges: list[LineRange] = Field(description="Citations to verify"),
) -> list[dict]:
    lines = {}
    for raw_line in numbered_text.split("\n"):
        line_no_str, _, text = raw_line.partition("\t")
        lines[int(line_no_str)] = text

    results = []
    for r in ranges:
        actual_start_text = lines.get(r.start_line)
        actual_end_text = lines.get(r.end_line)

        verified = (
            r.start_line <= r.end_line
            and actual_start_text is not None
            and actual_end_text is not None
            and actual_start_text == r.start_text
            and actual_end_text == r.end_text
        )

        result = {
            "start_line": r.start_line,
            "end_line": r.end_line,
            "verified": verified,
            "actual_start_text": actual_start_text,
            "actual_end_text": actual_end_text,
        }
        if r.id is not None:
            result["id"] = r.id
        results.append(result)

    return results


@mcp.tool(
    name="extract_headings",
    description=(
        "List every page of a report in order, with its heading lines (markdown "
        "'#'-prefixed), if any. Pages with no heading of their own (continuing the "
        "previous page's section) are included with an empty headings list, rather "
        "than omitted, so a caller scanning for a section's boundary can see gaps "
        "between headed pages instead of a page simply not existing. Deterministic "
        "text scan, no model involved -- a compact table-of-contents view for a step "
        "that needs to find a section without reading the whole report."
    ),
)
def extract_headings(
    report_id: str = Field(description=f"Report id: one of {_known_report_ids()}"),
) -> list[dict]:
    with open(_report_file(report_id), encoding="utf-8") as f:
        page_data = json.load(f)

    result = []
    for key in sorted(page_data, key=lambda k: int(k[5:9])):
        headings = [line.strip() for line in page_data[key].splitlines() if line.strip().startswith("#")]
        result.append({"page": int(key[5:9]), "headings": headings})
    return result


@mcp.tool(
    name="record_run",
    description=(
        "Persist one run's full result to disk as JSON, keyed by source_id, so it "
        "survives past the harness process that produced it. Overwrites any prior "
        "record for the same source_id."
    ),
)
def record_run(
    source_id: str = Field(description="The freeze_source source_id this run tagged"),
    result: dict = Field(description="The run's full result, recorded verbatim"),
) -> dict:
    RUNS_DIR.mkdir(exist_ok=True)
    path = RUNS_DIR / f"{source_id}.json"
    with open(path, "w", encoding="utf-8") as f:
        json.dump(result, f, indent=2)
    return {"path": str(path)}


if __name__ == "__main__":
    mcp.run(transport="stdio")

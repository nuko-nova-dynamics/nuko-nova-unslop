#!/usr/bin/env python3
"""Compare protected surface tokens between a source and rewrite.

The result is a conservative review queue, not semantic proof. Exit status 1
means protected tokens differ; exit status 0 means no surface difference was
found.
"""

from __future__ import annotations

import argparse
import bisect
import difflib
import json
import re
import sys
from collections import Counter
from pathlib import Path

from markdown_source import (
    SourceStructure,
    TableSpan,
    inline_code_content,
    link_target_spans,
    mask_spans,
    source_structure,
    url_spans,
)


UNITS_PATTERN = (
    r"(?:"
    r"%|°[CF]|℃|℉|[$€£¥₹]"
    r"|(?-i:[LWVA])(?![A-Za-z])"
    r"|(?-i:[mg])(?![A-Za-z])"
    r"|ms|us|μs|ns|s|sec(?:onds?)?|min(?:utes?)?|hrs?|hours?|days?|weeks?|months?|years?"
    r"|segundos?|minutos?|horas?|d[ií]as?|semanas?|meses|a[nñ]os?"
    r"|km|cm|mm|um|μm|nm|kg|mg|ug|μg|lb|lbs|oz|mi|ft|qt|mL|ml|dL"
    r"|kB|KB|MB|GB|TB|PB|KiB|MiB|GiB|TiB"
    r"|Hz|kHz|MHz|GHz|kW|MW|GW|mW|mV|kV|mA|kWh|Wh"
    r"|px|pt|rem|fps|rpm|bps|kbps|Mbps|Gbps"
    r")"
)

EN_MONTHS = (
    r"Jan(?:uary|\.)?|Feb(?:ruary|\.)?|Mar(?:ch|\.)?|Apr(?:il|\.)?|May"
    r"|Jun(?:e|\.)?|Jul(?:y|\.)?|Aug(?:ust|\.)?|Sept?\.?|September"
    r"|Oct(?:ober|\.)?|Nov(?:ember|\.)?|Dec(?:ember|\.)?"
)
ES_MONTHS = (
    r"enero|febrero|marzo|abril|mayo|junio|julio|agosto|septiembre|setiembre"
    r"|octubre|noviembre|diciembre"
    r"|ene\.?|feb\.?|mar\.?|abr\.?|may\.?|jun\.?|jul\.?|ago\.?|sept?\.?|oct\.?|nov\.?|dic\.?"
)
TIME_ZONES = (
    r"(?-i:UTC|GMT|EST|EDT|CST|CDT|MST|MDT|PST|PDT|CET|CEST|BST|IST|JST|AEST|AEDT|ART|BRT|COT|PET|CLT)"
)

PATTERNS = {
    "email": re.compile(r"\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b", re.IGNORECASE),
    "flag": re.compile(r"(?<!\w)--[a-zA-Z0-9][a-zA-Z0-9-]*"),
    "version": re.compile(
        r"\bv?\d+(?:\.\d+(?:\.\d+)?(?:[-+][0-9A-Za-z.-]+)?|(?:\.\d+)?\.x)\b"
    ),
    "date": re.compile(
        rf"\b(?:\d{{4}}-\d{{2}}-\d{{2}}"
        rf"|(?:{EN_MONTHS})\s+\d{{1,2}}(?:st|nd|rd|th)?(?:,\s*\d{{4}})?"
        rf"|\d{{1,2}}(?:st|nd|rd|th)?\s+(?:{EN_MONTHS})(?:\s+\d{{4}})?"
        rf"|\d{{1,2}}\s+de\s+(?:{ES_MONTHS})(?:\s+(?:de|del)\s+\d{{4}})?)"
        r"(?![A-Za-z0-9])",
        re.IGNORECASE,
    ),
    "time": re.compile(
        rf"(?<!\w)(?:"
        rf"\d{{1,2}}:\d{{2}}(?::\d{{2}})?(?:\s*(?:a\.?m\.?|p\.?m\.?|{TIME_ZONES}))?"
        rf"|\d{{1,2}}\s*(?:a\.m\.|p\.m\.|am|pm)"
        rf")(?![A-Za-z0-9])",
        re.IGNORECASE,
    ),
    "number": re.compile(
        rf"(?<![\w.-])(?:-?[$€£¥₹]?|[$€£¥₹]-?)\d+(?:[,.]\d+)*(?:\s?{UNITS_PATTERN})?(?![\w-])",
        re.IGNORECASE,
    ),
    "range": re.compile(
        rf"(?<![\w.-])-?\d+(?:\.\d+)*\s?[–—-]\s?-?\d+(?:\.\d+)*(?:\s?{UNITS_PATTERN})?(?![\w-])",
        re.IGNORECASE,
    ),
    "claim_scope": re.compile(
        r"\b(?:only|both|first|last|most|least|simultaneously"
        r"|s[oó]lo|[uú]nicamente|ambos|ambas|primero|primera|[uú]ltimo|[uú]ltima|simult[aá]neamente)\b"
        r"|\bat[ \t]+(?:once|the[ \t]+same[ \t]+time)\b"
        r"|\b(?:al[ \t]+mismo[ \t]+tiempo|a[ \t]+la[ \t]+vez)\b",
        re.IGNORECASE,
    ),
    "quote": re.compile(r'(?:(?<!\w)"([^"\n]{2,})"|“([^”\n]{2,})”|«([^»\n]{2,})»)'),
}

COMPARATIVE_LT_RE = re.compile(
    r"\b(?:less[ \t]+than|fewer[ \t]+than"
    r"|menor(?:es)?[ \t]+que|inferior(?:es)?[ \t]+a|menos[ \t]+de)\b"
    r"|\b(?:under|below)(?=[ \t]+(?:[$€£¥₹-]?)\d)",
    re.IGNORECASE,
)
COMPARATIVE_GT_RE = re.compile(
    r"\b(?:more[ \t]+than|greater[ \t]+than"
    r"|mayor(?:es)?[ \t]+que|superior(?:es)?[ \t]+a|m[aá]s[ \t]+de)\b"
    r"|\b(?:over|above)(?=[ \t]+(?:[$€£¥₹-]?)\d)",
    re.IGNORECASE,
)
UPPER_BOUND_RE = re.compile(
    r"\b(?:no[ \t]+more[ \t]+than|at[ \t]+most"
    r"|como[ \t]+m[aá]ximo|a[ \t]+lo[ \t]+sumo|como[ \t]+mucho)\b",
    re.IGNORECASE,
)
LOWER_BOUND_RE = re.compile(
    r"\b(?:no[ \t]+less[ \t]+than|at[ \t]+least"
    r"|al[ \t]+menos|como[ \t]+m[ií]nimo|por[ \t]+lo[ \t]+menos)\b",
    re.IGNORECASE,
)

# Spanish negative-reframe boilerplate (`no es/son/se trata solo/únicamente...`).
# Masked before both NEGATION_RE and claim_scope so removing the reframe does
# not emit false drift, while factual `solo` exclusivity stays protected.
ES_REFRAME_EXEMPT_RE = re.compile(
    r"\bno[ \t]+(?:es|son|se[ \t]+trata)[ \t]+(?:s[oó]lo|[uú]nicamente|simplemente)\b"
    r"(?=[^.!?;:—\n]{1,90}(?:[,;:][ \t]*(?:es\b|son\b|se[ \t]+trata[ \t]+de\b|sino[ \t]+(?!tambi[eé]n\b))"
    r"|[ \t]*—[ \t]*(?:es\b|son\b|se[ \t]+trata[ \t]+de\b|sino[ \t]+(?!tambi[eé]n\b)|\S)))",
    re.IGNORECASE,
)

# Slop-boilerplate negations that valid rewrites routinely delete without
# changing factual polarity (applied ONLY before NEGATION_RE).
SLOP_NEGATION_EXEMPT_RE = re.compile(
    r"\b(?:please[ \t]+)?(?:do[ \t]+not|don['’]t)[ \t]+hesitate\b"
    r"|\bno[ \t]+dude(?:s|n)?[ \t]+en\b"
    r"|\b(?:(?:it|this|that|we|they|you)(?:['’]s|['’]re|[ \t]+(?:is|are))[ \t]+not"
    r"|(?:is|are)n['’]t|(?:is|are)[ \t]+not|not)[ \t]+(?:just|merely|simply|solely)\b"
    r"(?=[^.!?;:—\n]{1,90}(?:[,;:][ \t]*(?:(?:it|this|that|we|they|you)(?:['’]s|['’]re|[ \t]+(?:is|are))\b"
    r"|but[ \t]+(?!also\b))|[ \t]*—[ \t]*\S))"
    r"|(?:^[ \t]*|[.!?][ \t]+)(?:no|without)[ \t]+"
    r"(?:surprises|fluff|filler|guessing|guesswork|scope[ \t]+creep|hidden[ \t]+fees"
    r"|fees|fuss|prep|hassle|headaches|shortcuts|templates)\b",
    re.IGNORECASE | re.MULTILINE,
)

IDENTIFIER_RE = re.compile(
    r"\b(?:[a-z][a-z0-9]*(?:_[a-z0-9]+)+"
    r"|[A-Z][A-Z0-9]*(?:_[A-Z0-9]+)+"
    r"|[a-z]+[A-Z][A-Za-z0-9]*"
    r"|[A-Za-z0-9_.-]+\.(?:py|js|ts|tsx|jsx|json|toml|ya?ml|ini|cfg|conf|env|sh|bash|zsh|sql|md|txt|csv|xml|html|css|go|rs|java|rb|php|c|cpp|h|hpp|lock|log))\b"
)

NEGATION_RE = re.compile(
    r"(?<!-)\b(?:"
    r"(?:aren|can|couldn|didn|doesn|don|hadn|hasn|haven|isn|mightn|mustn|needn|shan|shouldn|wasn|weren|won|wouldn)['’]t"
    r"|cannot|not|no(?![-.])"
    r"|never|nunca|jam[aá]s"
    r"|without|sin"
    r"|with[ \t]+(?:the[ \t]+(?:specific[ \t]+)?)?exception[ \t]+of"
    r"|unless|except|salvo|excepto"
    r"|neither|nor|tampoco"
    r")\b",
    re.IGNORECASE,
)

MODALITY_PATTERNS: dict[str, re.Pattern[str]] = {
    "epistemic_hedge": re.compile(
        r"\b(?:may|might|could|would|likely|unlikely|possible|possibly|probably|perhaps"
        r"|suggests?|indicates?|appears?|seems?|estimated|approximately|roughly"
        r"|puede|pueden|podr[ií]a|podr[ií]an|quiz[aá]s?|tal[ \t]+vez|probablemente|posiblemente"
        r"|aproximadamente|sugiere|sugieren|indica|indican|estimad[oa]s?)\b"
        r"|\babout(?=[ \t]+(?:[$€£¥₹-]?\d|(?:one|two|three|four|five|six|seven|eight|nine|ten|half|a[ \t]+dozen)\b))",
        re.IGNORECASE,
    ),
    "certainty": re.compile(
        r"\b(?:will|definitely|certainly|always|guaranteed|guarantees|proves?|undoubtedly"
        r"|siempre|definitivamente|seguramente|garantiza|garantizan|garantizad[oa]|demuestra|demuestran)\b",
        re.IGNORECASE,
    ),
    "obligation": re.compile(
        r"\b(?:must|shall|required|mandatory|have[ \t]+to|has[ \t]+to|need[ \t]+to|needs[ \t]+to"
        r"|debe|deben|obligatori[oa]s?|requiere|requieren)\b",
        re.IGNORECASE,
    ),
    "advisory": re.compile(
        r"\b(?:should|ought[ \t]+to|recommended|recommends?"
        r"|deber[ií]a|deber[ií]an|recomendad[oa]s?|recomienda|recomiendan)\b",
        re.IGNORECASE,
    ),
    "conditional": re.compile(
        r"\b(?:subject[ \t]+to|pending|provided[ \t]+that|assuming|contingent[ \t]+on|if[ \t]+and[ \t]+only[ \t]+if"
        r"|sujet[oa][ \t]+a|pendiente|siempre[ \t]+que|siempre[ \t]+y[ \t]+cuando|condicionad[oa][ \t]+a)\b",
        re.IGNORECASE,
    ),
}

TOKEN_KINDS = (
    "url",
    "email",
    "inline_code",
    "flag",
    "version",
    "date",
    "time",
    "number",
    "range",
    "claim_scope",
    "comparative",
    "negation",
    "identifier",
    "quote",
    "markdown_target",
)


def compare_markdown_tables(
    source: SourceStructure, rewrite: SourceStructure
) -> dict[str, dict[str, int]] | None:
    """Report Markdown table drift without printing protected table contents."""
    before = [table.cells for table in source.tables]
    after = [table.cells for table in rewrite.tables]
    if before == after:
        return None

    missing_count = sum((Counter(before) - Counter(after)).values())
    added_count = sum((Counter(after) - Counter(before)).values())
    return {
        "missing": {"original table": missing_count} if missing_count else {},
        "added": {"rewrite table": added_count} if added_count else {},
    }


def line_offsets(text: str) -> list[int]:
    """Return character offsets for the start of each line and the end of text."""
    offsets = [0]
    for line in text.splitlines(keepends=True):
        offsets.append(offsets[-1] + len(line))
    return offsets


def table_line_intervals(text: str, tables: tuple[TableSpan, ...]) -> list[tuple[int, int]]:
    """Return zero-based line intervals for recognized Markdown tables."""
    offsets = line_offsets(text)
    intervals: list[tuple[int, int]] = []
    for start, end, _ in tables:
        start_line = max(0, bisect.bisect_right(offsets, start) - 1)
        end_line = bisect.bisect_left(offsets, end)
        intervals.append((start_line, end_line))
    return intervals


def mapped_table_spans(
    source: str, target: str, source_tables: tuple[TableSpan, ...]
) -> list[tuple[int, int]]:
    """Map recognized source-table lines onto their corresponding target regions."""
    source_lines = source.splitlines(keepends=True)
    target_lines = target.splitlines(keepends=True)
    source_intervals = table_line_intervals(source, source_tables)
    target_offsets = line_offsets(target)
    spans: list[tuple[int, int]] = []

    matcher = difflib.SequenceMatcher(None, source_lines, target_lines, autojunk=False)
    for tag, source_start, source_end, target_start, target_end in matcher.get_opcodes():
        for table_start, table_end in source_intervals:
            overlap_start = max(source_start, table_start)
            overlap_end = min(source_end, table_end)
            if tag == "equal" and overlap_start < overlap_end:
                mapped_start = target_start + overlap_start - source_start
                mapped_end = target_start + overlap_end - source_start
                spans.append((target_offsets[mapped_start], target_offsets[mapped_end]))
            elif tag != "equal" and overlap_start < overlap_end:
                spans.append((target_offsets[target_start], target_offsets[target_end]))
            elif tag == "insert" and table_start <= source_start <= table_end:
                spans.append((target_offsets[target_start], target_offsets[target_end]))
    return spans


def mask_protected_blocks(
    text: str,
    structure: SourceStructure,
    additional_spans: list[tuple[int, int]] | None = None,
) -> str:
    """Hide fenced code and Markdown tables while retaining line structure."""
    spans = list(structure.fenced_code)
    spans.extend((table.start, table.end) for table in structure.tables)
    spans.extend(additional_spans or [])
    return mask_spans(text, spans)


def compare_fenced_code(
    source: str,
    rewrite: str,
    source_blocks: SourceStructure,
    rewrite_blocks: SourceStructure,
) -> dict[str, dict[str, int]] | None:
    """Report exact fenced-code drift without printing protected code."""
    before = [source[start:end] for start, end in source_blocks.fenced_code]
    after = [rewrite[start:end] for start, end in rewrite_blocks.fenced_code]
    if before == after:
        return None

    missing: dict[str, int] = {}
    added: dict[str, int] = {}
    for index in range(max(len(before), len(after))):
        label = f"block #{index + 1}"
        if index >= len(after):
            missing[label] = 1
        elif index >= len(before):
            added[label] = 1
        elif before[index] != after[index]:
            missing[f"{label} original"] = 1
            added[f"{label} rewrite"] = 1

    return {"missing": missing, "added": added}


def normalize(kind: str, match: re.Match[str]) -> str:
    if kind == "quote":
        return next(group for group in match.groups() if group is not None).strip()
    if kind == "claim_scope":
        value = re.sub(r"[ \t]+", " ", match.group(0).lower()).strip()
        return "solo" if value == "sólo" else value
    if kind == "date":
        return re.sub(r"\s+", " ", match.group(0)).strip().rstrip(",;:")
    if kind == "time":
        value = re.sub(r"\s+", " ", match.group(0)).strip().lower()
        if re.search(r"[ap]\.m\.$", value):
            return value
        return value.rstrip(".,;:")
    return match.group(0).rstrip(".,;:")


def _normalize_negation(raw: str) -> str:
    token = re.sub(r"[ \t]+", " ", raw.lower().replace("’", "'")).strip()
    if token in {"not", "cannot", "no"} or token.endswith("n't"):
        return "not"
    if token in {"never", "nunca", "jamás", "jamas"}:
        return "never"
    if token in {"without", "sin"}:
        return "without"
    if token in {"except", "salvo", "excepto"} or (
        token.startswith("with ") and "exception of" in token
    ):
        return "except"
    if token in {"neither", "tampoco"}:
        return "neither"
    return token


def _extract_modality(prose_for_semantics: str) -> Counter[str]:
    counts: Counter[str] = Counter()
    for cls, pattern in MODALITY_PATTERNS.items():
        count = sum(1 for _ in pattern.finditer(prose_for_semantics))
        if count:
            counts[cls] = count
    return counts


def _compare_modality(
    before_mod: Counter[str], after_mod: Counter[str]
) -> dict[str, dict[str, int]] | None:
    """Detect modality class presence drift and epistemic/obligation shifts."""
    missing: dict[str, int] = {}
    added: dict[str, int] = {}

    for cls in MODALITY_PATTERNS:
        before_count = before_mod[cls]
        after_count = after_mod[cls]
        if before_count > 0 and after_count == 0:
            missing[cls] = before_count
        elif before_count == 0 and after_count > 0:
            added[cls] = after_count

    # Catch epistemic upgrades (hedge decreased while certainty increased),
    # even when another hedge remains elsewhere in the document.
    if (
        before_mod["epistemic_hedge"] > after_mod["epistemic_hedge"]
        and after_mod["certainty"] > before_mod["certainty"]
    ):
        missing["epistemic_hedge"] = max(
            missing.get("epistemic_hedge", 0),
            before_mod["epistemic_hedge"] - after_mod["epistemic_hedge"],
        )
        added["certainty"] = max(
            added.get("certainty", 0),
            after_mod["certainty"] - before_mod["certainty"],
        )

    # Catch obligation <-> advisory shifts even if both classes were non-empty.
    if (
        before_mod["obligation"] > after_mod["obligation"]
        and after_mod["advisory"] > before_mod["advisory"]
    ):
        missing["obligation"] = max(
            missing.get("obligation", 0),
            before_mod["obligation"] - after_mod["obligation"],
        )
        added["advisory"] = max(
            added.get("advisory", 0),
            after_mod["advisory"] - before_mod["advisory"],
        )
    if (
        before_mod["advisory"] > after_mod["advisory"]
        and after_mod["obligation"] > before_mod["obligation"]
    ):
        missing["advisory"] = max(
            missing.get("advisory", 0),
            before_mod["advisory"] - after_mod["advisory"],
        )
        added["obligation"] = max(
            added.get("obligation", 0),
            after_mod["obligation"] - before_mod["obligation"],
        )

    if not missing and not added:
        return None
    return {"missing": missing, "added": added}


def extract(text: str) -> dict[str, Counter[str]]:
    structure = source_structure(text)
    inline_spans = list(structure.inline_code)
    text_no_inline = mask_spans(text, inline_spans)
    target_spans = link_target_spans(text_no_inline)
    found_urls = url_spans(text)
    email_spans = [match.span() for match in PATTERNS["email"].finditer(text)]
    date_spans = [match.span() for match in PATTERNS["date"].finditer(text)]

    tokens: dict[str, Counter[str]] = {
        kind: Counter(normalize(kind, match) for match in pattern.finditer(text))
        for kind, pattern in PATTERNS.items()
    }
    tokens["inline_code"] = Counter(
        inline_code_content(text, span).strip() for span in inline_spans
    )
    tokens["markdown_target"] = Counter(
        text[start:end].strip() for start, end in target_spans
    )
    tokens["url"] = Counter(
        text[start:end].rstrip(".,;:") for start, end in found_urls
    )

    prose_without_refs = mask_spans(
        text, [*inline_spans, *found_urls, *email_spans, *target_spans]
    )
    tokens["identifier"] = Counter(
        match.group(0) for match in IDENTIFIER_RE.finditer(prose_without_refs)
    )
    upper_bound_spans = [match.span() for match in UPPER_BOUND_RE.finditer(prose_without_refs)]
    lower_bound_spans = [match.span() for match in LOWER_BOUND_RE.finditer(prose_without_refs)]
    bound_spans = [*upper_bound_spans, *lower_bound_spans]
    es_reframe_spans = [match.span() for match in ES_REFRAME_EXEMPT_RE.finditer(prose_without_refs)]
    slop_neg_spans = [match.span() for match in SLOP_NEGATION_EXEMPT_RE.finditer(prose_without_refs)]
    prose_without_bounds = mask_spans(prose_without_refs, bound_spans)
    prose_for_negation = mask_spans(
        prose_without_bounds, [*es_reframe_spans, *slop_neg_spans]
    )
    tokens["claim_scope"] = Counter(
        normalize("claim_scope", match)
        for match in PATTERNS["claim_scope"].finditer(
            mask_spans(text, [*bound_spans, *es_reframe_spans])
        )
    )
    tokens["negation"] = Counter(
        _normalize_negation(match.group(0))
        for match in NEGATION_RE.finditer(prose_for_negation)
    )

    comparative: Counter[str] = Counter()
    lt_count = sum(1 for _ in COMPARATIVE_LT_RE.finditer(prose_without_bounds))
    gt_count = sum(1 for _ in COMPARATIVE_GT_RE.finditer(prose_without_bounds))
    if lt_count:
        comparative["less_than"] = lt_count
    if gt_count:
        comparative["more_than"] = gt_count
    if upper_bound_spans:
        comparative["upper_bound"] = len(upper_bound_spans)
    if lower_bound_spans:
        comparative["lower_bound"] = len(lower_bound_spans)
    tokens["comparative"] = comparative

    prose_for_modality = mask_spans(prose_without_refs, date_spans)
    tokens["_modality"] = _extract_modality(prose_for_modality)
    return tokens


def compare(source: str, rewrite: str) -> dict[str, dict[str, dict[str, int]]]:
    source = source.replace("\r\n", "\n")
    rewrite = rewrite.replace("\r\n", "\n")
    # Guard policy: compare fenced code and tables as whole blocks, then
    # compare tokens in the remaining text.
    source_blocks = source_structure(source)
    rewrite_blocks = source_structure(rewrite)
    markdown_table = compare_markdown_tables(source_blocks, rewrite_blocks)
    source_transition_spans = (
        mapped_table_spans(rewrite, source, rewrite_blocks.tables) if markdown_table else []
    )
    rewrite_transition_spans = (
        mapped_table_spans(source, rewrite, source_blocks.tables) if markdown_table else []
    )
    before = extract(mask_protected_blocks(source, source_blocks, source_transition_spans))
    after = extract(mask_protected_blocks(rewrite, rewrite_blocks, rewrite_transition_spans))
    result: dict[str, dict[str, dict[str, int]]] = {}
    fenced_code = compare_fenced_code(source, rewrite, source_blocks, rewrite_blocks)
    if fenced_code:
        result["fenced_code"] = fenced_code
    if markdown_table:
        result["markdown_table"] = markdown_table
    for kind in TOKEN_KINDS:
        missing = before[kind] - after[kind]
        added = after[kind] - before[kind]
        if missing or added:
            result[kind] = {"missing": dict(missing), "added": dict(added)}
    modality = _compare_modality(before["_modality"], after["_modality"])
    if modality:
        result["modality"] = modality
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Compare protected surface tokens in two UTF-8 files.")
    parser.add_argument("source")
    parser.add_argument("rewrite")
    parser.add_argument("--format", choices=("text", "json"), default="text")
    args = parser.parse_args(argv)
    source_path = Path(args.source)
    rewrite_path = Path(args.rewrite)
    differences = compare(
        source_path.read_text(encoding="utf-8"),
        rewrite_path.read_text(encoding="utf-8"),
    )
    if args.format == "json":
        print(json.dumps({"source": str(source_path), "rewrite": str(rewrite_path), "differences": differences}, indent=2, ensure_ascii=False))
    elif not differences:
        print("PASS: no protected surface-token differences found")
    else:
        print("REVIEW: protected surface tokens differ")
        for kind, changes in differences.items():
            if changes["missing"]:
                print(f"  {kind} missing: {changes['missing']}")
            if changes["added"]:
                print(f"  {kind} added: {changes['added']}")
        print("This check cannot detect semantic drift; compare meaning manually.")
    return 1 if differences else 0


if __name__ == "__main__":
    raise SystemExit(main())

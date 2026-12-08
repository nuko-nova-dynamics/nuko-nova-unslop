#!/usr/bin/env python3
"""Dependency-free writing-signal linter for Nuko Nova Unslop.

This tool reports explicit patterns, signal clusters, and document-shape
signals while leaving context-sensitive editorial decisions to the skill.
"""

from __future__ import annotations

import argparse
import json
import math
import re
import sys
from collections import defaultdict
from dataclasses import asdict, dataclass, replace
from pathlib import Path
from typing import Callable, Iterable

from markdown_source import (
    ATX_HEADING_RE,
    SourceStructure,
    THEMATIC_BREAK_RE,
    link_target_spans,
    mask_spans,
    source_structure,
    url_spans,
)


PROFILE_LEVEL = {"balanced": 1, "strict": 2, "nuko-nova": 3}

SIGNAL_FAMILIES = (
    "leak",
    "inflation",
    "rhetoric",
    "vagueness",
    "cringe",
    "rhythm_structure",
    "lexical",
)


@dataclass(frozen=True)
class Rule:
    rule_id: str
    label: str
    pattern: re.Pattern[str]
    suggestion: str
    severity: str = "warning"
    profiles: tuple[str, ...] = ("balanced", "strict", "nuko-nova")
    family: str = "rhetoric"
    confidence: str = "strong"
    match_filter: Callable[[str, str, re.Match[str]], bool] | None = None
    scan_stage: str = "masked"


@dataclass(frozen=True)
class Finding:
    rule_id: str
    label: str
    severity: str
    line: int
    column: int
    excerpt: str
    suggestion: str
    family: str = ""
    clustered: bool = False


def rx(pattern: str) -> re.Pattern[str]:
    return re.compile(pattern, re.IGNORECASE | re.MULTILINE)


CLI_COMMAND_PREFIX_RE = re.compile(
    r"(?:^|[\s$`(])(?:"
    r"git|npm|pnpm|yarn|npx|bun|pytest|python3?|pip|uv|cargo|go|docker|kubectl|"
    r"make|cmake|ssh|rsync|grep|rg|find|sed|awk|curl|rm|cp|mv|ln|chmod|chown|"
    r"tar|nix|brew|apt|gh|claude|codex"
    r")\b",
    re.IGNORECASE,
)
CLI_FLAG_FOLLOW_RE = re.compile(r"^[ \t]+-{1,2}[A-Za-z0-9]")

ROBUST_TECH_FOLLOW_RE = re.compile(
    r"^[ \t]+(?:regression|estimators?|standard[ \t]+errors?|statistics?|"
    r"optimization|control|pca|fit|scaling|inference|estimation)\b",
    re.IGNORECASE,
)
LEVERAGE_FINANCE_BEFORE_RE = re.compile(
    r"\b(?:operating|financial|debt|equity|margin|total)[ \t]+$",
    re.IGNORECASE,
)
LEVERAGE_FINANCE_FOLLOW_RE = re.compile(r"^[ \t]+ratios?\b", re.IGNORECASE)

VAGUE_AUTH_OWNED_BEFORE_RE = re.compile(
    r"\b(?:our|this|these|the|nuestros?|nuestras?|estos?|estas?)[ \t]+$",
    re.IGNORECASE,
)
VAGUE_AUTH_CITED_FOLLOW_RE = re.compile(
    r"^[ \t]*(?:\([^)\n]{2,50}\d{4}[^)\n]*\)|\[\d+\])"
)


def _filter_dash_substitute(text: str, masked: str, match: re.Match[str]) -> bool:
    """Exempt CLI argument separators (`--`) in command examples."""
    line_start = text.rfind("\n", 0, match.start()) + 1
    line_end = text.find("\n", match.end())
    if line_end < 0:
        line_end = len(text)
    prefix = text[line_start : match.start()]
    suffix = text[match.end() - 1 : line_end]
    if CLI_FLAG_FOLLOW_RE.match(suffix):
        return False
    if CLI_COMMAND_PREFIX_RE.search(prefix):
        return False
    return True


def _filter_vague_authority(text: str, masked: str, match: re.Match[str]) -> bool:
    """Exempt owned research/studies and immediately cited claims."""
    before = masked[max(0, match.start() - 20) : match.start()]
    if VAGUE_AUTH_OWNED_BEFORE_RE.search(before):
        return False
    after = masked[match.end() : min(len(masked), match.end() + 65)]
    if VAGUE_AUTH_CITED_FOLLOW_RE.match(after):
        return False
    return True


def _filter_watched_vocabulary(text: str, masked: str, match: re.Match[str]) -> bool:
    """Exempt fixed technical and financial collocations."""
    word = match.group(0).lower()
    if word.startswith("robust"):
        after = masked[match.end() : min(len(masked), match.end() + 40)]
        if ROBUST_TECH_FOLLOW_RE.match(after):
            return False
    if word == "leverage":
        before = masked[max(0, match.start() - 20) : match.start()]
        after = masked[match.end() : min(len(masked), match.end() + 20)]
        if LEVERAGE_FINANCE_BEFORE_RE.search(before) or LEVERAGE_FINANCE_FOLLOW_RE.match(after):
            return False
    return True


HISTORICAL_REV_BEFORE_RE = re.compile(
    r"\b(?:guerra|movimiento|ej[eé]rcito|partido|frente|tribunal|[eé]poca"
    r"|per[ií]odo|gobierno|lucha|proceso|historia|etapa|oleada)[ \t]+$",
    re.IGNORECASE,
)
ELECTRICAL_TRANS_FOLLOW_RE = re.compile(
    r"^[ \t]+(?:el[eé]ctric[oa]|de[ \t]+(?:voltaje|potencia|corriente|tensi[oó]n|distribuci[oó]n|aislamiento))\b",
    re.IGNORECASE,
)


def _filter_promotional_fog(text: str, masked: str, match: re.Match[str]) -> bool:
    """Exempt historical Spanish 'revolucionario' and electrical 'transformador'."""
    word = match.group(0).lower()
    if word.startswith("revolucionari"):
        before = masked[max(0, match.start() - 25) : match.start()]
        if HISTORICAL_REV_BEFORE_RE.search(before):
            return False
    if word.startswith("transformador"):
        after = masked[match.end() : min(len(masked), match.end() + 35)]
        if ELECTRICAL_TRANS_FOLLOW_RE.match(after):
            return False
    return True


PROMO_ADJ = (
    r"(?:seamless|robust|cutting[ -]?edge|scalable|innovative|intuitive|dynamic|"
    r"holistic|transformative|streamlined|comprehensive|powerful|effortless|"
    r"frictionless|modern|agile|reliable|versatile|impactful|actionable|"
    r"curated|bespoke|elevated|empowering|next[ -]?generation)"
)


RULES = (
    # --- Leak family ---
    Rule(
        "chatbot-artifact",
        "Chatbot artifact",
        rx(
            r"\A\s*(?:certainly|of course|por supuesto|claro que s[ií]),"
            r"|(?:^[ \t]*|[.!?][ \t]+)(?:certainly|of course)!"
            r"|(?:^[ \t]*|[.!?][ \t]+)¡?(?:por supuesto|claro que s[ií])!"
            r"|\b(?:(?:i )?hope this helps|would you like me to"
            r"|let me know if you(?:'d| would) like (?:me|us) to"
            r"|here(?:'s| is) (?:the|an?) (?:draft|overview|rewrite|summary|revised version)"
            r" (?:you requested|below)"
            r"|espero que esto te ayude|espero que te sea de ayuda"
            r"|(?:te gustar[ií]a|quieres) que (?:ampl[ií]e|profundice|redacte|ajuste)"
            r"|si quieres,? puedo (?:ampliar|profundizar|redactar))\b"
        ),
        "Remove the assistant-to-user wrapper and begin with the content.",
        "error",
        family="leak",
        confidence="leak",
    ),
    Rule(
        "cutoff-disclaimer",
        "Training-cutoff disclaimer",
        rx(
            r"\bas of my (?:last|latest) (?:training|knowledge) (?:update|cutoff)\b"
            r"|\bas an ai(?: language)? model\b"
            r"|\bmy knowledge cutoff\b"
            r"|\bhasta mi [uú]ltimo corte de conocimiento\b"
            r"|\bcomo modelo de (?:lenguaje(?: de ia)?|ia)\b"
            r"|\bseg[uú]n mi [uú]ltima actualizaci[oó]n de conocimiento\b"
        ),
        "Verify the fact, state what is unknown, or cut the sentence.",
        "error",
        family="leak",
        confidence="leak",
    ),
    Rule(
        "reasoning-artifact",
        "Reasoning artifact",
        rx(
            r"\b(?:let(?:'s| us) think step by step"
            r"|my reasoning is"
            r"|i need to (?:analyze|reason) (?:about|through) this"
            r"|pensemos paso a paso"
            r"|mi razonamiento es)\b"
        ),
        "Keep the conclusion or action, not hidden-process narration.",
        "error",
        family="leak",
        confidence="leak",
    ),
    Rule(
        "citation-leak",
        "Citation markup leak",
        rx(
            r"(?:oaicite|contentReference|turn\d+(?:search|view|fetch)\d+"
            r"|\ue200cite\ue202|\[(?:web|attached_file):\d+\]"
            r"|oai_citation:\d+‡?|\battributableIndex\b|<\|endoftext\|>)"
        ),
        "Repair the citation from its source or remove the broken marker.",
        "error",
        family="leak",
        confidence="leak",
    ),
    Rule(
        "citation-leak",
        "Citation markup leak",
        rx(r"utm_source=chatgpt\.com"),
        "Remove the assistant referral query parameter from the link.",
        "error",
        family="leak",
        confidence="leak",
        scan_stage="pre_url",
    ),
    Rule(
        "placeholder-leak",
        "Unfilled placeholder",
        rx(
            r"\[(?:your name|insert (?:statistic|citation|detail|text|date|link|number)"
            r"|todo(?::[^\]]*)?|tbd(?::[^\]]*)?|placeholder)\]"
            r"|(?-i:\b(?:TODO|TBD|FIXME)\b)"
        ),
        "Fill this from supplied material or mark the unresolved gap explicitly.",
        "error",
        family="leak",
        confidence="leak",
    ),
    # --- Inflation family ---
    Rule(
        "significance-inflation",
        "Significance inflation",
        rx(
            r"\b(?:pivotal moment|watershed moment|defining moment|testament to"
            r"|play(?:s|ed|ing)? (?:a )?(?:vital|crucial|key|pivotal) role"
            r"|mark(?:s|ed|ing)? (?:a )?(?:major|significant|historic|pivotal) shift"
            r"|indelible mark|set(?:s|ting) the stage for"
            r"|momento crucial|punto de inflexi[oó]n hist[oó]rico|testimonio de"
            r"|desempe[nñ]a(?:n|ndo|ba)? un papel (?:vital|crucial|fundamental|clave)"
            r"|juega(?:n)? un papel (?:vital|crucial|fundamental|clave)"
            r"|marca(?:n|do)? un (?:cambio|hito) (?:hist[oó]rico|significativo|trascendental)"
            r"|huella imborrable|sienta las bases para)\b"
        ),
        "State what happened and give a supported consequence.",
        family="inflation",
        confidence="strong",
    ),
    Rule(
        "promotional-fog",
        "Promotional fog",
        rx(
            r"\b(?:groundbreaking|game[ -]?chang(?:er|ing)|world[ -]?class"
            r"|best[ -]?in[ -]?class|cutting[ -]?edge|breathtaking|must[ -]?visit"
            r"|vibrant tapestry|unparalleled excellence|revolutionary solution"
            r"|revolucionari[oa]s?|de vanguardia|sin precedentes|de clase mundial"
            r"|cambio de paradigma|transformador(?:a|as|es)?)\b"
        ),
        "Replace the label with a supported feature, result, or constraint.",
        family="inflation",
        confidence="strong",
        match_filter=_filter_promotional_fog,
    ),
    Rule(
        "vague-authority",
        "Vague authority",
        rx(
            r"\b(?:experts (?:say|agree|believe|argue)"
            r"|studies (?:show|indicate|suggest)"
            r"|research (?:shows|indicates|suggests)"
            r"|industry (?:reports|observers) (?:say|suggest|note)"
            r"|some critics argue"
            r"|los expertos coinciden en que"
            r"|expertos (?:afirman|aseguran|coinciden en) que"
            r"|estudios (?:recientes )?(?:demuestran|indican|sugieren)(?: que)?"
            r"|investigaciones (?:recientes )?(?:demuestran|indican|sugieren)(?: que)?)\b"
        ),
        "Name a verified source or remove the appeal to authority.",
        family="inflation",
        confidence="strong",
        match_filter=_filter_vague_authority,
    ),
    Rule(
        "hedging-filler",
        "Importance announcement",
        rx(
            r"\bit(?:'s| is) (?:worth noting|important to (?:note|remember|understand)) that\b"
            r"|\b(?:cabe destacar que"
            r"|es importante (?:se[nñ]alar|destacar|recordar|notar) que"
            r"|vale la pena (?:se[nñ]alar|mencionar|destacar) que)\b"
        ),
        "State the point directly and delete the announcement that it matters.",
        family="inflation",
        confidence="strong",
    ),
    Rule(
        "formulaic-challenges",
        "Formulaic challenges wrap-up",
        rx(
            r"\b(?:despite (?:these|such|numerous|various) challenges,[^.!?\n]{1,60}"
            r"(?:continues? to thrive|remains? resilient|keeps? growing)"
            r"|faces? a myriad of challenges"
            r"|challenges and opportunities ahead"
            r"|not without its challenges"
            r"|a pesar de estos desaf[ií]os,[^.!?\n]{1,60}(?:sigue prosperando|contin[uú]a creciendo)"
            r"|no est[aá] exento de desaf[ií]os"
            r"|m[uú]ltiples desaf[ií]os y oportunidades)\b"
        ),
        "Name the specific obstacle and its supported outcome.",
        family="inflation",
        confidence="strong",
    ),
    Rule(
        "interpretive-label",
        "Opinion-free connector",
        rx(
            r"\bthis (?:underscores|speaks to)\b"
            r"|\bthis (?:signals|highlights) (?:that|the (?:need|importance|shift))\b"
            r"|\besto (?:subraya|refleja|pone de relieve) (?:la necesidad|la importancia|el cambio|que)\b"
        ),
        "State the judgment, trade-off, or consequence directly instead of a neutral connector.",
        "info",
        family="inflation",
        confidence="contextual",
    ),
    # --- Rhetoric family ---
    Rule(
        "negative-reframe",
        "Negative reframe",
        rx(
            r"\b(?:it|this|that)(?:(?:'s| is) not| isn't) "
            r"(?:just|merely|simply|solely|about)\s+[^.!?;:,]{2,90}[,;:.]\s*"
            r"(?:(?:it|this|that)(?:'s| is)\b|but (?!also\b))"
            r"|(?:^[ \t]*|[.!?][ \t]+)not (?:just|merely|simply|solely)\s+[^.!?;:,]{2,80}[,;:]\s*"
            r"(?:it(?:'s| is)\b|but (?!also\b))"
            r"|\bless about [^.!?;:,]{2,70},?\s+and more about\b"
            r"|\b(?:it|this|that)(?:(?:'s| is) not| isn't) an?\s+[^.!?;:,]{2,70}[;:.]\s*"
            r"(?:it|this|that)(?:'s| is) an?\b"
            r"|\bnot [^.!?]{2,55}\.\s*not [^.!?]{2,55}\.\s*(?:just|only)\b"
            r"|\bno (?:es|se trata) (?:s[oó]lo|[uú]nicamente|simplemente) (?:de )?"
            r"[^.!?;:,]{2,90}[,;:]\s*(?:es\b|se trata de\b|sino (?!tambi[eé]n\b))"
        ),
        "State the positive claim directly unless the contrast carries real information.",
        family="rhetoric",
        confidence="strong",
    ),
    Rule(
        "fake-insider",
        "Fake-insider setup",
        rx(
            r"\b(?:here(?:'s| is) (?:the thing|what nobody tells you|the uncomfortable truth)"
            r"|what most people (?:miss|get wrong)"
            r"|the part (?:everyone|most people) (?:misses|skips)"
            r"|that(?:'s| is) where [A-Za-z0-9][A-Za-z0-9 &'-]{1,40} comes in"
            r"|lo que nadie te cuenta"
            r"|la verdad inc[oó]moda es que"
            r"|lo que la mayor[ií]a pasa por alto)\b"
        ),
        "Remove the setup and let the claim stand on evidence.",
        family="rhetoric",
        confidence="strong",
    ),
    Rule(
        "signposting",
        "Signposting announcement",
        rx(
            r"\b(?:let(?:'s| us) (?:dive in|dive into|break this down|unpack)"
            r"|without further ado"
            r"|here(?:'s| is) what you need to know"
            r"|before we get into the details"
            r"|i hope this email finds you well"
            r"|en el mundo actual"
            r"|en el (?:acelerado )?panorama (?:digital )?actual"
            r"|profundicemos en"
            r"|sin m[aá]s pre[aá]mbulos"
            r"|espero que este correo (?:te|le) encuentre bien)\b"
        ),
        "Begin with the substance.",
        family="rhetoric",
        confidence="strong",
    ),
    Rule(
        "generic-conclusion",
        "Generic conclusion",
        rx(
            r"(?:(?:^|[.!?]\s+)to (?:sum up|summarize)\b|\bto (?:sum up|summarize),"
            r"|\b(?:in conclusion|in summary|at the end of the day"
            r"|the future looks bright|exciting times lie ahead|only time will tell"
            r"|(?:this )?represents? (?:a )?(?:major|significant|crucial) "
            r"(?:step (?:in the right direction|forward)|milestone(?: in (?:our|the) journey)?)"
            r"|(?:a )?crucial step forward"
            r"|en conclusi[oó]n|en resumen|para resumir|al final del d[ií]a"
            r"|el futuro parece brillante|solo el tiempo lo dir[aá]"
            r"|representa un (?:hito significativo|paso crucial hacia adelante))\b)"
        ),
        "End on a concrete fact, consequence, decision, or next action.",
        family="rhetoric",
        confidence="strong",
    ),
    Rule(
        "aphorism-formula",
        "Reusable aphorism formula",
        rx(
            r"\b(?:is the new currency of"
            r"|is the currency of (?:the future|trust|innovation|growth|leadership|success|modern)"
            r"|in a world where [^.!?\n]{4,80},"
            r"|partner in your (?:growth )?journey"
            r"|en un mundo donde [^.!?\n]{4,80},"
            r"|es la nueva moneda de"
            r"|socio en tu camino hacia el crecimiento)\b"
        ),
        "Replace the reusable slogan with the concrete relationship.",
        family="rhetoric",
        confidence="strong",
    ),
    Rule(
        "false-concession",
        "Staged false concession",
        rx(
            r"\b(?:while|although) [^.!?\n]{2,60}\b(?:is|are|remains?) "
            r"(?:important|valuable|undeniable|essential|useful|impressive),"
            r"[^.!?\n]{0,30}\b(?:what truly matters"
            r"|the real (?:question|challenge|issue|story|value|magic)"
            r"|it(?:'s| is) equally important)\b"
            r"|\b(?:aunque|si bien) [^.!?\n]{2,60}\b(?:es|son) "
            r"(?:importante|valios[oa]|esencial|innegable),"
            r"[^.!?\n]{0,30}\b(?:lo que realmente importa"
            r"|el verdadero (?:desaf[ií]o|reto|valor))\b"
        ),
        "State the real trade-off or priority directly.",
        family="rhetoric",
        confidence="strong",
    ),
    Rule(
        "forced-three",
        "Promotional adjective triplet",
        rx(rf"\b{PROMO_ADJ},\s+{PROMO_ADJ},?\s+and\s+{PROMO_ADJ}\b"),
        "Replace stacked promotional adjectives with specific capabilities or metrics.",
        "info",
        family="rhetoric",
        confidence="contextual",
    ),
    Rule(
        "rhetorical-qa",
        "Manufactured rhetorical Q&A",
        rx(
            r"\b(?:the catch|the result|the takeaway|the secret|sound familiar"
            r"|want to know why|the best part)\?\s+(?-i:[A-Z])"
            r"|\bwhy does [^.?!\n]{2,40} matter\?\s+because\b"
        ),
        "State the claim or answer directly unless the question serves the reader.",
        "info",
        family="rhetoric",
        confidence="contextual",
    ),
    Rule(
        "colon-reveal",
        "Theatrical colon reveal",
        rx(
            r"\b(?:what truly matters|the result|the takeaway|the outcome"
            r"|the real reason|the hard truth):\s+(?-i:[a-z])[^.?!\n]{2,60}[.!?]"
        ),
        "Write a normal declarative sentence instead of a theatrical colon setup.",
        "info",
        family="rhetoric",
        confidence="contextual",
    ),
    Rule(
        "false-range",
        "Non-scalar conceptual range",
        rx(
            r"\bfrom (?:startups to enterprises|ideation to execution|concept to launch"
            r"|strategy to execution|local teams to global enterprises"
            r"|small businesses to (?:fortune 500|global )?enterprises"
            r"|beginners to experts|onboarding to retention|vision to reality"
            r"|insight to action)\b"
            r"|\bdesde (?:startups hasta (?:grandes )?empresas"
            r"|la idea hasta la ejecuci[oó]n|la estrategia hasta la ejecuci[oó]n"
            r"|el concepto hasta el lanzamiento)\b"
        ),
        "Name the actual scope, audience, or sequence directly.",
        "info",
        family="rhetoric",
        confidence="contextual",
    ),
    Rule(
        "faux-conversational-opener",
        "Faux-conversational opener",
        rx(r"^[ \t]*(?:honestly|look|let(?:'s| us) be real),"),
        "Drop the staged conversational opener and state the point directly.",
        "info",
        profiles=("strict", "nuko-nova"),
        family="rhetoric",
        confidence="contextual",
    ),
    Rule(
        "via-negativa",
        "Via-negativa value proposition",
        rx(
            r"(?:^[ \t]*|[.!?][ \t]+)(?:No|Without)\s+"
            r"(?:surprises|fluff|filler|guessing|guesswork|scope creep|hidden fees"
            r"|fees|fuss|prep|hassle|headaches|shortcuts|templates)\b"
        ),
        "Describe what the reader receives or how the process works.",
        profiles=("nuko-nova",),
        family="rhetoric",
        confidence="strong",
    ),
    Rule(
        "collaborative-cta",
        "Generic collaborative call to action",
        rx(
            r"\bLet(?:'s| us) (?:build something|create something|get started"
            r"|work together|make it happen)(?: together)?\b"
        ),
        "Use the specific next action, such as applying, booking, or starting the project.",
        profiles=("nuko-nova",),
        family="rhetoric",
        confidence="strong",
    ),
    # --- Vagueness family ---
    Rule(
        "superficial-ing",
        "Superficial -ing clause",
        rx(
            r",\s*(?:highlighting|underscoring|showcasing|symbolizing|emphasizing"
            r"|fostering|empowering|paving the way for|solidifying|cementing"
            r"|destacando|subrayando|fomentando|impulsando|consolidando"
            r"|posicionando|simbolizando|enfatizando|empoderando"
            r"|allanando el camino para)\b[^.!?\n]{3,120}"
        ),
        "Delete the clause or state a supported mechanism or consequence.",
        family="vagueness",
        confidence="strong",
    ),
    Rule(
        "superficial-ing-contextual",
        "Contextual superficial -ing clause",
        rx(
            r",\s*(?:reflecting|demonstrating|ensuring)\b[^.!?\n]{0,40}\b"
            r"(?:commitment|importance|power|seamless|broader|lasting|vital|crucial"
            r"|excellence|alignment|resilience|dedication|scalability|impact|value"
            r"|success|future)\b[^.!?\n]{0,80}"
            r"|,\s*(?:garantizando|asegurando|demostrando|reflejando)\b[^.!?\n]{0,45}\b"
            r"(?:compromiso|importancia|excelencia|calidad|impacto|valor|[eé]xito"
            r"|crecimiento|futuro|eficiencia|innovaci[oó]n|resiliencia|liderazgo"
            r"|escalabilidad|sostenibilidad|experiencia|transformaci[oó]n|ventaja"
            r"|soluci[oó]n)\b[^.!?\n]{0,80}"
        ),
        "Check whether this trailing participle adds a real mechanism or just abstract polish.",
        "info",
        family="vagueness",
        confidence="contextual",
    ),
    Rule(
        "abstract-outcome",
        "Abstract outcome",
        rx(
            r"\b(?:unlock(?:s|ed|ing)? (?:new )?(?:value|potential|insights?|opportunities|efficiency|growth)"
            r"|elevat(?:e|es|ed|ing) (?:the |your |our )?(?:experience|workflow|brand|operations?)"
            r"|transform(?:s|ed|ing)? (?:the |your |our )?(?:workflow|business|experience|operations?)"
            r"|driv(?:e|es|ing) (?:meaningful |lasting |sustainable )?(?:impact|value|innovation|growth)"
            r"|navigat(?:e|es|ed|ing) the complexities"
            r"|desbloquea(?:r|ndo|n|mos)? (?:todo )?(?:el )?(?:valor|potencial|eficiencia|oportunidades)"
            r"|lleva(?:r|ndo|n|mos)? (?:a )?(?:tu|su|el|nuestr[oa]) "
            r"(?:negocio|empresa|proyecto|equipo|estrategia|marca|organizaci[oó]n) al siguiente nivel"
            r"|eleva(?:r|ndo|n|mos)? (?:la |tu |su )?(?:experiencia|marca)"
            r"|transforma(?:r|ndo|n|mos)? (?:el |tu |su )?(?:flujo de trabajo|negocio|experiencia)"
            r"|impulsa(?:r|ndo|n|mos)? (?:la innovaci[oó]n|el crecimiento|el [eé]xito"
            r"|resultados? (?:significativos?|sostenibles?|extraordinarios?)"
            r"|(?:el |un )?(?:impacto|valor|innovaci[oó]n) (?:significativo|sostenible|real))"
            r"|potencia(?:r|ndo|n|mos)? (?:tu|su|el|nuestro) (?:crecimiento|potencial|negocio|[eé]xito|productividad)"
            r"|navega(?:r|ndo)? las complejidades)\b"
        ),
        "Name what changes, for whom, and by what mechanism.",
        family="vagueness",
        confidence="strong",
    ),
    Rule(
        "corporate-therapist",
        "Corporate therapist voice",
        rx(
            r"\b(?:lean(?:s|ed|ing)? into (?:our|your|the) strengths"
            r"|foster(?:s|ed|ing)? (?:a culture of )?(?:alignment|accountability|collaboration|innovation|belonging)"
            r"|creat(?:e|es|ed|ing) space for"
            r"|meet(?:s|ing)? (?:people|teams) where they are"
            r"|fomenta(?:r|ndo|n)? una cultura de (?:alineaci[oó]n|colaboraci[oó]n|innovaci[oó]n)"
            r"|crear espacio para"
            r"|aprovechar nuestras fortalezas)\b"
        ),
        "Name the action, owner, behavior, or decision.",
        family="vagueness",
        confidence="strong",
    ),
    Rule(
        "copula-avoidance",
        "Inflated copula substitute",
        rx(
            r"\b(?:serves? as (?:a |the )?(?:cornerstone|hub|beacon|catalyst|testament"
            r"|foundation|pillar|bridge|linchpin|backbone)"
            r"|stands? as (?:a |the )?(?:testament|beacon|pillar|reminder|symbol)"
            r"|boasts? an?"
            r"|sirve como (?:pilar|piedra angular|catalizador|faro|testimonio)"
            r"|se erige como (?:un )?(?:testimonio|pilar|referente))\b"
        ),
        "Use a plain 'is' or 'has' unless the role distinction carries meaning.",
        "info",
        family="vagueness",
        confidence="contextual",
    ),
    Rule(
        "weak-verb-stack",
        "Wordy verb nominalization",
        rx(
            r"\b(?:(?:has|have|had) the ability to"
            r"|(?:is|are|was|were) currently in the process of"
            r"|conduct(?:s|ed|ing)? an analysis of"
            r"|mak(?:e|es|ing) a decision about"
            r"|perform(?:s|ed|ing)? an evaluation of"
            r"|tiene(?:n)? la capacidad de"
            r"|est[aá](?:n)? actualmente en proceso de"
            r"|realiza(?:r|ndo)? un an[aá]lisis de"
            r"|toma(?:r|ndo)? una decisi[oó]n sobre)\b"
        ),
        "Use the direct verb ('can', 'is -ing', 'analyze', 'decide').",
        "info",
        family="vagueness",
        confidence="contextual",
    ),
    # --- Cringe family ---
    Rule(
        "sycophancy",
        "Sycophantic opener or hype",
        rx(
            r"(?:^[ \t]*|[.!?][ \t]+)(?:great|excellent|fantastic|wonderful) question[!.]"
            r"|(?:^[ \t]*|[.!?][ \t]+)¡?(?:excelente|gran|fant[aá]stica) pregunta!"
            r"|\b(?:you(?:'re| are) absolutely right"
            r"|that(?:'s| is) a (?:great|brilliant|fantastic) (?:point|question|insight)"
            r"|(?:we(?:'re| are)|i(?:'m| am)) (?:so |absolutely )?(?:thrilled|delighted|excited)"
            r" to (?:announce|share|inform you)"
            r"|working tirelessly"
            r"|tienes toda la raz[oó]n"
            r"|estamos (?:encantados|entusiasmados|emocionados) de (?:anunciar|compartir)"
            r"|trabajando incansablemente)\b"
        ),
        "Drop the servile praise or performative enthusiasm and open with substance.",
        family="cringe",
        confidence="strong",
    ),
    Rule(
        "permission-giving",
        "Permission-giving boilerplate",
        rx(
            r"\b(?:feel free to (?:reach out|contact|let me know|ask|email|message)"
            r"|(?:please )?do(?:n't| not) hesitate to (?:reach out|contact|let me know|ask|email)"
            r"|no dude(?:s)? en (?:contactar(?:nos|me)?|escribir(?:nos|me)?|comunicarse|preguntar)"
            r"|si[eé]ntase libre de|si[eé]ntete libre de)\b"
        ),
        "State the concrete action, deadline, or contact path once.",
        family="cringe",
        confidence="strong",
    ),
    Rule(
        "fake-intimacy",
        "Unsupported familiarity",
        rx(
            r"\b(?:we(?:'ve| have) all been there|you know (?:the|that) feeling"
            r"|between you and me|trust me(?: on this)?)\b"
        ),
        "State the point without claiming closeness, consensus, or shared experience unless the relationship supports it.",
        "info",
        family="cringe",
        confidence="contextual",
    ),
    Rule(
        "performative-personality",
        "Canned personality performance",
        rx(
            r"(?:^[ \t]*|[.!?][ \t]+)plot twist\s*:"
            r"|\b(?:chef's kiss|mic drop|i'm not crying,? you(?:'re| are) crying|main character energy"
            r"|say it louder for (?:the )?people in the back|we did a thing)\b"
        ),
        "Keep the flourish only when it belongs to the voice, fits the audience, and carries meaning.",
        "info",
        family="cringe",
        confidence="contextual",
    ),
    # --- Rhythm/structure phrase rule ---
    Rule(
        "dash-substitute",
        "Spaced double-hyphen substitute",
        rx(r"(?<=\S)\s--\s(?=\S)"),
        "Restructure the sentence instead of substituting two hyphens for an em dash.",
        profiles=("strict", "nuko-nova"),
        family="rhythm_structure",
        confidence="strong",
        match_filter=_filter_dash_substitute,
    ),
    # --- Lexical family ---
    Rule(
        "watched-vocabulary",
        "Contextual AI-coded vocabulary",
        rx(
            r"\b(?:delv(?:e|es|ed|ing)|tapestr(?:y|ies)|testament|multifaceted"
            r"|ever-changing landscape|fast-paced(?: digital)? landscape"
            r"|seamless(?:ly)?|streamlin(?:e|es|ed|ing)|leverag(?:e|es|ed|ing)"
            r"|utiliz(?:e|es|ed|ing)|robust(?:ly|ness)?|empower(?:s|ed|ing)?"
            r"|supercharg(?:e|es|ed|ing)|myriad"
            r"|profundizar en el panorama|multifac[eé]tic[oa]s?|sin fisuras"
            r"|empodera(?:r|ndo|n)?|potencia(?:r|ndo)? al m[aá]ximo)\b"
        ),
        "Check whether a plainer, more exact word fits; preserve valid technical or authorial use.",
        "info",
        family="lexical",
        confidence="contextual",
        match_filter=_filter_watched_vocabulary,
    ),
)


# A straight quote attached to a word or number is not a prose opener (13").
QUOTED_SPAN_RE = re.compile(r'(?<!\w)"[^"\r\n]*"|“[^”\r\n]*”|«[^»\r\n]*»')
BLOCKQUOTE_RE = re.compile(
    r"^[ \t]{0,3}(?:(?:[-*+]|\d{1,9}[.)])[ \t]+)?[ \t]{0,3}>[^\n]*$",
    re.MULTILINE,
)
FRONTMATTER_KEY_RE = re.compile(r"^[ \t]*[A-Za-z_][A-Za-z0-9_-]*[ \t]*:")
HTML_TAG_RE = re.compile(
    r"</?[A-Za-z][A-Za-z0-9-]*"
    r"(?:[ \t\r\n\f]+[A-Za-z_:][A-Za-z0-9_.:-]*"
    r"(?:[ \t\r\n\f]*=[ \t\r\n\f]*(?:\"[^\"]*\"|'[^']*'|[^\s\"'=<>`]+))?)*"
    r"[ \t\r\n\f]*/?>"
)
REFERENCE_DEFINITION_RE = re.compile(
    r"^[ \t]{0,3}\[[^\]\r\n]+\]:[ \t]+(?:<[^>\r\n]*>|\S+)"
    r"(?:[ \t]+(?:\"[^\"\r\n]*\"|'[^'\r\n]*'|\([^\)\r\n]*\)))?[ \t]*$",
    re.MULTILINE,
)
SUPPRESSION_DIRECTIVE_RE = re.compile(
    r"^<!--\s*unslop:(ignore|disable|enable)(?:\s+([a-z0-9_,\s-]+?))?\s*-->$",
    re.IGNORECASE,
)


def frontmatter_range(text: str) -> tuple[int, int] | None:
    """Return leading YAML frontmatter only when it contains a mapping key."""
    lines = text.splitlines(keepends=True)
    if not lines or lines[0].rstrip("\r\n").lstrip("\ufeff") != "---":
        return None

    offset = len(lines[0])
    has_mapping_key = False
    for line in lines[1:]:
        body = line.rstrip("\r\n")
        if body == "---":
            return (0, offset + len(line)) if has_mapping_key else None
        if FRONTMATTER_KEY_RE.match(body):
            has_mapping_key = True
        offset += len(line)
    return None


@dataclass(frozen=True)
class _SuppressionState:
    ignored_lines: dict[int, set[str] | None]
    disabled_events: tuple[tuple[int, str, set[str] | None], ...]

    def is_suppressed(self, line: int, rule_id: str) -> bool:
        if line in self.ignored_lines:
            rules = self.ignored_lines[line]
            if rules is None or rule_id in rules:
                return True
        disabled_all = False
        disabled_rules: set[str] = set()
        re_enabled: set[str] = set()
        for event_line, action, rules in self.disabled_events:
            if event_line > line:
                break
            if action == "disable":
                if rules is None:
                    disabled_all = True
                    re_enabled.clear()
                else:
                    disabled_rules.update(rules)
                    re_enabled.difference_update(rules)
            elif action == "enable":
                if rules is None:
                    disabled_all = False
                    disabled_rules.clear()
                    re_enabled.clear()
                else:
                    disabled_rules.difference_update(rules)
                    if disabled_all:
                        re_enabled.update(rules)
        if disabled_all:
            return rule_id not in re_enabled
        return rule_id in disabled_rules


def _parse_suppression_directives(
    text: str, structure: SourceStructure
) -> _SuppressionState:
    """Parse ``<!-- unslop:... -->`` directives from recognized HTML comments."""
    lines = text.splitlines(keepends=True)
    ignored_lines: dict[int, set[str] | None] = {}
    disabled_events: list[tuple[int, str, set[str] | None]] = []

    for start, end in structure.html_comments:
        raw = text[start:end].strip()
        match = SUPPRESSION_DIRECTIVE_RE.match(raw)
        if match is None:
            continue
        action = match.group(1).lower()
        raw_rules = match.group(2)
        rule_set: set[str] | None = None
        if raw_rules:
            parsed = {
                token.strip().lower()
                for token in re.split(r"[\s,]+", raw_rules.strip())
                if token.strip()
            }
            if parsed:
                rule_set = parsed

        start_line, _ = position(text, start)
        end_line, _ = position(text, max(start, end - 1))

        if action == "ignore":
            line_start_offset = text.rfind("\n", 0, start) + 1
            before_comment = text[line_start_offset:start]
            if before_comment.strip():
                target_line = start_line
            else:
                target_line = end_line + 1
                while target_line <= len(lines) and not lines[target_line - 1].strip():
                    target_line += 1
            if target_line <= len(lines):
                existing = ignored_lines.get(target_line)
                if target_line in ignored_lines:
                    if existing is None or rule_set is None:
                        ignored_lines[target_line] = None
                    else:
                        ignored_lines[target_line] = existing | rule_set
                else:
                    ignored_lines[target_line] = rule_set
        else:
            disabled_events.append((start_line, action, rule_set))

    disabled_events.sort(key=lambda item: item[0])
    return _SuppressionState(
        ignored_lines=ignored_lines,
        disabled_events=tuple(disabled_events),
    )


def _mask_views(
    text: str, structure: SourceStructure
) -> tuple[str, str, str]:
    """Build offset-preserving masked views in strict precedence order.

    Returns ``(stage1_no_url_masked, prose_with_quotes, fully_masked)``.
    Stage 1 hides code, comments, closed HTML blocks, display math,
    frontmatter, and HTML tags before scanning links, URLs, and reference
    definitions.
    """
    protected_ranges = [
        *structure.fenced_code,
        *structure.inline_code,
        *structure.closed_html_blocks,
        *structure.math_blocks,
    ]
    source_only_ranges = list(structure.html_comments)
    if leading_frontmatter := frontmatter_range(text):
        source_only_ranges.append(leading_frontmatter)

    indented_ranges = list(structure.indented_code)
    non_prose_ranges = [*protected_ranges, *source_only_ranges, *indented_ranges]
    html_ranges = []
    for match in HTML_TAG_RE.finditer(text):
        start, end = match.span()
        # Attributes may contain literal markup, but tags cannot start or end
        # inside another protected source span.
        if any(
            protected_start < end
            and start < protected_end
            and not (start <= protected_start and protected_end <= end)
            for protected_start, protected_end in non_prose_ranges
        ):
            continue
        html_ranges.append((start, end))

    stage1 = mask_spans(text, [*non_prose_ranges, *html_ranges])

    # Scan blockquotes against original text while confirming `>` survived Stage 1.
    blockquote_spans = [
        match.span()
        for match in BLOCKQUOTE_RE.finditer(text)
        if stage1[match.start() + match.group().index(">")] == ">"
    ]
    stage1_no_quotes = mask_spans(stage1, blockquote_spans)
    pre_url = mask_spans(
        stage1_no_quotes,
        [match.span() for match in QUOTED_SPAN_RE.finditer(stage1_no_quotes)],
    )

    # Stage 2: scan Markdown reference definitions, balanced link targets, and
    # balanced URLs on Stage 1 output so code/comments cannot pollute them.
    ref_spans = [match.span() for match in REFERENCE_DEFINITION_RE.finditer(stage1)]
    stage1_no_refs = mask_spans(stage1, ref_spans)
    target_spans = link_target_spans(stage1_no_refs)
    found_urls = url_spans(mask_spans(stage1_no_refs, target_spans))
    stage2 = mask_spans(stage1_no_refs, [*target_spans, *found_urls])

    # Stage 3: blockquotes (including list-nested `- >`).
    prose_with_quotes = mask_spans(
        stage2,
        [
            match.span()
            for match in BLOCKQUOTE_RE.finditer(text)
            if stage2[match.start() + match.group().index(">")] == ">"
        ],
    )
    # Stage 4: straight, curly, and guillemet quotations.
    fully_masked = mask_spans(
        prose_with_quotes,
        [match.span() for match in QUOTED_SPAN_RE.finditer(prose_with_quotes)],
    )
    return pre_url, prose_with_quotes, fully_masked


def mask_exempt_spans(text: str) -> str:
    structure = source_structure(text)
    _, _, fully_masked = _mask_views(text, structure)
    return fully_masked


def position(text: str, offset: int) -> tuple[int, int]:
    line = text.count("\n", 0, offset) + 1
    previous = text.rfind("\n", 0, offset)
    column = offset + 1 if previous < 0 else offset - previous
    return line, column


def excerpt(text: str, start: int, end: int, width: int = 120) -> str:
    line_start = text.rfind("\n", 0, start) + 1
    line_end = text.find("\n", end)
    if line_end < 0:
        line_end = len(text)
    value = re.sub(r"\s+", " ", text[line_start:line_end]).strip()
    if len(value) <= width:
        return value
    return value[: width - 1].rstrip() + "…"


@dataclass(frozen=True)
class _Candidate:
    finding: Finding
    confidence: str
    profiles: tuple[str, ...]
    line_end: int = 0
    cluster_gated: bool = False


def _phrase_candidates(
    text: str,
    masked: str,
    pre_url: str,
    profile: str,
) -> list[_Candidate]:
    candidates: list[_Candidate] = []
    for rule in RULES:
        if profile not in rule.profiles:
            continue
        haystack = pre_url if rule.scan_stage == "pre_url" else masked
        for match in rule.pattern.finditer(haystack):
            if rule.match_filter is not None and not rule.match_filter(text, haystack, match):
                continue
            raw_span = match.group(0)
            leading = len(raw_span) - len(raw_span.lstrip(".!? \t\r\n"))
            match_start = match.start() + leading
            line, column = position(text, match_start)
            end_line, _ = position(text, max(match_start, match.end() - 1))
            candidates.append(
                _Candidate(
                    finding=Finding(
                        rule.rule_id,
                        rule.label,
                        rule.severity,
                        line,
                        column,
                        excerpt(text, match_start, match.end()),
                        rule.suggestion,
                        family=rule.family,
                    ),
                    confidence=rule.confidence,
                    profiles=rule.profiles,
                    line_end=end_line,
                )
            )
    return candidates


STRUCTURAL_DASH_PREFIX_RE = re.compile(
    r"^\s*(?:"
    r"[-*+]\s+(?:\*\*[^*\n]{1,50}\*\*|`{1,3}[^`\n]{1,50}`{1,3})"
    r"|#{1,6}\s+(?:\[[^\]\n]{1,50}\]|v?\d+(?:\.\d+){1,3})"
    r")\s*$"
)


def balanced_structural_dash_offsets(
    text: str, masked: str, offsets: list[int]
) -> set[int]:
    """Exclude label separators from balanced rhythm counts, not strict house checks."""
    exempt: set[int] = set()
    for offset in offsets:
        line_start = text.rfind("\n", 0, offset) + 1
        if STRUCTURAL_DASH_PREFIX_RE.match(text[line_start:offset]):
            exempt.add(offset)
    return exempt


SPANISH_DIALOGUE_LINE_RE = re.compile(r"^[ \t]*—(?=\S)")
SPANISH_SPEECH_VERB_RE = re.compile(
    r"^—(?:dijo|respondi[oó]|pregunt[oó]|a[nñ]adi[oó]|murmur[oó]|grit[oó]"
    r"|susurr[oó]|explic[oó]|pens[oó]|replic[oó]|contest[oó]|insisti[oó]"
    r"|exclam[oó]|coment[oó]|interrumpi[oó]|concluy[oó]|asegur[oó]|record[oó]"
    r"|confes[oó]|advirti[oó]|se[nñ]al[oó]|prosigui[oó]|continu[oó]|musit[oó]"
    r"|balbuce[oó]|sonri[oó]|asinti[oó]|neg[oó])\b",
    re.IGNORECASE,
)


def spanish_dialogue_raya_offsets(text: str, offsets: list[int]) -> set[int]:
    """Exempt standard Spanish literary dialogue rayas (opening & speech incisos)."""
    exempt: set[int] = set()
    by_line: dict[int, list[int]] = defaultdict(list)
    for offset in offsets:
        line_start = text.rfind("\n", 0, offset) + 1
        by_line[line_start].append(offset)

    for line_start, line_offsets in by_line.items():
        line_end = text.find("\n", line_start)
        if line_end < 0:
            line_end = len(text)
        line_text = text[line_start:line_end]
        if not SPANISH_DIALOGUE_LINE_RE.match(line_text):
            continue
        first_raya = line_start + line_text.index("—")
        inciso_open = False
        for offset in sorted(line_offsets):
            if offset == first_raya:
                exempt.add(offset)
                continue
            rest = text[offset:line_end]
            if SPANISH_SPEECH_VERB_RE.match(rest):
                exempt.add(offset)
                inciso_open = True
                continue
            if (
                inciso_open
                and offset > line_start
                and not text[offset - 1].isspace()
                and (offset + 1 == line_end or text[offset + 1] in ".,?!;: \t\r")
            ):
                exempt.add(offset)
                inciso_open = False
    return exempt


def dash_finding(text: str, masked: str, profile: str) -> Finding | None:
    # Match rendered dashes without decoding or shifting original source offsets.
    # An odd backslash run escapes the ampersand, leaving a literal entity.
    offsets = [
        match.start()
        for match in re.finditer(r"—|&mdash;|&#0{0,3}8212;|&#[xX]0{0,2}2014;", masked)
        if match.group() == "—"
        or (match.start() - len(masked[: match.start()].rstrip("\\"))) % 2 == 0
    ]
    # Exempt standard Spanish literary dialogue rayas in all profiles.
    offsets = sorted(set(offsets) - spanish_dialogue_raya_offsets(text, offsets))
    if profile == "balanced":
        offsets = sorted(
            set(offsets) - balanced_structural_dash_offsets(text, masked, offsets)
        )
    words = max(1, len(re.findall(r"\b[\w’'-]+\b", masked)))
    if not offsets:
        return None
    threshold = 4 if profile == "balanced" else 1
    density = len(offsets) * 500 / words
    if profile == "balanced" and (len(offsets) < threshold or density < threshold):
        return None
    if profile != "balanced" and len(offsets) < threshold:
        return None
    line, column = position(text, offsets[0])
    return Finding(
        "dash-cluster",
        "Em-dash cluster" if len(offsets) > 1 else "Em dash in new prose",
        "info" if profile == "balanced" else "warning",
        line,
        column,
        excerpt(text, offsets[0], offsets[0] + 1),
        f"Review {len(offsets)} em dash(es); restructure mutable prose with a comma, colon, parentheses, "
        "or a separate sentence rather than staccato fragments. Preserve quotations, fixed strings, and "
        "valid en-dash ranges.",
        family="rhythm_structure",
    )


TRANSITION_STACK_RE = re.compile(
    r"(?:^|[.!?][ \t]+)(?P<word>"
    r"Additionally|Moreover|Furthermore|Importantly|Notably|Consequently"
    r"|Nevertheless|Nonetheless|That said|With that said|In addition"
    r"|On the other hand|Ultimately"
    r"|Adem[aá]s|Asimismo|Por otro lado|Por otra parte|Sin embargo"
    r"|No obstante|En consecuencia|Por consiguiente|Cabe mencionar"
    r"|En [uú]ltima instancia"
    r"),",
    re.MULTILINE,
)


def _transition_stack_candidates(
    text: str, masked: str, profile: str
) -> list[_Candidate]:
    matches = list(TRANSITION_STACK_RE.finditer(masked))
    if not matches:
        return []
    count = len(matches)
    words = max(1, len(WORD_TOKEN_RE.findall(masked)))
    density = count * 500 / words
    line_to_para = _line_paragraph_map(text)
    para_ids = [
        line_to_para.get(position(text, m.start("word"))[0], 1) for m in matches
    ]
    has_adjacent_pair = any(
        para_ids[idx + 1] - para_ids[idx] <= 1 for idx in range(len(para_ids) - 1)
    )

    first = matches[0]
    word_start = first.start("word")
    line, column = position(text, word_start)

    balanced_stack = count >= 3 and (density >= 1.5 or has_adjacent_pair)
    strict_stack = profile != "balanced" and count >= 2 and (density >= 1.5 or has_adjacent_pair)
    if balanced_stack or strict_stack:
        return [
            _Candidate(
                finding=Finding(
                    "transition-stack",
                    "Formulaic transition stack",
                    "warning",
                    line,
                    column,
                    excerpt(text, word_start, first.end()),
                    f"Review {count} repeated formulaic transitions; connect the ideas directly instead of stacking announcements.",
                    family="rhythm_structure",
                ),
                confidence="strong",
                profiles=("balanced", "strict", "nuko-nova"),
                line_end=line,
            )
        ]

    if profile != "balanced":
        for match in matches:
            if match.group("word").lower() in {"moreover", "furthermore"}:
                m_start = match.start("word")
                m_line, m_col = position(text, m_start)
                return [
                    _Candidate(
                        finding=Finding(
                            "transition-stack",
                            "Formulaic transition",
                            "info",
                            m_line,
                            m_col,
                            excerpt(text, m_start, match.end()),
                            "Connect the ideas directly; announcement transitions often flatten the rhythm.",
                            family="rhythm_structure",
                        ),
                        confidence="contextual",
                        profiles=("strict", "nuko-nova"),
                        line_end=m_line,
                    )
                ]
    return []


# --- Prose-only sentence & paragraph segmentation ---

LIST_LINE_RE = re.compile(r"^[ \t]{0,3}(?:[-*+]|\d{1,9}[.)])[ \t]+")
SETEXT_UNDERLINE_RE = re.compile(r"^[ \t]{0,3}(?:=+|-+)[ \t]*$")
WORD_TOKEN_RE = re.compile(r"\b[\w’'-]+\b")
FIRST_WORD_RE = re.compile(r"[A-Za-zÁÉÍÓÚÑáéíóúñ]+")

NON_ENDING_TITLES = frozenset(
    {
        "dr", "mr", "mrs", "ms", "prof", "st", "fig", "eq", "no", "vol", "pp",
        "ed", "eds", "jan", "feb", "mar", "apr", "jun", "jul", "aug", "sep",
        "sept", "oct", "nov", "dec", "sr", "sra", "srta", "ud", "uds", "pág",
        "págs", "núm", "tel", "av", "aprox",
    }
)
CONTEXT_ABBREVS = frozenset(
    {"etc", "vs", "al", "eg", "ie", "inc", "ltd", "corp", "co", "jr"}
)
DETERMINER_STARTERS = frozenset(
    {
        "the", "this", "it", "these", "those",
        "el", "la", "los", "las", "este", "esta", "esto", "estos", "estas",
    }
)


@dataclass(frozen=True)
class _ProseSentence:
    start: int
    end: int
    words: int
    first_word: str
    paragraph_idx: int
    run_group: int


@dataclass(frozen=True)
class _ProseParagraph:
    paragraph_idx: int
    start: int
    end: int
    sentences: tuple[_ProseSentence, ...]
    words: int


def _prepare_rhythm_surface(
    text: str, structure: SourceStructure
) -> str:
    """Create a length-preserving surface for rhythm segmentation.

    Hides non-prose blocks (code blocks, comments, closed HTML, math, tables,
    frontmatter, HTML tags, reference definitions, link targets, URLs) while
    preserving word tokens inside inline code and quotations so word counts
    never collapse on technical or quoted sentences.
    """
    hard_hidden: list[tuple[int, int]] = [
        *structure.fenced_code,
        *structure.indented_code,
        *structure.html_comments,
        *structure.closed_html_blocks,
        *structure.math_blocks,
        *((table.start, table.end) for table in structure.tables),
    ]
    if leading_frontmatter := frontmatter_range(text):
        hard_hidden.append(leading_frontmatter)

    # Neutralize periods/terminators inside inline code without erasing words.
    chars = list(text)
    for start, end in structure.inline_code:
        for index in range(start, end):
            ch = chars[index]
            if ch in "`":
                chars[index] = " "
            elif ch in ".!?":
                chars[index] = "_"
    surface = "".join(chars)

    non_prose_for_tags = [*hard_hidden, *structure.inline_code]
    html_ranges = []
    for match in HTML_TAG_RE.finditer(text):
        start, end = match.span()
        if any(
            p_start < end
            and start < p_end
            and not (start <= p_start and p_end <= end)
            for p_start, p_end in non_prose_for_tags
        ):
            continue
        html_ranges.append((start, end))

    stage1 = mask_spans(surface, [*hard_hidden, *html_ranges])
    ref_spans = [match.span() for match in REFERENCE_DEFINITION_RE.finditer(stage1)]
    stage1_no_refs = mask_spans(stage1, ref_spans)
    target_spans = link_target_spans(stage1_no_refs)
    found_urls = url_spans(mask_spans(stage1_no_refs, target_spans))
    return mask_spans(stage1_no_refs, [*target_spans, *found_urls])


def _neutralize_inner_quote_terminators(para: str) -> str:
    """Keep internal punctuation inside quotations from splitting enclosing sentences."""
    chars = list(para)
    for match in QUOTED_SPAN_RE.finditer(para):
        q_start, q_end = match.span()
        for idx in range(q_start + 1, q_end - 1):
            if chars[idx] in ".!?":
                # Keep a terminator right before the closing quote only when it
                # closes the reporting sentence (followed by whitespace + capital or end).
                if idx == q_end - 2:
                    rest = para[q_end:]
                    if not rest.strip() or re.match(r"^\s+[A-ZÁÉÍÓÚÑ¡¿\"“«]", rest):
                        continue
                chars[idx] = " "
    return "".join(chars)


def _is_abbreviation_dot(para: str, dot_index: int) -> bool:
    """Return True when the period at ``dot_index`` belongs to an abbreviation."""
    # Multi-dot abbreviations such as e.g., i.e., a.m., p.m., U.S., Ph.D.
    prefix = para[max(0, dot_index - 12) : dot_index + 1]
    if re.search(r"(?:^|[\s(\[\"“«])(?:[A-Za-z]\.){2,}$", prefix):
        lower_prefix = prefix.lower()
        rest = para[dot_index + 1 :]
        if re.search(r"(?:e\.g\.|i\.e\.|p\.ej\.)$", lower_prefix):
            return True
        # a.m./p.m./U.S. do not split before lowercase, comma, digit, or U.S. + proper noun.
        if re.match(r"^[ \t]*[,;:)\]]|^[ \t]+[a-záéíóúñ0-9]", rest):
            return True
        if re.search(r"(?:u\.s\.|u\.k\.|u\.n\.)$", lower_prefix):
            return True
        return False

    # Single capital initial like `J. K. Rowling` or `A. Smith`.
    if re.search(r"(?:^|[\s(\[\"“«])[A-Z]\.$", prefix):
        rest = para[dot_index + 1 :]
        if re.match(r"^[ \t]+[A-Z]", rest):
            return True

    word_match = re.search(r"([A-Za-zÁÉÍÓÚÑáéíóúñ]+)\.$", prefix)
    if not word_match:
        return False
    word = word_match.group(1).lower()
    if word in NON_ENDING_TITLES:
        return True
    if word in CONTEXT_ABBREVS:
        rest = para[dot_index + 1 :]
        if re.match(r"^[ \t]*[,;:)\]]|^[ \t]+[a-záéíóúñ0-9]", rest):
            return True
    return False


def _segment_paragraph_sentences(
    para_text: str, para_start: int, paragraph_idx: int, run_group: int
) -> list[_ProseSentence]:
    """Split one soft-wrap-joined prose paragraph into accurate sentences."""
    # Mask lowercase ellipsis continuations (both ASCII `...` and Unicode `…`)
    # without changing string length.
    cleaned = re.sub(r"(?<!\.)\.{3}(?!\.)(?=[ \t]+[a-záéíóúñü])", "   ", para_text)
    cleaned = re.sub(r"…(?=[ \t]+[a-záéíóúñü])", " ", cleaned)
    cleaned = _neutralize_inner_quote_terminators(cleaned)

    sentences: list[_ProseSentence] = []
    length = len(cleaned)
    seg_start = 0
    index = 0

    while index < length:
        ch = cleaned[index]
        if ch not in ".!?":
            index += 1
            continue

        # Consume repeated terminal punctuation (`...`, `?!`, `!!`).
        end_punct = index
        while end_punct + 1 < length and cleaned[end_punct + 1] in ".!?":
            end_punct += 1

        # Consume immediate closing quotes/brackets after terminator.
        end_close = end_punct + 1
        while end_close < length and cleaned[end_close] in "\"'”’»)]":
            end_close += 1

        # A terminator must be followed by whitespace or paragraph end; this
        # prevents splits on decimals (`99.9%`), versions (`v3.2.1`), domains
        # (`example.com`), and filenames (`config.toml`).
        if end_close < length and cleaned[end_close] not in " \t":
            index = end_punct + 1
            continue

        # Single dot abbreviation check (not multi-dot ellipsis).
        if ch == "." and end_punct == index and _is_abbreviation_dot(cleaned, index):
            index = end_punct + 1
            continue

        raw_slice = cleaned[seg_start:end_close]
        words = WORD_TOKEN_RE.findall(raw_slice)
        if words:
            first_match = FIRST_WORD_RE.search(raw_slice)
            first_word = first_match.group(0).lower() if first_match else words[0].lower()
            sentences.append(
                _ProseSentence(
                    start=para_start + seg_start,
                    end=para_start + end_close,
                    words=len(words),
                    first_word=first_word,
                    paragraph_idx=paragraph_idx,
                    run_group=run_group,
                )
            )
        seg_start = end_close
        index = end_close

    return sentences


def _extract_prose_paragraphs(
    text: str, structure: SourceStructure
) -> list[_ProseParagraph]:
    """Extract contiguous prose paragraphs, joining soft wraps with exact offsets."""
    surface = _prepare_rhythm_surface(text, structure)
    raw_lines = text.splitlines(keepends=True)
    surface_lines = surface.splitlines(keepends=True)
    offsets: list[int] = []
    cursor = 0
    for line in raw_lines:
        offsets.append(cursor)
        cursor += len(line)

    # Identify Setext heading title lines (non-blank line before `===` / `---`).
    excluded_lines: set[int] = set()
    for idx, raw_line in enumerate(raw_lines):
        stripped = raw_line.rstrip("\r\n")
        if idx > 0 and SETEXT_UNDERLINE_RE.match(stripped):
            prev_surface = surface_lines[idx - 1].strip()
            if prev_surface and not BLOCKQUOTE_RE.match(raw_lines[idx - 1].rstrip("\r\n")):
                excluded_lines.add(idx - 1)
                excluded_lines.add(idx)

    # Mark structural non-prose lines (headings, blockquotes, lists, breaks, tables, etc.).
    in_list = False
    for idx, raw_line in enumerate(raw_lines):
        if idx in excluded_lines:
            in_list = False
            continue
        raw_body = raw_line.rstrip("\r\n")
        surf_body = surface_lines[idx].rstrip("\r\n")
        if not surf_body.strip():
            in_list = False
            continue
        if ATX_HEADING_RE.match(surf_body.lstrip(" \t")) and len(surf_body) - len(surf_body.lstrip(" ")) <= 3:
            excluded_lines.add(idx)
            in_list = False
            continue
        if THEMATIC_BREAK_RE.fullmatch(surf_body.strip()):
            excluded_lines.add(idx)
            in_list = False
            continue
        if BLOCKQUOTE_RE.match(raw_body):
            excluded_lines.add(idx)
            in_list = False
            continue
        if LIST_LINE_RE.match(raw_body):
            excluded_lines.add(idx)
            in_list = True
            continue
        if in_list and (raw_body.startswith(("  ", "\t"))):
            excluded_lines.add(idx)
            continue
        in_list = False

    paragraphs: list[_ProseParagraph] = []
    paragraph_idx = 0
    run_group = 0
    active_lines: list[int] = []

    def flush_paragraph() -> None:
        nonlocal paragraph_idx, active_lines
        if not active_lines:
            return
        start = offsets[active_lines[0]]
        last = active_lines[-1]
        end = offsets[last] + len(raw_lines[last])
        # Replace line endings with spaces so indices stay 1:1 with `text`.
        para_str = surface[start:end].replace("\r", " ").replace("\n", " ")
        sents = _segment_paragraph_sentences(para_str, start, paragraph_idx, run_group)
        if sents:
            paragraphs.append(
                _ProseParagraph(
                    paragraph_idx=paragraph_idx,
                    start=start,
                    end=end,
                    sentences=tuple(sents),
                    words=sum(sent.words for sent in sents),
                )
            )
            paragraph_idx += 1
        active_lines = []

    for idx in range(len(raw_lines)):
        if idx in excluded_lines:
            flush_paragraph()
            run_group += 1
            continue
        surf_body = surface_lines[idx].strip()
        if not surf_body:
            flush_paragraph()
            if raw_lines[idx].strip():
                # Line was masked (code block, table, math, HTML comment, etc.).
                run_group += 1
            continue
        active_lines.append(idx)

    flush_paragraph()
    return paragraphs


def _rhythm_candidates(
    text: str, structure: SourceStructure
) -> list[_Candidate]:
    paragraphs = _extract_prose_paragraphs(text, structure)
    all_sentences = [sent for para in paragraphs for sent in para.sentences]
    candidates: list[_Candidate] = []

    # 1. Staccato drama: 3 consecutive <=4 word prose sentences, OR sustained
    #    anti-slop-slop choppy run of >=5 consecutive <=6 word sentences (mean <= 5.5).
    staccato_hit = False
    for index in range(len(all_sentences) - 2):
        window = all_sentences[index : index + 3]
        if (
            window[0].run_group == window[1].run_group == window[2].run_group
            and all(sent.words <= 4 for sent in window)
        ):
            start = window[0].start
            line, column = position(text, start)
            candidates.append(
                _Candidate(
                    finding=Finding(
                        "staccato-drama",
                        "Stacked short sentences",
                        "warning",
                        line,
                        column,
                        excerpt(text, start, min(len(text), window[2].end)),
                        "Join related thoughts unless each short sentence earns its emphasis.",
                        family="rhythm_structure",
                    ),
                    confidence="strong",
                    profiles=("balanced", "strict", "nuko-nova"),
                    line_end=position(text, max(start, window[2].end - 1))[0],
                )
            )
            staccato_hit = True
            break

    if not staccato_hit:
        for index in range(len(all_sentences) - 4):
            window5 = all_sentences[index : index + 5]
            if (
                len({sent.run_group for sent in window5}) == 1
                and all(sent.words <= 6 for sent in window5)
                and (sum(sent.words for sent in window5) / 5.0) <= 5.5
            ):
                start = window5[0].start
                line, column = position(text, start)
                candidates.append(
                    _Candidate(
                        finding=Finding(
                            "staccato-drama",
                            "Sustained choppy short sentences",
                            "warning",
                            line,
                            column,
                            excerpt(text, start, min(len(text), window5[4].end)),
                            "Join related short sentences into varied prose instead of a choppy sequence.",
                            family="rhythm_structure",
                        ),
                        confidence="strong",
                        profiles=("balanced", "strict", "nuko-nova"),
                        line_end=position(text, max(start, window5[4].end - 1))[0],
                    )
                )
                break

    # 2. Uniform rhythm: global prose CV < 0.22 AND normalized RMSSD < 0.25 (n >= 8).
    lengths = [sent.words for sent in all_sentences]
    if len(lengths) >= 8:
        mean = sum(lengths) / len(lengths)
        variance = sum((value - mean) ** 2 for value in lengths) / len(lengths)
        cv = math.sqrt(variance) / mean if mean else 0.0
        rmssd_norm = (
            sum(abs(lengths[i + 1] - lengths[i]) for i in range(len(lengths) - 1))
            / ((len(lengths) - 1) * mean)
            if mean
            else 0.0
        )
        if 10 <= mean <= 28 and cv < 0.22 and rmssd_norm < 0.25:
            first_start = all_sentences[0].start
            line, column = position(text, first_start)
            candidates.append(
                _Candidate(
                    finding=Finding(
                        "uniform-rhythm",
                        "Uniform sentence rhythm",
                        "info",
                        line,
                        column,
                        excerpt(text, first_start, min(len(text), first_start + 80)),
                        "Check whether repeated sentence length and shape make the prose feel assembled.",
                        family="rhythm_structure",
                    ),
                    confidence="strong",
                    profiles=("balanced", "strict", "nuko-nova"),
                    line_end=line,
                )
            )

    # 3. Paragraph-length uniformity: triple-gated contextual check.
    multi_paras = [para for para in paragraphs if len(para.sentences) >= 3]
    if len(multi_paras) >= 4:
        para_words = [para.words for para in multi_paras]
        para_mean = sum(para_words) / len(para_words)
        para_std = math.sqrt(
            sum((w - para_mean) ** 2 for w in para_words) / len(para_words)
        )
        para_cv = para_std / para_mean if para_mean else 1.0
        sent_counts = [len(para.sentences) for para in multi_paras]
        sc_spread = max(sent_counts) - min(sent_counts)
        para_sent_lens = [sent.words for para in multi_paras for sent in para.sentences]
        sent_mean = sum(para_sent_lens) / len(para_sent_lens)
        sent_std = math.sqrt(
            sum((w - sent_mean) ** 2 for w in para_sent_lens) / len(para_sent_lens)
        )
        sent_cv = sent_std / sent_mean if sent_mean else 1.0
        if para_mean >= 30 and para_cv < 0.10 and sc_spread <= 1 and sent_cv < 0.28:
            first_start = multi_paras[0].start
            line, column = position(text, first_start)
            candidates.append(
                _Candidate(
                    finding=Finding(
                        "paragraph-uniformity",
                        "Uniform paragraph shape",
                        "info",
                        line,
                        column,
                        excerpt(text, first_start, min(len(text), first_start + 80)),
                        "Vary paragraph length and sentence structure according to argument weight.",
                        family="rhythm_structure",
                    ),
                    confidence="contextual",
                    profiles=("balanced", "strict", "nuko-nova"),
                    line_end=line,
                )
            )

    # 4. Opener monotony: consecutive identical sentence starters within ONE paragraph.
    for para in paragraphs:
        if len(para.sentences) < 4:
            continue
        run_word = ""
        run_len = 0
        run_start_sent: _ProseSentence | None = None
        for sent in para.sentences:
            if sent.first_word == run_word and run_word:
                run_len += 1
            else:
                run_word = sent.first_word
                run_len = 1
                run_start_sent = sent
            threshold = 4 if run_word in DETERMINER_STARTERS else 5
            if run_len >= threshold and run_start_sent is not None:
                line, column = position(text, run_start_sent.start)
                candidates.append(
                    _Candidate(
                        finding=Finding(
                            "opener-monotony",
                            "Repetitive sentence openers",
                            "info",
                            line,
                            column,
                            excerpt(
                                text,
                                run_start_sent.start,
                                min(len(text), sent.end),
                            ),
                            f"Vary consecutive sentences opening with '{run_word}' in this paragraph.",
                            family="rhythm_structure",
                        ),
                        confidence="contextual",
                        profiles=("balanced", "strict", "nuko-nova"),
                        line_end=position(text, max(run_start_sent.start, sent.end - 1))[0],
                    )
                )
                break

    return candidates


# --- Structural checks: tiny-sections & inline-label-list ---

H2_H3_HEADING_RE = re.compile(r"^[ \t]{0,3}#{2,3}[ \t]+\S")
INLINE_LABEL_BULLET_RE = re.compile(
    r"^[ \t]{0,3}(?:[-*+]|\d{1,9}[.)])[ \t]+\*\*([^*\n]{2,50}?):?\*\*:?[ \t]+(.+)$"
)
ECHO_STOPWORDS = frozenset(
    {
        "that", "this", "with", "from", "into", "your", "their", "have", "will",
        "about", "more", "most", "some", "when", "what", "which", "they", "them",
        "para", "como", "pero", "este", "esta", "estos", "estas", "sobre", "entre",
    }
)


def _tiny_sections_candidates(
    text: str, structure: SourceStructure
) -> list[_Candidate]:
    """Flag >=4 consecutive H2/H3 sections each containing only 4-24 prose words."""
    surface = _prepare_rhythm_surface(text, structure)
    raw_lines = text.splitlines(keepends=True)
    surface_lines = surface.splitlines(keepends=True)
    offsets: list[int] = []
    cursor = 0
    for line in raw_lines:
        offsets.append(cursor)
        cursor += len(line)

    # Track spans of code/tables/math/inline-code so sections containing them are exempt.
    code_or_struct_spans = [
        *structure.fenced_code,
        *structure.indented_code,
        *structure.inline_code,
        *structure.math_blocks,
        *structure.closed_html_blocks,
        *((table.start, table.end) for table in structure.tables),
    ]

    heading_indices: list[tuple[int, int]] = []
    for idx, line in enumerate(raw_lines):
        if any(s <= offsets[idx] < e for s, e in code_or_struct_spans):
            continue
        if ATX_HEADING_RE.match(line.lstrip(" \t")) and len(line) - len(line.lstrip(" ")) <= 3:
            level = len(line.lstrip(" \t")) - len(line.lstrip(" \t").lstrip("#"))
            heading_indices.append((idx, level))

    if len(heading_indices) < 4:
        return []

    run: list[int] = []
    for pos_idx, (h_idx, level) in enumerate(heading_indices):
        if level not in (2, 3):
            run = []
            continue
        next_h = (
            heading_indices[pos_idx + 1][0]
            if pos_idx + 1 < len(heading_indices)
            else len(raw_lines)
        )
        sec_start = offsets[h_idx] + len(raw_lines[h_idx])
        sec_end = offsets[next_h] if next_h < len(raw_lines) else len(text)

        has_non_prose = any(
            s < sec_end and sec_start < e for s, e in code_or_struct_spans
        )
        if not has_non_prose:
            for b_idx in range(h_idx + 1, next_h):
                raw_b = raw_lines[b_idx].rstrip("\r\n")
                if LIST_LINE_RE.match(raw_b) or BLOCKQUOTE_RE.match(raw_b):
                    has_non_prose = True
                    break

        if has_non_prose:
            run = []
            continue

        body_words = WORD_TOKEN_RE.findall(
            " ".join(surface_lines[b_idx] for b_idx in range(h_idx + 1, next_h))
        )
        if 4 <= len(body_words) <= 24:
            run.append(h_idx)
            if len(run) == 4:
                first_offset = offsets[run[0]]
                line, column = position(text, first_offset)
                return [
                    _Candidate(
                        finding=Finding(
                            "tiny-sections",
                            "Fragmented micro-sections",
                            "warning",
                            line,
                            column,
                            excerpt(text, first_offset, first_offset + len(raw_lines[run[0]])),
                            "Merge consecutive one-sentence headings into cohesive paragraphs.",
                            family="rhythm_structure",
                        ),
                        confidence="strong",
                        profiles=("balanced", "strict", "nuko-nova"),
                        line_end=line,
                    )
                ]
        else:
            run = []

    return []


def _inline_label_list_candidates(
    text: str, structure: SourceStructure
) -> list[_Candidate]:
    """Detect >=4 consecutive bold-label bullets, gated on label echoing or clusters."""
    raw_lines = text.splitlines(keepends=True)
    offsets: list[int] = []
    cursor = 0
    for line in raw_lines:
        offsets.append(cursor)
        cursor += len(line)

    non_prose = [
        *structure.fenced_code,
        *structure.indented_code,
        *structure.html_comments,
        *structure.closed_html_blocks,
        *structure.math_blocks,
        *((table.start, table.end) for table in structure.tables),
    ]

    candidates: list[_Candidate] = []
    run: list[tuple[int, str, str]] = []

    def flush_run() -> None:
        nonlocal run
        if len(run) >= 4:
            echo_count = 0
            for _, label, body in run:
                label_words = {
                    w.lower()
                    for w in re.findall(r"[A-Za-zÁÉÍÓÚÑáéíóúñ]{4,}", label)
                    if w.lower() not in ECHO_STOPWORDS
                }
                opening_words = {
                    w.lower()
                    for w in re.findall(r"[A-Za-zÁÉÍÓÚÑáéíóúñ]{4,}", body)[:5]
                }
                if label_words & opening_words:
                    echo_count += 1
            first_idx = run[0][0]
            last_idx = run[-1][0]
            first_offset = offsets[first_idx]
            line, column = position(text, first_offset)
            candidates.append(
                _Candidate(
                    finding=Finding(
                        "inline-label-list",
                        "Repeated bold-label bullets",
                        "info",
                        line,
                        column,
                        excerpt(text, first_offset, first_offset + len(raw_lines[first_idx])),
                        "Use prose or drop redundant bold labels that repeat the bullet text.",
                        family="rhythm_structure",
                    ),
                    confidence="contextual",
                    profiles=("balanced", "strict", "nuko-nova"),
                    line_end=last_idx + 1,
                    # If >=3 bullets echo their own bold label, it qualifies directly;
                    # otherwise require co-occurring writing signals in the list block.
                    cluster_gated=echo_count < 3,
                )
            )
        run = []

    for idx, line in enumerate(raw_lines):
        if any(s <= offsets[idx] < e for s, e in non_prose):
            flush_run()
            continue
        raw_body = line.rstrip("\r\n")
        if BLOCKQUOTE_RE.match(raw_body):
            flush_run()
            continue
        match = INLINE_LABEL_BULLET_RE.match(raw_body)
        if match:
            run.append((idx, match.group(1), match.group(2)))
        elif not raw_body.strip():
            # Allow loose single-blank-line separation inside a bullet run only if next continues.
            if idx + 1 < len(raw_lines) and INLINE_LABEL_BULLET_RE.match(
                raw_lines[idx + 1].rstrip("\r\n")
            ):
                continue
            flush_run()
        else:
            flush_run()
    flush_run()
    return candidates


def _line_paragraph_map(text: str) -> dict[int, int]:
    """Map 1-based line numbers to paragraph block IDs."""
    mapping: dict[int, int] = {}
    paragraph = 1
    in_block = False
    for line_no, raw_line in enumerate(text.splitlines(), start=1):
        stripped = raw_line.strip()
        if not stripped:
            if in_block:
                paragraph += 1
                in_block = False
            mapping[line_no] = paragraph
            continue
        if ATX_HEADING_RE.match(raw_line.lstrip(" \t")) and len(raw_line) - len(raw_line.lstrip(" ")) <= 3:
            if in_block:
                paragraph += 1
            mapping[line_no] = paragraph
            paragraph += 1
            in_block = False
            continue
        in_block = True
        mapping[line_no] = paragraph
    return mapping


def analyze_text(
    text: str, profile: str = "balanced"
) -> tuple[list[Finding], list[dict[str, object]]]:
    """Run deterministic checks and paragraph signal-cluster aggregation."""
    if profile not in PROFILE_LEVEL:
        raise ValueError(f"unknown profile: {profile}")

    structure = source_structure(text)
    suppressions = _parse_suppression_directives(text, structure)
    pre_url_raw, _, masked_raw = _mask_views(text, structure)
    # Curly apostrophes are normal typography; match phrases through them
    # without shifting offsets.
    masked = masked_raw.replace("’", "'").replace("‘", "'")
    pre_url = pre_url_raw.replace("’", "'").replace("‘", "'")

    candidates: list[_Candidate] = []
    candidates.extend(_phrase_candidates(text, masked, pre_url, profile))

    dash = dash_finding(text, masked, profile)
    if dash:
        candidates.append(
            _Candidate(
                finding=dash,
                confidence="strong",
                profiles=("balanced", "strict", "nuko-nova"),
                line_end=dash.line,
            )
        )

    candidates.extend(_transition_stack_candidates(text, masked, profile))
    candidates.extend(_rhythm_candidates(text, structure))
    candidates.extend(_tiny_sections_candidates(text, structure))
    candidates.extend(_inline_label_list_candidates(text, structure))

    # Honor profile eligibility and inline suppression comments before clustering.
    active = [
        item
        for item in candidates
        if profile in item.profiles
        and not suppressions.is_suppressed(item.finding.line, item.finding.rule_id)
    ]

    # Gate non-echoing `inline-label-list` on genuine co-occurring signals
    # (>=1 leak/strong peer or >=2 contextual peers inside its line range).
    non_list_peers = [
        item
        for item in active
        if item.finding.rule_id != "inline-label-list"
    ]
    filtered: list[_Candidate] = []
    for item in active:
        if item.cluster_gated:
            peers_in_list = [
                peer
                for peer in non_list_peers
                if item.finding.line <= peer.finding.line <= item.line_end
            ]
            has_strong_peer = any(
                peer.confidence in {"leak", "strong"} for peer in peers_in_list
            )
            if not has_strong_peer and len(peers_in_list) < 2:
                continue
        filtered.append(item)

    # Group candidates by paragraph to detect signal clusters.
    line_to_para = _line_paragraph_map(text)
    para_groups: dict[int, list[_Candidate]] = defaultdict(list)
    for item in filtered:
        para_id = line_to_para.get(item.finding.line, 1)
        para_groups[para_id].append(item)

    clustered_paras: set[int] = set()
    clusters: list[dict[str, object]] = []
    for para_id, group in sorted(para_groups.items()):
        families = sorted({item.finding.family for item in group if item.finding.family})
        if len(families) >= 2 or len(group) >= 3:
            clustered_paras.add(para_id)
            clusters.append(
                {
                    "paragraph": para_id,
                    "line": min(item.finding.line for item in group),
                    "families": families,
                    "signal_count": len(group),
                }
            )

    emitted: list[Finding] = []
    for item in filtered:
        para_id = line_to_para.get(item.finding.line, 1)
        in_cluster = para_id in clustered_paras
        if profile == "balanced":
            if item.confidence == "contextual":
                if not in_cluster or "balanced" not in item.profiles:
                    continue
                finding = replace(item.finding, severity="info", clustered=True)
            else:
                finding = replace(item.finding, clustered=in_cluster)
        else:
            finding = replace(item.finding, clustered=in_cluster)
        emitted.append(finding)

    emitted.sort(key=lambda item: (item.line, item.column, item.rule_id))
    return emitted, clusters


def rhythm_findings(text: str, masked: str) -> list[Finding]:
    """Compatibility helper returning rhythm findings for callers importing it directly."""
    structure = source_structure(text)
    return [item.finding for item in _rhythm_candidates(text, structure)]


def lint_text(text: str, profile: str = "balanced") -> list[Finding]:
    findings, _ = analyze_text(text, profile)
    return findings


def iter_inputs(paths: list[str]) -> Iterable[tuple[str, str]]:
    if not paths:
        yield "<stdin>", sys.stdin.read()
        return
    for raw in paths:
        path = Path(raw)
        yield str(path), path.read_text(encoding="utf-8")


def render_text(
    source: str,
    findings: list[Finding],
    clusters: list[dict[str, object]] | None = None,
) -> str:
    if not findings:
        return f"{source}: no deterministic writing signals found"
    lines = [f"{source}: {len(findings)} writing signal(s)"]
    if clusters:
        summary = ", ".join(
            f"line {c['line']} ({'+'.join(c['families'])}, {c['signal_count']} signals)"
            for c in clusters
        )
        lines.append(f"  signal clusters: {summary}")
    for item in findings:
        lines.append(
            f"{source}:{item.line}:{item.column}: {item.severity} "
            f"[{item.rule_id}] {item.label}: {item.excerpt}\n"
            f"  {item.suggestion}"
        )
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Report deterministic anti-slop writing signals for editorial review."
    )
    parser.add_argument("paths", nargs="*", help="UTF-8 text or Markdown files; reads stdin when omitted")
    parser.add_argument("--profile", choices=sorted(PROFILE_LEVEL), default="balanced")
    parser.add_argument("--format", choices=("text", "json"), default="text")
    parser.add_argument("--fail-on-findings", action="store_true")
    args = parser.parse_args(argv)

    records = []
    total = 0
    for source, content in iter_inputs(args.paths):
        findings, clusters = analyze_text(content, args.profile)
        total += len(findings)
        if args.format == "json":
            records.append(
                {
                    "source": source,
                    "profile": args.profile,
                    "findings": [asdict(item) for item in findings],
                    "clusters": clusters,
                }
            )
        else:
            print(render_text(source, findings, clusters))
    if args.format == "json":
        print(json.dumps(records, indent=2, ensure_ascii=False))
    return 1 if args.fail_on_findings and total else 0


if __name__ == "__main__":
    raise SystemExit(main())

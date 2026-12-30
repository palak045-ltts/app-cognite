#!/usr/bin/env python3
"""Generate realistic English workorders and workitems from redacted SAP events data."""

from __future__ import annotations

import csv
import hashlib
import random
import re
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ASSETS_CSV = ROOT / "modules/quickstart/sourcesystem/cdf_sap_assets/raw/dump.Table.csv"
WORKORDER_CSV = ROOT / "modules/quickstart/sourcesystem/cdf_sap_events/raw/workorder.Table.csv"
WORKITEM_CSV = ROOT / "modules/quickstart/sourcesystem/cdf_sap_events/raw/workitem.Table.csv"

SEED = 42
TAG_PATTERN = re.compile(r"^[0-9]{2,3}-[A-Z]{1,6}-[0-9]{2,5}[A-Z0-9]*(?:-[A-Z0-9]+)*$")
OVERUSED_TAG = "23-KA-9101"
OVERUSED_REASSIGN_PERCENT = 70

FUNCTION_CODE_NOUNS = {
    "PCV": "pressure control valve",
    "PT": "pressure transmitter",
    "PDT": "pressure differential transmitter",
    "PDI": "pressure differential indicator",
    "PI": "pressure indicator",
    "PIC": "pressure indicating controller",
    "PSL": "pressure switch low",
    "PSLL": "pressure switch low-low",
    "PSV": "pressure safety valve",
    "YPSV": "pressure safety valve",
    "ESDV": "ESD valve",
    "ESDP": "ESD valve",
    "EPV": "emergency purge valve",
    "FV": "flow control valve",
    "FT": "flow transmitter",
    "FO": "flow orifice",
    "FI": "flow indicator",
    "LT": "level transmitter",
    "LG": "level gauge",
    "LV": "level control valve",
    "LSHH": "level switch high-high",
    "TE": "temperature element",
    "TT": "temperature transmitter",
    "TI": "temperature indicator",
    "TAH": "temperature alarm high",
    "TAHH": "temperature alarm high-high",
    "TSHH": "temperature switch high-high",
    "TV": "temperature control valve",
    "KA": "compressor",
    "SU": "water mist unit",
    "VG": "scrubber vessel",
    "GK": "cooling unit",
    "HV": "hand valve",
    "PV": "pressure control valve",
    "XY": "positioner",
    "ZS": "limit switch",
    "FE": "flow element",
    "YE": "vibration element",
    "YT": "vibration transmitter",
    "YI": "vibration indicator",
    "YAHH": "vibration alarm high-high",
    "YAH": "vibration alarm high",
    "LEX": "local exchanger",
    "EZSH": "ESD valve",
    "EZSM": "ESD valve",
    "EXY": "explosion-proof instrument",
    "PAH": "pressure alarm high",
    "PAL": "pressure alarm low",
    "FE": "flow element",
}

ACTIONS = [
    "Function test",
    "Inspection",
    "Calibration",
    "Replacement",
    "Overhaul",
    "Leak check",
    "Modification",
    "Installation",
    "Preventive maintenance",
    "Condition monitoring",
]

WO_STATUSDESC = {
    "Avsluttet": "Completed",
    "Kansellert": "Cancelled",
    "Planlegging maintenance specialist": "Planning maintenance specialist",
    "Ferdig planlagt": "Planning completed",
    "Planlegging onshore": "Planning onshore",
    "Materiell *** bestilling": "Material ordering",
    "Revalidering": "Revalidation",
    "Planlegging offshore": "Planning offshore",
    "Godkjent klar for ***": "Approved ready for execution",
    "***": "In progress",
    "Onshore *** hos ***": "Onshore coordination",
}

WO_PRIORITYDESC = {
    "Ikke kritisk (utføres sammen med planlagt vedlikehold)": "Not critical (performed with planned maintenance)",
    "Kan føre til produksjonsstans (utføres innen *** dager)": "May cause production shutdown (perform within 14 days)",
    "Fare for produksjonsstans (utføres innen *** dager)": "Risk of production shutdown (perform within 7 days)",
    "Fare for ***, *** eller *** (utføres innen *** dag)": "Risk of HSE incident (perform within 1 day)",
}

WO_SHUTDOWNDESC = {
    "Under drift": "During operation",
    "Hovedutstyrs nedstengning": "Major equipment shutdown",
    "Revisjon (full shutdown)": "Turnaround (full shutdown)",
    "Utstyrs nedstenging": "Equipment shutdown",
    "Utføres før revisjonsstans": "Performed before turnaround shutdown",
}

WO_DISCIPLINE = {
    "Onshore": "Onshore",
    "Automasjon": "Automation",
    "Mekanisk": "Mechanical",
    "Drift": "Operations",
    "Elektro": "Electrical",
    "Prosjekt": "Project",
    "Inspeksjon": "Inspection",
    "Tjenester": "Services",
}

WO_FAILUREMODE = {
    "Other - spesifiser *** fritekst beskrivelse": "Other - specify in free text",
    "Unormal instrumentavlesing": "Abnormal instrument reading",
    "Mindre driftsproblemer (løse deler, skitt, fargendringer, etc.)": "Minor operational issues (loose parts, dirt, discoloration, etc.)",
    "Uønsket drift": "Undesired operation",
    "Strukturell/mekanisk skade": "Structural/mechanical damage",
    "Parameteravvik": "Parameter deviation",
    "Utvendig lekkasje - væske for hjelpesystemer": "External leakage - auxiliary system fluid",
    "Virker feil": "Malfunction",
    "Tilstoppet": "Blocked",
    "Havari": "Breakdown",
    "Innvendig lekkasje": "Internal leakage",
}

WO_OBSERVMETHOD = {
    "Tilfeldig observasjon": "Random observation",
    "Kontinuerlig tilstandsovervåking  (online Condition Monitoring)": "Continuous condition monitoring (online)",
    "Forebyggende vedlikehold": "Preventive maintenance",
    "Inspeksjon": "Inspection",
    "Funksjonstesting": "Functional testing",
    "Produksjonsforstyrrelser": "Production disturbances",
    "Periodisk tilstandsovervåking (offline Condition Monitoring)": "Periodic condition monitoring (offline)",
    "Korrektivt vedlikehold": "Corrective maintenance",
    "På signal  (mislykket forsøk på *** aktivere et utstyr)": "On signal (failed attempt to activate equipment)",
}

WO_CONDITION = {
    "Uvel / Unwell - Mindre feil / Incipient Failure": "Unwell - Minor fault / Incipient failure",
    "OK - (Barriere) funksjon ikke berørt / Function not influenced": "OK - Barrier function not influenced",
    "Syk / Sick - Alvorlig feil /  Degraded Failure": "Sick - Serious fault / Degraded failure",
    "NA - Ikke arbeid på utstyr / Other, equipment not involved ": "N/A - No work on equipment",
    "Død / Dead - Utstyret har sviktet / Critical Failure": "Dead - Equipment has failed / Critical failure",
}

NO_WORD_REPLACEMENTS = {
    "årlig": "Annual",
    "Årlig": "Annual",
    "Ørlig": "Annual",
    "ørlig": "Annual",
    "rlig": "Annual",
    "Funksjonstest": "Function test",
    "funksjonstest": "function test",
    "Ettersyn": "Inspection",
    "ettersyn": "inspection",
    "Inspeksjon": "Inspection",
    "inspeksjon": "inspection",
    "Kontroll": "Control",
    "kontroll": "control",
    "ventil": "valve",
    "Ventil": "Valve",
    "instrumentering": "instrumentation",
    "Instrumentering": "Instrumentation",
    "månedlig": "monthly",
    "Månedlig": "Monthly",
    "ukentlig": "weekly",
    "Ukentlig": "Weekly",
    "Detaljert": "Detailed",
    "detaljert": "detailed",
    "Fjerne": "Remove",
    "fjerne": "remove",
    "på": "on",
    "av": "of",
    "og": "and",
    "for": "for",
    "Vedlikehold/Test": "Maintenance/Test",
    "Valhall plattform": "Valhall platform",
    "PRØVETAKING": "SAMPLING",
    "ENDRING AV EKSISTERENDE": "CHANGE OF EXISTING",
    "INSTALLASJON": "INSTALLATION",
    "SAMPLING": "SAMPLING",
    "visuell": "visual",
    "Visuell": "Visual",
    "utstyr": "equipment",
    "Utstyr": "Equipment",
    "kompressor": "compressor",
    "Kompressor": "Compressor",
    "høyspenningsmotorer": "high-voltage motors",
    "vanntåkeanlegg": "water mist system",
    "ventilasjonssystem": "ventilation system",
    "Blow Down ventiler": "blowdown valves",
    "seal gass kompressor": "seal gas compressor",
    "manuelle utløsere": "manual triggers",
    "alarmlys": "alarm lights",
    "Klargjøring og tilbakestilling": "Preparation and reset",
    "Sikkerhetskritisk": "Safety-critical",
    "sikkerhetskritisk": "safety-critical",
    "lås": "locks",
    "forriglinger": "interlocks",
    "ventilposisjon": "valve position",
    "Nedstenging": "Shutdown",
    "nedstenging": "shutdown",
    "Revisjon": "Turnaround",
    "revisjon": "turnaround",
    "Prosjekt": "Project",
    "Mekanisk": "Mechanical",
    "Automasjon": "Automation",
    "Elektro": "Electrical",
    "Drift": "Operations",
    "Inspeksjon": "Inspection",
    "Tjenester": "Services",
    "Avsluttet": "Completed",
    "Kansellert": "Cancelled",
    "DETALJERT INSPEKSJON AV EX UTSTYR": "DETAILED INSPECTION OF EX EQUIPMENT",
    "MEKANISK": "MECHANICAL",
    "PLANLEGGING": "PLANNING",
    "GJENNOMGANG": "REVIEW",
    "INTERLOCK DRIFT GJENNOMGANG": "INTERLOCK OPERATIONS REVIEW",
    "ELEKTRO": "ELECTRICAL",
    "FOR ONSHORE": "FOR ONSHORE",
}

TEXT_COLUMNS_WO = [
    "WORKORDER_DESC",
    "WORKORDER_TITLE",
    "MODPROJECT_TITLE",
    "WORKPACKAGE_NAME",
    "WORKORDER_DESTINATIONAREA",
    "WORKORDER_FAILUREMODENAME",
    "WORKORDER_INTERVALTYPENAME",
    "WORKORDER_OBSERVMETHODNAME",
    "WORKORDER_CONDITIONBEFORENAME",
    "WORKORDER_STATUSDESC",
    "WORKORDER_PRIORITYDESC",
    "WORKORDER_SHUTDOWNDESC",
    "WORKORDER_LEADDISCIPLINEDESC",
    "WORKORDER_TISLOCATIONNAME",
]

TEXT_COLUMNS_WI = [
    "WORKORDER_ITEMINFO",
    "WORKORDER_ITEMNAME",
    "WORKORDER_TASKNAME",
    "WORKORDER_ITEMTESTMETHODNAME",
    "WORKORDER_ITEMINVOLVEDAREA",
]

TASK_PHRASES = {
    "Funksjonstest av": "Function test of",
    "Funksjonstest": "Function test",
    "Kontroll av sikkerhetskritisk instrumentering": "Inspection of safety-critical instrumentation",
    "Kontroll og funksjonstest": "Inspection and function test",
    "Ettersyn av instrumentering": "Inspection of instrumentation",
    "Ettersyn og funklsjonstest": "Inspection and function test",
    "Ettersyn og funksjonstest": "Inspection and function test",
    "Inspeksjon av": "Inspection of",
    "Inspeksjon": "Inspection",
    "Sjekke": "Check",
    "SJEKK AV": "CHECK OF",
    "Ørlig sampling assessment": "Annual sampling assessment",
    "Ørlig ettersyn av instrumentering": "Annual inspection of instrumentation",
    "Ørlig kontroll og funksjonstest": "Annual inspection and function test",
    "Ørlig ettersyn av": "Annual inspection of",
    "Ørlig visuell inspeksjon": "Annual visual inspection",
    "MND AUTO.": "Monthly AUTO.",
    "MND AUT,": "Monthly AUTO,",
    "MND MEK.": "Monthly MECH.",
    "MND DRIFT.": "Monthly OPS.",
    "MND ELEKTRO.": "Monthly ELECTRICAL.",
    "MND ONN": "Monthly ONN",
    "MND,": "Monthly,",
    "MND.": "Monthly.",
    "MND": "Monthly",
    "DRIFT.": "OPS.",
    "MEK.": "MECH.",
    "ELEKTRO.": "ELECTRICAL.",
    "AUTO.": "AUTO.",
    "vanntåkeanlegg": "water mist system",
    "ventilasjonssystem": "ventilation system",
    "høyspenningsmotorer": "high-voltage motors",
    "Blow Down ventiler": "blowdown valves",
    "seal gass kompressor": "seal gas compressor",
    "ESDV ventil": "ESDV valve",
    "ESDV ventil instrumentering": "ESDV valve instrumentation",
    "XV ventil instrumentering": "XV valve instrumentation",
    "manuelle utløsere/alarmlys": "manual triggers/alarm lights",
    "lås, forriglinger og ventilposisjon": "locks, interlocks and valve position",
    "LÅS, SKILT OG VENTILPOSISJON": "LOCKS, SIGNS AND VALVE POSITION",
    "Klargjøring og tilbakestilling": "Preparation and reset",
    "Kontroll av N2 Trykk": "N2 pressure check",
    "Sikkerhetskritisk Instrumentering": "Safety-critical instrumentation",
    "IPL/SIF - Funksjonstest av Sikkerhetskritisk Instrumentering": "IPL/SIF - Function test of safety-critical instrumentation",
    "COND.MON FOR CRITICAL ESD VALVES": "Condition monitoring for critical ESD valves",
    "Instrument - EX Inspeksjon Kontroll": "Instrument - EX inspection control",
    "Monthly monitoring control valves": "Monthly monitoring control valves",
    "Daily monitoring control valves": "Daily monitoring control valves",
    "Monthly meeting with SCORE": "Monthly meeting with SCORE",
    "Monthly SCORE meeting with BP": "Monthly SCORE meeting with BP",
    "WEEKLY AND MONTHLY ACTIVITIES": "WEEKLY AND MONTHLY ACTIVITIES",
    "WEEKLY AND MONTHLY ACTIVITIES ***": "WEEKLY AND MONTHLY ACTIVITIES",
    "Review of SIS LoP controllers performance": "Review of SIS LoP controllers performance",
    "APLICATION CHECK": "APPLICATION CHECK",
    "AND APLICATION CHECK": "AND APPLICATION CHECK",
}


def stable_bucket(key: str) -> int:
    digest = hashlib.sha256(key.encode("utf-8")).hexdigest()
    return int(digest[:8], 16) % 100


def rng_for(key: str) -> random.Random:
    seed = int(hashlib.md5(key.encode("utf-8")).hexdigest()[:8], 16)
    return random.Random(seed)


def parse_tags_from_external_ids(value: str) -> list[str]:
    if not value or value.strip() in {"", "WMT:VAL"}:
        return []
    tags = []
    for part in value.split(";"):
        part = part.strip()
        if not part:
            continue
        tag = part.removeprefix("WMT:")
        if tag and tag != "VAL":
            tags.append(tag)
    return tags


def tag_area(tag: str) -> str:
    return tag.split("-", 1)[0]


def tag_function_code(tag: str) -> str:
    parts = tag.split("-")
    return parts[1] if len(parts) > 1 else ""


EQUIPMENT_EXPANSIONS: list[tuple[str, str]] = [
    (r"1ststgdisccool", "1st stage discharge cooler"),
    (r"1ststgdischclr", "1st stage discharge cooler"),
    (r"1ststgdischcooler", "1st stage discharge cooler"),
    (r"1ststgsuctscrubber", "1st stage suction scrubber"),
    (r"1ststgsuctscrub", "1st stage suction scrubber"),
    (r"1ststgsuctcooler", "1st stage suction cooler"),
    (r"1ststgsuctcool", "1st stage suction cooler"),
    (r"1ststgsuctclr", "1st stage suction cooler"),
    (r"1ststgcompseal", "1st stage compressor seal"),
    (r"1ststgcomp", "1st stage compressor"),
    (r"1ststggear", "1st stage gear"),
    (r"1ststgscrub", "1st stage scrubber"),
    (r"1st\s*stg\s*compr", "1st stage compressor"),
    (r"1st\s*stg\s*comp", "1st stage compressor"),
    (r"1st\s*stage\s*compressor", "1st stage compressor"),
    (r"1ststg", "1st stage"),
    (r"compr(?!essor)", "compressor"),
    (r"journbrg", "journal bearing"),
    (r"journ\s*brg", "journal bearing"),
    (r"coolmed", "cooling medium"),
    (r"dischclr", "discharge cooler"),
    (r"disccool", "discharge cooler"),
    (r"suctscrub", "suction scrubber"),
    (r"suctcool", "suction cooler"),
    (r"suctclr", "suction cooler"),
    (r"sealgas", "seal gas"),
    (r"compseal", "compressor seal"),
    (r"boostfltr", "boost filter"),
    (r"shaft\s*axial\s*pos", "shaft axial position"),
    (r"inner\s*seal", "inner seal"),
    (r"outer\s*seal", "outer seal"),
    (r"lube\s*oil", "lube oil"),
    (r"lo\s*header", "lube oil header"),
    (r"hot\s*gas\s*bp", "hot gas bypass"),
    (r"anti[\s-]*surge", "anti-surge"),
    (r"hv\s*swgr", "HV switchgear"),
    (r"water\s*mist", "water mist"),
    (r"purge\s*air", "purge air"),
    (r"purge\s*unit", "purge unit"),
    (r"esdv", "ESD valve"),
    (r"encl", "enclosure"),
    (r"\bmtr\b", "motor"),
    (r"\bhtr\b", "heater"),
    (r"i-face", "interface"),
    (r"topfoam", "top foam"),
    (r"offgas", "offgas"),
    (r"\bb/d\b", "blowdown"),
    (r"gas\s*in\b", "gas inlet"),
    (r"gas\s*out\b", "gas outlet"),
    (r"liq\s*out\b", "liquid outlet"),
    (r"coolmed\s*in", "cooling medium inlet"),
    (r"coolmed\s*out", "cooling medium outlet"),
    (r"\bnde\b", "non-drive end"),
    (r"\beq\b", "equipment"),
    (r"\bpos\b", "position"),
    (r"\balarm\b", "alarm"),
    (r"\bdoor\b", "door"),
    (r"\btubes\b", "tubes"),
    (r"\bequal\b", "equalizing"),
    (r"\bstv\b", "suction throttle valve"),
]


def expand_equipment_text(text: str) -> str:
    if not text:
        return text
    result = re.sub(r"^VRD\s*-\s*", "", text, flags=re.IGNORECASE)
    result = re.sub(r"^SOFT TAG\s+VRD\s*-\s*", "soft tag ", result, flags=re.IGNORECASE)
    result = re.sub(r"^SOFT TAG\s+", "soft tag ", result, flags=re.IGNORECASE)
    result = re.sub(r"^VRD\s+PH\b", "PH", result, flags=re.IGNORECASE)
    for pattern, replacement in EQUIPMENT_EXPANSIONS:
        result = re.sub(pattern, replacement, result, flags=re.IGNORECASE)
    result = re.sub(r"bearinglube", "bearing lube", result, flags=re.IGNORECASE)
    result = re.sub(r"endjournal", "end journal", result, flags=re.IGNORECASE)
    result = re.sub(r"(\w)(lube oil)", r"\1 \2", result, flags=re.IGNORECASE)
    result = re.sub(r"\s+", " ", result).strip()
    return result


def equipment_noun(tag: str, asset_desc: dict[str, str]) -> str:
    desc = asset_desc.get(tag, "")
    if desc:
        cleaned = expand_equipment_text(desc)
        if cleaned:
            return cleaned.lower()
    code = tag_function_code(tag)
    return FUNCTION_CODE_NOUNS.get(code, "equipment")


def format_asset_phrase(tag: str, asset_desc: dict[str, str]) -> str:
    return f"{equipment_noun(tag, asset_desc)} {tag}"


def join_phrases(phrases: list[str]) -> str:
    if not phrases:
        return ""
    if len(phrases) == 1:
        return phrases[0]
    if len(phrases) == 2:
        return f"{phrases[0]} and {phrases[1]}"
    return ", ".join(phrases[:-1]) + f", and {phrases[-1]}"


def format_tag_reference(tags: list[str]) -> str:
    if not tags:
        return ""
    if len(tags) == 1:
        return f"for tag {tags[0]}"
    if len(tags) == 2:
        return f"for tag {tags[0]} and {tags[1]}"
    return f"for tags {', '.join(tags[:-1])} and {tags[-1]}"


def extract_tag_reference_tags(tag_block: str) -> list[str]:
    parts = re.split(r"\s+for tag\s+", tag_block, flags=re.IGNORECASE)
    tags: list[str] = []
    for index, part in enumerate(parts):
        segment = part.strip()
        if not segment:
            continue
        if index == 0:
            segment = re.sub(r"^for tag\s+", "", segment, flags=re.IGNORECASE).strip()
            if not segment:
                continue
        if " and " in segment:
            left, right = segment.split(" and ", 1)
            tags.extend([left.strip(), right.strip()])
        else:
            tags.append(segment)
    return [tag for tag in tags if tag]


def normalize_tag_references(text: str) -> str:
    first = re.search(r"\bfor tag\b", text, re.IGNORECASE)
    if not first:
        return text
    base = text[: first.start()].rstrip()
    tags = extract_tag_reference_tags(text[first.start() :])
    if len(tags) < 2:
        return text
    return f"{base} {format_tag_reference(tags)}".strip()


def load_assets() -> tuple[set[str], dict[str, str], dict[str, list[str]]]:
    valid_tags: set[str] = set()
    descriptions: dict[str, str] = {}
    by_area: dict[str, list[str]] = defaultdict(list)
    with ASSETS_CSV.open(encoding="utf-8", newline="") as fh:
        reader = csv.DictReader(fh)
        for row in reader:
            tag = (row.get("WMT_TAG_NAME") or "").strip()
            if not tag:
                continue
            valid_tags.add(tag)
            descriptions[tag] = (row.get("WMT_TAG_DESC") or "").strip()
            by_area[tag_area(tag)].append(tag)
    return valid_tags, descriptions, by_area


def choose_tag_count(r: random.Random) -> int:
    roll = r.random()
    if roll < 0.70:
        return 1
    if roll < 0.90:
        return 2
    return 3


def should_reassign_overused(source_key: str, tag: str) -> bool:
    if tag != OVERUSED_TAG:
        return False
    return stable_bucket(f"{source_key}:rebalance:{tag}") % 100 < OVERUSED_REASSIGN_PERCENT


def rebalance_tag(
    tag: str,
    source_key: str,
    r: random.Random,
    valid_tags: set[str],
    by_area: dict[str, list[str]],
    areas: list[str],
    exclude: set[str] | None = None,
) -> str:
    if not should_reassign_overused(source_key, tag):
        return tag
    blocked = {OVERUSED_TAG, tag, *(exclude or set())}
    return pick_tags(r, valid_tags, by_area, [], areas, 1, exclude=blocked)[0]


def rebalance_tags(
    tags: list[str],
    source_key: str,
    r: random.Random,
    valid_tags: set[str],
    by_area: dict[str, list[str]],
    areas: list[str],
) -> list[str]:
    rebalanced: list[str] = []
    for tag in tags:
        rebalanced.append(
            rebalance_tag(tag, source_key, r, valid_tags, by_area, areas, exclude=set(rebalanced))
        )
    return rebalanced


def pick_tags(
    r: random.Random,
    valid_tags: set[str],
    by_area: dict[str, list[str]],
    preferred: list[str],
    areas: list[str],
    count: int,
    exclude: set[str] | None = None,
) -> list[str]:
    blocked = exclude or set()
    selected: list[str] = []
    pool = [t for t in preferred if t in valid_tags and t not in blocked]
    if not pool:
        area_pool: list[str] = []
        for area in areas:
            area_pool.extend(t for t in by_area.get(area, []) if t not in blocked)
        if not area_pool:
            area_pool = [t for t in valid_tags if t not in blocked]
        pool = area_pool
    while len(selected) < count and pool:
        candidate = r.choice(pool)
        if candidate not in selected:
            selected.append(candidate)
        elif len(selected) >= len(set(pool)):
            break
    return selected[:count]


def make_fake_tag(r: random.Random, valid_tags: set[str], areas: list[str]) -> str:
    area = r.choice(areas or ["23", "48", "45"])
    fake_codes = ["MY", "ZZ", "XX", "TMP", "TST", "UNK"]
    for _ in range(50):
        code = r.choice(fake_codes)
        number = r.randint(1000, 99999)
        tag = f"{area}-{code}-{number}"
        if tag not in valid_tags:
            return tag
    return f"{area}-MY-4449"


def replace_placeholders(text: str, r: random.Random) -> str:
    if not text or "***" not in text:
        return text
    replacements = ["1", "3", "6", "12", "14", "30"]
    while "***" in text:
        text = text.replace("***", r.choice(replacements), 1)
    return text


def translate_text(text: str, mapping: dict[str, str], r: random.Random | None = None) -> str:
    if not text:
        return text
    result = text
    for src, dst in sorted(mapping.items(), key=lambda item: len(item[0]), reverse=True):
        result = result.replace(src, dst)
    if r is not None:
        result = replace_placeholders(result, r)
    return result


def scrub_text(text: str, r: random.Random) -> str:
    if not text:
        return text
    result = translate_text(text, TASK_PHRASES, r)
    result = translate_text(result, NO_WORD_REPLACEMENTS, r)
    result = re.sub(r"(?<=\d)-(?=årlig|rlig|ørlig)", "-Annual ", result, flags=re.IGNORECASE)
    result = re.sub(r"(?<=\d)-(?=Annual\s)", "-Annual ", result)
    result = re.sub(r"\bårlig\b", "Annual", result, flags=re.IGNORECASE)
    result = re.sub(r"\brlig\b", "Annual", result, flags=re.IGNORECASE)
    result = replace_placeholders(result, r)
    result = re.sub(r"\s+", " ", result).strip()
    return normalize_tag_references(result)


def scrub_row_fields(row: list[str], header: list[str], fields: list[str], r: random.Random) -> None:
    idx = {name: i for i, name in enumerate(header)}
    for field in fields:
        if field in idx and row[idx[field]]:
            row[idx[field]] = scrub_text(row[idx[field]], r)


def translate_task_name(task: str, r: random.Random) -> str:
    return scrub_text(task, r)


def build_workorder_text(
    tags: list[str],
    asset_desc: dict[str, str],
    maint_type: str,
    r: random.Random,
    text_only: bool,
) -> tuple[str, str]:
    action = r.choice(ACTIONS)

    if maint_type == "MOD":
        action = r.choice(["Modification", "Installation", "Replacement"])
    elif maint_type == "INSP":
        action = r.choice(["Inspection", "Condition monitoring", "Leak check"])

    if tags:
        asset_phrases = [format_asset_phrase(tag, asset_desc) for tag in tags[:3]]
        asset_text = join_phrases(asset_phrases)
        title = f"{action.upper()} - {asset_text.upper()}"
        desc = f"{action} of {asset_text}."
    else:
        title = f"{action.upper()} - GENERAL PROCESS EQUIPMENT"
        desc = f"{action} of general process equipment."

    return title, desc


def assign_workorder_assets(
    row: list[str],
    header: list[str],
    valid_tags: set[str],
    descriptions: dict[str, str],
    by_area: dict[str, list[str]],
) -> dict:
    idx = {name: i for i, name in enumerate(header)}
    source_id = row[idx["sourceId"]]
    bucket = stable_bucket(source_id)
    r = rng_for(source_id)

    existing = parse_tags_from_external_ids(row[idx["assetExternalIds"]])
    areas = list({tag_area(t) for t in existing if tag_area(t).isdigit()}) or ["23"]
    count = choose_tag_count(r)
    existing = rebalance_tags(existing, source_id, r, valid_tags, by_area, areas)
    base_tags = pick_tags(r, valid_tags, by_area, existing, areas, count)

    text_only = False
    fake = False
    if bucket < 75:
        mode = "valid"
        tags = base_tags
        external = ";".join(f"WMT:{t}" for t in tags)
    elif bucket < 95:
        mode = "text_only"
        text_only = True
        tags = base_tags
        external = ""
    else:
        mode = "fake"
        fake = True
        tags = [make_fake_tag(r, valid_tags, areas)]
        if r.random() < 0.4:
            tags.append(make_fake_tag(r, valid_tags, areas))
        external = ";".join(f"WMT:{t}" for t in tags[:2])

    maint_type = row[idx["WORKORDER_MAITENANCETYPE"]] or "MAI"
    title, desc = build_workorder_text(tags if not fake else base_tags, descriptions, maint_type, r, text_only)

    return {
        "mode": mode,
        "assetExternalIds": external,
        "WORKORDER_TITLE": title,
        "WORKORDER_DESC": desc,
        "tags": tags if not fake else base_tags,
        "areas": areas,
        "WORKORDER_NUMBER": row[idx["WORKORDER_NUMBER"]],
    }


def translate_workorder_fields(row: list[str], header: list[str], r: random.Random) -> None:
    idx = {name: i for i, name in enumerate(header)}

    def tr(field: str, mapping: dict[str, str]) -> None:
        value = row[idx[field]]
        if value in mapping:
            row[idx[field]] = mapping[value]
        elif value:
            row[idx[field]] = replace_placeholders(value, r)

    tr("WORKORDER_STATUSDESC", WO_STATUSDESC)
    tr("WORKORDER_PRIORITYDESC", WO_PRIORITYDESC)
    tr("WORKORDER_SHUTDOWNDESC", WO_SHUTDOWNDESC)
    tr("WORKORDER_LEADDISCIPLINEDESC", WO_DISCIPLINE)
    tr("WORKORDER_FAILUREMODENAME", WO_FAILUREMODE)
    tr("WORKORDER_OBSERVMETHODNAME", WO_OBSERVMETHOD)
    tr("WORKORDER_CONDITIONBEFORENAME", WO_CONDITION)
    if row[idx["WORKORDER_TISLOCATIONNAME"]] == "Valhall plattform":
        row[idx["WORKORDER_TISLOCATIONNAME"]] = "Valhall platform"
    if row[idx["WORKORDER_INTERVALTYPENAME"]] == "***":
        row[idx["WORKORDER_INTERVALTYPENAME"]] = "Month"


def process_workorders(
    rows: list[list[str]],
    valid_tags: set[str],
    descriptions: dict[str, str],
    by_area: dict[str, list[str]],
) -> tuple[list[list[str]], dict[str, dict]]:
    header = rows[0]
    dup_idx = [i for i, name in enumerate(header) if name == "source"]
    drop_idx = dup_idx[1] if len(dup_idx) > 1 else None

    new_header = [col for i, col in enumerate(header) if i != drop_idx]
    out_rows = [new_header]
    wo_map: dict[str, dict] = {}
    stats = {"valid": 0, "text_only": 0, "fake": 0}

    for row in rows[1:]:
        if drop_idx is not None:
            row = [v for i, v in enumerate(row) if i != drop_idx]
        r = rng_for(row[new_header.index("sourceId")])
        assignment = assign_workorder_assets(row, new_header, valid_tags, descriptions, by_area)
        stats[assignment["mode"]] += 1

        row[new_header.index("assetExternalIds")] = assignment["assetExternalIds"]
        row[new_header.index("WORKORDER_TITLE")] = assignment["WORKORDER_TITLE"]
        row[new_header.index("WORKORDER_DESC")] = assignment["WORKORDER_DESC"]
        translate_workorder_fields(row, new_header, r)
        scrub_row_fields(row, new_header, TEXT_COLUMNS_WO, r)

        wo_map[assignment["WORKORDER_NUMBER"]] = assignment
        out_rows.append(row)

    print("Workorder asset modes:", stats)
    return out_rows, wo_map


def process_workitems(
    rows: list[list[str]],
    valid_tags: set[str],
    descriptions: dict[str, str],
    by_area: dict[str, list[str]],
    wo_map: dict[str, dict],
) -> list[list[str]]:
    header = rows[0]
    dup_idx = [i for i, name in enumerate(header) if name == "source"]
    drop_idx = dup_idx[1] if len(dup_idx) > 1 else None
    new_header = [col for i, col in enumerate(header) if i != drop_idx]
    out_rows = [new_header]
    stats = {"valid": 0, "text_only": 0, "fake": 0, "area": 0}

    idx = {name: i for i, name in enumerate(new_header)}

    for row in rows[1:]:
        if drop_idx is not None:
            row = [v for i, v in enumerate(row) if i != drop_idx]

        source_id = row[idx["sourceId"]]
        wo_number = row[idx["WORKORDER_NUMBER"]]
        parent = wo_map.get(wo_number, {})
        parent_tags = parent.get("tags", [])
        parent_areas = parent.get("areas", ["23"])
        bucket = stable_bucket(source_id)
        r = rng_for(source_id)

        existing_tag = row[idx["WORKORDER_ITEMNAME"]].strip()
        if existing_tag in valid_tags:
            existing_tag = rebalance_tag(
                existing_tag, source_id, r, valid_tags, by_area, parent_areas
            )
        if existing_tag in {"", "VAL,B00"} or row[idx["WORKORDER_ITEMTYPEOFOBJECT"]] == "AREA":
            candidate_tags = parent_tags
            item_type = row[idx["WORKORDER_ITEMTYPEOFOBJECT"]]
        else:
            candidate_tags = [existing_tag] if existing_tag in valid_tags else parent_tags
            item_type = "TAG"

        if bucket < 75:
            mode = "valid"
            if item_type == "AREA":
                row[idx["WORKORDER_ITEMNAME"]] = existing_tag or "VAL,B00"
                row[idx["assetExternalIds"]] = "WMT:VAL"
                stats["area"] += 1
            else:
                tag = candidate_tags[0] if candidate_tags else pick_tags(r, valid_tags, by_area, [], parent_areas, 1)[0]
                if parent_tags and tag not in parent_tags and tag_area(tag) not in parent_areas:
                    tag = parent_tags[r.randint(0, len(parent_tags) - 1)]
                row[idx["WORKORDER_ITEMNAME"]] = tag
                row[idx["assetExternalIds"]] = f"WMT:{tag}"
        elif bucket < 95:
            mode = "text_only"
            tag_count = choose_tag_count(r)
            if parent_tags:
                tags = parent_tags[:tag_count]
            elif candidate_tags:
                tags = candidate_tags[:tag_count]
            else:
                tags = pick_tags(r, valid_tags, by_area, [], parent_areas, tag_count)
            row[idx["WORKORDER_ITEMNAME"]] = ""
            row[idx["assetExternalIds"]] = ""
            task = translate_task_name(row[idx["WORKORDER_TASKNAME"]], r)
            tags_to_reference = [tag for tag in tags if tag not in task]
            if tags_to_reference:
                task = f"{task} {format_tag_reference(tags_to_reference)}".strip(" ,") if task else format_tag_reference(tags_to_reference).capitalize()
            row[idx["WORKORDER_TASKNAME"]] = task
            row[idx["WORKORDER_ITEMTESTMETHODNAME"]] = (
                "Maintenance/Test"
                if row[idx["WORKORDER_ITEMTESTMETHODNAME"]] == "Vedlikehold/Test"
                else row[idx["WORKORDER_ITEMTESTMETHODNAME"]]
            )
            if row[idx["WORKORDER_ITEMINFO"]]:
                row[idx["WORKORDER_ITEMINFO"]] = scrub_text(row[idx["WORKORDER_ITEMINFO"]], r)
            scrub_row_fields(row, new_header, ["WORKORDER_ITEMINVOLVEDAREA"], r)
            stats[mode] += 1
            out_rows.append(row)
            continue
        else:
            mode = "fake"
            if item_type == "AREA":
                tag = make_fake_tag(r, valid_tags, parent_areas)
            else:
                tag = make_fake_tag(r, valid_tags, parent_areas)
            row[idx["WORKORDER_ITEMNAME"]] = tag
            row[idx["assetExternalIds"]] = f"WMT:{tag}"

        stats[mode] += 1

        row[idx["WORKORDER_ITEMTESTMETHODNAME"]] = (
            "Maintenance/Test" if row[idx["WORKORDER_ITEMTESTMETHODNAME"]] == "Vedlikehold/Test" else row[idx["WORKORDER_ITEMTESTMETHODNAME"]]
        )
        row[idx["WORKORDER_TASKNAME"]] = translate_task_name(row[idx["WORKORDER_TASKNAME"]], r)
        if row[idx["WORKORDER_ITEMINFO"]]:
            row[idx["WORKORDER_ITEMINFO"]] = scrub_text(row[idx["WORKORDER_ITEMINFO"]], r)
        scrub_row_fields(row, new_header, ["WORKORDER_ITEMINVOLVEDAREA", "WORKORDER_ITEMTESTMETHODNAME"], r)

        out_rows.append(row)

    print("Workitem asset modes:", stats)
    return out_rows


def write_csv(path: Path, rows: list[list[str]]) -> None:
    with path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.writer(fh)
        writer.writerows(rows)


def strip_key_column(rows: list[list[str]]) -> list[list[str]]:
    if not rows or rows[0][0] != "key":
        return rows
    return [[col for i, col in enumerate(rows[0]) if i != 0]] + [
        [v for i, v in enumerate(row) if i != 0] for row in rows[1:]
    ]


def inject_workorder_keys(rows: list[list[str]]) -> list[list[str]]:
    header = rows[0]
    idx = {name: i for i, name in enumerate(header)}
    keys = [row[idx["sourceId"]] for row in rows[1:]]
    return [["key", *header]] + [[key, *row] for key, row in zip(keys, rows[1:], strict=True)]


def inject_workitem_keys(rows: list[list[str]]) -> list[list[str]]:
    header = rows[0]
    idx = {name: i for i, name in enumerate(header)}
    counters: dict[str, int] = defaultdict(int)
    out = [["key", *header]]
    for row in rows[1:]:
        base = "|".join(
            row[idx[name]]
            for name in ("sourceId", "WORKORDER_NUMBER", "WORKORDER_ITEMNAME", "WORKORDER_TASKNUMBER")
        )
        counters[base] += 1
        out.append([f"{base}|{counters[base]:03d}", *row])
    return out


def validate(rows_wo: list[list[str]], rows_wi: list[list[str]], valid_tags: set[str], wo_map: dict[str, dict]) -> None:
    wo_header = rows_wo[0]
    wi_header = rows_wi[0]
    assert wo_header.count("source") == 1, "workorder should have one source column"
    assert wi_header.count("source") == 1, "workitem should have one source column"
    assert wo_header[0] == "key", "workorder should have key as first column"
    assert wi_header[0] == "key", "workitem should have key as first column"
    assert len(wo_header) == 62, f"expected 62 workorder columns, got {len(wo_header)}"
    assert len(wi_header) == 29, f"expected 29 workitem columns, got {len(wi_header)}"

    wo_idx = {n: i for i, n in enumerate(wo_header)}
    wi_idx = {n: i for i, n in enumerate(wi_header)}

    asterisk_wo = sum(1 for row in rows_wo[1:] if "***" in row[wo_idx["WORKORDER_TITLE"]] or "***" in row[wo_idx["WORKORDER_DESC"]])
    asterisk_wi = sum(1 for row in rows_wi[1:] if "***" in row[wi_idx["WORKORDER_TASKNAME"]])
    print(f"Remaining *** in workorders: {asterisk_wo}, workitems: {asterisk_wi}")

    modes = {"valid": 0, "text_only": 0, "fake": 0}
    for row in rows_wo[1:]:
        ext = row[wo_idx["assetExternalIds"]]
        title = row[wo_idx["WORKORDER_TITLE"]]
        desc = row[wo_idx["WORKORDER_DESC"]]
        if not ext:
            modes["text_only"] += 1
        else:
            tags = parse_tags_from_external_ids(ext)
            if any(t not in valid_tags for t in tags):
                modes["fake"] += 1
            else:
                modes["valid"] += 1
        assert 0 <= len(parse_tags_from_external_ids(ext)) <= 3 or not ext

    print("Workorder distribution from output:", modes)


def main() -> None:
    valid_tags, descriptions, by_area = load_assets()
    print(f"Loaded {len(valid_tags)} asset tags")

    with WORKORDER_CSV.open(encoding="utf-8", newline="") as fh:
        wo_rows = strip_key_column(list(csv.reader(fh)))
    with WORKITEM_CSV.open(encoding="utf-8", newline="") as fh:
        wi_rows = strip_key_column(list(csv.reader(fh)))

    wo_out, wo_map = process_workorders(wo_rows, valid_tags, descriptions, by_area)
    wi_out = process_workitems(wi_rows, valid_tags, descriptions, by_area, wo_map)

    wo_final = inject_workorder_keys(wo_out)
    wi_final = inject_workitem_keys(wi_out)
    write_csv(WORKORDER_CSV, wo_final)
    write_csv(WORKITEM_CSV, wi_final)
    validate(wo_final, wi_final, valid_tags, wo_map)
    print("Done.")


if __name__ == "__main__":
    main()

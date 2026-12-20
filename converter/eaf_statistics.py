"""Measure annotation coverage in ELAN files using millisecond time slots."""

import xml.etree.ElementTree as ET
from pathlib import Path

CATEGORIES = ("Orthographic", "IPA", "Nonstandard Devanagari")


def children(node, tag):
    return [child for child in node if child.tag.rsplit("}", 1)[-1] == tag]


def union_duration(intervals):
    """Duration of the union, so simultaneous annotations count once."""
    total = 0
    end = None
    for start, stop in sorted(intervals):
        if end is None or start > end:
            total += stop - start
            end = stop
        elif stop > end:
            total += stop - end
            end = stop
    return total


def read_eaf(path):
    root = ET.parse(path).getroot()
    if root.tag.rsplit("}", 1)[-1] != "ANNOTATION_DOCUMENT":
        raise ValueError("Not an ELAN annotation document.")
    for header in children(root, "HEADER"):
        if header.get("TIME_UNITS", "milliseconds").lower() != "milliseconds":
            raise ValueError("Only millisecond EAF time units are supported.")
    slots = {}
    for order in children(root, "TIME_ORDER"):
        for slot in children(order, "TIME_SLOT"):
            try:
                slots[slot.get("TIME_SLOT_ID")] = int(slot.get("TIME_VALUE"))
            except (TypeError, ValueError):
                continue
    annotations = {}
    tiers = {}
    warnings = []
    for tier in children(root, "TIER"):
        name = tier.get("TIER_ID", "")
        tiers[name] = []
        for wrapper in children(tier, "ANNOTATION"):
            for item in wrapper:
                tag = item.tag.rsplit("}", 1)[-1]
                if tag not in ("ALIGNABLE_ANNOTATION", "REF_ANNOTATION"):
                    continue
                values = children(item, "ANNOTATION_VALUE")
                nonempty = bool(values and "".join(values[0].itertext()).strip())
                aid = item.get("ANNOTATION_ID")
                if not aid:
                    warnings.append("Annotation without ID")
                    continue
                annotations[aid] = (item, tag)
                tiers[name].append((aid, nonempty))

    def resolve(aid):
        seen = set()
        while aid in annotations and aid not in seen:
            seen.add(aid)
            item, tag = annotations[aid]
            if tag == "ALIGNABLE_ANNOTATION":
                start = slots.get(item.get("TIME_SLOT_REF1"))
                end = slots.get(item.get("TIME_SLOT_REF2"))
                return (
                    (start, end)
                    if start is not None and end is not None and 0 <= start <= end
                    else None
                )
            aid = item.get("ANNOTATION_REF")
        return None

    if any(tag == "REF_ANNOTATION" for _, tag in annotations.values()):
        warnings.append(
            "Reference annotations inherit ancestor times; subdivisions may share intervals."
        )
    result = {}
    extent = 0
    for name, items in tiers.items():
        intervals = []
        for aid, nonempty in items:
            interval = resolve(aid)
            if interval is None:
                warnings.append(f"Unresolved or invalid time for {aid}")
                continue
            extent = max(extent, interval[1])
            if nonempty:
                intervals.append(interval)
        result[name] = intervals
    return {
        "path": str(path),
        "tiers": result,
        "timeline_end_ms": extent,
        "warnings": list(dict.fromkeys(warnings)),
    }


def scan_folder(folder, recursive=True):
    folder = Path(folder)
    if not folder.is_dir():
        raise ValueError("Choose an existing folder.")
    paths = folder.rglob("*") if recursive else folder.iterdir()
    results = []
    for path in sorted(p for p in paths if p.is_file() and p.suffix.lower() == ".eaf"):
        try:
            results.append(read_eaf(path))
        except (OSError, ValueError, ET.ParseError) as exc:
            results.append({"path": str(path), "error": str(exc), "tiers": {}})
    return results


def summarize(files, mapping):
    """Map exact tier IDs to categories; report both coverage and summed duration."""
    rows = []
    totals = {
        category: {"tiers": 0, "annotations": 0, "coverage_ms": 0, "sum_ms": 0}
        for category in CATEGORIES
    }
    for file in files:
        metrics = {
            category: {"tiers": 0, "annotations": 0, "coverage_ms": 0, "sum_ms": 0}
            for category in CATEGORIES
        }
        intervals = {category: [] for category in CATEGORIES}
        for tier, spans in file["tiers"].items():
            category = mapping.get(tier)
            if category not in metrics:
                continue
            metric = metrics[category]
            metric["tiers"] += 1
            metric["annotations"] += len(spans)
            metric["sum_ms"] += sum(end - start for start, end in spans)
            intervals[category].extend(spans)
        for category in CATEGORIES:
            metrics[category]["coverage_ms"] = union_duration(intervals[category])
            for key, value in metrics[category].items():
                totals[category][key] += value
        rows.append(
            {
                "path": file["path"],
                "metrics": metrics,
                "error": file.get("error", ""),
                "warnings": file.get("warnings", []),
                "timeline_end_ms": file.get("timeline_end_ms", 0),
            }
        )
    return rows, totals

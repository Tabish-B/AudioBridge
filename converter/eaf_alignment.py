"""Read ELAN tiers and add a reviewable IPA tier linked to timed annotations."""

from __future__ import annotations

import re
import unicodedata
import xml.etree.ElementTree as ET
from functools import lru_cache
from pathlib import Path


def _children(element, name):
    return [child for child in element if child.tag.rsplit("}", 1)[-1] == name]


def read_timed_tiers(path):
    parser = ET.XMLParser(target=ET.TreeBuilder(insert_comments=True))
    tree = ET.parse(path, parser=parser)
    root = tree.getroot()
    slots = {
        slot.get("TIME_SLOT_ID"): slot.get("TIME_VALUE")
        for slot in root.iter()
        if slot.tag.rsplit("}", 1)[-1] == "TIME_SLOT"
    }
    tiers = []
    for tier in _children(root, "TIER"):
        annotations = []
        for wrapper in _children(tier, "ANNOTATION"):
            if not len(wrapper):
                continue
            annotation = wrapper[0]
            if annotation.tag.rsplit("}", 1)[-1] != "ALIGNABLE_ANNOTATION":
                continue
            start_ref, end_ref = annotation.get("TIME_SLOT_REF1"), annotation.get("TIME_SLOT_REF2")
            start, end = slots.get(start_ref), slots.get(end_ref)
            if start is None or end is None:
                continue
            value = next(
                (
                    child.text or ""
                    for child in annotation
                    if child.tag.rsplit("}", 1)[-1] == "ANNOTATION_VALUE"
                ),
                "",
            )
            annotations.append(
                {
                    "annotation_id": annotation.get("ANNOTATION_ID"),
                    "start": int(start),
                    "end": int(end),
                    "start_ref": start_ref,
                    "end_ref": end_ref,
                    "text": value,
                }
            )
        if annotations:
            annotations.sort(key=lambda item: (item["start"], item["end"]))
            tiers.append({"id": tier.get("TIER_ID", ""), "annotations": annotations})
    return tree, root, tiers


def _sound_key(text):
    # Ignore common IPA notation differences when comparing broad pronunciations.
    text = unicodedata.normalize("NFD", text.casefold())
    text = "".join(c for c in text if not unicodedata.combining(c) and c not in "ːˑ:ʰʱ.ˈˌ/[]|‖ ")
    return text.translate(
        str.maketrans({"g": "ɡ", "ɾ": "r", "ʋ": "v", "ɪ": "i", "ʊ": "u", "ɑ": "a"})
    )


@lru_cache(maxsize=100000)
def _distance(left, right):
    if left == right:
        return 0.0
    if not left or not right:
        return 1.0
    previous = list(range(len(right) + 1))
    for i, a in enumerate(left, 1):
        current = [i]
        for j, b in enumerate(right, 1):
            current.append(min(current[-1] + 1, previous[j] + 1, previous[j - 1] + (a != b)))
        previous = current
    return previous[-1] / max(len(left), len(right))


def align_ipa_to_blocks(ipa_text, annotations, mode="automatic"):
    """Suggest block boundaries using phonetic sequence alignment, or explicit lines.

    Return blocks and indices needing review. No source audio is analyzed.
    """
    from .devanagari_ipa import WORD, predict_word

    if not annotations:
        raise ValueError("Select a source tier with timed annotations.")
    if not ipa_text.strip():
        raise ValueError("Paste the complete IPA transcription first.")
    if mode == "lines":
        lines = ipa_text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
        if len(lines) == len(annotations) + 1 and lines[-1] == "":
            lines.pop()
        if len(lines) != len(annotations):
            raise ValueError(
                f"Expected {len(annotations)} lines, received {len(lines)}. Use one line per source block."
            )
        return [line.strip() for line in lines], set()
    if mode != "automatic":
        raise ValueError("Unknown alignment mode.")

    # Standalone prosodic marks belong to the preceding IPA token.
    tokens = []
    for token in re.findall(r"\S+", ipa_text):
        if token in ("|", "‖") and tokens:
            tokens[-1] += " " + token
        else:
            tokens.append(token)
    words, owners = [], []
    for index, item in enumerate(annotations):
        for token in item["text"].split():
            token = token.strip("।॥.,!?;:…“”‘’\"'()")
            if not token:
                continue
            match = WORD.fullmatch(token)
            predicted = predict_word(token)[0] if match else token
            words.append(_sound_key(predicted))
            owners.append(index)
    if not words or not tokens:
        raise ValueError("The source and IPA must contain words.")
    target = [_sound_key(token) for token in tokens]
    n, m = len(words), len(target)
    # A narrow band around the expected position keeps long recordings practical.
    # Store only one byte per traceback cell and two rows of scores.
    band = 48
    traces = []
    previous = {}
    for i in range(n + 1):
        center = round(i * m / n)
        low, high = max(0, center - band), min(m, center + band)
        row, trace = {}, bytearray(high - low + 1)
        for j in range(low, high + 1):
            if i == 0 and j == 0:
                row[j] = 0.0
                continue
            choices = []
            if i and j and j - 1 in previous:
                distance = _distance(words[i - 1], target[j - 1])
                choices.append((previous[j - 1] + 1.45 * distance, 1))
            if i and j in previous:
                choices.append((previous[j] + 0.85, 2))
            if j and j - 1 in row:
                choices.append((row[j - 1] + 0.85, 3))
            if choices:
                score, operation = min(choices)
                row[j], trace[j - low] = score, operation
        traces.append((low, trace))
        previous = row
    if m not in previous:
        raise ValueError("Could not align this transcription. Use one line per source block.")

    assigned = [[] for _ in annotations]
    review = set()
    i, j = n, m
    while i or j:
        low, trace = traces[i]
        operation = trace[j - low] if 0 <= j - low < len(trace) else 0
        if operation == 1:
            owner = owners[i - 1]
            assigned[owner].append(tokens[j - 1])
            if _distance(words[i - 1], target[j - 1]) > 0.35:
                review.add(owner)
            i, j = i - 1, j - 1
        elif operation == 2:
            review.add(owners[i - 1])
            i -= 1
        elif operation == 3:
            owner = owners[i - 1] if i else owners[0]
            assigned[owner].append(tokens[j - 1])
            review.add(owner)
            if i < n:
                review.add(owners[i])
            j -= 1
        else:
            raise ValueError("Alignment exceeded the search range. Use one line per source block.")
    blocks = [" ".join(reversed(items)) for items in assigned]
    review.update(index for index, block in enumerate(blocks) if not block)
    return blocks, review


def split_ipa_by_reference(ipa_text, annotations):
    """Return the automatic proposal. Call align_ipa_to_blocks for review flags."""
    return align_ipa_to_blocks(ipa_text, annotations)[0]


def existing_tier_text(path, tier_name):
    """Read an existing tier, including symbolic associations, in time order."""
    from .spt import read_tiers

    tiers = read_tiers(path)
    if tier_name not in tiers:
        raise ValueError("The selected tier was not found.")
    items = sorted(
        tiers[tier_name],
        key=lambda item: (item["start"] is None, item["start"] or 0, item["end"] or 0),
    )
    return " ".join(item["text"] for item in items)


def join_source_annotations(annotations):
    """Join timed source text into one transcription, keeping block order and spacing."""
    blocks = [" ".join(item["text"].split()) for item in annotations]
    return " ".join(block for block in blocks if block)


def add_reference_tier(
    tree, root, source_tier, ipa_blocks, tier_name="IPA", placement="after_source"
):
    if placement not in ("after_source", "end"):
        raise ValueError("Choose to place the IPA tier after its source or at the end.")
    tiers = _children(root, "TIER")
    source_element = next(
        (tier for tier in tiers if tier.get("TIER_ID") == source_tier["id"]), None
    )
    if source_element is None:
        raise ValueError("Could not find the selected source tier in this EAF file.")
    if any(tier.get("TIER_ID") == tier_name for tier in tiers):
        raise ValueError(f"A tier named {tier_name!r} already exists. Choose another name.")
    source_annotations = source_tier["annotations"]
    if len(ipa_blocks) != len(source_annotations):
        raise ValueError("There must be one reviewed IPA block for every source annotation.")
    existing_types = {item.get("LINGUISTIC_TYPE_ID") for item in _children(root, "LINGUISTIC_TYPE")}
    type_id = "audiobridge-ipa-reference"
    suffix = 1
    while type_id in existing_types:
        type_id = f"audiobridge-ipa-reference-{suffix}"
        suffix += 1
    root_tag = root.tag
    qualify = (
        (lambda name: f"{root_tag.split('}', 1)[0]}}}{name}")
        if "}" in root_tag
        else (lambda name: name)
    )
    linguistic_type = ET.Element(
        qualify("LINGUISTIC_TYPE"),
        {
            "LINGUISTIC_TYPE_ID": type_id,
            "TIME_ALIGNABLE": "false",
            "CONSTRAINTS": "Symbolic_Association",
            "GRAPHIC_REFERENCES": "false",
        },
    )
    root.insert(
        max(
            (
                i
                for i, child in enumerate(root)
                if child.tag.rsplit("}", 1)[-1] == "LINGUISTIC_TYPE"
            ),
            default=max(
                (i for i, child in enumerate(root) if child.tag.rsplit("}", 1)[-1] == "TIER"),
                default=-1,
            ),
        )
        + 1,
        linguistic_type,
    )
    if not any(
        c.get("STEREOTYPE") == "Symbolic_Association" for c in _children(root, "CONSTRAINT")
    ):
        constraint = ET.Element(
            qualify("CONSTRAINT"),
            {
                "STEREOTYPE": "Symbolic_Association",
                "DESCRIPTION": "1-1 association with a parent annotation",
            },
        )
        root.insert(
            max(
                (i for i, child in enumerate(root) if child.tag.rsplit("}", 1)[-1] == "CONSTRAINT"),
                default=max(
                    (
                        i
                        for i, child in enumerate(root)
                        if child.tag.rsplit("}", 1)[-1] == "LINGUISTIC_TYPE"
                    ),
                    default=-1,
                ),
            )
            + 1,
            constraint,
        )
    tier = ET.Element(
        qualify("TIER"),
        {
            "TIER_ID": tier_name,
            "PARENT_REF": source_tier["id"],
            "LINGUISTIC_TYPE_REF": type_id,
        },
    )
    existing_ids = {
        element.get("ANNOTATION_ID") for element in root.iter() if element.get("ANNOTATION_ID")
    }
    next_id = 1
    for index, (source, value) in enumerate(zip(source_annotations, ipa_blocks), 1):
        wrapper = ET.SubElement(tier, qualify("ANNOTATION"))
        annotation_id = f"audiobridge{index}"
        while annotation_id in existing_ids:
            next_id += 1
            annotation_id = f"audiobridge{next_id}"
        existing_ids.add(annotation_id)
        reference = ET.SubElement(
            wrapper,
            qualify("REF_ANNOTATION"),
            {
                "ANNOTATION_ID": annotation_id,
                "ANNOTATION_REF": source["annotation_id"],
            },
        )
        ET.SubElement(reference, qualify("ANNOTATION_VALUE")).text = value.strip()
    if placement == "after_source":
        index = list(root).index(source_element) + 1
    else:
        index = (
            max(
                (i for i, child in enumerate(root) if child.tag.rsplit("}", 1)[-1] == "TIER"),
                default=-1,
            )
            + 1
        )
    root.insert(index, tier)
    return tree


def save_eaf(tree, destination):
    destination = Path(destination)
    if destination.exists():
        raise FileExistsError(f"Output already exists: {destination}")
    tree.write(destination, encoding="UTF-8", xml_declaration=True)
    return destination

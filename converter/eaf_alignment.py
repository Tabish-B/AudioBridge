"""Read ELAN tiers and add a reviewable IPA tier linked to timed annotations."""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET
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
            tiers.append({"id": tier.get("TIER_ID", ""), "annotations": annotations})
    return tree, root, tiers


def split_ipa_by_reference(ipa_text, annotations):
    """Allocate IPA tokens proportionally to source-block word counts."""
    tokens = re.findall(r"\S+", ipa_text)
    if not tokens:
        raise ValueError("Paste the complete IPA transcription first.")
    weights = [max(1, len(re.findall(r"\S+", item["text"]))) for item in annotations]
    total = sum(weights)
    result, consumed, cumulative = [], 0, 0
    for weight in weights:
        cumulative += weight
        boundary = round(cumulative / total * len(tokens))
        result.append(" ".join(tokens[consumed:boundary]))
        consumed = boundary
    if consumed < len(tokens):
        result[-1] = (result[-1] + " " + " ".join(tokens[consumed:])).strip()
    return result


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

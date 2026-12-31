"""Export preservation transcriptions from selected ELAN tiers without changing source files."""

from __future__ import annotations

import html
import io
import re
import shutil
import sys
import tempfile
import unicodedata
import uuid
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

from converter.tier_names import resolve_names

from .eaf_statistics import children

_FONTS_REGISTERED = False

ASSETS = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent)) / "assets" / "spt"
DEFAULT_CREDITS = {
    "project": "Preservation and Promotion of Endangered Dialects of Erstwhile Doda District with the help of A.I based Approaches",
    "institution": "University of Jammu, Bhaderwah Campus",
    "funder": "Department of Science and Technology – Science and Heritage Research Initiative",
    "pi": "Prof. Subhash Chander",
    "pa": "Tabish Butt",
    "jrf": "Ranjeet Bhagat",
}
LABELS = ("Standard Devanagari", "IPA", "Nonstandard Devanagari / dialect notes")
SPEAKER_LABEL = re.compile(
    r"(?<!\S)(?:P0?([12])|Speaker\s*0?([12])|Participant\s*0?([12]))\s*[:：]\s*",
    re.IGNORECASE,
)


def read_tiers(path):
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
            except (ValueError, TypeError):
                pass
    items, tiers = {}, {}
    for tier in children(root, "TIER"):
        name = tier.get("TIER_ID", "")
        if not name or name in tiers:
            raise ValueError("Missing or duplicate tier ID.")
        tiers[name] = []
        for wrapper in children(tier, "ANNOTATION"):
            for item in wrapper:
                tag = item.tag.rsplit("}", 1)[-1]
                if tag not in ("ALIGNABLE_ANNOTATION", "REF_ANNOTATION"):
                    continue
                aid = item.get("ANNOTATION_ID")
                if not aid or aid in items:
                    raise ValueError("Missing or duplicate annotation ID.")
                values = children(item, "ANNOTATION_VALUE")
                value = "".join(values[0].itertext()).strip() if values else ""
                items[aid] = (item, tag)
                tiers[name].append((aid, value))

    def resolve(aid):
        seen = set()
        while aid in items and aid not in seen:
            seen.add(aid)
            item, tag = items[aid]
            if tag == "ALIGNABLE_ANNOTATION":
                start = slots.get(item.get("TIME_SLOT_REF1"))
                end = slots.get(item.get("TIME_SLOT_REF2"))
                if start is not None and end is not None and 0 <= start <= end:
                    return start, end
                break
            aid = item.get("ANNOTATION_REF")
        return None

    result = {}
    for name, entries in tiers.items():
        annotations = []
        for aid, value in entries:
            if not value:
                continue
            span = resolve(aid)
            if span is None:
                annotations.append({"start": None, "end": None, "text": value})
            else:
                annotations.append({"start": span[0], "end": span[1], "text": value})
        result[name] = annotations
    return result


def read_participants(path):
    """Read explicit tier participant labels for speaker suggestions."""
    root = ET.parse(path).getroot()
    return {tier.get("TIER_ID"): tier.get("PARTICIPANT") or "" for tier in children(root, "TIER")}


def _ordered(items):
    return sorted(items, key=lambda a: (a["start"] is None, a["start"] or 0, a["end"] or 0))


def _match_key(word):
    return unicodedata.normalize("NFD", word).replace("\u093c", "").casefold()


def _annotated_text(text, notes, sentence_marks):
    """Keep source words and insert notes next to uniquely matching spellings."""
    words = list(re.finditer(r"\S+", text))
    punctuation = "।॥.,!?…:;“”‘’\"'"

    def key(word):
        return _match_key(word.strip(punctuation))

    insertions = {}
    remaining = []
    for note in notes:
        # A gloss after a spaced dash is retained in the bracket, but not used to match.
        candidate = re.split(r"\s+[-–—]\s+", note, maxsplit=1)[0].split()
        target = [key(word) for word in candidate]
        matches = []
        if target and all(target):
            for index in range(len(words) - len(target) + 1):
                if [key(w.group()) for w in words[index : index + len(target)]] == target:
                    last = words[index + len(target) - 1]
                    end = last.start() + len(last.group().rstrip(punctuation))
                    matches.append(end)
        if len(matches) == 1:
            insertions.setdefault(matches[0], []).append(note)
        else:
            remaining.append(note)
    runs, cursor = [], 0
    for position, values in sorted(insertions.items()):
        runs.append((text[cursor:position], "standard"))
        runs.extend((f" [{note}]", "dialect") for note in values)
        cursor = position
    runs.append((text[cursor:], "standard"))
    runs.extend((f" [{note}]", "dialect") for note in remaining)
    if sentence_marks and text.rstrip() and text.rstrip()[-1] not in punctuation + "-–—":
        runs.append((" ।", "standard"))
    return [(value, kind) for value, kind in runs if value]


def _paragraph_runs(turns, limit=65):
    """Group consecutive EAF blocks into readable paragraphs."""
    runs, count = [], 0
    for _, _, turn in turns:
        if runs:
            if count >= limit:
                runs.append(("\n\n", "break"))
                count = 0
            else:
                runs.append((" ", "standard" if turn[0][1] != "ipa" else "ipa"))
        runs.extend(turn)
        count += sum(len(text.split()) for text, _ in turn)
    return runs


def transcription(tiers, selected, sentence_marks=True, ipa_marks=False):
    """Build continuous text runs, placing dialect entries beside their timed source."""
    standard, ipa, dialect = selected
    required = [name for name in selected if name]
    if not standard or not ipa or len(set(required)) != len(required):
        raise ValueError("Select distinct standard and IPA tiers, and an optional dialect tier.")
    missing = [name for name in required if name not in tiers]
    if missing:
        raise ValueError("Missing selected tier: " + ", ".join(missing))
    source = _ordered(tiers[standard])
    if not source:
        raise ValueError("The selected standard tier has no text.")
    marks = [[] for _ in source]
    unplaced = []
    for item in _ordered(tiers[dialect]) if dialect else []:
        matches = []
        if item["start"] is not None:
            for index, block in enumerate(source):
                if block["start"] is None:
                    continue
                overlap = min(item["end"], block["end"]) - max(item["start"], block["start"])
                if overlap > 0 or (item["start"], item["end"]) == (block["start"], block["end"]):
                    matches.append((overlap, -index))
        if matches:
            marks[-max(matches)[1]].append(item["text"])
        else:
            unplaced.append(item["text"])
    standard_turns = []
    for block, notes in zip(source, marks):
        turn = _annotated_text(block["text"], notes, sentence_marks)
        standard_turns.append((block["start"], block.get("order", (0, 0)), turn))
    for note in unplaced:
        mark = (f" [{note}]", "dialect")
        standard_turns[-1][2].append(mark)
    ipa_items = _ordered(tiers[ipa])

    def ipa_text(item):
        text = item["text"]
        if ipa_marks and text.rstrip() and text.rstrip()[-1] not in "|‖.!?।":
            # Only explicit source punctuation at the same end time supports a major boundary.
            major = item["end"] is not None and any(
                block["end"] == item["end"]
                and block["text"].rstrip()[-1:] in ("।", "॥", ".", "!", "?")
                for block in source
            )
            return text + (" ‖" if major else " |")
        return text

    ipa_turns = [
        (item["start"], item.get("order", (0, 0)), [(ipa_text(item), "ipa")]) for item in ipa_items
    ]
    return {
        "standard": _paragraph_runs(standard_turns),
        "ipa": _paragraph_runs(ipa_turns),
        "standard_turns": standard_turns,
        "ipa_turns": ipa_turns,
    }


def dialogue_rows(speakers, key):
    """Keep turn order while placing each speaker in their own column."""
    events = [
        (start, order, speaker, runs)
        for speaker, data in enumerate(speakers)
        for start, order, runs in data[key + "_turns"]
    ]
    events.sort(key=lambda event: (event[0] is None, event[0] or 0, event[1], event[2]))
    rows = []
    for _, _, speaker, runs in events:
        if speaker == 1 and rows and rows[-1][0] and not rows[-1][1]:
            rows[-1][1] = list(runs)
        else:
            row = [[], []]
            row[speaker] = list(runs)
            rows.append(row)
    return rows


def split_labeled_tiers(tiers, selected):
    """Separate explicitly labeled P1/P2 text without guessing speaker identity."""
    if len(selected) != 3 or not selected[0] or not selected[1]:
        raise ValueError("Select standard and IPA tiers for labeled dialogue.")
    names = [name for name in selected if name]
    if len(set(names)) != len(names) or any(name not in tiers for name in names):
        raise ValueError("Select distinct existing tiers for labeled dialogue.")
    split = [{}, {}]
    for name in names:
        for speaker in split:
            speaker[name] = []
        for index, item in enumerate(_ordered(tiers[name])):
            matches = list(SPEAKER_LABEL.finditer(item["text"]))
            if not matches or item["text"][: matches[0].start()].strip():
                raise ValueError(f"Unlabeled dialogue in tier {name}. Label each turn P1: or P2:.")
            for n, match in enumerate(matches):
                end = matches[n + 1].start() if n + 1 < len(matches) else len(item["text"])
                text = item["text"][match.end() : end].strip()
                number = int(next(value for value in match.groups() if value))
                if text:
                    split[number - 1][name].append({**item, "text": text, "order": (index, n)})
    return split, [selected, selected]


def document_sections(tiers, selections, sentence_marks=True, ipa_marks=False):
    """Return sections with one column for monologue or two for dialogue."""
    if isinstance(selections, dict):
        selected = resolve_names(tiers, selections["labeled"])
        split, groups = split_labeled_tiers(tiers, selected)
        speakers = [
            transcription(data, group, sentence_marks, ipa_marks)
            for data, group in zip(split, groups)
        ]
        return [
            (title, dialogue_rows(speakers, key), 2)
            for title, key in (("Standard Devanagari", "standard"), ("IPA", "ipa"))
        ]
    if isinstance(selections[0], str):
        selections = [resolve_names(tiers, selections)]
    if len(selections) not in (1, 2):
        raise ValueError("Choose one speaker or two speakers.")
    used = [name for group in selections for name in group if name]
    if len(set(used)) != len(used):
        raise ValueError("Each speaker must use distinct tiers.")
    speakers = [transcription(tiers, group, sentence_marks, ipa_marks) for group in selections]
    return [
        (
            title,
            speakers[0][key] if len(speakers) == 1 else dialogue_rows(speakers, key),
            len(speakers),
        )
        for title, key in (("Standard Devanagari", "standard"), ("IPA", "ipa"))
    ]


COLORS = {"standard": "18251F", "ipa": "294F79", "dialect": "80601D"}


def _logos(credits):
    return [
        Path(credits.get("university_logo") or ASSETS / "university-jammu.png"),
        Path(credits.get("funder_logo") or ASSETS / "dst.png"),
    ]


def _credit_lines(credits):
    return [
        [(credits["project"], True)],
        [(f"Funded by {credits['funder']}", False)],
        [
            ("PI: ", False),
            (credits["pi"], True),
            ("   |   PA: ", False),
            (credits["pa"], True),
            ("   |   JRF: ", False),
            (credits["jrf"], True),
        ],
    ]


def _logo_image(path):
    """Remove transparent padding so the visible logo fills its allotted space."""
    from PySide6.QtGui import QImage

    image = QImage(str(path))
    if image.isNull() or not image.hasAlphaChannel():
        return image
    image = image.convertToFormat(QImage.Format.Format_RGBA8888)
    pixels = bytes(image.constBits())
    width, height, stride = image.width(), image.height(), image.bytesPerLine()
    left, top, right, bottom = width, height, 0, 0
    for y in range(height):
        alpha = pixels[y * stride + 3 : y * stride + width * 4 : 4]
        if not alpha.strip(b"\0"):
            continue
        left = min(left, width - len(alpha.lstrip(b"\0")))
        right = max(right, len(alpha.rstrip(b"\0")))
        top, bottom = min(top, y), y + 1
    return image.copy(left, top, right - left, bottom - top) if right > left else image


def _png_data(image):
    from PySide6.QtCore import QBuffer, QIODevice

    buffer = QBuffer()
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    if not image.save(buffer, "PNG"):
        raise OSError("Could not prepare the logo image.")
    return bytes(buffer.data())


def _faded_image(source, opacity):
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QImage, QPainter

    if source.isNull():
        return source
    image = QImage(source.size(), QImage.Format.Format_ARGB32_Premultiplied)
    image.fill(Qt.GlobalColor.transparent)
    painter = QPainter(image)
    painter.setOpacity(opacity)
    painter.drawImage(0, 0, source)
    painter.end()
    return image


def _watermark_image(credits):
    from PySide6.QtCore import Qt

    source = _logo_image(_logos(credits)[0])
    if source.isNull():
        return source
    source = source.scaled(
        400, 400, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation
    )
    return _faded_image(source, 0.16)


def _docx_watermark(section, credits):
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    from docx.shared import Inches, Pt

    image = _watermark_image(credits)
    if image.isNull():
        return
    paragraph = section.header.paragraphs[0]
    paragraph.paragraph_format.space_after = Pt(0)
    paragraph.paragraph_format.line_spacing = Pt(1)
    width = Inches(2.8 * image.width() / max(image.width(), image.height()))
    height = Inches(2.8 * image.height() / max(image.width(), image.height()))
    shape = paragraph.add_run().add_picture(io.BytesIO(_png_data(image)), width, height)
    inline = shape._inline
    anchor = OxmlElement("wp:anchor")
    for name, value in {
        "distT": "0",
        "distB": "0",
        "distL": "0",
        "distR": "0",
        "simplePos": "0",
        "relativeHeight": "0",
        "behindDoc": "1",
        "locked": "0",
        "layoutInCell": "1",
        "allowOverlap": "1",
    }.items():
        anchor.set(name, value)
    simple = OxmlElement("wp:simplePos")
    simple.set("x", "0")
    simple.set("y", "0")
    anchor.append(simple)
    for axis in ("H", "V"):
        position = OxmlElement("wp:position" + axis)
        position.set("relativeFrom", "page")
        align = OxmlElement("wp:align")
        align.text = "center"
        position.append(align)
        anchor.append(position)
    for tag in ("wp:extent", "wp:effectExtent"):
        element = inline.find(qn(tag))
        if element is not None:
            anchor.append(element)
    anchor.append(OxmlElement("wp:wrapNone"))
    for tag in ("wp:docPr", "wp:cNvGraphicFramePr", "a:graphic"):
        element = inline.find(qn(tag))
        if element is not None:
            if tag == "wp:docPr":
                element.set("id", "9999")
                element.set("name", "University watermark")
            anchor.append(element)
    inline.getparent().replace(inline, anchor)


def write_docx(path, sample, sections, credits, watermark=True):
    from docx import Document
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    from docx.shared import Inches, Pt, RGBColor
    from PySide6.QtGui import QFontDatabase, QGuiApplication

    devanagari_font = "Noto Sans Devanagari"
    if QGuiApplication.instance() and any(
        name.casefold() == "nirmala ui" for name in QFontDatabase.families()
    ):
        devanagari_font = "Nirmala UI"

    doc = Document()
    section = doc.sections[0]
    section.page_width, section.page_height = Inches(8.27), Inches(11.69)
    section.top_margin = Inches(0.75)
    section.bottom_margin = Inches(1.2)
    section.footer_distance = Inches(0.25)
    section.left_margin = section.right_margin = Inches(0.8)
    normal = doc.styles["Normal"]
    normal.font.name = "Noto Sans"
    normal.font.size = Pt(15)
    normal.paragraph_format.space_after = Pt(6)
    normal.paragraph_format.line_spacing = 1.6
    size_cs = OxmlElement("w:szCs")
    size_cs.set(qn("w:val"), "30")
    normal.element.get_or_add_rPr().append(size_cs)
    normal.element.get_or_add_rPr().rFonts.set(qn("w:cs"), "Noto Sans Devanagari")
    normal.element.get_or_add_rPr().rFonts.set(qn("w:eastAsia"), "Noto Sans Devanagari")

    def compact(paragraph):
        paragraph.paragraph_format.space_after = Pt(2)
        paragraph.paragraph_format.space_before = Pt(0)
        paragraph.paragraph_format.line_spacing = 1.1

    def picture(paragraph, logo, width, height):
        image = _faded_image(_logo_image(logo), 0.78)
        if not image.isNull():
            scale = min(width / image.width(), height / image.height())
            paragraph.add_run().add_picture(
                io.BytesIO(_png_data(image)),
                Inches(image.width() * scale),
                Inches(image.height() * scale),
            )

    p = doc.add_paragraph()
    compact(p)
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = p.add_run(credits["institution"])
    run.bold = True
    run.font.size = Pt(12)
    run.font.color.rgb = RGBColor.from_string("214D3D")
    p = doc.add_paragraph()
    run = p.add_run("Supplementary Preservation Transcription (SPT)")
    run.bold = True
    run.font.size = Pt(20)
    run.font.color.rgb = RGBColor.from_string("214D3D")
    compact(p)
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    for line in _credit_lines(credits):
        p = doc.add_paragraph()
        compact(p)
        for text, bold in line:
            run = p.add_run(text)
            run.bold = bold
            run.font.size = Pt(10)
            run.font.color.rgb = RGBColor.from_string("45584E")
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(18)
    p.paragraph_format.space_after = Pt(6)
    p.paragraph_format.line_spacing = 1.1
    p.paragraph_format.keep_with_next = True
    run = p.add_run(sample)
    run.bold = True
    run.font.size = Pt(12)
    run.font.color.rgb = RGBColor.from_string("214D3D")
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    border = OxmlElement("w:pBdr")
    for edge in ("top", "left", "bottom", "right"):
        line = OxmlElement("w:" + edge)
        for key, value in (("val", "single"), ("sz", "8"), ("space", "6"), ("color", "316A53")):
            line.set(qn("w:" + key), value)
        border.append(line)
    p._p.get_or_add_pPr().append(border)
    if watermark:
        _docx_watermark(section, credits)

    def write_runs(paragraph, runs, document=None):
        for text, kind in runs:
            if kind == "break":
                if document is not None:
                    paragraph = document.add_paragraph()
                continue
            run = paragraph.add_run(text)
            run.font.color.rgb = RGBColor.from_string(COLORS[kind])
            if kind == "standard":
                run.font.name = devanagari_font
                fonts = run._r.get_or_add_rPr().rFonts
                fonts.set(qn("w:cs"), devanagari_font)
                fonts.set(qn("w:eastAsia"), devanagari_font)
            if kind == "ipa":
                run.font.size = Pt(14)
            elif kind == "dialect":
                run.font.size = Pt(13)

    for title, content, column_count in sections:
        p = doc.add_paragraph()
        if title == "IPA":
            p.paragraph_format.page_break_before = True
        p.paragraph_format.space_before = Pt(12)
        p.paragraph_format.space_after = Pt(5)
        p.paragraph_format.keep_with_next = True
        run = p.add_run(title)
        run.bold = True
        run.font.size = Pt(15)
        run.font.color.rgb = RGBColor.from_string("214D3D" if title != "IPA" else COLORS["ipa"])

        if column_count == 1:
            write_runs(doc.add_paragraph(), content, doc)
        else:
            table = doc.add_table(rows=1, cols=2)
            table.autofit = False
            for column in table.columns:
                column.width = Inches(3.3)
                for cell in column.cells:
                    cell.width = Inches(3.3)
            table.rows[0]._tr.get_or_add_trPr().append(OxmlElement("w:tblHeader"))
            for index in range(2):
                p = table.cell(0, index).paragraphs[0]
                compact(p)
                p.add_run(f"P{index + 1}").bold = True
            for pair in content:
                cells = table.add_row().cells
                for cell, runs in zip(cells, pair):
                    write_runs(cell.paragraphs[0], runs)
    footer = section.footer.paragraphs[0]
    footer.paragraph_format.space_after = Pt(0)
    footer.paragraph_format.line_spacing = Pt(1)
    table = section.footer.add_table(rows=1, cols=3, width=Inches(6.67))
    table.autofit = False
    for column, width in zip(table.columns, (3.4, 1.27, 2.0)):
        column.width = Inches(width)
        for cell in column.cells:
            cell.width = Inches(width)
            compact(cell.paragraphs[0])
    left, middle, right = table.rows[0].cells
    picture(left.paragraphs[0], _logos(credits)[0], 0.58, 0.58)
    left.paragraphs[0].add_run("     ")
    picture(left.paragraphs[0], _logos(credits)[1], 1.15, 0.58)
    footer = right.paragraphs[0]
    footer.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    footer.add_run("SPT  |  ").font.size = Pt(9)
    field = OxmlElement("w:fldSimple")
    field.set(qn("w:instr"), "PAGE")
    footer._p.append(field)
    doc.core_properties.title = f"Supplementary Preservation Transcription — {sample}"
    buffer = io.BytesIO()
    doc.save(buffer)
    embed_docx_fonts(buffer.getvalue(), path)


def embed_docx_fonts(document, path):
    """Embed the OFL-licensed fonts so Devanagari and IPA remain portable in Word."""
    from lxml import etree

    w = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
    r = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
    package = "http://schemas.openxmlformats.org/package/2006/relationships"
    content = "http://schemas.openxmlformats.org/package/2006/content-types"
    with zipfile.ZipFile(io.BytesIO(document)) as original:
        fonts = etree.fromstring(original.read("word/fontTable.xml"))
        types = etree.fromstring(original.read("[Content_Types].xml"))
        rel_path = "word/_rels/fontTable.xml.rels"
        rels = (
            etree.fromstring(original.read(rel_path))
            if rel_path in original.namelist()
            else etree.Element(f"{{{package}}}Relationships", nsmap={None: package})
        )
        if not any(item.get("Extension") == "odttf" for item in types):
            etree.SubElement(
                types,
                f"{{{content}}}Default",
                Extension="odttf",
                ContentType="application/vnd.openxmlformats-officedocument.obfuscatedFont",
            )
        additions = {}
        for index, (family, filename) in enumerate(
            (
                ("Noto Sans", "NotoSans-Regular.ttf"),
                ("Noto Sans Devanagari", "NotoSansDevanagari-Regular.ttf"),
            ),
            1,
        ):
            font = next((item for item in fonts if item.get(f"{{{w}}}name") == family), None)
            if font is None:
                font = etree.SubElement(fonts, f"{{{w}}}font", {f"{{{w}}}name": family})
            key = uuid.uuid4()
            rel_id = f"rIdAudioBridgeFont{index}"
            etree.SubElement(
                font,
                f"{{{w}}}embedRegular",
                {
                    f"{{{r}}}id": rel_id,
                    f"{{{w}}}fontKey": "{" + str(key).upper() + "}",
                },
            )
            target = f"fonts/spt-{index}.odttf"
            etree.SubElement(
                rels, f"{{{package}}}Relationship", Id=rel_id, Type=r + "/font", Target=target
            )
            data = bytearray((ASSETS / "fonts" / filename).read_bytes())
            mask = key.bytes[::-1]
            for offset in range(32):
                data[offset] ^= mask[offset % 16]
            additions["word/" + target] = bytes(data)

        def serialize(root):
            return etree.tostring(root, xml_declaration=True, encoding="UTF-8", standalone=True)

        replacements = {
            "word/fontTable.xml": serialize(fonts),
            "[Content_Types].xml": serialize(types),
            rel_path: serialize(rels),
        }
        with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as output:
            for item in original.infolist():
                output.writestr(item, replacements.pop(item.filename, original.read(item.filename)))
            for name, data in {**replacements, **additions}.items():
                output.writestr(name, data)


def register_fonts():
    global _FONTS_REGISTERED
    if _FONTS_REGISTERED:
        return
    from PySide6.QtGui import QFontDatabase

    for name in ("NotoSans-Regular.ttf", "NotoSansDevanagari-Regular.ttf"):
        if QFontDatabase.addApplicationFont(str(ASSETS / "fonts" / name)) < 0:
            raise ValueError(f"Could not load bundled font {name}.")
    _FONTS_REGISTERED = True


def write_pdf(path, sample, sections, credits, watermark=True):
    from PySide6.QtCore import QMarginsF, QRectF, QSizeF, Qt
    from PySide6.QtGui import (
        QColor,
        QFont,
        QFontDatabase,
        QImage,
        QPageLayout,
        QPageSize,
        QPainter,
        QPdfWriter,
        QTextDocument,
    )

    register_fonts()
    writer = QPdfWriter(str(path))
    writer.setTitle(f"Supplementary Preservation Transcription - {sample}")
    writer.setCreator("AudioBridge")
    writer.setResolution(96)
    writer.setPageSize(QPageSize(QPageSize.PageSizeId.A4))
    writer.setPageMargins(QMarginsF(20, 18, 20, 18), QPageLayout.Unit.Millimeter)
    doc = QTextDocument()
    font = QFont()
    font.setFamilies(["Noto Sans", "Noto Sans Devanagari"])
    font.setPointSize(15)
    doc.setDefaultFont(font)
    escape = html.escape
    use_nirmala = any(name.casefold() == "nirmala ui" for name in QFontDatabase.families())

    logos = [_faded_image(_logo_image(logo), 0.78) for logo in _logos(credits)]
    parts = [
        '<p style="text-align:center; margin:4px 0; color:#214d3d; font-size:14pt">'
        f"<b>{escape(credits['institution'])}</b></p>"
        '<p style="text-align:center; margin:4px 0; color:#214d3d; font-size:20pt; font-weight:700">'
        "<b>Supplementary Preservation Transcription (SPT)</b></p>"
    ]
    for line in _credit_lines(credits):
        content = "".join(f"<b>{escape(text)}</b>" if bold else escape(text) for text, bold in line)
        parts.append(f'<p style="margin:2px 0; color:#45584e; font-size:10pt">{content}</p>')
    parts.append('<p style="margin:0; font-size:12pt">&nbsp;</p>')
    parts.append(
        '<table width="100%" border="1" cellspacing="0" cellpadding="5"><tr>'
        '<td align="center" valign="middle" height="32">'
        f'<span style="color:#214d3d; font-size:12pt"><b>{escape(sample)}</b></span>'
        "</td></tr></table>"
    )

    def render_runs(runs):
        return "".join(
            f'<span style="{("font-family: Nirmala UI; " if use_nirmala and kind == "standard" else "")}'
            f"color:#{COLORS[kind]}; font-size:"
            f'{17 if kind == "ipa" else 15 if kind == "dialect" else 18}pt">'
            f"{escape(text).replace(chr(10), '<br>')}</span>"
            for text, kind in runs
        )

    for title, content, column_count in sections:
        color = COLORS["ipa"] if title == "IPA" else "214D3D"
        parts.append(
            f'<h2 style="color:#{color}; font-size:15pt; margin-top:16px; margin-bottom:6px">{title}</h2>'
        )
        if column_count == 1:
            paragraphs, current = [], []
            for run in content:
                if run[1] == "break":
                    paragraphs.append(current)
                    current = []
                else:
                    current.append(run)
            paragraphs.append(current)
            for paragraph in paragraphs:
                parts.append(
                    '<p style="margin:8px 0; line-height:160%; color:#18251f">'
                    f"{render_runs(paragraph)}</p>"
                )
        else:
            parts.append('<table width="100%" cellspacing="0" cellpadding="4"><tr>')
            for index in range(2):
                parts.append(
                    '<td width="50%" valign="top">'
                    f'<span style="color:#{color}"><b>P{index + 1}</b></span></td>'
                )
            parts.append("</tr>")
            for pair in content:
                parts.append("<tr>")
                for runs in pair:
                    parts.append(
                        '<td width="50%" valign="top"><p style="line-height:160%; margin:4px 0">'
                        f"{render_runs(runs)}</p></td>"
                    )
                parts.append("</tr>")
            parts.append("</table>")
    doc.setHtml("".join(parts))
    # Mark speaker headings as table headers for multi-page dialogue exports.
    from PySide6.QtGui import QTextFormat, QTextTable

    for title, _, _ in sections:
        if title == "IPA":
            cursor = doc.find("IPA")
            if not cursor.isNull():
                block_format = cursor.blockFormat()
                block_format.setPageBreakPolicy(QTextFormat.PageBreakFlag.PageBreak_AlwaysBefore)
                cursor.setBlockFormat(block_format)

    for frame in doc.rootFrame().childFrames():
        if isinstance(frame, QTextTable) and frame.rows() > 1 and frame.columns() == 2:
            table_format = frame.format()
            table_format.setHeaderRowCount(1)
            frame.setFormat(table_format)
    size = writer.pageLayout().paintRectPixels(96).size()
    body_height = size.height() - 72
    watermark_image = _watermark_image(credits) if watermark else QImage()
    doc.setPageSize(QSizeF(size.width(), body_height))
    painter = QPainter(writer)
    try:
        for page in range(doc.pageCount()):
            if page and not writer.newPage():
                raise OSError("Could not create PDF page.")
            painter.save()
            painter.setClipRect(QRectF(0, 0, size.width(), body_height))
            if not watermark_image.isNull():
                scale = 250 / max(watermark_image.width(), watermark_image.height())
                width, height = watermark_image.width() * scale, watermark_image.height() * scale
                painter.drawImage(
                    QRectF((size.width() - width) / 2, (body_height - height) / 2, width, height),
                    watermark_image,
                )
            painter.translate(0, -page * body_height)
            doc.drawContents(painter, QRectF(0, page * body_height, size.width(), body_height))
            painter.restore()
            painter.setPen(QColor("#52695e"))
            painter.setFont(QFont("Noto Sans", 9))
            for index, (image, bounds) in enumerate(zip(logos, ((54, 54), (105, 54)))):
                if image.isNull():
                    continue
                scale = min(bounds[0] / image.width(), bounds[1] / image.height())
                width, height = image.width() * scale, image.height() * scale
                x = 0 if index == 0 else 65
                painter.drawImage(QRectF(x, body_height + (64 - height) / 2, width, height), image)
            painter.drawText(
                QRectF(0, body_height + 3, size.width(), 60),
                Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
                f"SPT  |  {page + 1}",
            )
    finally:
        painter.end()


def export_sample(
    source,
    destination,
    selected,
    credits=None,
    formats=("docx", "pdf"),
    sentence_marks=True,
    watermark=True,
    ipa_marks=False,
):
    source, destination = Path(source), Path(destination)
    credits = {**DEFAULT_CREDITS, **(credits or {})}
    sections = document_sections(read_tiers(source), selected, sentence_marks, ipa_marks)
    if not formats or any(fmt not in ("docx", "pdf") for fmt in formats):
        raise ValueError("Choose DOCX, PDF, or both.")
    targets = [destination / f"{source.stem}.{fmt}" for fmt in dict.fromkeys(formats)]
    if any(path.exists() for path in targets):
        raise FileExistsError("An output with this sample name already exists.")
    destination.mkdir(parents=True, exist_ok=True)
    created = []
    try:
        with tempfile.TemporaryDirectory() as folder:
            for target in targets:
                temp = Path(folder) / target.name
                writer = write_docx if target.suffix == ".docx" else write_pdf
                writer(temp, source.stem, sections, credits, watermark)
                with temp.open("rb") as src, target.open("xb") as out:
                    created.append(target)
                    shutil.copyfileobj(src, out)
    except Exception:
        for path in created:
            path.unlink(missing_ok=True)
        raise
    return targets

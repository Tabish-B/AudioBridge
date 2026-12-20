"""Conservative, reviewable Hindi pronunciation predictions from Devanagari."""

import json
import re
import unicodedata
from pathlib import Path

VOWELS = dict(zip("अआइईउऊएऐओऔऋ", ("ə", "aː", "ɪ", "iː", "ʊ", "uː", "eː", "ɛː", "oː", "ɔː", "rɪ")))
MATRAS = dict(zip("ािीुूेैोौृ", ("aː", "ɪ", "iː", "ʊ", "uː", "eː", "ɛː", "oː", "ɔː", "rɪ")))
CONSONANTS = dict(
    zip(
        "कखगघङचछजझञटठडढणतथदधनपफबभमयरलवशषसह",
        (
            "k",
            "kʰ",
            "ɡ",
            "ɡʱ",
            "ŋ",
            "tʃ",
            "tʃʰ",
            "dʒ",
            "dʒʱ",
            "ɲ",
            "ʈ",
            "ʈʰ",
            "ɖ",
            "ɖʱ",
            "ɳ",
            "t̪",
            "t̪ʰ",
            "d̪",
            "d̪ʱ",
            "n",
            "p",
            "pʰ",
            "b",
            "bʱ",
            "m",
            "j",
            "ɾ",
            "l",
            "ʋ",
            "ʃ",
            "ʂ",
            "s",
            "ɦ",
        ),
    )
)
NUKTA = {"क": "q", "ख": "x", "ग": "ɣ", "ज": "z", "ड": "ɽ", "ढ": "ɽʱ", "फ": "f", "य": "ʒ"}
WORD = re.compile(r"[\u0900-\u097f\ua8e0-\ua8ff\u200c\u200d]+")
PROFILES = ("Standard Hindi", "Custom dialect")
# Broad reference pronunciations. Every entry still requires researcher review.
HINDI_REFERENCE = {
    "पानी": "paːniː",
    "किताब": "kɪt̪aːb",
    "कमल": "kəməl",
    "सड़क": "səɽək",
    "फ़िल्म": "fɪlm",
    "घर": "ɡʱəɾ",
    "नाम": "naːm",
    "भारत": "bʱaːɾət̪",
    "हिंदी": "ɦɪn̪d̪iː",
    "भाषा": "bʱaːʂaː",
    "दिन": "d̪ɪn",
    "रात": "ɾaːt̪",
    "आप": "aːp",
    "है": "ɦɛː",
    "हैं": "ɦɛ̃ː",
    "और": "ɔːɾ",
    "एक": "eːk",
    "दो": "d̪oː",
    "क्या": "kjaː",
    "नमस्ते": "nəməst̪eː",
    "भारतवर्ष": "bʱaːɾət̪ʋəɾʂ",
}


def valid_profile(name):
    return isinstance(name, str) and bool(name.strip()) and not name.startswith("_")


def normalize_word(word):
    return unicodedata.normalize("NFC", word.strip())


def predict_word(word, overrides=None):
    """Return a broad Hindi prediction and reasons for extra review."""
    overrides = overrides or {}
    consonants = {**CONSONANTS, **overrides.get("consonants", {})}
    nukta = {**NUKTA, **overrides.get("nukta", {})}
    text = unicodedata.normalize("NFD", word)
    units = []
    warnings = []
    i = 0
    while i < len(text):
        char = text[i]
        if char in consonants:
            sound = consonants[char]
            i += 1
            if i < len(text) and text[i] == "़":
                sound = nukta.get(char, "")
                if not sound:
                    warnings.append("Unmapped nukta combination")
                    sound = "�"
                i += 1
            if i < len(text) and text[i] == "्":
                units.append([sound, ""])
                i += 1
            elif i < len(text) and text[i] in MATRAS:
                units.append([sound, MATRAS[text[i]]])
                i += 1
            else:
                units.append([sound, "ə"])
        elif char in VOWELS:
            units.append(["", VOWELS[char]])
            i += 1
        elif char in "ंँ":
            units.append(["", "̃" if char == "ँ" else "N"])
            i += 1
        elif char == "ः":
            units.append(["ɦ", ""])
            warnings.append("Visarga pronunciation varies")
            i += 1
        elif char in "\u200c\u200d":
            i += 1
        else:
            warnings.append(f"Unsupported character U+{ord(char):04X}")
            units.append(["�", ""])
            i += 1

    # Hindi final schwa deletion and a limited medial CəCV heuristic.
    if units and units[-1][0] and units[-1][1] == "ə" and len(units) > 1:
        units[-1][1] = ""
    for j in range(len(units) - 2, 0, -1):
        if (
            units[j][0]
            and units[j][1] == "ə"
            and units[j - 1][1]
            and units[j + 1][0]
            and units[j + 1][1] not in ("", "N", "̃")
        ):
            units[j][1] = ""
            warnings.append("Check medial schwa")
    output = []
    for j, (consonant, vowel) in enumerate(units):
        if vowel == "N":
            following = units[j + 1][0] if j + 1 < len(units) else ""
            nasal = next(
                (
                    n
                    for group, n in (
                        (("k", "ɡ", "x", "q"), "ŋ"),
                        (("tʃ", "dʒ"), "ɲ"),
                        (("ʈ", "ɖ"), "ɳ"),
                        (("p", "b", "f"), "m"),
                        (("t̪", "d̪"), "n"),
                    )
                    if following.startswith(group)
                ),
                "",
            )
            output.append(nasal or "̃")
            if not nasal:
                warnings.append("Check nasalization")
        else:
            output.append(consonant + vowel)
    return "".join(output), tuple(dict.fromkeys(warnings))


class PronunciationStore:
    """User-owned, profile-specific pronunciations explicitly saved by a reviewer."""

    def __init__(self, path=None):
        self.path = Path(path) if path else Path.home() / ".audiobridge" / "pronunciations.json"
        self.entries = {}
        if self.path.exists():
            data = json.loads(self.path.read_text(encoding="utf-8"))
            if not isinstance(data, dict):
                raise ValueError("Invalid pronunciation dictionary.")
            self.entries = data

    def lookup(self, profile, word):
        value = self.entries.get(profile, {}).get(normalize_word(word), [])
        return value if isinstance(value, list) else []

    def profiles(self):
        extra = sorted(
            name for name in self.entries if name != "_mappings" and name not in PROFILES
        )
        return (*PROFILES, *extra)

    def mappings(self, profile):
        return self.entries.get("_mappings", {}).get(profile, {})

    def write(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self.path.with_suffix(".tmp")
        temporary.write_text(
            json.dumps(self.entries, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        temporary.replace(self.path)

    def replace(self, data):
        if not isinstance(data, dict):
            raise ValueError("Dictionary must be a JSON object.")
        for profile, entries in data.items():
            if profile == "_mappings":
                if not isinstance(entries, dict):
                    raise ValueError("Invalid mappings.")
                for name, mapping in entries.items():
                    if not valid_profile(name) or not isinstance(mapping, dict):
                        raise ValueError("Invalid mapping profile.")
                    for kind, values in mapping.items():
                        if kind not in ("consonants", "nukta") or not isinstance(values, dict):
                            raise ValueError("Use consonants or nukta mappings.")
                        if any(
                            key not in CONSONANTS or not isinstance(value, str) or not value.strip()
                            for key, value in values.items()
                        ):
                            raise ValueError(
                                "Mapping keys must be base consonants with nonempty IPA values."
                            )
                continue
            if not valid_profile(profile) or not isinstance(entries, dict):
                raise ValueError("Invalid pronunciation profile.")
            for word, values in entries.items():
                if (
                    not isinstance(word, str)
                    or not is_word(word)
                    or not isinstance(values, list)
                    or not values
                ):
                    raise ValueError("Each word needs a list of pronunciations.")
                if any(
                    not isinstance(value, str) or not value.strip() or "�" in value
                    for value in values
                ):
                    raise ValueError("Invalid IPA pronunciation.")
        normalized = {
            profile: (
                {normalize_word(word): values for word, values in entries.items()}
                if profile != "_mappings"
                else entries
            )
            for profile, entries in data.items()
        }
        old = self.entries
        self.entries = normalized
        try:
            self.write()
        except OSError:
            self.entries = old
            raise

    def save(self, profile, word, ipa):
        word, ipa = normalize_word(word), ipa.strip()
        if not valid_profile(profile) or not is_word(word) or not ipa or "�" in ipa:
            raise ValueError("Enter a valid word and its reviewed IPA.")
        self.entries.setdefault(profile, {})[word] = [ipa]
        self.write()


def inspect_spelling(word):
    """Explain unsupported or unusual orthographic sequences without classifying dialects."""
    text = unicodedata.normalize("NFD", word)
    reasons = []
    previous = ""
    for char in text:
        if char == "़" and previous not in CONSONANTS:
            reasons.append("Nukta is not attached to a recognized consonant")
        elif char in MATRAS and previous not in CONSONANTS and previous != "़":
            reasons.append("Vowel sign in an unusual position")
        elif char == "्" and previous not in CONSONANTS and previous != "़":
            reasons.append("Virama in an unusual position")
        elif char not in (CONSONANTS.keys() | VOWELS.keys() | MATRAS.keys() | set("़्ंँः\u200c\u200d")):
            reasons.append(f"Unsupported character U+{ord(char):04X}")
        if char in "ंँः" and (not previous or previous in "ंँः्"):
            reasons.append("Nasal or breath sign in an unusual position")
        if char == "़" and previous in CONSONANTS and previous not in NUKTA:
            reasons.append("Nukta combination has no default pronunciation")
        if char in "\u200c\u200d" and previous != "्":
            reasons.append("Joiner outside a virama sequence")
        previous = char
    return tuple(dict.fromkeys(reasons))


def is_review_token(token):
    """Include mixed-script words, numbers and orphan marks for manual review."""
    return any(unicodedata.category(c)[0] in "LMN" for c in token)


def convert_word(word, profile, store):
    if not is_word(word):
        return "", "Needs review", "Non-Devanagari text, number or unattached mark"
    spelling = inspect_spelling(word)
    entries = store.lookup(profile, word)
    if len(entries) == 1:
        return entries[0], "Verified", "; ".join(spelling)
    if spelling:
        return entries[0] if entries else predict_word(word)[0], "Needs review", "; ".join(spelling)
    if len(entries) > 1:
        return entries[0], "Needs review", "Multiple dictionary pronunciations"
    if profile != "Standard Hindi":
        mappings = store.mappings(profile)
        if mappings:
            ipa, warnings = predict_word(word, mappings)
            return (
                ipa,
                "Needs review",
                "Custom mapping with Hindi schwa rules; verify against audio. "
                + "; ".join(warnings),
            )
        return "", "Needs review", "No verified dialect pronunciation"
    reference = HINDI_REFERENCE.get(normalize_word(word)) if not store.mappings(profile) else None
    if reference:
        return reference, "Reference", "Broad Hindi reference; verify against the recording"
    ipa, warnings = predict_word(word, store.mappings(profile))
    reason = "; ".join(("Word outside the reference dictionary", *warnings))
    return ipa, "Needs review", reason


def tokenize(text):
    """Preserve separators while exposing other scripts and numbers for review."""
    tokens = []
    previous = None
    for char in text:
        devanagari = "\u0900" <= char <= "\u097f" or "\ua8e0" <= char <= "\ua8ff"
        category = unicodedata.category(char)[0]
        if devanagari and category in "LM":
            kind = "devanagari"
        elif char in "\u200c\u200d" and previous == "devanagari":
            kind = "devanagari"
        elif category in "LMN":
            kind = "other_text"
        else:
            kind = "separator"
        if kind == previous:
            tokens[-1] += char
        else:
            tokens.append(char)
        previous = kind
    return tokens


def is_word(token):
    return bool(
        WORD.fullmatch(token) and any(unicodedata.category(c).startswith("L") for c in token)
    )

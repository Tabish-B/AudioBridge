"""Common ELAN tier names used across recordings."""

ALIASES = (
    ("devanagari script", "orthographic", "orthography", "devanagari"),
    ("ipa",),
    ("dialect specific", "dialect script", "nonstandard devanagari", "non standard devanagari"),
)


def normalized(name):
    return " ".join(name.casefold().replace("_", " ").replace("-", " ").split())


def source_index(tiers):
    return next((i for i, tier in enumerate(tiers) if normalized(tier["id"]) in ALIASES[0]), 0)


def resolve_names(tiers, selected):
    """Prefer explicit names and only substitute unambiguous aliases within this file."""
    result = []
    for name, aliases in zip(selected, ALIASES):
        if name and name not in tiers and normalized(name) in aliases:
            matches = [key for key in tiers if normalized(key) in aliases]
            if len(matches) == 1:
                name = matches[0]
        result.append(name)
    return result

"""Coffee variant checks used by the archived pilot and retail trials."""

import re

DECAF = r"\b(?:decaf\w*|deca|dek)\b"
DECAF_EXCLUSION = re.compile(rf"\b(?:non[\s‐‑–-]+|not\s+(?:actually\s+)?){DECAF}")

CAFFEINE_EXCLUSION = re.compile(
    r"\b(?:non[\s‐‑–-]+|(?:no|not|never|without|doesn['’]t|don['’]t|isn['’]t|aren['’]t) "
    r"(?:actually )?(?:(?:contain|use|made (?:from|with)|include|using|containing) )?"
    r"(?:any )?(?:(?:regular|fully) )?)caffeinated\b"
)
CAFFEINATED_CLAIM = re.compile(
    r"\b(?:contains?|uses?|made (?:from|with)|(?:is|are))\s+(?:(?:regular|fully)\s+)?caffeinated\b|"
    r"(?:^|[.;]\s*)(?:(?:regular|fully)\s+)?caffeinated(?:\s+coffee)?(?:\s+(?:capsules?|pods?))?(?=\s*(?:[.;]|$))"
)


def decaf_conflict(name, description):
    return (
        DECAF_EXCLUSION.search(name + " " + description)
        or re.search(r"\bcaffeinated\b", CAFFEINE_EXCLUSION.sub(" ", name))
        or CAFFEINATED_CLAIM.search(CAFFEINE_EXCLUSION.sub(" ", description))
    )


def pack_text(text):
    # Normalise a retailer's "10s" unit before parsing multipliers.
    text = re.sub(r"(?<!\d)(\d{1,3})['’]?s(?=\b|x\s*\d)", r"\1 pods ", text)
    text = re.sub(r"\b(\d+)\s*(?:pcs|pk)\b", r"\1 pods", text)
    text = re.sub(
        r"\b(?:twin|double|triple|multi)[ -]?(?:packs?|sleeves?|boxes?)\b", "two boxes", text
    )
    text = re.sub(r"\bsleeves\b", "boxes", text)
    return re.sub(r"\bpacks(?=\s+of\b)", "boxes", text)

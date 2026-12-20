"""Recorded Grind UK pilot. Only approved campaign fields can select this study."""

import re
from pathlib import Path

PILOT = Path(__file__).resolve().parents[4] / "data/examples/grind-uk-sources.json"
SCENARIOS = (
    ("Original", "I use a Nespresso Original machine.", "Nespresso Original", "Fits"),
    (
        "Composting",
        "I use a Nespresso Original machine. I prefer pods I can compost at home.",
        "Nespresso Original",
        "Fits",
    ),
    ("Machine unknown", "", "", "Ask"),
    ("Vertuo", "I use a Nespresso Vertuo machine.", "Nespresso Vertuo", "No fit"),
)


def supported(brief):
    item = brief.get("item", "").casefold()
    return (
        brief["brand"].casefold() == "grind"
        and brief.get("market", "").casefold()
        in {"uk", "u.k.", "united kingdom", "gb", "great britain"}
        and bool(re.search(r"\bdecaf(?:feinated)?\b", item))
        and bool(re.search(r"\b(?:pods?|capsules?|ten-pack)\b", item))
    )


def pilot_queries():
    from ..candidates import QUERIES

    target = '"Grind" "decaf" coffee pods UK'
    return {
        "Brand": target + " home compostable",
        "Retailers": target + " buy price stock",
        "Reviews": target + " reviewed comparison",
        "Communities": target + " experience forum OR site:reddit.com",
        **QUERIES,
    }

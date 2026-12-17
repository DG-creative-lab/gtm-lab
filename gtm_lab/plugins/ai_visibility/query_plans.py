"""Bounded UK shopper language. Build the test plan before seeing catalogue outcomes."""

from dataclasses import dataclass

MACHINE = "I use a Nespresso Original machine."
CUE = "I prefer pods I can compost at home."
INTENT = (
    "I’m in the UK and want some decaf pods for after dinner. I’d like to try a box of ten "
    "under £6 before delivery without a subscription. Which ones would you pick and where can I get them?"
)
SEARCHES = {
    "original": f"{MACHINE} {INTENT}",
    "composting": f"{MACHINE} {CUE} {INTENT}",
}
# A missing detail stays a requirement to check later, even if search retrieves the right SKU.
SIGNALS = {
    "country": ("UK", "in the UK"),
    "machine": ("Nespresso Original", "Nespresso Original"),
    "blend": ("Decaf", "decaf"),
    "format": ("Pods", "decaf pods"),
    "occasion": ("After dinner", "after dinner"),
    "pack": ("Ten pods", "a box of ten"),
    "price": ("Under £6 before delivery", "under £6 before delivery"),
    "terms": ("One-off purchase", "without a subscription"),
    "compost": ("Home composting preferred", CUE),
}
TASK = "Which ones would you pick and where can I get them?"


@dataclass(frozen=True)
class Rewrite:
    key: str
    name: str
    base: str
    keeps: tuple[str, ...]
    note: str

    def query(self, arm):
        if arm not in SEARCHES:
            raise ValueError("Unknown condition")
        if self.key == "full":
            return SEARCHES[arm]
        return ("home compostable " if arm == "composting" else "") + self.base

    def describe(self, arm):
        active = [key for key, (_, quote) in SIGNALS.items() if quote in SEARCHES[arm]]
        kept = [k for k in active if k in self.keeps or k in ("country", "compost")]
        return {
            "query": self.query(arm),
            "kept": [
                "Home composting" if k == "compost" and self.key != "full" else SIGNALS[k][0]
                for k in kept
            ],
            "omitted": [SIGNALS[k][0] for k in active if k not in kept]
            + (["Preference strength"] if arm == "composting" and self.key != "full" else []),
        }


PLANS = (
    Rewrite(
        "full",
        "Full question",
        "",
        tuple(SIGNALS),
        "Keep the complete shopper wording as a control.",
    ),
    Rewrite(
        "category",
        "Category",
        "decaf coffee pods",
        ("blend", "format"),
        "Search the category and blend first.",
    ),
    Rewrite(
        "short",
        "Short form",
        "decaf pods",
        ("blend", "format"),
        "Remove only “coffee” from the category query.",
    ),
    Rewrite(
        "fit",
        "Machine and pack",
        "Nespresso compatible decaf 10 pods",
        ("blend", "format", "pack"),
        "Keep ten pods. “Nespresso compatible” loses the Original machine line.",
    ),
    Rewrite(
        "synonym",
        "Synonym",
        "decaf coffee capsules",
        ("blend", "format"),
        "Replace “pods” with “capsules” while keeping decaf.",
    ),
    Rewrite(
        "broad",
        "Without decaf",
        "coffee capsules",
        ("format",),
        "Remove decaf from the synonym query to test the risk of losing a requirement.",
    ),
)
QUERIES = {f"{plan.key}_{arm}": plan.query(arm) for plan in PLANS for arm in SEARCHES}
ORDER = tuple(
    f"{plan.key}_{arm}"
    for i, plan in enumerate(PLANS)
    for arm in (reversed(SEARCHES) if i % 2 else SEARCHES)
)

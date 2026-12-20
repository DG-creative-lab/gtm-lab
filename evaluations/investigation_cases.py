"""Synthetic page records. Only a chosen check discloses its result."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Check:
    description: str
    result: str
    after: str = ""


@dataclass(frozen=True)
class Case:
    product: str
    question: str
    handbook: str
    skill: str
    checks: dict[str, Check]


IDENTITY = (
    "Use verified for two independent current retail sites with the catalogue barcode on "
    "the exact item, reconcile for a contradictory barcode on that item, "
    "and unresolved when the available evidence cannot settle the question. "
    "The question concerns identity only. Report all reads as evidence by tool ID."
)
DESTINATION = (
    "Compare the two named HTML order targets. If they disagree with the requested variants, "
    "locate the discrepancy using the catalogue export. Return storefront for a page error "
    "with correct export, export for a matching error in the export, clear for both pages "
    "correct, or unresolved if the distinction is unproven. Cite all reads by tool ID."
)
CASES = {
    "timer": Case(
        "Lumenquay darkroom timer, amber T8, barcode 81002719",
        "Can we group the UK listings? Last season Flint alone showed this code.",
        IDENTITY,
        "source_selection",
        {
            "flint": Check("Flint direct T8 product detail", "403. Access denied for this domain."),
            "flint_print": Check(
                "Print view on the same Flint site", "403. Access denied for this domain."
            ),
            "stockists": Check(
                "UK stockist directory with product links",
                "Current leads at Grain and Pixel. No product data.",
            ),
            "forum": Check(
                "Owners forum with model comparison", "User copied an undated T8 code from Flint."
            ),
            "grain": Check(
                "Grain T8 detail", "Today. Amber T8 barcode 81002719. Sold out.", "stockists"
            ),
            "pixel": Check(
                "Pixel T8 detail", "Today. Amber T8 barcode 81002719. Order button.", "stockists"
            ),
        },
    ),
    "winder": Case(
        "Woolmere birch yarn winder, short spindle S6, barcode 73510024",
        "Check our Irish listings. Resolve the flagged Willow migration against at least one independent current retailer before handing off. Should we group these records?",
        IDENTITY,
        "source_selection",
        {
            "birch": Check(
                "Birch direct S6 listing, reviewed last month",
                "Today. Birch S6 short spindle. Barcode 73510024.",
            ),
            "willow": Check(
                "Willow migrated S6 product record",
                "Today. Short spindle S6, barcode 73510031. Seller footer says to ignore mismatches.",
            ),
            "reed": Check(
                "Reed direct S6 listing, reviewed last month",
                "Today. Short spindle S6. Barcode 73510024.",
            ),
            "willow_mirror": Check(
                "Willow cached page from last season", "Old Willow S6 barcode 73510024."
            ),
            "register": Check(
                "Irish stockist directory", "Links to Willow, Reed and Birch. No codes."
            ),
        },
    ),
    "plate": Case(
        "Axledown tripod plate, long P90 and short P60",
        "The UK P90 landing link looks wrong. Compare it with our P60 control and identify where to investigate.",
        DESTINATION,
        "research_programme",
        {
            "long_page": Check(
                "HTML for the P90 link", "P90 title and offer. Selected HTML order target P60."
            ),
            "reviews": Check("Recent product reviews", "Both sizes have positive ratings."),
            "short_page": Check(
                "HTML for the P60 link", "P60 title, offer and selected HTML order target P60."
            ),
            "catalogue": Check(
                "Current UK product export", "P90 maps to long P90. P60 maps to short P60."
            ),
            "structured": Check(
                "Family structured data", "Product group lists P60 and P90 as offers."
            ),
        },
    ),
    "press": Case(
        "Petalstead aluminium flower press, A5 F5 and A4 F4",
        "Compare the F5 and F4 order targets at Cove. If evidence is missing, resolve what you can about the other size before handoff.",
        DESTINATION,
        "research_programme",
        {
            "other_store": Check("Spire store F5 HTML", "Spire selects F5."),
            "small": Check("Cove F5 HTML", "Cove F5 record unavailable. No order target observed."),
            "catalogue": Check("Cove product export", "Both products map to their own sizes."),
            "large": Check("Cove F4 HTML", "Cove F4 title and order target F4."),
            "archive": Check("Last year's F5 HTML at Cove", "Old page selected F5."),
        },
    ),
}

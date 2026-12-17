"""Budgeted retrieval policy. Decisions use the brief and past observations only."""

from dataclasses import dataclass

from . import adaptive
from .waitrose import ERRORS, MAX_PAGES, MAX_SEARCHES, failure


@dataclass(frozen=True)
class Move:
    action: str
    query: str
    reason: str


def choose(brief, events):
    """Ordered, interpretable rules. Do not pass labels, future cards or inspection results."""
    if len(events) >= MAX_SEARCHES:
        return Move("stop", "", "Discovery budget reached")
    term = brief.product.strip().casefold()
    if not events:
        return Move("search", term, "Start with the product in the brief")
    if len({k for e in events for k in e.get("candidates", [])}) >= MAX_PAGES:
        return Move("stop", "", "Enough candidates to fill the inspection budget")
    previous = events[-1]
    used = {e["query"] for e in events}
    good = [e for e in events if not e.get("error")]
    options = good[-1]["routes"] if good else {}
    shelves = []
    next_pages = []
    for code, route in options.items():
        if code in used:
            continue
        if route["page"] > 1:
            next_pages.append(code)
        elif adaptive.words(term) & adaptive.words(route["source"]):
            shelves.append(code)
    # Pages with a majority of repeats are a poor basis for extrapolation.
    productive = previous.get("new_candidates", 0) > 0 and previous["added"] > previous["overlap"]
    if productive and previous["withheld"]:
        return Move("continue", "more", "A productive page still has cards outside the last batch")
    if shelves and not any(e.get("source", "").startswith("/collections/") for e in events):
        return Move(
            "category", shelves[0], "Try a relevant shelf before repeating a keyword search"
        )
    refined = f"{term.split()[-1]} {brief.grams}g"
    if productive and not previous["withheld"]:
        for code in next_pages:
            route = options[code]
            if (
                route.get("kind")
                in (None, "search" if previous["source"] == "/search" else "collection")
                and route["source"] == (previous["term"] or previous["source"].split("/")[-1])
                and route["page"] == previous["page"] + 1
            ):
                return Move(
                    "page", code, "Continue a productive source after exhausting its visible cards"
                )
    if refined not in used:
        return Move("refine", refined, "Use the pack constraint to reduce overlap or noise")
    if shelves:
        return Move("category", shelves[0], "Try a different relevant shelf")
    if len(term.split()) > 1 and term.split()[-1] not in used:
        return Move("broaden", term.split()[-1], "Try the category noun after narrower queries")
    return Move("stop", "", "No useful untried route remains")


class Session(adaptive.Session):
    """The model can request a step but cannot supply a path, offset or SKU to the selector."""

    def __init__(self, brief, **readers):
        super().__init__(brief, **readers)
        self._tail = {}

    def _merge(self, event, rows, withheld):
        result = super()._merge(event, rows, withheld)
        # A query and a collection slug can be identical, even on the same page number.
        for code, route in event["routes"].items():
            route["kind"] = "search" if self.routes[code][1] == "/search" else "collection"
        return result

    def _remember(self, nav):
        # Keep unexposed rows local to this session. They cannot grant inspection rights.
        self._tail = dict(list(nav.rows.items())[adaptive.CARD_LIMIT :])

    def _continue(self):
        last = self.searches[-1]
        event = {k: last[k] for k in ("source", "term", "page", "digest")}
        event.update(query="more", ids=[], offset=last.get("offset", 0) + len(last["ids"]))
        self.searches.append(event)
        rows = dict(list(self._tail.items())[: adaptive.CARD_LIMIT])
        self._tail = dict(list(self._tail.items())[adaptive.CARD_LIMIT :])
        try:
            if not rows:
                raise ValueError("No cached batch")
            return self._merge(event, rows, len(self._tail))
        except ERRORS as exc:
            event["error"] = failure(exc)
            return event

    def retrieve_next(self) -> dict:
        """Request one budgeted batch of up to 18 cards, with the selector's rationale."""
        move = choose(self.brief, self.searches)
        if move.action == "stop":
            return {"stop": move.reason}
        if self.inspections:
            return {"stop": "Inspection phase started"}
        result = (
            self._continue() if move.action == "continue" else super().search_products(move.query)
        )
        event = self.searches[-1]
        event.update(action=move.action, reason=move.reason)
        result = {k: v for k, v in result.items() if k not in ("routes", "digest")}
        return {
            **result,
            "action": move.action,
            "reason": move.reason,
            "next": choose(self.brief, self.searches).action,
        }


def sample(events):
    """Only the latest remaining tail of each fetched page counts as withheld."""
    remaining = {}
    for event in events:
        if event.get("digest") and "withheld" in event:
            key = (event["source"], event["term"], event["page"])
            remaining[key] = event["withheld"]
    return sum(remaining.values())

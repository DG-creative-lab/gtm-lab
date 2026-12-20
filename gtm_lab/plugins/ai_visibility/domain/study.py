"""A campaign snapshot and its eligible observations."""

from gtm_lab.campaigns.brief import Campaign

from ..discovery import Board, initial, supported
from ..merchant import initial as merchant_reference
from .observation import Capture


class Study:
    def __init__(
        self,
        campaign: Campaign,
        prior_revision=None,
        *,
        discovery=None,
        merchant=None,
        project=None,
        decisions=None,
        experiments=None,
    ):
        self.project = project
        self.experiments = experiments or []
        self.decisions = decisions or []
        self.merchant = (merchant or merchant_reference()) if supported(campaign.brief) else None
        self.board = Board.model_validate_json(discovery) if discovery else initial(campaign.brief)
        self.stored_stamp = self.board.stamp if discovery else None
        if discovery and supported(campaign.brief):
            # Supplement pre-resolution research rows only. Operator findings always win.
            seeds = {p.url: p.finding for p in initial(campaign.brief).pages}
            pages = []
            for page in self.board.pages:
                f = page.finding
                if (
                    f
                    and f.reviewer == "Research"
                    and not f.variants
                    and page.url in seeds
                    and page.origin == "UK research"
                    and seeds[page.url].variants
                ):
                    page = page.model_copy(update={"finding": seeds[page.url]})
                elif (
                    f
                    and f.reviewer == "Research"
                    and not f.one_off_price
                    and (seed := seeds.get(page.url))
                    and seed.one_off_price
                    and f.one_off in (None, True)
                    and f == seed.model_copy(update={"one_off": f.one_off, "one_off_price": ""})
                ):
                    page = page.model_copy(update={"finding": seed})
                pages.append(page)
            self.board = self.board.model_copy(update={"pages": pages})
        self.data = campaign
        self.revision = campaign.revision
        self.prior_revision = prior_revision
        values = campaign.model_dump(mode="json")
        self.knowledge = {
            k: values[k] for k in ("brief", "profiles", "sources", "as_of", "documents")
        }
        self.plan = values["plan"]

    def case_for(self, case):
        if not case:
            return self.data.default_case
        if case not in self.data.profiles:
            raise ValueError("Unknown shopper for this campaign")
        return case

    def context(self, case):
        return {
            "brief": self.data.brief,
            "shopper": self.data.profiles[case].label,
            "as_of": self.knowledge["as_of"],
            "reference_material": self.knowledge["documents"],
            **(
                {
                    "workspace_reference": self.data.library.summary(),
                    "commercial_policy": self.data.library.policies,
                }
                if self.data.library
                else {}
            ),
        }

    def review(self, capture: Capture):
        slot = self.plan.get(capture.slot)
        if not slot or slot["prompt"] != capture.prompt:
            raise ValueError("Capture does not match the planned prompt")
        label = capture.review.label
        expected = self.data.profiles[slot["case"]].expected
        if label == "verified" and expected != "Fits":
            raise ValueError("A verified endorsement requires a matching shopper")
        if label in ("excluded", "incompatible") and expected != "No fit":
            raise ValueError("This label requires an excluded shopper")
        return {
            **capture.model_dump(mode="json"),
            **slot,
            "origin": "operator",
            "revision": self.revision,
        }

    def indexed(self, entries):
        indexed = {}
        for row in entries:
            if (
                row.get("origin") != "operator"
                or not row.get("revision")
                or row["revision"] not in (self.revision, self.prior_revision)
            ):
                continue
            key = row["slot"]
            if (
                key not in self.plan
                or row["prompt"] != self.plan[key]["prompt"]
                or (key in indexed and indexed[key] != row)
            ):
                raise ValueError("Conflicting capture")
            indexed[key] = row
        return indexed

    def facts(self, depth, edited):
        primary = self.data.proposed if edited else self.data.current
        if not primary:
            raise ValueError("Supply both versions of the wording first")
        if not 0 <= depth <= len(self.data.evidence):
            raise ValueError("Unknown evidence depth")
        return [primary, *self.data.evidence[:depth]]

    def packet(self, case, depth, edited):
        # A trial gets only the shopper description and visible words, never the answer key.
        return {
            "profile": self.data.profiles[case].label,
            "facts": [f.text for f in self.facts(depth, edited)],
        }

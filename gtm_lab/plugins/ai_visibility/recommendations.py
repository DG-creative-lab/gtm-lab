"""Read-only comparison of planned consumer answers, frozen at review time."""

import json
import re
from collections import defaultdict
from hashlib import sha256
from itertools import pairwise
from urllib.parse import urlsplit

from .collection import Line
from .commerce.links import offer_destinations
from .discovery import canonical, supported
from .feedback import destination, reconcile
from .identity import listings
from .merchant_pages import DARK, HOUSE
from .pilots.pod_identity import eligible
from .pilots.pod_identity import match as match_offer
from .planning import QUEUE

# Bump whenever the calculation or interpretation of a comparison changes.
COMPARISON_ALGORITHM = "cross-platform-recommendations-v6"


def _card(text, quote):
    """Read only an adjacent shopping-card byline, never a free-form transcript."""
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    for title, line in pairwise(lines):
        if title == quote and re.fullmatch(r"[\w &’'®.-]{1,65} · [\w.-]+\.[a-z]{2,10}", line):
            return line
    return ""


def _expand_negation(text):
    """Normalize common English negative contractions for evidence checks."""
    return re.sub(r"\b([a-z]+)n['’]t\b", r"\1 not", text, flags=re.IGNORECASE)


def _brand_disputed(quote, brand):
    """Withhold credit when an excerpt explicitly displaces or equivocates about the brand."""
    name = r"(?<!\w)" + re.escape(brand) + r"(?!\w)"
    text = _expand_negation(re.sub(r"https?://\S+", "", quote))
    before = (
        r"\b(?:no|not(?:\s+recommend(?:ing)?)?|never(?:\s+recommend(?:ing)?)?|avoid|exclude|excluding|without|instead of|rather than|other than)\s+(?:the\s+)?"
        + name
    )
    after = (
        name
        + r"(?:\s+[\w'-]+){0,3}\s+(?:(?:is|are|was|were)\s+)?(?:not recommended|not (?:a|my|the) recommendation|excluded|ruled out|instead of which)\b"
    )
    alternative = r"(?:\bor\s+" + name + r"|" + name + r"(?:\s+[\w'-]+){0,3}\s+or\b)"
    # Check the full target clause before shortening product titles at “for”.
    # A negative predicate about a separate alternative must not deny the target.
    target_clause = re.split(
        r"\b(?:instead of|rather than)\b", text, maxsplit=1, flags=re.IGNORECASE
    )[0]
    denial = name + (
        r"(?:[^;.!?\n]|\.(?<=\d\.)(?=\d))*\b(?:not\s+(?:(?:highly|generally|at all)\s+)?recommended|"
        r"no\s+longer\s+recommended|never\s+recommended|should\s+be\s+avoided|"
        r"must\s+be\s+avoided|not\s+worth\s+(?:trying|buying)|"
        r"not\s+(?:a|the|my)\s+(?:good\s+)?(?:choice|recommendation))\b"
    )
    return bool(
        re.search(before + "|" + after + "|" + alternative, text, re.IGNORECASE)
        or re.search(denial, target_clause, re.IGNORECASE)
    )


def _brand_product_title(quote, brand):
    """Require an explicit brand-and-product title, not a contextual mention or seller label.

    This intentionally leaves prose and unsupported formats unresolved. A reviewed
    excerpt can be narrowed to the product title without changing the saved answer.
    """
    text = re.sub(r"https?://\S+", "", quote).strip().strip("*_")
    # Merchant title segments and pack separators are not sentence boundaries.
    text = re.sub(r"\s*\|\s*", " ", text).removesuffix("…")
    text = re.sub(r",\s*(?=\d+\s+pods?\b)", " ", text, flags=re.IGNORECASE)
    # An alternative can follow an affirmative product; assess only the named pick.
    text = re.split(r"\b(?:instead of|rather than)\b", text, maxsplit=1, flags=re.IGNORECASE)[
        0
    ].strip()
    # Compatibility applies to the identified product, not to the manufacturer.
    text = re.split(r"\s+for\s+", text, maxsplit=1, flags=re.IGNORECASE)[0].strip()
    pattern = (
        r"^\s*(?:\d+[.)]\s*)?(?:(?:i\s+)?recommend\s+|(?:try|choose|pick)\s+)?"
        r"(?:the\s+)?" + re.escape(brand) + r"(?:\s*:\s*|\s+[-–—]\s+|\s+)(.+?)\s*[.!]?\s*$"
    )
    match = re.fullmatch(pattern, text, re.IGNORECASE)
    if not match:
        return False
    product = match.group(1).strip()
    # These words signal prose, an alternative or an equipment claim rather than
    # an unambiguous product title. Do not infer a product identity from them.
    if re.search(
        r"\b(?:i|we|you|they|he|she|it|is|are|was|were|recommend|recommends|"
        r"choose|pick|compatible|suitable|works?|fits?|instead|rather|or|"
        r"no|not|never|avoid|exclud(?:e|ed|ing)|reject(?:ed|ing)?|declin(?:e|ed|ing))\b",
        _expand_negation(product),
        re.IGNORECASE,
    ):
        return False
    if product.count("(") != product.count(")") or re.search(r"\)[^(]*\(", product):
        return False
    return bool(re.fullmatch(r"[\w][\w\s&'’®./+()–—-]{0,119}", product))


def _session(setup):
    """Use only unambiguous affirmative sign-in observations."""
    setup = _expand_negation(setup)
    found = set()
    for match in re.finditer(r"\bsigned[- ](in|out)\b", setup, re.IGNORECASE):
        prefix = setup[max(0, match.start() - 45) : match.start()]
        clause = re.split(r"[.;:!?\n]", prefix)[-1]
        if re.search(r"\b(?:not|never|neither|nor)\b[^.;:!?]*$", clause, re.IGNORECASE):
            continue
        suffix = setup[match.end() : match.end() + 40]
        if re.search(r"\b(?:maybe|possibly|perhaps|uncertain|unsure)\b", clause, re.IGNORECASE):
            continue
        if re.match(r"\s*\?", suffix) or re.match(
            r"\s*(?:[,–-]|\()\s*(?:not (?:sure|certain)|unknown|uncertain|unsure)\b",
            suffix,
            re.IGNORECASE,
        ):
            continue
        if re.match(r"\s+(?:was |is )?(?:not|never)\b", suffix, re.IGNORECASE):
            continue
        found.add("signed " + match.group(1).lower())
    return next(iter(found)) if len(found) == 1 else "uncontrolled"


def _linked_box(quote, url, brand):
    """A short box label needs the exact corresponding Grind selector."""
    if brand.casefold() != "grind" or url not in (HOUSE, DARK):
        return False
    # Only credit a self-contained title, not a title followed by unknown prose.
    title = quote.strip().removesuffix(".")
    blend = "house" if url == HOUSE else "dark"
    return bool(
        re.fullmatch(
            rf"10 pod box \({blend} decaf\)"
            r"(?:\s+at £\d+(?:\.\d{2})? for 10 direct from grind|\ngrind\.co\.uk · grind\.co\.uk)?",
            title,
            re.IGNORECASE,
        )
    ) and not re.search(
        r"\b(?:not|never|avoid|instead|rather|or)\b", _expand_negation(quote), re.IGNORECASE
    )


def _product(line, text, brand):
    quote = line["quote"]
    result = line["result"]
    byline = _card(text, quote)
    named = re.search(
        r"(?<!\w)" + re.escape(brand) + r"(?!\w)", re.sub(r"https?://\S+", "", quote), re.IGNORECASE
    )
    disputed = _brand_disputed(quote, brand)
    url = canonical(line["link"]) if line.get("link") else ""
    attributed = _brand_product_title(quote, brand) or _linked_box(quote, url, brand)
    # A choice between two blends of the same brand leaves the blend unknown.
    if brand.casefold() == "grind" and re.fullmatch(
        r"grind (?:house|dark) decaf or (?:house|dark) decaf", quote, re.IGNORECASE
    ):
        attributed, disputed = True, False
    target = not disputed and attributed
    issues = ["Brand recommendation is displaced or ambiguous"] if disputed else []
    if named and not attributed and not disputed:
        issues.append("Brand is not clearly attributed to the recommended product")
    displayed = ""
    if byline and url:
        label, _, domain = byline.partition(" · ")
        host = urlsplit(url).hostname or ""
        if not ("." + host).endswith("." + domain.lower()):
            issues.append("Card domain differs from the linked seller")
        if named and label.casefold().startswith(brand.casefold() + " "):
            issues.append(f"Check card attribution “{label}” against the product title and seller")
    if result["state"] in ("Conflict", "Ambiguous"):
        issues.append(result["reason"])
    if target and result["state"] == "Listing only":
        issues.append("Known listing, exact variant unresolved")
    # A card price belongs to its displayed merchant, not automatically to the inline link.
    if target and url:
        for part in text.split(quote)[1:]:
            shown = re.match(r"\s*£(\d+\.\d\d)\s*\n([^\n]{1,50})\n", part)
            if not shown:
                continue
            displayed = "£" + shown[1]
            seller = shown[2].strip()
            if seller == "& more prices":
                following = part[shown.end() :].splitlines()
                seller = following[0].removesuffix("& more").strip() if following else ""
            if re.fullmatch(r"[\w &'’.-]{1,40}", seller) and re.search(r"[A-Za-z]", seller):
                displayed += " · " + seller
            for offer in result["candidates"]:
                if (
                    offer["url"].rstrip("/") == url.rstrip("/")
                    and offer["price"]
                    and offer["price"] != "£" + shown[1]
                ):
                    issues.append(
                        f"Displayed £{shown[1]} vs {offer['label']} {offer['price']} in the catalogue. Check sellers separately"
                    )
            break
    return {
        "name": quote[:160],
        "byline": byline,
        "displayed": displayed,
        "rank": line["rank"],
        "pick": line["pick"],
        "target": target,
        "identity": result["state"],
        "url": url,
        "flags": issues,
    }


def _answer(key, row, brand, current, brief, task):
    matches = row.get("matches", [])
    attributed = {
        index: _product(line, row["text"], brand)
        for index, line in enumerate(matches)
        if line["role"] == "Recommended"
    }
    if isinstance(current, list) and len(current) == len(matches):
        for index, product in attributed.items():
            now = current[index]
            if now.get("state") and now["state"] != product["identity"]:
                product["current_match"] = {
                    "state": now["state"],
                    "reason": now.get("reason", ""),
                }
    products = sorted(attributed.values(), key=lambda p: p["rank"] or 99)
    targets = [p for p in products if p["target"]]
    ranks = [p["rank"] for p in targets if p["rank"]]
    label = row["review"]["label"]
    session = _session(row.get("setup", ""))
    verified = False
    source = row.get("review", {}).get("source")
    if (
        label == "verified"
        and source
        and isinstance(current, list)
        and len(current) == len(matches)
    ):
        for index, (line, now) in enumerate(zip(matches, current, strict=True)):
            if index not in attributed or not line.get("rank") or line["rank"] > 3:
                continue
            if not attributed[index]["target"]:
                continue
            try:
                link = destination(line)
                if not link:
                    continue
                # The reviewed source and the destination must describe the
                # same current offer, including its reviewed variant aliases.
                candidates = [
                    offer
                    for offer in now.get("candidates", [])
                    if link.rstrip("/") in offer_destinations(offer)
                ]
                candidate = {**line, "result": {**now, "candidates": candidates}}
                if eligible(candidate, brief, task, source):
                    verified = True
                    break
            except (KeyError, TypeError, ValueError, ArithmeticError):
                # Older records may lack the evidence needed for verification.
                continue
    return {
        "slot": key,
        "surface": row["surface"],
        "observed": row["observed_at"],
        "session": row.get("conditions", {}).get("session", session),
        "review": label,
        "rank": min(ranks, default=None),
        "picked": any(p["pick"] for p in targets),
        "products": products,
        "verified": verified,
    }


def _tests(rows, gaps, unmatched, eligible):
    """Order checks by shopper harm, incomplete evidence and reversible next action."""
    flags = [(r, p) for r in rows for p in r["products"] if p["flags"]]
    tests = []

    def add(title, why, action, refs):
        tests.append(
            {
                "title": title,
                "hypothesis": why,
                "action": action,
                "slots": list(dict.fromkeys(refs))[:8],
            }
        )

    wrong = [r["slot"] for r in rows if r["review"] == "incompatible"]
    if wrong:
        add(
            "Check incompatible recommendations",
            "Machine requirements may be missing from the product page.",
            "Verify the exact pack and repeat the incompatible control before pursuing visibility.",
            wrong,
        )
    if gaps:
        add(
            "Complete the matched questions",
            "Unequal coverage could explain an apparent platform difference.",
            "Review the outstanding first answers with the same prompt and repeat number.",
            gaps,
        )
    if unmatched:
        add(
            "Align the questions",
            "Different wording or repetition can change the shortlist.",
            "Plan identical wording and repeat numbers on every comparison platform.",
            unmatched,
        )
    conflicts = [r["slot"] for r, p in flags if any("card attribution" in x for x in p["flags"])]
    if conflicts:
        add(
            "Check the card label",
            "A product card may attach the wrong brand to a correct destination.",
            "Compare title, brand field and seller page in fresh sessions. A consistent match would weaken this explanation.",
            conflicts,
        )
    uncertain = [r["slot"] for r, p in flags if p["target"]]
    if uncertain:
        add(
            "Verify the exact offer",
            "The link may identify a product family while leaving the variant or price unclear.",
            "Check the barcode, variant, pack size and one-off price at the linked seller. Keep the original rank.",
            uncertain,
        )
    by_repeat = defaultdict(list)
    for row in eligible:
        by_repeat[row["surface"], row["repeat"]].append(row)
    variations = []
    for group in by_repeat.values():
        visible = [r for r in group if (r["rank"] or 99) <= 3]
        absent = [r for r in group if r["review"] == "absent"]
        if visible and absent:
            variations.extend([visible[0]["slot"], absent[0]["slot"]])
    if variations:
        add(
            "Isolate the shopper preference",
            "A stated preference may bring the product onto a shortlist. Session context could also explain the change.",
            "Vary only that preference in fresh matched pairs. Compare top-three inclusion within each platform. A disappearing gap weakens the hypothesis.",
            variations,
        )
    if eligible:
        add(
            "Repeat in alternating order",
            "Account context or ordinary variation may explain differences in the shortlist.",
            "Repeat with comparable sign-in settings. Track top three, first pick and verified offer separately. Check controls for harm.",
            [r["slot"] for r in eligible],
        )
    return tests


def _current_matches(study, rows):
    """Use the shared reconciliation matcher on only the planned comparison rows."""
    if supported(study.data.brief):
        return reconcile(study, rows, study.board)["current"]
    inventory = listings(study.board)
    current = {}
    for row in rows:
        if not row.get("matches"):
            continue
        current[row["slot"]] = [
            match_offer(
                Line.model_validate({key: item[key] for key in Line.model_fields if key in item}),
                inventory,
                brand=study.data.brief["brand"],
            )
            for item in row["matches"]
        ]
    return current


def compare(study, entries, *, compact=False):
    indexed = study.indexed(entries)
    brand = study.data.brief["brand"]
    plan = {k: t for k, t in study.plan.items() if t["surface"] in QUEUE}
    current = _current_matches(study, [indexed[k] for k in plan if k in indexed])
    # Bind saved chat comparisons to exactly the plan and reviewed captures used.
    evidence = {
        "algorithm": COMPARISON_ALGORITHM,
        "project": study.project,
        "revision": study.revision,
        "plan": plan,
        "records": {k: indexed[k] for k in plan if k in indexed},
        "current_matches": {k: current[k] for k in plan if k in current},
    }
    snapshot = sha256(json.dumps(evidence, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
    surfaces = list(dict.fromkeys(t["surface"] for t in plan.values()))
    groups = defaultdict(dict)
    for key, t in plan.items():
        groups[t["case"], t["repeat"], t["prompt"]][t["surface"]] = key
    blocks = []
    gaps = []
    unmatched = []
    included = []
    for (case, repeat, prompt), keys in groups.items():
        profile = study.data.profiles[case]
        aligned = len(surfaces) >= 2 and len(keys) == len(surfaces)
        answers = []
        pending = []
        for surface, key in keys.items():
            r = indexed.get(key)
            if (
                not r
                or r.get("surface") != surface
                or r.get("case") != case
                or r.get("repeat") != repeat
            ):
                pending.append(key)
                continue
            a = _answer(key, r, brand, current.get(key), study.data.brief, plan[key])
            a["fit"] = profile.expected
            a["repeat"] = repeat
            answers.append(a)
        if not aligned:
            unmatched.extend(keys.values())
        else:
            gaps.extend(pending)
            if not pending:
                included.extend(answers)
        blocks.append(
            {
                "shopper": profile.label,
                "case": case,
                "repeat": repeat,
                "prompt": prompt,
                "fit": profile.expected,
                "aligned": aligned,
                "pending": pending,
                "answers": answers,
            }
        )
    eligible = [r for r in included if r["fit"] == "Fits"]

    def counts(rows):
        return {
            "answers": len(rows),
            "top3": sum((r["rank"] or 99) <= 3 for r in rows),
            "picks": sum(r["picked"] for r in rows),
            "verified": sum(r["verified"] for r in rows),
            "unresolved": sum(r["rank"] is None and r["review"] != "absent" for r in rows),
        }

    total = counts(eligible)
    stats = [
        dict(surface=s, **counts([r for r in eligible if r["surface"] == s])) for s in surfaces
    ]
    reviewed = sum(len(b["answers"]) for b in blocks)
    tests = _tests([r for b in blocks for r in b["answers"]], gaps, unmatched, eligible)
    dataset = study.data.brief.get("dataset", "")
    synthetic = bool(re.search(r"\b(synthetic|fictional|simulated)\b", dataset, re.IGNORECASE))
    evidence = "Synthetic dataset" if synthetic else "Operator-reviewed platform answers"
    summary = f"{reviewed} of {len(plan)} planned answers reviewed. "
    if eligible:
        summary += (
            f"Of {len(eligible)} matched answers for suitable shoppers, {total['top3']} placed {brand} in the top three, "
            f"{total['picks']} named it as first pick and {total['verified']} included a verified offer."
        )
    elif len(surfaces) < 2:
        summary += "Plan the same question on at least two consumer platforms."
    else:
        summary += "No complete matched set for suitable shoppers yet. Missing answers are unknown."
    warning = ""
    if study.data.replication:
        warning = "Includes matched reviews regardless of protocol deviations. Use the replication report for confidence estimates. "
        summary = warning + summary
    if synthetic:
        summary = evidence + ". " + summary
    result = {
        "snapshot": snapshot,
        "brand": brand,
        "evidence": evidence,
        "reviewed": reviewed,
        "planned": len(plan),
        "matched": len(included),
        "total": total,
        "platforms": stats,
        "blocks": blocks,
        "tests": tests,
        "limits": warning
        + "Compare like sessions and repeat before drawing conclusions. A visible name does not establish the variant or offer. Controls and incomplete sets stay outside totals.",
    }
    if compact:
        # Keep the model payload bounded for large campaigns. Totals always use the full ledger.
        result["blocks"] = blocks[:8]
        for b in result["blocks"]:
            b["prompt"] = b["prompt"][:400]
            for a in b["answers"]:
                a["products"] = [p for p in a["products"] if (p["rank"] or 99) <= 3 or p["pick"]]
        result["omitted"] = len(blocks) - len(result["blocks"])
    return {"title": "Cross-platform recommendations", "answer": summary, "comparison": result}

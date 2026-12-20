"""Resolve only the current campaign's inputs. Reference material cannot approve scope."""

from dataclasses import dataclass

from gtm_lab.campaigns.brief import Campaign
from gtm_lab.knowledge_base.library import normal
from gtm_lab.knowledge_base.references import Document

# Only explicit business facts are eligible for prefill. Keep URLs, platform
# permissions, shopper prompts and fit decisions out of document suggestions.
FIELDS = ("brand", "item", "market", "goal", "audience", "behaviour", "demographics")
ALIASES = {"product": "item", "objective": "goal", "behavior": "behaviour", "platform": "platforms"}
PUBLIC = ("brand", "item", "market")
ORIGINAL = "Original campaign request"


def labels(text):
    for line in text.splitlines():
        key, sep, value = line.replace("**", "").lstrip(" -#*").partition(":")
        key = key.strip().casefold()
        if sep and value.strip():
            yield ALIASES.get(key, key), value.strip()


@dataclass(frozen=True)
class Suggestions:
    values: dict[str, str]
    sources: dict[str, str]
    warnings: list[str]
    matches: dict[str, str]


def suggestions(fields: dict[str, str], documents: list[Document]) -> Suggestions:
    """Resolve agreement without choosing by document order or combining unrelated products."""
    options = {key: {} for key in FIELDS}
    warnings = []
    identity = {k: normal(fields[k]) for k in PUBLIC if fields.get(k)}
    for i, doc in enumerate(documents, 1):
        source = f"{doc.title} (document {i})"
        entries = [(key, value) for key, value in labels(doc.text) if key in FIELDS]
        conflicts = {k for k, v in entries if k in identity and normal(v) != identity[k]}
        if conflicts:
            warnings.append(
                f"{source} differs on {', '.join(sorted(conflicts))}. Check the scope before using this document."
            )
            continue
        for key, value in entries:
            options[key].setdefault(normal(value), (value, source))
    # Reject unrelated documents first, then compare all remaining candidates.
    # Do not blend the audiences or policies of two possible target products.
    ambiguous = [key for key in PUBLIC if key not in identity and len(options[key]) > 1]
    if ambiguous:
        warnings.append(
            f"Documents disagree on {', '.join(ambiguous)}. Confirm the product and market before using these notes."
        )
        return Suggestions({}, {}, warnings, {})
    values, sources, matches = {}, {}, {}
    for key, choices in options.items():
        if not choices:
            continue
        if fields.get(key):
            if set(choices) == {normal(fields[key])}:
                matches[key] = choices[normal(fields[key])][1]
            else:
                warnings.append(f"Check {key}. The brief takes precedence over conflicting notes.")
        elif len(choices) > 1:
            warnings.append(f"Documents disagree on {key}. Confirm this field.")
        else:
            value, source = next(iter(choices.values()))
            if len(value) <= (2000 if key in ("goal", "behaviour") else 140):
                values[key], sources[key] = value, source
            else:
                warnings.append(f"Summarise {key} from {source} before approval.")
    return Suggestions(values, sources, warnings, matches)


def public_subject(brief):
    """Deliberate allowlist for both follow-up search and assessment."""
    if any(not brief.get(key, "").strip() for key in PUBLIC):
        raise ValueError("Confirm the public brand, product and market first.")
    return {key: brief[key] for key in PUBLIC}


def report(campaign: Campaign):
    brief = campaign.brief
    docs = campaign.documents
    notes = suggestions(brief, docs)
    confirmed = {k: brief[k] for k in (*FIELDS, "platforms") if brief.get(k)}
    missing = [key for key in PUBLIC if key not in confirmed]
    lines = [
        "Approved brief · " + " · ".join(f"{key} = {value}" for key, value in confirmed.items())
    ]
    if campaign.library:
        lines.append(campaign.library.notes())
    lines.extend(notes.warnings)
    for key, source in notes.matches.items():
        lines.append(f"Matches {key} in {source}.")
    for key, source in notes.sources.items():
        lines.append(f"Unconfirmed {key} from {source} · {notes.values[key]}")
    if missing:
        lines.append("Confirm " + ", ".join(missing) + " in the brief before a product search.")
    else:
        lines.append(
            "Check the exact variant on the manufacturer’s page and an independent listing. Verify local price, stock and shopper fit separately."
        )
    return {
        "title": "Research scope",
        "answer": "\n".join(lines),
        "confirmed": confirmed,
        "missing": missing,
        "suggestions": notes.values,
        "document_sources": notes.sources,
        "document_matches": notes.matches,
        "warnings": notes.warnings,
        "revision": campaign.revision,
    }

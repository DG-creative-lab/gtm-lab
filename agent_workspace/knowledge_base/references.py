"""Reference documents and source claims supplied with a campaign."""

from pydantic import Field, HttpUrl, model_validator

from agent_workspace.contracts import Key, Name, Text, Value


class Source(Value):
    id: Key
    label: Name
    claim: Text
    url: HttpUrl

    @model_validator(mode="after")
    def public_url(self):
        if self.url.username or self.url.password:
            raise ValueError("Use public source links without credentials")
        return self


class Document(Value):
    title: Name
    text: str = Field(min_length=1, max_length=12000)


def check_sources(knowledge):
    sources = knowledge["sources"]
    documents = knowledge["documents"]
    claims = [s["claim"] for s in sources[:2]]
    notes = [d["title"] + " — " + d["text"][:500] for d in documents[:3]]
    return {
        "title": "Campaign evidence",
        "answer": "\n\n".join(claims + notes)
        or "No supporting material supplied. Add a product source or policy to the brief.",
        "sources": sources,
    }

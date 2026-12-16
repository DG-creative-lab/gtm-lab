"""Restrict previous turns to the same chat, plugin revision, model and route."""


def recall(history, *, key, version, model, route, name, origin):
    recent = (
        [
            {
                "question": r["question"]["text"],
                "case": r["question"]["case"],
                "answer": r["result"].get("commentary", r["result"]["report"].get("answer", ""))[
                    :700
                ],
            }
            for r in history
            if r["id"] != key
            and r["result"]
            and r["result"].get("report")
            and r["result"].get("plugin") == version
            and r["result"].get("route") == route
            and r["result"].get("model") == name
        ][:4]
        if model and route
        else []
    )
    previous = next(
        (
            r
            for r in history
            if r["result"]
            and r["result"].get("plugin") == version
            and r["result"]["status"] == "complete"
            and r["result"].get("origin") == origin
            and r["result"].get("model") == name
            and r["result"].get("route") == route
        ),
        None,
    )

    if not previous:
        return recent[::-1], None
    return recent[::-1], {
        "operation": previous["id"],
        "case": previous["question"]["case"],
        "last_tool": previous["result"]["events"][-1]["tool"],
    }

def infer_listing_type(query: str) -> str:
    q = query.lower()
    short_term_hints = [
        "per night",
        "nightly",
        "nights",
        "airbnb",
        "vacation rental",
        "holiday stay",
        "ferienwohnung",
        "few nights",
        "weekend stay",
        "weekend trip",
    ]
    long_term_hints = [
        "per month",
        "monthly",
        "monatlich",
        "kaltmiete",
        "warmmiete",
        "long-term",
        "yearly",
        "jahresmiete",
    ]

    if any(h in q for h in short_term_hints):
        return "short_term"
    if any(h in q for h in long_term_hints):
        return "long_term"
    return "long_term"
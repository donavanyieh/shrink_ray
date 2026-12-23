def recipient_name(first: str, last: str):
    name = " ".join(part.strip() for part in [first, last] if part.strip())
    return name

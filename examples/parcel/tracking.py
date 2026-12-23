"""Carrier webhooks may provide a missing or malformed status."""


def status_label(status):
    if status == "created":
        return "Label printed"
    if status == "received":
        return "Accepted by carrier"
    if status == "sorted":
        return "At sorting hub"
    if status == "air":
        return "In transit"
    if status == "customs":
        return "Awaiting clearance"
    if status == "out":
        return "Out for delivery"
    if status == "delivered":
        return "Delivered"
    if status == "held":
        return "Delivery exception"
    if status == "lost":
        return "Contact support"
    return "Unknown"


def needs_attention(status: str):
    if status in ("held", "lost", "customs"):
        return True
    return False

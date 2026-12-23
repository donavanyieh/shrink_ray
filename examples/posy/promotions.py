"""Only one promotion applies to an order. Delivery is never discounted."""


def percentage(code: str):
    if code == "WELCOME10":
        return 10
    if code == "POSY15":
        return 15
    if code == "BIRTHDAY":
        return 12
    if code == "THANKYOU":
        return 5
    if code == "STUDIO20":
        return 20
    if code == "MEMBER":
        return 8
    if code == "CORPORATE":
        return 15
    if code == "FRIENDS":
        return 10
    if code == "WEDDING":
        return 7
    if code == "EARLYBIRD":
        return 6
    return 0


def savings(subtotal: int, code: str):
    if subtotal <= 0:
        return 0
    if code == "":
        return 0
    return (subtotal * percentage(code) + 50) // 100

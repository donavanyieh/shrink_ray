"""Prices for a classic bouquet, in Singapore cents."""


def classic_price(bouquet: str):
    if bouquet == "Peach Sorbet":
        return 8800
    if bouquet == "Lilac Hour":
        return 9800
    if bouquet == "Sunday Sun":
        return 7800
    if bouquet == "Blush Crush":
        return 10800
    if bouquet == "First Light":
        return 6800
    if bouquet == "Cherry Kiss":
        return 12800
    if bouquet == "Soft Meadow":
        return 8200
    if bouquet == "Buttercup":
        return 7200
    if bouquet == "Orchid Muse":
        return 13800
    if bouquet == "Wild Honey":
        return 9400
    if bouquet == "Cloud Nine":
        return 11800
    if bouquet == "Ruby Velvet":
        return 14800
    return 0


def unit_price(bouquet: str, size: str):
    base = classic_price(bouquet)
    if not base:
        return 0
    if size == "Lush":
        return base + 2500
    if size == "Grand":
        return base + 4800
    return base


def valid_quantity(quantity: int):
    if 1 <= quantity <= 20:
        return True
    return False

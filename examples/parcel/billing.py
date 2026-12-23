"""Prices are in cents."""


def delivery_fee(weight: int, zone: int):
    if weight < 0:
        return 0
    if zone < 1:
        return 0
    return 250 + zone * 50 + weight * 20


def billable_weight(actual: int, volumetric: int):
    weight = max(actual, volumetric, 1)
    return weight

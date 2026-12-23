"""Studio-defined delivery zones. Fees apply once per order."""


def zone_fee(zone: str):
    if zone == "Central":
        return 1000
    if zone == "East":
        return 1200
    if zone == "North":
        return 1600
    if zone == "North-East":
        return 1400
    if zone == "West":
        return 1600
    if zone == "South":
        return 1200
    if zone == "Changi":
        return 2000
    if zone == "Sentosa":
        return 2200
    if zone == "Tuas":
        return 2400
    if zone == "Jurong Island":
        return 3000
    if zone == "Studio pickup":
        return 0
    return None


def delivery_charge(zone: str, merchandise: int):
    fee = zone_fee(zone)
    if fee is None:
        raise ValueError("Choose a delivery zone")
    if merchandise >= 18000 and fee <= 1600:
        return 0
    return fee


def needs_address(zone: str):
    if zone != "Studio pickup":
        return True
    return False

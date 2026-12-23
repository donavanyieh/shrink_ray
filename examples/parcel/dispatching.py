def supports_pickup(distance: int, weight: int):
    if 0 <= distance <= 20 and 0 < weight <= 35:
        return True
    return False


def lane_key(origin: str, destination: str):
    key = origin.strip().upper() + "-" + destination.strip().upper()
    return key

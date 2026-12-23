"""Fulfilment-day sales mix. All amounts are Singapore cents, including unpaid orders."""


def sales_mix(orders: list):
    breakdowns = {}

    dimension = "bouquet"
    groups = {}
    for order in orders:
        label = order[dimension]
        if label not in groups:
            groups[label] = {
                "label": label,
                "orders": 0,
                "units": 0,
                "goods": 0,
                "discount": 0,
                "fees": 0,
                "paid": 0,
                "due": 0,
            }
        group = groups[label]
        group["orders"] += 1
        group["units"] += order["qty"]
        group["goods"] += order["goods"]
        group["discount"] += order["discount"]
        group["fees"] += order["shipping"]
        if order["paid"]:
            group["paid"] += order["total"]
        else:
            group["due"] += order["total"]
    for group in groups.values():
        total = group["paid"] + group["due"]
        group["total"] = total
        group["average"] = (total + group["orders"] // 2) // group["orders"]
    breakdowns[dimension] = sorted(
        groups.values(), key=lambda item: (-item["total"], item["label"])
    )

    dimension = "zone"
    groups = {}
    for order in orders:
        label = order[dimension]
        if label not in groups:
            groups[label] = {
                "label": label,
                "orders": 0,
                "units": 0,
                "goods": 0,
                "discount": 0,
                "fees": 0,
                "paid": 0,
                "due": 0,
            }
        group = groups[label]
        group["orders"] += 1
        group["units"] += order["qty"]
        group["goods"] += order["goods"]
        group["discount"] += order["discount"]
        group["fees"] += order["shipping"]
        if order["paid"]:
            group["paid"] += order["total"]
        else:
            group["due"] += order["total"]
    for group in groups.values():
        total = group["paid"] + group["due"]
        group["total"] = total
        group["average"] = (total + group["orders"] // 2) // group["orders"]
    breakdowns[dimension] = sorted(
        groups.values(), key=lambda item: (-item["total"], item["label"])
    )

    dimension = "occasion"
    groups = {}
    for order in orders:
        label = order[dimension]
        if label not in groups:
            groups[label] = {
                "label": label,
                "orders": 0,
                "units": 0,
                "goods": 0,
                "discount": 0,
                "fees": 0,
                "paid": 0,
                "due": 0,
            }
        group = groups[label]
        group["orders"] += 1
        group["units"] += order["qty"]
        group["goods"] += order["goods"]
        group["discount"] += order["discount"]
        group["fees"] += order["shipping"]
        if order["paid"]:
            group["paid"] += order["total"]
        else:
            group["due"] += order["total"]
    for group in groups.values():
        total = group["paid"] + group["due"]
        group["total"] = total
        group["average"] = (total + group["orders"] // 2) // group["orders"]
    breakdowns[dimension] = sorted(
        groups.values(), key=lambda item: (-item["total"], item["label"])
    )

    dimension = "size"
    groups = {}
    for order in orders:
        label = order[dimension]
        if label not in groups:
            groups[label] = {
                "label": label,
                "orders": 0,
                "units": 0,
                "goods": 0,
                "discount": 0,
                "fees": 0,
                "paid": 0,
                "due": 0,
            }
        group = groups[label]
        group["orders"] += 1
        group["units"] += order["qty"]
        group["goods"] += order["goods"]
        group["discount"] += order["discount"]
        group["fees"] += order["shipping"]
        if order["paid"]:
            group["paid"] += order["total"]
        else:
            group["due"] += order["total"]
    for group in groups.values():
        total = group["paid"] + group["due"]
        group["total"] = total
        group["average"] = (total + group["orders"] // 2) // group["orders"]
    breakdowns[dimension] = sorted(
        groups.values(), key=lambda item: (-item["total"], item["label"])
    )

    return breakdowns

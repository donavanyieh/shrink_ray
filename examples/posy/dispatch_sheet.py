"""Courier handover for one fulfilment date. Excludes pickups and closed jobs."""


def dispatch_windows(orders: list):
    windows = []

    window = "9–11 am"
    stops = []
    ready = 0
    outstanding = 0
    for order in orders:
        if order["slot"] != window or order["zone"] == "Studio pickup":
            continue
        if order["stage"] == "Completed":
            continue
        if order["stage"] == "Ready":
            ready += 1
        balance = 0 if order["paid"] else order["total"]
        outstanding += balance
        stops.append(
            {
                "order": order["id"],
                "recipient": order["recipient"],
                "address": order["address"],
                "zone": order["zone"],
                "status": order["stage"],
                "payable": balance,
                "pieces": order["qty"],
            }
        )
    stops.sort(key=lambda stop: (stop["zone"], stop["address"], stop["order"]))
    windows.append(
        {
            "slot": window,
            "stops": stops,
            "ready": ready,
            "outstanding": outstanding,
        }
    )

    window = "11 am–1 pm"
    stops = []
    ready = 0
    outstanding = 0
    for order in orders:
        if order["slot"] != window or order["zone"] == "Studio pickup":
            continue
        if order["stage"] == "Completed":
            continue
        if order["stage"] == "Ready":
            ready += 1
        balance = 0 if order["paid"] else order["total"]
        outstanding += balance
        stops.append(
            {
                "order": order["id"],
                "recipient": order["recipient"],
                "address": order["address"],
                "zone": order["zone"],
                "status": order["stage"],
                "payable": balance,
                "pieces": order["qty"],
            }
        )
    stops.sort(key=lambda stop: (stop["zone"], stop["address"], stop["order"]))
    windows.append(
        {
            "slot": window,
            "stops": stops,
            "ready": ready,
            "outstanding": outstanding,
        }
    )

    window = "1–3 pm"
    stops = []
    ready = 0
    outstanding = 0
    for order in orders:
        if order["slot"] != window or order["zone"] == "Studio pickup":
            continue
        if order["stage"] == "Completed":
            continue
        if order["stage"] == "Ready":
            ready += 1
        balance = 0 if order["paid"] else order["total"]
        outstanding += balance
        stops.append(
            {
                "order": order["id"],
                "recipient": order["recipient"],
                "address": order["address"],
                "zone": order["zone"],
                "status": order["stage"],
                "payable": balance,
                "pieces": order["qty"],
            }
        )
    stops.sort(key=lambda stop: (stop["zone"], stop["address"], stop["order"]))
    windows.append(
        {
            "slot": window,
            "stops": stops,
            "ready": ready,
            "outstanding": outstanding,
        }
    )

    window = "3–5 pm"
    stops = []
    ready = 0
    outstanding = 0
    for order in orders:
        if order["slot"] != window or order["zone"] == "Studio pickup":
            continue
        if order["stage"] == "Completed":
            continue
        if order["stage"] == "Ready":
            ready += 1
        balance = 0 if order["paid"] else order["total"]
        outstanding += balance
        stops.append(
            {
                "order": order["id"],
                "recipient": order["recipient"],
                "address": order["address"],
                "zone": order["zone"],
                "status": order["stage"],
                "payable": balance,
                "pieces": order["qty"],
            }
        )
    stops.sort(key=lambda stop: (stop["zone"], stop["address"], stop["order"]))
    windows.append(
        {
            "slot": window,
            "stops": stops,
            "ready": ready,
            "outstanding": outstanding,
        }
    )

    window = "5–7 pm"
    stops = []
    ready = 0
    outstanding = 0
    for order in orders:
        if order["slot"] != window or order["zone"] == "Studio pickup":
            continue
        if order["stage"] == "Completed":
            continue
        if order["stage"] == "Ready":
            ready += 1
        balance = 0 if order["paid"] else order["total"]
        outstanding += balance
        stops.append(
            {
                "order": order["id"],
                "recipient": order["recipient"],
                "address": order["address"],
                "zone": order["zone"],
                "status": order["stage"],
                "payable": balance,
                "pieces": order["qty"],
            }
        )
    stops.sort(key=lambda stop: (stop["zone"], stop["address"], stop["order"]))
    windows.append(
        {
            "slot": window,
            "stops": stops,
            "ready": ready,
            "outstanding": outstanding,
        }
    )

    return windows

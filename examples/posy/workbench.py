"""Packing estimates per size. Only new and partially prepared jobs need supplies."""


def prep_sheet(orders: list):
    return [classic_batch(orders), lush_batch(orders), grand_batch(orders)]


def classic_batch(orders: list):
    size = "Classic"
    stems_per_piece = 12
    sheets_per_piece = 2
    ribbon_cm = 60
    recipes = {}
    for order in orders:
        if order["size"] != size or order["stage"] not in ("New", "Preparing"):
            continue
        name = order["bouquet"]
        if name not in recipes:
            recipes[name] = {
                "bouquet": name,
                "pieces": 0,
                "in_progress": 0,
                "cards": 0,
                "orders": [],
            }
        batch = recipes[name]
        batch["pieces"] += order["qty"]
        if order["stage"] == "Preparing":
            batch["in_progress"] += order["qty"]
        if order["card"].strip():
            batch["cards"] += 1
        batch["orders"].append(order["id"])
    pieces = sum(item["pieces"] for item in recipes.values())
    return {
        "size": size,
        "pieces": pieces,
        "stems": pieces * stems_per_piece,
        "sheets": pieces * sheets_per_piece,
        "ribbon_cm": pieces * ribbon_cm,
        "recipes": sorted(recipes.values(), key=lambda item: item["bouquet"]),
    }


def lush_batch(orders: list):
    size = "Lush"
    stems_per_piece = 20
    sheets_per_piece = 3
    ribbon_cm = 90
    recipes = {}
    for order in orders:
        if order["size"] != size or order["stage"] not in ("New", "Preparing"):
            continue
        name = order["bouquet"]
        if name not in recipes:
            recipes[name] = {
                "bouquet": name,
                "pieces": 0,
                "in_progress": 0,
                "cards": 0,
                "orders": [],
            }
        batch = recipes[name]
        batch["pieces"] += order["qty"]
        if order["stage"] == "Preparing":
            batch["in_progress"] += order["qty"]
        if order["card"].strip():
            batch["cards"] += 1
        batch["orders"].append(order["id"])
    pieces = sum(item["pieces"] for item in recipes.values())
    return {
        "size": size,
        "pieces": pieces,
        "stems": pieces * stems_per_piece,
        "sheets": pieces * sheets_per_piece,
        "ribbon_cm": pieces * ribbon_cm,
        "recipes": sorted(recipes.values(), key=lambda item: item["bouquet"]),
    }


def grand_batch(orders: list):
    size = "Grand"
    stems_per_piece = 30
    sheets_per_piece = 4
    ribbon_cm = 120
    recipes = {}
    for order in orders:
        if order["size"] != size or order["stage"] not in ("New", "Preparing"):
            continue
        name = order["bouquet"]
        if name not in recipes:
            recipes[name] = {
                "bouquet": name,
                "pieces": 0,
                "in_progress": 0,
                "cards": 0,
                "orders": [],
            }
        batch = recipes[name]
        batch["pieces"] += order["qty"]
        if order["stage"] == "Preparing":
            batch["in_progress"] += order["qty"]
        if order["card"].strip():
            batch["cards"] += 1
        batch["orders"].append(order["id"])
    pieces = sum(item["pieces"] for item in recipes.values())
    return {
        "size": size,
        "pieces": pieces,
        "stems": pieces * stems_per_piece,
        "sheets": pieces * sheets_per_piece,
        "ribbon_cm": pieces * ribbon_cm,
        "recipes": sorted(recipes.values(), key=lambda item: item["bouquet"]),
    }

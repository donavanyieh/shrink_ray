"""Order and quote service. All money values are integer cents."""

import json
import sqlite3
from contextlib import contextmanager
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
import re

from dispatch_sheet import dispatch_windows
from workbench import prep_sheet
from sales import sales_mix
from arrangements import classic_price, unit_price, valid_quantity
from delivery import delivery_charge, needs_address, zone_fee
from promotions import percentage, savings

ROOT = Path(__file__).resolve().parent
CATALOG = json.loads((ROOT / "catalog.json").read_text(encoding="utf-8"))
PICKUP = "Studio pickup"
SG = timezone(timedelta(hours=8))


def now():
    return datetime.now(SG)


class Conflict(Exception):
    pass


class Studio:
    def __init__(self, path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as db:
            db.execute(
                "CREATE TABLE IF NOT EXISTS orders (id INTEGER PRIMARY KEY AUTOINCREMENT, revision INTEGER NOT NULL, data TEXT NOT NULL)"
            )
            db.execute("CREATE TABLE IF NOT EXISTS settings (name TEXT PRIMARY KEY)")
            if db.execute("INSERT OR IGNORE INTO settings VALUES ('seeded')").rowcount:
                self.seed(db)

    @contextmanager
    def connect(self):
        db = sqlite3.connect(self.path, timeout=5)
        try:
            with db:
                yield db
        finally:
            db.close()

    @staticmethod
    def price(d):
        if not isinstance(d, dict):
            raise ValueError("Expected an order")
        for key, options in [
            ("bouquet", "flowers"),
            ("size", "sizes"),
            ("zone", "zones"),
            ("code", "codes"),
        ]:
            if type(d.get(key)) is not str or d[key] not in CATALOG[options]:
                raise ValueError("Invalid " + key)
        if type(d.get("qty")) is not int or not valid_quantity(d["qty"]):
            raise ValueError("Quantity must be between 1 and 20")
        goods = unit_price(d["bouquet"], d["size"]) * d["qty"]
        discount = savings(goods, d["code"])
        shipping = delivery_charge(d["zone"], goods - discount)
        return dict(
            goods=goods,
            discount=discount,
            shipping=shipping,
            total=goods - discount + shipping,
        )

    @classmethod
    def validate(cls, raw):
        prices = cls.price(raw)
        data = {k: raw[k] for k in ("bouquet", "size", "zone", "code", "qty")}
        for k, n in [
            ("name", 80),
            ("phone", 20),
            ("recipient", 80),
            ("address", 220),
            ("note", 400),
            ("card", 300),
            ("day", 10),
            ("occasion", 40),
            ("stage", 20),
            ("slot", 20),
        ]:
            value = raw.get(k, "")
            if not isinstance(value, str) or len(value.strip()) > n:
                raise ValueError("Invalid " + k)
            data[k] = value.strip()
        if not data["name"]:
            raise ValueError("Enter the customer name")
        phone = re.sub(r"[ ()-]", "", data["phone"])
        if phone.startswith("+65"):
            phone = phone[3:]
        if not re.fullmatch("[0-9]{8}", phone):
            raise ValueError("Use an 8-digit Singapore phone number")
        data["phone"] = phone
        if needs_address(data["zone"]):
            if not data["address"] or not data["recipient"]:
                raise ValueError("Delivery requires a recipient and address")
        else:
            data["address"] = ""
            data["recipient"] = ""
        for key in ("stage", "occasion", "slot"):
            if data[key] not in CATALOG[key + "s"]:
                raise ValueError("Choose a valid " + key)
        if type(raw.get("paid")) is not bool:
            raise ValueError("Set payment status")
        data["paid"] = raw["paid"]
        day = date.fromisoformat(data["day"])
        if day.isoformat() != data["day"] or not 2000 <= day.year <= 2100:
            raise ValueError("Choose a valid fulfilment date")
        return {**data, **prices}

    @staticmethod
    def row(record):
        if not record:
            raise KeyError("Order no longer exists")
        return dict(id=record[0], revision=record[1], **json.loads(record[2]))

    def list(self):
        with self.connect() as db:
            return [
                self.row(r) for r in db.execute("SELECT * FROM orders ORDER BY id DESC")
            ]

    def read(self, key):
        with self.connect() as db:
            return self.row(
                db.execute("SELECT * FROM orders WHERE id=?", (key,)).fetchone()
            )

    def create(self, data):
        valid = self.validate(data)
        with self.connect() as db:
            key = db.execute(
                "INSERT INTO orders(revision,data) VALUES(1,?)", (json.dumps(valid),)
            ).lastrowid
            return dict(id=key, revision=1, **valid)

    def change(self, key, data, delete=False):
        if not isinstance(data, dict) or type(data.get("revision")) is not int:
            raise ValueError("Missing order revision")
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            old = self.row(
                db.execute("SELECT * FROM orders WHERE id=?", (key,)).fetchone()
            )
            if old["revision"] != data["revision"]:
                raise Conflict("This order changed elsewhere. Refresh before editing.")
            if delete:
                db.execute("DELETE FROM orders WHERE id=?", (key,))
                return {"id": key}
            valid = self.validate(data)
            db.execute(
                "UPDATE orders SET revision=revision+1,data=? WHERE id=?",
                (json.dumps(valid), key),
            )
            return dict(id=key, revision=old["revision"] + 1, **valid)

    def reports(self, day):
        date.fromisoformat(day)
        rows = [order for order in self.list() if order["day"] == day]
        return dict(
            day=day,
            prep=prep_sheet(rows),
            dispatch=dispatch_windows(rows),
            sales=sales_mix(rows),
        )

    def dashboard(self):
        return dict(
            catalog=CATALOG,
            prices={k: classic_price(k) for k in CATALOG["flowers"]},
            rates={k: percentage(k) for k in CATALOG["codes"]},
            fees={k: zone_fee(k) for k in CATALOG["zones"]},
            orders=self.list(),
            clock=now().isoformat(),
        )

    def seed(self, db):
        names = [
            "Amelia Tan",
            "Marcus Koh",
            "Priya Nair",
            "Grace Lim",
            "Daniel Ong",
            "Chloe Wong",
            "Noah Lee",
            "Hana Aziz",
            "Sofia Goh",
            "James Teo",
            "Aisha Noor",
            "Brandon Ng",
            "Jia Min",
            "Ravi Menon",
            "Sarah Chua",
            "Isabel Tan",
            "Ethan Low",
            "Naomi Chan",
        ]
        streets = [
            "12 Garden Walk, #03-01",
            "81 Fern Lane, #05-06",
            "4 Willow Crescent",
            "26 Jasmine Way, #12-04",
            "9 Orchard Grove, #06-01",
            "18 Clover Close",
        ]
        notes = [
            "Leave with reception on arrival.",
            "Please use a cream ribbon.",
            "Call five minutes before arrival.",
            "Keep the invoice separate.",
            "No lilies, please.",
            "Add a handwritten card.",
        ]
        day = now().date()
        for i, offset in enumerate(
            [0] * 12 + [1, 1, 1, 2, 2, 3, 4, 5, 6, 7, -1, -1, -1, -2, -3, -5]
        ):
            j = i % len(names)
            zone = [
                "East",
                PICKUP,
                "Central",
                "North-East",
                PICKUP,
                "West",
                "South",
                PICKUP,
                "Central",
                "East",
                PICKUP,
                "North",
            ][i % 12]
            stage = (
                [0, 1, 2, 1, 0, 2, 1, 0, 3, 2, 3, 3][i % 12]
                if offset == 0
                else (3 if offset < 0 else i % 2)
            )
            order = dict(
                name=names[j],
                phone=str(80000000 + j * 101 + 31),
                bouquet=list(CATALOG["flowers"])[i % 12],
                size=CATALOG["sizes"][[0, 1, 0, 0, 2, 0, 1][i % 7]],
                qty=2 if i in (6, 15, 25) else 1,
                stage=CATALOG["stages"][stage],
                zone=zone,
                day=str(day + timedelta(days=offset)),
                slot=CATALOG["slots"][[3, 2, 1, 3, 4, 2, 3, 4, 0, 2, 0, 1][i % 12]],
                paid=i not in (1, 4, 7, 13, 18, 19),
                code="WELCOME10" if i in (2, 10, 13) else "",
                address=streets[i % 6],
                recipient=names[(j + 5) % 18],
                note=notes[i % 6],
                card=[
                    "Thinking of you, always.",
                    "Happy birthday! Here’s to another wonderful year.",
                    "Congratulations on the new home!",
                    "",
                ][i % 4],
                occasion=CATALOG["occasions"][[1, 2, 3, 0, 5, 6, 4][i % 7]],
            )
            db.execute(
                "INSERT INTO orders VALUES(?,1,?)",
                (1048 - i, json.dumps(self.validate(order))),
            )

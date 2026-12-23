import tempfile
import unittest
from pathlib import Path

from studio import Studio, CATALOG, Conflict, PICKUP
from delivery import delivery_charge
from promotions import savings


class QuoteTests(unittest.TestCase):
    sample = dict(
        bouquet="Peach Sorbet", size="Classic", qty=2, zone="East", code="WELCOME10"
    )

    def test_live_demo(self):
        self.assertEqual(
            Studio.price(self.sample),
            dict(goods=17600, discount=1760, shipping=1200, total=17040),
        )

    def test_free_delivery_threshold_after_discount(self):
        self.assertEqual(delivery_charge("West", 17999), 1600)
        self.assertEqual(delivery_charge("West", 18000), 0)
        self.assertEqual(delivery_charge("Tuas", 20000), 2400)
        self.assertEqual(
            Studio.price(dict(self.sample, bouquet="Lilac Hour"))["shipping"], 1200
        )
        self.assertEqual(
            Studio.price(dict(self.sample, bouquet="Lilac Hour", code=""))["shipping"],
            0,
        )

    def test_rounding(self):
        self.assertEqual(savings(105, "WELCOME10"), 11)
        self.assertEqual(savings(104, "WELCOME10"), 10)
        self.assertEqual(savings(150, ""), 0)

    def test_catalog(self):
        for bouquet in CATALOG["flowers"]:
            with self.subTest(bouquet=bouquet):
                quotes = [
                    Studio.price(
                        dict(self.sample, bouquet=bouquet, size=s, zone=PICKUP)
                    )
                    for s in CATALOG["sizes"]
                ]
                self.assertGreater(quotes[0]["goods"], 0)
                self.assertEqual(
                    [q["goods"] - quotes[0]["goods"] for q in quotes], [0, 5000, 9600]
                )
                self.assertTrue(all(q["shipping"] == 0 for q in quotes))

    def test_invalid_quote(self):
        for edit in [
            dict(qty=0),
            dict(qty=21),
            dict(qty=True),
            dict(zone=""),
            dict(code="FREE"),
            dict(bouquet="Rose"),
            dict(size="Mini"),
        ]:
            with self.assertRaises(ValueError):
                Studio.price({**self.sample, **edit})


class OrderTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / "test.db"
        self.shop = Studio(self.path)
        self.draft = dict(
            self.shop.list()[0], **QuoteTests.sample, phone="+65 8000 1234", total=1
        )

    def test_persistence_and_totals(self):
        saved = self.shop.create(self.draft)
        self.assertEqual(saved["total"], 17040)
        self.assertEqual(saved["phone"], "80001234")
        reopened = Studio(self.path)
        self.assertEqual(reopened.read(saved["id"]), saved)
        self.assertEqual(len(reopened.list()), 29)
        changed = reopened.change(
            saved["id"], dict(saved, zone=PICKUP, stage="Completed")
        )
        self.assertEqual(changed["address"], "")
        self.assertEqual(changed["total"], 15840)
        self.assertEqual(self.shop.read(saved["id"])["stage"], "Completed")
        self.shop.change(saved["id"], changed, delete=True)
        with self.assertRaises(KeyError):
            reopened.read(saved["id"])

    def test_stale_revision(self):
        old = self.shop.create(self.draft)
        self.shop.change(old["id"], dict(old, paid=False))
        for delete in [True, False]:
            with self.assertRaises(Conflict):
                self.shop.change(old["id"], old, delete)
        self.assertFalse(self.shop.read(old["id"])["paid"])

    def test_validation(self):
        for edit in [
            dict(address=""),
            dict(recipient=" "),
            dict(phone="887"),
            dict(day="2026-02-30"),
            dict(stage="Lost"),
            dict(paid="false"),
        ]:
            with self.assertRaises(ValueError):
                self.shop.create({**self.draft, **edit})


if __name__ == "__main__":
    unittest.main()

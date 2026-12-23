"""Independent checks on totals, operations and grouping for a whole day."""

from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from dispatch_sheet import dispatch_windows
from sales import sales_mix
from workbench import prep_sheet
from studio import CATALOG, PICKUP, Studio


class ReportTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.shop = Studio(Path(temp.name) / "orders.db")
        self.start = self.shop.read(1048)
        self.day = self.start["day"]
        self.orders = [o for o in self.shop.list() if o["day"] == self.day]

    def test_sales_reconcile_every_dimension(self):
        report = sales_mix(self.orders)
        self.assertEqual(set(report), {"zone", "size", "bouquet", "occasion"})
        for key, rows in report.items():
            self.assertEqual(sum(r["orders"] for r in rows), len(self.orders))
            self.assertEqual(
                sum(r["total"] for r in rows), sum(o["total"] for o in self.orders)
            )
            self.assertEqual(
                rows, sorted(rows, key=lambda r: (-r["total"], r["label"]))
            )
            for row in rows:
                same = [o for o in self.orders if o[key] == row["label"]]
                self.assertEqual(row["units"], sum(o["qty"] for o in same))
                self.assertEqual(
                    row["total"], row["goods"] - row["discount"] + row["fees"]
                )
                self.assertEqual(
                    row["due"], sum(o["total"] for o in same if not o["paid"])
                )
                self.assertEqual(row["paid"] + row["due"], row["total"])

    def test_packing_estimates(self):
        for i, (stems, sheets, ribbon) in enumerate(
            [(12, 2, 60), (20, 3, 90), (30, 4, 120)]
        ):
            size = CATALOG["sizes"][i]
            jobs = [
                dict(
                    self.start,
                    id=j,
                    stage=stage,
                    size=size,
                    qty=2,
                    card="  " if j else "Hello",
                )
                for j, stage in enumerate(CATALOG["stages"])
            ]
            bucket = prep_sheet(jobs)[i]
            self.assertEqual(bucket["size"], size)
            self.assertEqual(
                (
                    bucket["pieces"],
                    bucket["stems"],
                    bucket["sheets"],
                    bucket["ribbon_cm"],
                ),
                (4, 4 * stems, 4 * sheets, 4 * ribbon),
            )
            self.assertEqual(
                bucket["recipes"],
                [
                    dict(
                        bouquet=self.start["bouquet"],
                        pieces=4,
                        in_progress=2,
                        cards=1,
                        orders=[0, 1],
                    )
                ],
            )

    def test_dispatch_excludes_pickups_and_closed(self):
        windows = dispatch_windows(self.orders)
        self.assertEqual([w["slot"] for w in windows], CATALOG["slots"])
        actual = [s["order"] for w in windows for s in w["stops"]]
        self.assertCountEqual(
            actual,
            [
                o["id"]
                for o in self.orders
                if o["zone"] != PICKUP and o["stage"] != "Completed"
            ],
        )
        for w in windows:
            self.assertEqual(
                w["ready"], sum(s["status"] == "Ready" for s in w["stops"])
            )
            self.assertEqual(w["outstanding"], sum(s["payable"] for s in w["stops"]))

    def test_empty_day(self):
        result = self.shop.reports("2000-01-01")
        self.assertFalse(any(result["sales"].values()))
        self.assertFalse(any(w["stops"] for w in result["dispatch"]))
        self.assertEqual(sum(row["pieces"] for row in result["prep"]), 0)

    def test_reports_track_real_order_changes(self):
        other = "2099-01-02"
        saved = self.shop.create(
            dict(self.start, day=other, qty=2, paid=False, stage="New")
        )

        def snapshot():
            r = self.shop.reports(other)
            return (
                sum(x["pieces"] for x in r["prep"]),
                sum(x["ready"] for x in r["dispatch"]),
                sum(x["due"] for x in r["sales"]["zone"]),
            )

        self.assertEqual(snapshot(), (2, 0, saved["total"]))
        updated = self.shop.change(saved["id"], dict(saved, paid=True, stage="Ready"))
        self.assertEqual(snapshot(), (0, 1, 0))
        self.shop.change(updated["id"], updated, delete=True)
        self.assertEqual(snapshot(), (0, 0, 0))

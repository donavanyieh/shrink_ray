import unittest
import billing
import dispatching
import tracking
import labels


class TestParcel(unittest.TestCase):
    def test_ready(self):
        self.assertEqual(tracking.status_label("out"), "Out for delivery")

    def test_surcharge(self):
        self.assertEqual(billing.delivery_fee(1, 2), 370)

    def test_hold(self):
        self.assertTrue(tracking.needs_attention("held"))

    def test_address(self):
        self.assertEqual(labels.recipient_name(" May ", "Tan"), "May Tan")

    def test_booking(self):
        self.assertEqual(dispatching.lane_key("sin", "hkg"), "SIN-HKG")
        self.assertTrue(dispatching.supports_pickup(20, 35))

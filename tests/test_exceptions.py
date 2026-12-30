from datetime import datetime, timedelta
from decimal import Decimal
from types import SimpleNamespace

from app.exceptions import (
    detect_sla_breaches,
    detect_billing_overcharges,
    detect_stalled_shipments,
    detect_orphans_and_conflicts
)


# Helper function: Create sample order
def make_order(
    order_id="ORD001",
    promised_at=None,
    cancelled=False,
    order_value="1000",
    contracted_rate="100",
    carrier="DHL",
    customer_tier="Enterprise",
    currency="USD"
):
    return SimpleNamespace(
        order_id=order_id,
        promised_at=promised_at or datetime(2026, 12, 20),
        cancelled=cancelled,
        order_value=Decimal(order_value),
        contracted_rate=Decimal(contracted_rate),
        carrier=carrier,
        customer_tier=customer_tier,
        currency=currency
    )


# Helper function: Create tracking event
def make_event(
    event_id="EVT001",
    order_id="ORD001",
    status="InTransit",
    event_time=None,
    carrier="DHL"
):
    return SimpleNamespace(
        event_id=event_id,
        order_id=order_id,
        status=status,
        event_time=event_time or datetime(2026, 12, 18),
        carrier=carrier
    )


# Helper function: Create invoice
def make_invoice(
    invoice_id="INV001",
    order_id="ORD001",
    billed_amount="150",
    currency="USD",
    invoice_date=None
):
    return SimpleNamespace(
        invoice_id=invoice_id,
        order_id=order_id,
        billed_amount=Decimal(billed_amount),
        currency=currency,
        invoice_date=invoice_date or datetime(2026, 12, 18)
    )


# Fake database for testing
class FakeDB:

    def __init__(self):
        self.records = []

    def add(self, record):
        self.records.append(record)


# TEST 1: Late delivery detection
def test_late_delivery_detected():

    db = FakeDB()

    order = make_order(
        promised_at=datetime(2026, 12, 20)
    )

    event = make_event(
        status="Delivered",
        event_time=datetime(2026, 12, 22)
    )

    count = detect_sla_breaches(
        db,
        [order],
        {"ORD001": [event]},
        datetime(2026, 12, 25)
    )

    assert count == 1
    assert db.records[0].exception_type == "SLA Breach"
    assert db.records[0].dollar_impact == Decimal("1000.00")


# TEST 2: Billing overcharge detection
def test_billing_overcharge_detected():

    db = FakeDB()

    order = make_order(
        contracted_rate="100"
    )

    invoice = make_invoice(
        billed_amount="150"
    )

    count = detect_billing_overcharges(
        db,
        [order],
        [invoice]
    )

    assert count == 1
    assert db.records[0].exception_type == "Billing Overcharge"
    assert db.records[0].dollar_impact == Decimal("50.00")


# TEST 3: Stalled shipment detection
def test_stalled_shipment_detected():

    db = FakeDB()

    now = datetime(2026, 12, 25)

    order = make_order()

    event = make_event(
        status="InTransit",
        event_time=now - timedelta(hours=72)
    )

    count = detect_stalled_shipments(
        db,
        [order],
        {"ORD001": [event]},
        now
    )

    assert count == 1
    assert db.records[0].exception_type == "Stalled Shipment"


# TEST 4: Orphan tracking detection
def test_orphan_tracking_detected():

    db = FakeDB()

    orphan_event = make_event(
        event_id="EVT999",
        order_id="ORD999"
    )

    count = detect_orphans_and_conflicts(
        db,
        [],
        [orphan_event],
        []
    )

    assert count == 1
    assert db.records[0].exception_type == "Orphan/Conflict"
    assert db.records[0].order_id == "ORD999"


# TEST 5: Cancelled shipment invoice detection
def test_cancelled_shipment_invoice_detected():

    db = FakeDB()

    order = make_order(
        cancelled=True
    )

    invoice = make_invoice(
        billed_amount="200"
    )

    count = detect_billing_overcharges(
        db,
        [order],
        [invoice]
    )

    assert count == 1
    assert db.records[0].dollar_impact == Decimal("200.00")


# TEST 6: Overdue order without tracking detection
def test_overdue_order_without_tracking_detected():

    db = FakeDB()

    now = datetime(2026, 12, 25)

    order = make_order(
        order_id="ORD002",
        promised_at=datetime(2026, 12, 20),
        order_value="2000"
    )

    count = detect_sla_breaches(
        db,
        [order],
        {},
        now
    )

    assert count == 1
    assert db.records[0].exception_type == "SLA Breach"
    assert db.records[0].order_id == "ORD002"
    assert db.records[0].dollar_impact == Decimal("2000.00")
    assert "no tracking events were found" in db.records[0].description


# TEST 7: Duplicate shipment invoice detection
def test_duplicate_invoice_detected():

    db = FakeDB()

    order = make_order()

    invoice1 = make_invoice(
        invoice_id="INV001",
        billed_amount="100",
        invoice_date=datetime(2026, 12, 18)
    )

    invoice2 = make_invoice(
        invoice_id="INV002",
        billed_amount="150",
        invoice_date=datetime(2026, 12, 19)
    )

    count = detect_billing_overcharges(
        db,
        [order],
        [invoice1, invoice2]
    )

    assert count == 1
    assert db.records[0].exception_type == "Billing Overcharge"
    assert db.records[0].dollar_impact == Decimal("150.00")
    assert "duplicate" in db.records[0].description.lower()


# TEST 8: Contradictory tracking status detection
def test_contradictory_tracking_status_detected():

    db = FakeDB()

    order = make_order()

    delivered_event = make_event(
        event_id="EVT001",
        status="Delivered",
        event_time=datetime(2026, 12, 20)
    )

    transit_event = make_event(
        event_id="EVT002",
        status="InTransit",
        event_time=datetime(2026, 12, 21)
    )

    count = detect_orphans_and_conflicts(
        db,
        [order],
        [delivered_event, transit_event],
        []
    )

    assert count == 1
    assert db.records[0].exception_type == "Orphan/Conflict"
    assert db.records[0].order_id == "ORD001"
    assert "conflict" in db.records[0].description.lower()

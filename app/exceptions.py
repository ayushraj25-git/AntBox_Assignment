
from datetime import datetime, timedelta
from decimal import Decimal

from database.database import SessionLocal
from database.models import (
    Order,
    TrackingEvent,
    Invoice,
    ExceptionRecord
)


FX_RATES = {
    "USD": Decimal("1.00"),
    "EUR": Decimal("1.10")
}

BILLING_TOLERANCE = Decimal("0.05")
STALLED_HOURS = 48


def to_usd(amount, currency):
    if currency not in FX_RATES:
        raise ValueError(f"Unsupported currency: {currency}")

    return (
        Decimal(str(amount)) * FX_RATES[currency]
    ).quantize(Decimal("0.01"))


def save_exception(
    db,
    order_id,
    exception_type,
    description,
    dollar_impact=Decimal("0.00"),
    carrier=None,
    customer_tier=None
):
    record = ExceptionRecord(
        order_id=order_id,
        exception_type=exception_type,
        description=description,
        dollar_impact=dollar_impact,
        carrier=carrier,
        customer_tier=customer_tier,
        resolved=False
    )

    db.add(record)


# 1. SLA BREACH DETECTION
def detect_sla_breaches(db, orders, tracking_by_order, now):
    count = 0

    for order in orders:

        if order.cancelled:
            continue

        events = tracking_by_order.get(order.order_id, [])

        delivered_events = [
            event for event in events
            if event.status == "Delivered"
        ]

        late_delivery = (
            bool(delivered_events)
            and max(
                event.event_time for event in delivered_events
            ) > order.promised_at
        )

        overdue_undelivered = (
            not delivered_events
            and now > order.promised_at
        )

        if late_delivery or overdue_undelivered:

            order_value_usd = to_usd(
                order.order_value,
                order.currency
            )

            if late_delivery:

                delivery_time = max(
                    event.event_time
                    for event in delivered_events
                )

                description = (
                    f"Order delivered late. "
                    f"Promised: {order.promised_at}; "
                    f"actual delivery: {delivery_time}. "
                )

            elif not events:

                description = (
                    f"Order is past its promised date but no "
                    f"tracking events were found. "
                    f"Promised: {order.promised_at}. "
                )

            else:

                latest = max(
                    events,
                    key=lambda event: event.event_time
                )

                description = (
                    f"Order is past its promised date and "
                    f"has not been delivered. "
                    f"Promised: {order.promised_at}; "
                    f"latest status: {latest.status}; "
                    f"last update: {latest.event_time}. "
                )

            description += (
                f"Customer tier: {order.customer_tier}. "
                f"Order value exposure: "
                f"${order_value_usd:.2f} USD. "
                "This is order value at risk, not an "
                "estimated contractual SLA penalty."
            )

            save_exception(
                db,
                order.order_id,
                "SLA Breach",
                description,
                order_value_usd,
                order.carrier,
                order.customer_tier
            )

            count += 1

    return count


# 2. BILLING OVERCHARGE DETECTION
def detect_billing_overcharges(db, orders, invoices):
    count = 0

    orders_by_id = {
        order.order_id: order
        for order in orders
    }

    for invoice in invoices:

        order = orders_by_id.get(invoice.order_id)

        if not order:
            continue

        billed_usd = to_usd(
            invoice.billed_amount,
            invoice.currency
        )

        contracted_usd = to_usd(
            order.contracted_rate,
            order.currency
        )

        # Invoice for cancelled shipment
        if order.cancelled:

            impact = billed_usd

            save_exception(
                db,
                order.order_id,
                "Billing Overcharge",
                (
                    f"Invoice {invoice.invoice_id} billed a "
                    f"cancelled shipment. "
                    f"Billed amount: ${billed_usd:.2f} USD."
                ),
                impact,
                order.carrier,
                order.customer_tier
            )

            count += 1
            continue

        allowed_amount = (
            contracted_usd
            * (Decimal("1.00") + BILLING_TOLERANCE)
        )

        if billed_usd > allowed_amount:

            impact = billed_usd - contracted_usd

            save_exception(
                db,
                order.order_id,
                "Billing Overcharge",
                (
                    f"Invoice {invoice.invoice_id}: "
                    f"billed ${billed_usd:.2f} USD versus "
                    f"contracted ${contracted_usd:.2f} USD. "
                    f"Allowed tolerance: 5%. "
                    f"Excess over contracted rate: "
                    f"${impact:.2f} USD."
                ),
                impact,
                order.carrier,
                order.customer_tier
            )

            count += 1

    return count


# 3. STALLED SHIPMENT DETECTION
def detect_stalled_shipments(
    db,
    orders,
    tracking_by_order,
    now
):
    count = 0

    active_statuses = {
        "PickedUp",
        "InTransit",
        "Delayed",
        "OutForDelivery"
    }

    for order in orders:

        events = tracking_by_order.get(order.order_id, [])

        if not events:
            continue

        latest = max(
            events,
            key=lambda event: event.event_time
        )

        if latest.status not in active_statuses:
            continue

        age = now - latest.event_time

        if age > timedelta(hours=STALLED_HOURS):

            hours = age.total_seconds() / 3600

            save_exception(
                db,
                order.order_id,
                "Stalled Shipment",
                (
                    f"No tracking update for {hours:.1f} hours. "
                    f"Latest status: {latest.status}; "
                    f"last update: {latest.event_time}. "
                    f"Threshold: {STALLED_HOURS} hours."
                ),
                Decimal("0.00"),
                order.carrier,
                order.customer_tier
            )

            count += 1

    return count


# 4. ORPHAN AND CONFLICT DETECTION
def detect_orphans_and_conflicts(
    db,
    orders,
    tracking,
    invoices
):
    count = 0

    valid_order_ids = {
        order.order_id
        for order in orders
    }

    # Orphan tracking events
    for event in tracking:

        if event.order_id not in valid_order_ids:

            save_exception(
                db,
                event.order_id,
                "Orphan/Conflict",
                (
                    f"Tracking event {event.event_id} references "
                    f"ERP order {event.order_id}, which does not exist."
                ),
                Decimal("0.00"),
                event.carrier
            )

            count += 1

    # Orphan invoices
    for invoice in invoices:

        if invoice.order_id not in valid_order_ids:

            impact = to_usd(
                invoice.billed_amount,
                invoice.currency
            )

            save_exception(
                db,
                invoice.order_id,
                "Orphan/Conflict",
                (
                    f"Invoice {invoice.invoice_id} references "
                    f"missing ERP order {invoice.order_id}. "
                    f"Billed amount: ${impact:.2f} USD."
                ),
                impact
            )

            count += 1

    # Cancelled orders with tracking events
    for order in orders:

        if not order.cancelled:
            continue

        events = [
            event for event in tracking
            if event.order_id == order.order_id
        ]

        if events:

            save_exception(
                db,
                order.order_id,
                "Orphan/Conflict",
                (
                    f"Cancelled ERP order has "
                    f"{len(events)} tracking events."
                ),
                Decimal("0.00"),
                order.carrier,
                order.customer_tier
            )

            count += 1

    return count


# 5. RUN ALL DETECTION FUNCTIONS
def run_detection():

    db = SessionLocal()

    try:

        # Remove previous detection results
        db.query(ExceptionRecord).delete()
        db.commit()

        orders = db.query(Order).all()
        tracking = db.query(TrackingEvent).all()
        invoices = db.query(Invoice).all()

        tracking_by_order = {}

        for event in tracking:

            tracking_by_order.setdefault(
                event.order_id, []
            ).append(event)

        now = datetime.now()

        sla_count = detect_sla_breaches(
            db,
            orders,
            tracking_by_order,
            now
        )

        billing_count = detect_billing_overcharges(
            db,
            orders,
            invoices
        )

        stalled_count = detect_stalled_shipments(
            db,
            orders,
            tracking_by_order,
            now
        )

        orphan_count = detect_orphans_and_conflicts(
            db,
            orders,
            tracking,
            invoices
        )

        db.commit()

        print("\n========== EXCEPTION REPORT ==========")

        print(f"SLA Breaches: {sla_count}")
        print(f"Billing Overcharges: {billing_count}")
        print(f"Stalled Shipments: {stalled_count}")
        print(f"Orphan/Conflict: {orphan_count}")

        print(
            "Total Exceptions:",
            sla_count
            + billing_count
            + stalled_count
            + orphan_count
        )

        print("\nDollar impact by exception type:")

        for exception_type in [
            "SLA Breach",
            "Billing Overcharge",
            "Stalled Shipment",
            "Orphan/Conflict"
        ]:

            records = db.query(ExceptionRecord).filter_by(
                exception_type=exception_type
            ).all()

            total = sum(
                (
                    Decimal(str(record.dollar_impact))
                    for record in records
                ),
                Decimal("0.00")
            )

            print(f"{exception_type}: ${total:.2f}")

        print("======================================")

    finally:
        db.close()


if __name__ == "__main__":
    run_detection()




from datetime import datetime, timedelta
from decimal import Decimal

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


def to_usd(amount, currency="USD"):
    amount = Decimal(str(amount))
    rate = FX_RATES.get(currency, Decimal("1.00"))
    return (amount * rate).quantize(Decimal("0.01"))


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
        dollar_impact=to_usd(dollar_impact),
        carrier=carrier,
        customer_tier=customer_tier,
        resolved=False
    )

    db.add(record)
    return record


# 1. SLA BREACH DETECTION
def detect_sla_breaches(db, orders, tracking_by_order, now=None):

    now = now or datetime.utcnow()
    count = 0

    for order in orders:

        if order.cancelled:
            continue

        events = tracking_by_order.get(order.order_id, [])

        delivered_events = [
            event for event in events
            if event.status == "Delivered"
        ]

        late_delivery = any(
            event.event_time > order.promised_at
            for event in delivered_events
        )

        overdue_not_delivered = (
            now > order.promised_at and not delivered_events
        )

        if late_delivery or overdue_not_delivered:

            if late_delivery:
                description = (
                    f"Order {order.order_id} was delivered after "
                    f"the promised date {order.promised_at}."
                )
            else:
                description = (
                    f"Order {order.order_id} is overdue and has not "
                    f"been delivered. no tracking events were found "
                    f"or no Delivered event was recorded."
                )

            impact = to_usd(
                order.order_value,
                order.currency
            )

            save_exception(
                db,
                order.order_id,
                "SLA Breach",
                description,
                impact,
                order.carrier,
                order.customer_tier
            )

            count += 1

    return count


# 2. BILLING OVERCHARGE DETECTION
def detect_billing_overcharges(db, orders, invoices):

    count = 0

    order_map = {
        order.order_id: order
        for order in orders
    }

    invoices_by_order = {}

    for invoice in invoices:
        invoices_by_order.setdefault(
            invoice.order_id, []
        ).append(invoice)

    for order_id, order_invoices in invoices_by_order.items():

        order = order_map.get(order_id)

        if not order:
            continue

        sorted_invoices = sorted(
            order_invoices,
            key=lambda invoice: (
                invoice.invoice_date,
                invoice.invoice_id
            )
        )

        for index, invoice in enumerate(sorted_invoices):

            billed = to_usd(
                invoice.billed_amount,
                invoice.currency
            )

            contracted = to_usd(
                order.contracted_rate,
                order.currency
            )

            # Cancelled shipment billing
            if order.cancelled:

                save_exception(
                    db,
                    order.order_id,
                    "Billing Overcharge",
                    (
                        f"Invoice {invoice.invoice_id} billed a "
                        f"cancelled shipment. Billed amount: "
                        f"${billed} USD."
                    ),
                    billed,
                    order.carrier,
                    order.customer_tier
                )

                count += 1
                continue

            # Additional invoice for the same order
            if index > 0:

                save_exception(
                    db,
                    order.order_id,
                    "Billing Overcharge",
                    (
                        f"Potential duplicate shipment billing: "
                        f"additional invoice {invoice.invoice_id} "
                        f"for order {order.order_id}. "
                        f"Billed amount: ${billed} USD. "
                        f"Manual review required."
                    ),
                    billed,
                    order.carrier,
                    order.customer_tier
                )

                count += 1
                continue

            # Normal overcharge check
            allowed_amount = (
                contracted * (Decimal("1.00") + BILLING_TOLERANCE)
            )

            if billed > allowed_amount:

                excess = billed - contracted

                save_exception(
                    db,
                    order.order_id,
                    "Billing Overcharge",
                    (
                        f"Invoice {invoice.invoice_id}: billed "
                        f"${billed} USD versus contracted "
                        f"${contracted} USD. Allowed tolerance: "
                        f"5%. Excess over contracted rate: "
                        f"${excess} USD."
                    ),
                    excess,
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
    now=None
):

    now = now or datetime.utcnow()
    count = 0

    active_statuses = {
        "PickedUp",
        "InTransit",
        "Delayed",
        "OutForDelivery"
    }

    for order in orders:

        if order.cancelled:
            continue

        events = tracking_by_order.get(order.order_id, [])

        if not events:
            continue

        latest_event = max(
            events,
            key=lambda event: event.event_time
        )

        if latest_event.status not in active_statuses:
            continue

        elapsed = now - latest_event.event_time

        if elapsed > timedelta(hours=STALLED_HOURS):

            hours = round(
                elapsed.total_seconds() / 3600,
                1
            )

            description = (
                f"Order {order.order_id} has had no tracking "
                f"update for {hours} hours. Latest status: "
                f"{latest_event.status}."
            )

            save_exception(
                db,
                order.order_id,
                "Stalled Shipment",
                description,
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
    tracking_events,
    invoices
):

    count = 0

    order_map = {
        order.order_id: order
        for order in orders
    }

    # Orphan tracking records
    for event in tracking_events:

        if event.order_id not in order_map:

            save_exception(
                db,
                event.order_id,
                "Orphan/Conflict",
                (
                    f"Tracking event {event.event_id} references "
                    f"order {event.order_id}, which does not exist "
                    f"in ERP records."
                ),
                Decimal("0.00"),
                event.carrier,
                None
            )

            count += 1

    # Orphan invoice records
    for invoice in invoices:

        if invoice.order_id not in order_map:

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
                    f"unknown order {invoice.order_id}. "
                    f"Billed amount: ${impact} USD."
                ),
                impact,
                None,
                None
            )

            count += 1

    # Cancelled orders with tracking events
    for event in tracking_events:

        order = order_map.get(event.order_id)

        if order and order.cancelled:

            save_exception(
                db,
                order.order_id,
                "Orphan/Conflict",
                (
                    f"Cancelled order {order.order_id} has "
                    f"tracking event {event.event_id} with "
                    f"status {event.status}."
                ),
                Decimal("0.00"),
                order.carrier,
                order.customer_tier
            )

            count += 1

    # Delivered followed by contradictory status
    events_by_order = {}

    for event in tracking_events:

        if event.order_id in order_map:
            events_by_order.setdefault(
                event.order_id, []
            ).append(event)

    for order_id, events in events_by_order.items():

        sorted_events = sorted(
            events,
            key=lambda event: event.event_time
        )

        delivered_event = None

        for event in sorted_events:

            if event.status == "Delivered":
                delivered_event = event
                continue

            if (
                delivered_event is not None
                and event.event_time > delivered_event.event_time
            ):

                order = order_map[order_id]

                save_exception(
                    db,
                    order_id,
                    "Orphan/Conflict",
                    (
                        f"Tracking status conflict for order "
                        f"{order_id}: Delivered was recorded at "
                        f"{delivered_event.event_time}, but later "
                        f"event {event.event_id} reported "
                        f"{event.status} at {event.event_time}."
                    ),
                    Decimal("0.00"),
                    order.carrier,
                    order.customer_tier
                )

                count += 1
                break

    return count


# RUN ALL DETECTION RULES
def run_detection(db):

    db.query(ExceptionRecord).delete()
    db.commit()

    orders = db.query(Order).all()
    tracking_events = db.query(TrackingEvent).all()
    invoices = db.query(Invoice).all()

    tracking_by_order = {}

    for event in tracking_events:
        tracking_by_order.setdefault(
            event.order_id, []
        ).append(event)

    sla_count = detect_sla_breaches(
        db,
        orders,
        tracking_by_order
    )

    billing_count = detect_billing_overcharges(
        db,
        orders,
        invoices
    )

    stalled_count = detect_stalled_shipments(
        db,
        orders,
        tracking_by_order
    )

    conflict_count = detect_orphans_and_conflicts(
        db,
        orders,
        tracking_events,
        invoices
    )

    db.commit()

    print("\n========== DETECTION SUMMARY ==========")
    print(f"SLA Breaches: {sla_count}")
    print(f"Billing Overcharges: {billing_count}")
    print(f"Stalled Shipments: {stalled_count}")
    print(f"Orphan/Conflict: {conflict_count}")
    print(
        f"Total Exceptions: "
        f"{sla_count + billing_count + stalled_count + conflict_count}"
    )


if __name__ == "__main__":

    from database.database import SessionLocal

    db = SessionLocal()

    try:
        run_detection(db)
    finally:
        db.close()



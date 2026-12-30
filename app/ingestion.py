import csv
import json
from pathlib import Path
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation

from database.database import SessionLocal
from database.models import Order, TrackingEvent, Invoice, Quarantine


BASE_DIR = Path(__file__).resolve().parent.parent
RAW_DIR = BASE_DIR / "data" / "raw"


def parse_date(value):
    formats = [
        "%Y-%m-%d",
        "%d/%m/%Y",
        "%Y-%m-%dT%H:%M:%S",
        "%Y-%m-%dT%H:%M:%S.%f",
    ]

    for date_format in formats:
        try:
            return datetime.strptime(value, date_format)
        except ValueError:
            continue

    raise ValueError(f"Unsupported date format: {value}")


def quarantine_record(db, source, record_key, payload, reason):
    record_key = str(record_key) if record_key else None

    existing = db.query(Quarantine).filter_by(
        source=source,
        record_key=record_key,
        reason=reason
    ).first()

    if existing:
        return False

    record = Quarantine(
        source=source,
        record_key=record_key,
        raw_payload=json.dumps(payload, default=str),
        reason=reason,
        quarantined_at=datetime.now(timezone.utc).replace(tzinfo=None)
    )

    db.add(record)
    db.flush()

    return True


def ingest_orders(db):
    inserted = 0
    quarantined = 0
    seen_ids = set()

    with open(RAW_DIR / "orders.csv", encoding="utf-8") as file:
        reader = csv.DictReader(file)

        for row in reader:
            order_id = row.get("order_id")

            if order_id in seen_ids:
                if quarantine_record(
                    db, "orders.csv", order_id, row,
                    "Duplicate ERP order_id"
                ):
                    quarantined += 1
                continue

            seen_ids.add(order_id)

            existing = db.query(Order).filter_by(
                order_id=order_id
            ).first()

            if existing:
                continue

            try:
                if not order_id:
                    raise ValueError("Missing order_id")

                rate = Decimal(row["contracted_rate"])
                order_value = Decimal(row["order_value"])

                if rate < 0:
                    raise ValueError("Negative contracted rate")

                if order_value < 0:
                    raise ValueError("Negative order value")

                currency = row["currency"].strip()

                if currency == "$":
                    currency = "USD"

                if currency not in ["USD", "EUR"]:
                    raise ValueError(f"Unsupported currency: {currency}")

                carrier = row.get("carrier", "").strip() or None

                order = Order(
                    order_id=order_id,
                    customer_name=row["customer_name"].strip(),
                    customer_tier=row["customer_tier"].strip(),
                    carrier=carrier,
                    promised_at=parse_date(row["promised_date"]),
                    contracted_rate=rate,
                    order_value=order_value,
                    currency=currency,
                    status=row.get("status", "Pending"),
                    cancelled=row.get("cancelled", "").lower() == "true"
                )

                db.add(order)
                db.flush()
                inserted += 1

                if not carrier:
                    if quarantine_record(
                        db, "orders.csv", order_id, row,
                        "Missing carrier code"
                    ):
                        quarantined += 1

            except (ValueError, KeyError, InvalidOperation) as error:
                if quarantine_record(
                    db, "orders.csv", order_id, row, str(error)
                ):
                    quarantined += 1

    db.commit()
    return inserted, quarantined


def ingest_tracking(db):
    inserted = 0
    quarantined = 0
    seen_ids = set()

    with open(RAW_DIR / "tracking.json", encoding="utf-8") as file:
        events = json.load(file)

    for event in events:
        event_id = event.get("event_id")

        if event_id in seen_ids:
            if quarantine_record(
                db, "tracking.json", event_id, event,
                "Duplicate tracking event_id"
            ):
                quarantined += 1
            continue

        seen_ids.add(event_id)

        existing = db.query(TrackingEvent).filter_by(
            event_id=event_id
        ).first()

        if existing:
            continue

        try:
            if not event_id:
                raise ValueError("Missing event_id")

            tracking = TrackingEvent(
                event_id=event_id,
                order_id=event["order_id"],
                status=event["status"],
                event_time=parse_date(event["event_time"]),
                carrier=event.get("carrier") or None
            )

            db.add(tracking)
            db.flush()
            inserted += 1

        except (ValueError, KeyError) as error:
            if quarantine_record(
                db, "tracking.json", event_id, event, str(error)
            ):
                quarantined += 1

    db.commit()
    return inserted, quarantined


def ingest_invoices(db):
    inserted = 0
    quarantined = 0
    seen_ids = set()

    with open(RAW_DIR / "invoices.json", encoding="utf-8") as file:
        invoices = json.load(file)

    for data in invoices:
        invoice_id = data.get("invoice_id")

        if invoice_id in seen_ids:
            if quarantine_record(
                db, "invoices.json", invoice_id, data,
                "Duplicate invoice_id"
            ):
                quarantined += 1
            continue

        seen_ids.add(invoice_id)

        existing = db.query(Invoice).filter_by(
            invoice_id=invoice_id
        ).first()

        if existing:
            continue

        try:
            if not invoice_id:
                raise ValueError("Missing invoice_id")

            amount = Decimal(data["billed_amount"])

            if amount < 0:
                raise ValueError("Negative invoice amount")

            currency = data["currency"].strip()

            if currency == "$":
                currency = "USD"

            if currency not in ["USD", "EUR"]:
                raise ValueError(f"Unsupported currency: {currency}")

            invoice = Invoice(
                invoice_id=invoice_id,
                order_id=data["order_id"],
                billed_amount=amount,
                currency=currency,
                invoice_date=parse_date(data["invoice_date"])
            )

            db.add(invoice)
            db.flush()
            inserted += 1

        except (ValueError, KeyError, InvalidOperation) as error:
            if quarantine_record(
                db, "invoices.json", invoice_id, data, str(error)
            ):
                quarantined += 1

    db.commit()
    return inserted, quarantined


def run_ingestion():
    db = SessionLocal()

    try:
        orders, order_quarantine = ingest_orders(db)
        tracking, tracking_quarantine = ingest_tracking(db)
        invoices, invoice_quarantine = ingest_invoices(db)

        print("\n========== INGESTION REPORT ==========")
        print(f"Orders inserted: {orders}")
        print(f"Tracking events inserted: {tracking}")
        print(f"Invoices inserted: {invoices}")
        print(f"Orders quarantined: {order_quarantine}")
        print(f"Tracking quarantined: {tracking_quarantine}")
        print(f"Invoices quarantined: {invoice_quarantine}")
        print("======================================")

    finally:
        db.close()


if __name__ == "__main__":
    run_ingestion()



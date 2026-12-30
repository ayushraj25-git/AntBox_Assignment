
import csv
import json
import random
from pathlib import Path
from datetime import datetime, timedelta
from decimal import Decimal


# Project paths
BASE_DIR = Path(__file__).resolve().parent.parent
RAW_DIR = BASE_DIR / "data" / "raw"

RAW_DIR.mkdir(parents=True, exist_ok=True)

random.seed(42)


CARRIERS = ["DHL", "FedEx", "UPS", "BlueDart"]
TIERS = ["Enterprise", "Standard"]

STATUSES = [
    "PickedUp",
    "InTransit",
    "OutForDelivery",
    "Delivered"
]

BASE_DATE = datetime(2026, 12, 1)


def generate_orders():
    orders = []

    for i in range(1, 61):
        order_date = BASE_DATE + timedelta(
            days=random.randint(0, 10)
        )

        promised_date = order_date + timedelta(
            days=random.randint(2, 5)
        )

        currency = random.choice(["USD", "USD", "$", "EUR"])

        rate = Decimal(random.randint(50, 500))

        # Customer order value
        order_value = Decimal(random.randint(500, 5000))

        date_format = (
            order_date.strftime("%Y-%m-%d")
            if i % 2 == 0
            else order_date.strftime("%d/%m/%Y")
        )

        carrier = random.choice(CARRIERS)

        # Missing carrier code fault
        if i % 15 == 0:
            carrier = ""

        orders.append({
            "order_id": f"ORD{i:03}",
            "customer_name": f"Customer {i}",
            "customer_tier": random.choice(TIERS),
            "carrier": carrier,
            "order_date": date_format,
            "promised_date": promised_date.strftime("%Y-%m-%d"),
            "contracted_rate": str(rate),
            "order_value": str(order_value),
            "currency": currency,
            "status": "Pending",
            "cancelled": i % 20 == 0
        })

    # Duplicate ERP row fault
    orders.append(orders[0].copy())

    with open(
        RAW_DIR / "orders.csv",
        "w",
        newline="",
        encoding="utf-8"
    ) as file:
        writer = csv.DictWriter(
            file,
            fieldnames=orders[0].keys()
        )
        writer.writeheader()
        writer.writerows(orders)

    return orders


def generate_tracking(orders):
    events = []

    for order_index, order in enumerate(orders[:60]):
        order_id = order["order_id"]

        # First 5 orders deliberately have stale tracking
        if order_index < 5:
            start = datetime(2026, 12, 20, 10, 0, 0)

            statuses = [
                "PickedUp",
                "InTransit",
                "Delayed",
                "InTransit"
            ]

        else:
            start = BASE_DATE + timedelta(
                days=random.randint(0, 10)
            )

            statuses = STATUSES

        for index, status in enumerate(statuses):
            event_time = start + timedelta(hours=index * 24)

            events.append({
                "event_id": f"EVT_{order_id}_{index}",
                "order_id": order_id,
                "status": status,
                "event_time": event_time.isoformat(),
                "carrier": order["carrier"]
            })

    # Duplicate webhook with same event ID
    events.append(events[0].copy())

    # Orphan tracking record
    events.append({
        "event_id": "EVT_ORPHAN_001",
        "order_id": "ORD999",
        "status": "InTransit",
        "event_time": "2026-12-20T10:00:00",
        "carrier": "DHL"
    })

    # Out-of-order events
    random.shuffle(events)

    with open(
        RAW_DIR / "tracking.json",
        "w",
        encoding="utf-8"
    ) as file:
        json.dump(events, file, indent=4)


def generate_invoices(orders):
    invoices = []

    for index, order in enumerate(orders[:60], start=1):
        contracted = Decimal(order["contracted_rate"])

        billed = contracted

        # Deliberate billing overcharges
        if index % 5 == 0:
            billed = contracted + Decimal("50.00")

        invoices.append({
            "invoice_id": f"INV{index:03}",
            "order_id": order["order_id"],
            "billed_amount": str(billed),
            "currency": order["currency"],
            "invoice_date": "2026-12-25"
        })

    # Duplicate invoice fault
    invoices.append(invoices[0].copy())

    # Orphan invoice fault
    invoices.append({
        "invoice_id": "INV_ORPHAN_001",
        "order_id": "ORD999",
        "billed_amount": "250.00",
        "currency": "USD",
        "invoice_date": "25/12/2026"
    })

    with open(
        RAW_DIR / "invoices.json",
        "w",
        encoding="utf-8"
    ) as file:
        json.dump(invoices, file, indent=4)


def main():
    orders = generate_orders()
    generate_tracking(orders)
    generate_invoices(orders)

    print("Messy datasets generated successfully!")
    print("ERP order rows:", len(orders))
    print("Unique ERP orders: 60")
    print("Tracking events: 242")
    print("Invoices: 62")
    print("Stalled shipments seeded: 5")
    print("Order value field added successfully!")
    print("Location:", RAW_DIR)


if __name__ == "__main__":
    main()


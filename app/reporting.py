
from decimal import Decimal
from collections import defaultdict

from database.database import SessionLocal
from database.models import ExceptionRecord


def calculate_total(records):
    return sum(
        (
            Decimal(str(record.dollar_impact or 0))
            for record in records
        ),
        Decimal("0.00")
    )


def format_money(amount):
    return f"${amount:,.2f}"


def run_reporting():

    db = SessionLocal()

    try:

        exceptions = db.query(ExceptionRecord).all()

        if not exceptions:
            print("No exceptions found. Run detection first.")
            return

        type_records = defaultdict(list)

        for record in exceptions:
            type_records[record.exception_type].append(record)

        sla_exposure = calculate_total(
            type_records["SLA Breach"]
        )

        billing_recovery = calculate_total(
            type_records["Billing Overcharge"]
        )

        orphan_exposure = calculate_total(
            type_records["Orphan/Conflict"]
        )

        stalled_exposure = calculate_total(
            type_records["Stalled Shipment"]
        )

        total_exposure = (
            sla_exposure
            + billing_recovery
            + orphan_exposure
            + stalled_exposure
        )

        print("\n========== FINANCIAL RISK REPORT ==========")

        print(
            f"Total categorized exposure: "
            f"{format_money(total_exposure)}"
        )

        print("\n--- Financial Breakdown ---")

        print(
            f"SLA order value exposure: "
            f"{format_money(sla_exposure)}"
        )

        print(
            f"Billing overcharge amount: "
            f"{format_money(billing_recovery)}"
        )

        print(
            f"Orphan invoice exposure: "
            f"{format_money(orphan_exposure)}"
        )

        print(
            f"Stalled shipment quantified amount: "
            f"{format_money(stalled_exposure)}"
        )

        print(
            "\nNote: SLA exposure represents order value, "
            "not actual contractual penalty."
        )

        print(
            "Exception categories can overlap. "
            "Do not interpret their sum as unique customer loss."
        )


        carrier_risk = defaultdict(Decimal)

        for record in exceptions:

            carrier = record.carrier or "Unknown"

            carrier_risk[carrier] += Decimal(
                str(record.dollar_impact or 0)
            )

        print("\n--- Dollar Exposure by Carrier ---")

        for carrier, amount in sorted(
            carrier_risk.items(),
            key=lambda item: item[1],
            reverse=True
        ):

            print(
                f"{carrier}: {format_money(amount)}"
            )

    
        tier_risk = defaultdict(Decimal)

        for record in exceptions:

            tier = record.customer_tier or "Unknown"

            tier_risk[tier] += Decimal(
                str(record.dollar_impact or 0)
            )

        print("\n--- Dollar Exposure by Customer Tier ---")

        for tier, amount in sorted(
            tier_risk.items(),
            key=lambda item: item[1],
            reverse=True
        ):

            print(
                f"{tier}: {format_money(amount)}"
            )

    
        print("\n--- Exception Type Breakdown ---")

        for exception_type, records in type_records.items():

            amount = calculate_total(records)

            print(
                f"{exception_type}: "
                f"{len(records)} records | "
                f"{format_money(amount)}"
            )


        print("\n--- Carrier-wise Exception Breakdown ---")

        carrier_type_risk = defaultdict(Decimal)

        for record in exceptions:

            carrier = record.carrier or "Unknown"

            key = (
                carrier,
                record.exception_type
            )

            carrier_type_risk[key] += Decimal(
                str(record.dollar_impact or 0)
            )

        for (carrier, exception_type), amount in sorted(
            carrier_type_risk.items(),
            key=lambda item: item[1],
            reverse=True
        ):

            print(
                f"{carrier} | {exception_type}: "
                f"{format_money(amount)}"
            )


        print("\n--- Top 3 Financial Fixes ---")

        recommendations = [
            (
                "SLA Breach",
                sla_exposure,
                "Prioritize overdue deliveries, especially Enterprise customers. "
                "Confirm contractual penalties with SwiftShip."
            ),
            (
                "Billing Overcharge",
                billing_recovery,
                "Audit carrier invoices, validate contracted rates, "
                "and dispute confirmed excess charges."
            ),
            (
                "Orphan/Conflict",
                orphan_exposure,
                "Investigate orphan invoices and match them against ERP records."
            ),
            (
                "Stalled Shipment",
                stalled_exposure,
                "Contact carriers and investigate shipments without updates for 48 hours."
            )
        ]

        ranked_fixes = sorted(
            recommendations,
            key=lambda item: item[1],
            reverse=True
        )

        for rank, (name, amount, action) in enumerate(
            ranked_fixes[:3],
            start=1
        ):

            print(f"\n{rank}. {name}")

            print(
                f"   Quantified exposure: "
                f"{format_money(amount)}"
            )

            print(
                f"   Recommended fix: {action}"
            )

        print("\n============================================")

    finally:
        db.close()


if __name__ == "__main__":
    run_reporting()


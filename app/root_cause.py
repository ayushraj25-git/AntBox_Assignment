from decimal import Decimal

from database.database import SessionLocal
from database.models import Order, Invoice, ExceptionRecord
from app.exceptions import to_usd


def main():
    db = SessionLocal()

    try:
        exceptions = (
            db.query(ExceptionRecord)
            .order_by(ExceptionRecord.dollar_impact.desc())
            .limit(3)
            .all()
        )

        print("\n========== TOP 3 ROOT CAUSE RECORDS ==========")

        for index, record in enumerate(exceptions, start=1):

            print(f"\n--- RECORD {index} ---")
            print("Exception:", record.exception_type)
            print("Order ID:", record.order_id)
            print("Carrier:", record.carrier)
            print("Customer tier:", record.customer_tier)
            print(
                "Dollar impact:",
                f"${Decimal(str(record.dollar_impact)):.2f}"
            )
            print("Description:", record.description)

            order = (
                db.query(Order)
                .filter_by(order_id=record.order_id)
                .first()
            )

            if order:
                print("Promised date:", order.promised_at)
                print("Order value:", order.order_value, order.currency)
                print("Contracted rate:", order.contracted_rate, order.currency)

                invoices = (
                    db.query(Invoice)
                    .filter_by(order_id=order.order_id)
                    .all()
                )

                for invoice in invoices:
                    billed_usd = to_usd(
                        invoice.billed_amount,
                        invoice.currency
                    )

                    contracted_usd = to_usd(
                        order.contracted_rate,
                        order.currency
                    )

                    print("Invoice ID:", invoice.invoice_id)
                    print("Invoice date:", invoice.invoice_date)
                    print(f"Billed amount: ${billed_usd:.2f} USD")
                    print(f"Contracted amount: ${contracted_usd:.2f} USD")

            else:
                print("No matching ERP order found.")

        print("\n==============================================")

    finally:
        db.close()


if __name__ == "__main__":
    main()
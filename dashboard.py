
import streamlit as st
import pandas as pd

from database.database import SessionLocal
from database.models import (
    Order,
    TrackingEvent,
    Invoice,
    Quarantine,
    ExceptionRecord
)


st.set_page_config(
    page_title="SwiftShip Operations Dashboard",
    page_icon="📦",
    layout="wide"
)

st.title("📦 SwiftShip Logistics")
st.subheader("Shipment Exception & Financial Risk Dashboard")



db = SessionLocal()

try:
    orders = db.query(Order).all()
    exceptions = db.query(ExceptionRecord).all()
    quarantines = db.query(Quarantine).all()
    tracking_events = (
        db.query(TrackingEvent)
        .order_by(TrackingEvent.event_time)
        .all()
    )
    invoices = db.query(Invoice).all()

finally:
    db.close()


order_df = pd.DataFrame([
    {
        "Order ID": o.order_id,
        "Customer": o.customer_name,
        "Customer Tier": o.customer_tier,
        "Carrier": o.carrier or "Unknown",
        "Promised Date": o.promised_at,
        "Status": o.status,
        "Cancelled": o.cancelled,
        "Order Value": float(o.order_value or 0),
        "Contracted Rate": float(o.contracted_rate or 0),
        "Currency": o.currency
    }
    for o in orders
])

exception_df = pd.DataFrame([
    {
        "Order ID": e.order_id or "N/A",
        "Exception Type": e.exception_type,
        "Description": e.description,
        "Dollar Impact": float(e.dollar_impact or 0),
        "Carrier": e.carrier or "Unknown",
        "Customer Tier": e.customer_tier or "Unknown",
        "Resolved": e.resolved
    }
    for e in exceptions
])

tracking_df = pd.DataFrame([
    {
        "Event ID": event.event_id,
        "Order ID": event.order_id,
        "Status": event.status,
        "Event Time": event.event_time,
        "Carrier": event.carrier or "Unknown"
    }
    for event in tracking_events
])

invoice_df = pd.DataFrame([
    {
        "Invoice ID": invoice.invoice_id,
        "Order ID": invoice.order_id,
        "Billed Amount": float(invoice.billed_amount),
        "Currency": invoice.currency,
        "Invoice Date": invoice.invoice_date
    }
    for invoice in invoices
])

quarantine_df = pd.DataFrame([
    {
        "Source": q.source,
        "Record Key": q.record_key,
        "Reason": q.reason,
        "Quarantined At": q.quarantined_at
    }
    for q in quarantines
])

total_risk = sum(
    float(e.dollar_impact or 0)
    for e in exceptions
)

sla_orders = {
    e.order_id
    for e in exceptions
    if e.exception_type == "SLA Breach" and e.order_id
}

sla_rate = (
    len(sla_orders) / len(orders) * 100
    if orders else 0
)

billing_risk = sum(
    float(e.dollar_impact or 0)
    for e in exceptions
    if e.exception_type == "Billing Overcharge"
)

col1, col2, col3, col4 = st.columns(4)

col1.metric(
    "Total Dollar Risk",
    f"${total_risk:,.2f}"
)

col2.metric(
    "SLA Breach Rate",
    f"{sla_rate:.1f}%"
)

col3.metric(
    "Billing Overcharges",
    f"${billing_risk:,.2f}"
)

col4.metric(
    "Quarantined Records",
    len(quarantines)
)

st.caption(
    "Note: Total dollar risk is recorded exposure, not confirmed financial loss. "
    "SLA impact represents affected order value, not contractual penalties. "
    "Exception categories may overlap."
)


st.divider()
st.header("Exception Filters")

if exception_df.empty:

    st.info("No exceptions found. Run exception detection first.")

else:

    carriers = sorted(exception_df["Carrier"].unique())
    tiers = sorted(exception_df["Customer Tier"].unique())
    types = sorted(exception_df["Exception Type"].unique())

    c1, c2, c3 = st.columns(3)

    with c1:
        selected_carrier = st.selectbox(
            "Carrier",
            ["All"] + carriers
        )

    with c2:
        selected_tier = st.selectbox(
            "Customer Tier",
            ["All"] + tiers
        )

    with c3:
        selected_type = st.selectbox(
            "Exception Type",
            ["All"] + types
        )

    filtered_df = exception_df.copy()

    if selected_carrier != "All":
        filtered_df = filtered_df[
            filtered_df["Carrier"] == selected_carrier
        ]

    if selected_tier != "All":
        filtered_df = filtered_df[
            filtered_df["Customer Tier"] == selected_tier
        ]

    if selected_type != "All":
        filtered_df = filtered_df[
            filtered_df["Exception Type"] == selected_type
        ]



    st.subheader("Exception Records")

    detail_df = (
        filtered_df
        .sort_values("Dollar Impact", ascending=False)
        .reset_index(drop=True)
    )

    st.dataframe(
        detail_df,
        width="stretch",
        hide_index=True
    )



    st.subheader("Exception Details")

    if not detail_df.empty:

        selected_index = st.selectbox(
            "Select Exception",
            options=list(range(len(detail_df))),
            format_func=lambda i: (
                f"{detail_df.iloc[i]['Order ID']} | "
                f"{detail_df.iloc[i]['Exception Type']} | "
                f"${detail_df.iloc[i]['Dollar Impact']:,.2f}"
            )
        )

        selected_record = detail_df.iloc[selected_index]
        selected_order = selected_record["Order ID"]

        st.write(
            "**Exception:**",
            selected_record["Exception Type"]
        )

        st.write(
            "**Dollar Impact:**",
            f"${selected_record['Dollar Impact']:,.2f}"
        )

        st.write(
            "**Description:**",
            selected_record["Description"]
        )

        st.write(
            "**Resolved:**",
            "Yes" if selected_record["Resolved"] else "No"
        )


        order = next(
            (
                o for o in orders
                if o.order_id == selected_order
            ),
            None
        )

        st.divider()

        erp_col, tracking_col, invoice_col = st.columns(3)


        with erp_col:

            st.markdown("### ERP Order Details")

            if order:

                st.write("**Order ID:**", order.order_id)
                st.write("**Customer:**", order.customer_name)
                st.write("**Tier:**", order.customer_tier)
                st.write("**Carrier:**", order.carrier or "Unknown")
                st.write("**Promised Date:**", str(order.promised_at))
                st.write(
                    "**Order Value:**",
                    f"{float(order.order_value):,.2f} {order.currency}"
                )
                st.write(
                    "**Contracted Rate:**",
                    f"{float(order.contracted_rate):,.2f} {order.currency}"
                )
                st.write("**Status:**", order.status)
                st.write("**Cancelled:**", order.cancelled)

            else:

                st.warning("No matching ERP order found.")



        with tracking_col:

            st.markdown("### Tracking Events")

            order_tracking = tracking_df[
                tracking_df["Order ID"] == selected_order
            ] if not tracking_df.empty else pd.DataFrame()

            if not order_tracking.empty:

                st.dataframe(
                    order_tracking.drop(columns=["Order ID"]),
                    width="stretch",
                    hide_index=True
                )

            else:

                st.warning("No tracking events found.")


        with invoice_col:

            st.markdown("### Invoice Details")

            order_invoices = invoice_df[
                invoice_df["Order ID"] == selected_order
            ] if not invoice_df.empty else pd.DataFrame()

            if not order_invoices.empty:

                st.dataframe(
                    order_invoices.drop(columns=["Order ID"]),
                    width="stretch",
                    hide_index=True
                )

            else:

                st.warning("No invoice records found.")

    else:

        st.info("No exceptions match the selected filters.")



st.divider()
st.header("Quarantined Records")

if quarantine_df.empty:

    st.success("No quarantined records.")

else:

    st.dataframe(
        quarantine_df,
        width="stretch",
        hide_index=True
    )



st.divider()

st.caption(
    "SwiftShip Logistics | AntBox Shipment Monitoring System"
)

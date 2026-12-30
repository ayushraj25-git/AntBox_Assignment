# SwiftShip Logistics — Shipment Exception & Financial Risk Dashboard

A Python-based logistics monitoring and financial risk dashboard built for the AntBox FDE Intern Assignment.

## Live Dashboard

[Open Live Streamlit Dashboard](https://antboxassignment-9tmyksghkes4cbbpba4e2s.streamlit.app/)

## GitHub Repository

[AntBox Assignment](https://github.com/ayushraj25-git/AntBox_Assignment)

## Project Overview

SwiftShip Logistics faces operational and financial challenges caused by shipment delays, carrier billing disputes, missing tracking updates, and inconsistent data.

This project processes ERP orders, carrier tracking events, and invoice records to identify exceptions and calculate their financial exposure.

## Key Features

- Synthetic logistics dataset with 60 orders, 241 tracking events, and 61 invoices.
- Data ingestion and normalization.
- Duplicate and invalid record quarantine.
- SLA breach detection.
- Carrier billing overcharge detection.
- Stalled shipment detection.
- Orphan and conflict detection.
- Financial risk reporting by exception type, carrier, and customer tier.
- Root-cause analysis with order and invoice references.
- Interactive Streamlit dashboard with filters and record-level details.
- Automated tests using pytest.

## Technology Stack

- Python 3.13
- Streamlit
- Pandas
- SQLAlchemy
- SQLite
- Pytest
- Git and GitHub

## Project Structure

```text
AntBox_Assignment/
├── app/
│   ├── exceptions.py
│   ├── ingestion.py
│   ├── reporting.py
│   └── root_cause.py
├── data/
│   └── raw/
├── database/
│   ├── database.py
│   ├── init_db.py
│   └── models.py
├── generator/
│   └── generate_data.py
├── tests/
│   └── test_exceptions.py
├── dashboard.py
├── antbox.db
├── requirements.txt
└── CUSTOMER_HANDOVER.md
```

## Run Locally

1. Clone the repository:

```bash
git clone https://github.com/ayushraj25-git/AntBox_Assignment.git
cd AntBox_Assignment
```

2. Create and activate a virtual environment:

```bash
python -m venv .venv
```

Windows PowerShell:

```powershell
.venv\Scripts\Activate.ps1
```

3. Install dependencies:

```bash
pip install -r requirements.txt
```

4. Run the dashboard:

```bash
streamlit run dashboard.py
```

## Run Tests

```bash
python -m pytest -v
```

**Latest test result: 8 passed.**

## Financial Reporting Note

The dashboard reports recorded financial exposure, not confirmed financial loss.

SLA impact uses affected order value as an exposure proxy, not actual contractual penalties. Exception categories may overlap. Billing overcharge amounts are calculated using the configured 5% tolerance.

## Customer Handover

See [CUSTOMER_HANDOVER.md](CUSTOMER_HANDOVER.md) for the business diagnosis, Day 1 action plan, next 30-day plan, operational runbook, and proposed KPIs.

## Deployment

The dashboard is publicly deployed using Streamlit Community Cloud and connected to this GitHub repository.
# Gym Manager v1.0
Local development prototype. Python 3.10+ recommended. Extract the ZIP, open PowerShell in the extracted folder, then run:

    python -m pip install -r requirements.txt
    python -m streamlit run app.py

Open the local URL printed by Streamlit. Create your business, first location and owner account. Add locations, members, then staff/member accounts under Administration. Generate monthly charges under Billing. Record payments manually; simulated automatic payments are bookkeeping demonstrations only. Members sign in with their assigned credentials. No real card or bank data should be entered.

SQLite creates gym.db alongside app.py. Back up the database with the application stopped. Use fictional data for testing. To reset a test database, stop the application and rename gym.db.

Owner can administer and export; staff can manage operations across all locations; members see their own ledger and feedback. All active members can check in at all locations; overdue balances do not deny access. Dues are generated manually for the selected month on the first day, with no proration or historical membership reconstruction. Service charges are tracked, not appointments or inventory. Payments are account-level credits, not allocated to invoices; no refunds or reconciliation workflow yet. Simulated payments count in reports, so never mix them with real bookkeeping.

The schema includes gym identifiers, but the UI provisions only one business per database. Commercial multi-tenant onboarding, location-specific staff permissions, password resets/change, audit logs, rate limiting, HTTPS, payment provider webhooks, automatic billing, physical access hardware and production security review are future work. Do not expose this prototype to the public internet or use it for live financial operations.

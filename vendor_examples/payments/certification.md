# Northstar Payments — Partner Certification

Before production credentials are issued, every partner completes certification.

## Steps
1. Complete the integration in the sandbox environment.
2. Run the certification test suite from the dashboard: create transfers that settle, fail and
   return; list accounts across at least two institutions; receive and acknowledge webhooks.
3. Submit the certification request with your production webhook URL and expected monthly volume.
4. Northstar reviews the submission and may request a demo.
5. Production credentials are issued after approval.

## Requirements
- Webhook signature verification must be implemented.
- Transfers must display the Northstar-provided failure reason in partner support tools.
- Partners must store `X-Northstar-Request-Id` values for at least 30 days.

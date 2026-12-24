# CYBRA bot review — 2026-12-24
Baseline 968f0d084f5df1e661c3d569f398a8133ff12f87, cybra_bot.py blob 0e14f3a81c80acb2c59359098c0432c71e7d5b4a.
Scope: bot.inventory / bot.paper / bot.runtime; local isolated QA. No runtime dispatch, credentials, actual trade, withdrawal, or financial posting. Baseline strategy is not a profitability guarantee.

## Findings
1. Original always uses mainnet, no environment choice.
2. Original POST signature uses sorted form data instead of Bybit V5 timestamp + API key + receive window + exact JSON body; incompatible request format.
3. No receive window or server clock validation.
4. Market order quantity unit is ambiguous for spot buy vs sell; instrument filters, balances, min notional, fees and slippage not verified.
5. API keys typed visibly; exception reporting and full order payload logging are unsafe.
6. No response HTTP/retCode/schema or freshness checks; no time/order validation; NaN/infinity can enter strategy.
7. Strategy starts before full sample window. Stale history survives outages.
8. Cooldown is only in memory, allows alternating trades, and records intent as if successful.
9. No exchange idempotency, persistence, reconciliation of ambiguous request, final fill confirmation or independent reserve checks.
10. Infinite AutoHeal reinitializes and asks for keys again; a crash can restart trading without durable state.
11. 7.py is a shell fragment with .py extension and gives SyntaxError; not imported or executed.
12. No regression tests in original repository.

## Candidate
Preserves original moving-average signal rule in bounded, timestamp-validated observation mode. Separate explicit mainnet/testnet fixed HTTPS read-only routes; no credentials, no writes, no redirect, bounded response, no uncontrolled restart, full-window warm-up and gap reset, deterministic offline replay. An invalid or unreachable provider stops without fabricating data. The original main branch remains untouched. This candidate intentionally does not have an order-submission path; not a trading deployment.

Run: python3 -m unittest -v test_cybra_bot
Public read: python3 cybra_bot.py --mode testnet --samples 1
Public read: python3 cybra_bot.py --mode mainnet --samples 1
Replay: python3 cybra_bot.py --mode replay --file synthetic-prices.json

Remaining order engine gates: authorized testnet account, verified V5 signature and exact JSON body, correct marketUnit and instrument filters, durable idempotency and ambiguous-order stop/reconciliation, independent QA/Safety/OPS/Finance and separate owner authorization before any real order. Mainnet public data does not validate account or order permissions.

Official references: https://bybit-exchange.github.io/docs/v5/guide
https://bybit-exchange.github.io/docs/v5/order/create-order
https://bybit-exchange.github.io/docs/v5/market/tickers

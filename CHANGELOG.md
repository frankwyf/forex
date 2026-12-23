# Changelog

## 0.4.0

- Add a symbol-specific market evidence workbench with consistent chart and snapshot reads.
- Bound chart payloads with UTC OHLC buckets and expose observed gaps with unknown calendar status.
- Add an offline failure demo, frozen task evaluation and synthetic benchmark.
- Keep model and MCP integration disabled pending measured user demand and benefit.

## 0.3.1 — 2026-12-20

- Add reproducible daily reference-rate quality and local explanation evaluations.
- Keep deterministic explanations after the local model comparison.
- Stabilize latest-run selection and the Windows clock-sensitive test.

## 0.3.0 — 2026-12-20

- Record recent collection runs and per-instrument outcomes, with atomic snapshot publication and late-run protection.
- Display recent data provenance, failures and observed quality warnings.
- Update Django, Soup Sieve and bundled ECharts security dependencies.
- Add dependency and workflow security gates, scoped component inventory and release provenance verification.
- Add an offline explanation contract and synthetic evaluation cases. No model service is enabled.

The new migration adds collection metadata tables. Existing market rows are preserved and have unknown provenance until a successful run.

## 0.2.0 — 2026-10-22

See [release notes](docs/releases/v0.2.0.md) for the offline demo, chart contract fixes, production configuration guards, isolated checks, cross-platform CI and verified source archives.

This release also includes historical and recent data integrity work from PRs #2, #3 and #4. Existing chart endpoint URLs remain available; successful chart responses are now JSON objects. No database migration is required.

## 0.1.0

Initial open-source Django market-data collection and visualization application.

# Avi Growth, Policy Radar & Distribution Automation

Automated CI workflows supporting `aviperera.com`, `SovDash`, and Avi Perera's AI governance research ecosystem.

## Workflows
1. **Social Card Publisher (`.github/workflows/social-card-publisher.yml`)**
   - Polls `https://aviperera.com/feed/` every 6 hours (plus manual dispatch).
   - Generates publication-grade `1200×1350` dark-navy visual cards (`Pillow`) for new articles and uploads them as build artifacts.
   - Optionally syndicates directly to Bluesky ATProto (`BSKY_HANDLE` + `BSKY_APP_PASSWORD` secrets) and pings IndexNow (`INDEXNOW_KEY` secret).
   - Opens a ready-to-paste **LinkedIn + Substack Notes** distribution draft issue in GitHub for zero-friction cross-posting.

2. **CFP, Grant & Fellowship Scanner (`.github/workflows/cfp-grant-scanner.yml`)**
   - Runs every Tuesday & Friday at `09:00 UTC`.
   - Monitors public UNIDIR, Future of Life Institute (FLI), Survival and Flourishing Fund (SFF), UKRI, and Turing/GovAI opportunity feeds.
   - Scores items by relevance (`LAWS`, `International Law`, `AI Governance`, `SovDash`, `Disarmament`), deduplicates against `state/seen_opportunities.json`, and creates a prioritized GitHub Issue when new calls/grants appear.

3. **Weekly Global AI & LAWS Policy Radar (`.github/workflows/policy-radar-digest.yml`)**
   - Runs Mondays at `08:00 UTC`.
   - Scans UNODA, UNIDIR, EU Digital Strategy / AI Office, UK Gov AI, and NIST AI feeds for legislative or multilateral developments, deduplicates via `state/seen_policy_items.json`, and creates a structured weekly delta issue ready for addition to `global-ai-policy-tracker` and `ai-policy-timeline`.

## Optional Repository Secrets
Configure in `Settings → Secrets and variables → Actions`:
- `BSKY_HANDLE` — e.g. `aviperera.bsky.social`
- `BSKY_APP_PASSWORD` — Bluesky App Password for automated posting
- `INDEXNOW_KEY` — IndexNow key for instant search engine crawl notification

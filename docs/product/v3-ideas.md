# v3 Ideas — Parking Lot

Not v2 scope. Recorded so they aren't lost. Do not ticket anything here.

## Monetization + promotion loop (SaaS subscription)

Start paid features at a deliberately tiny price and make the price growth itself the marketing:

- Launch: **10 birr/month, 100 birr/year** for the subscription tier.
- At each user milestone (10 → 50 → 100 paying users), **double the price** (or similar step), and publicly promote each milestone/price increase ("price goes up at the next 50 users — lock in now").
- Early users keep their locked-in price (grandfathering) — that's what makes "subscribe before the increase" a real incentive.
- Which features are paid vs free is undecided — candidates: alerts on premium sources, org features, higher upload limits, BYOK-free hosted models.
- Payment rails: Chapa (already integrated in ecommerce-api project — reusable knowledge).

## Other v3 candidates (from v2 planning)

- Multi-step agentic router (only if v2 eval data shows question classes needing it — see D21).
- Multi-org membership per user (v2 is single-org — see D26).
- Category-level alert filtering (see D13).
- Attachment → library promotion button (see D32).
- **Permissioned sharing:** authenticated grants for individual users or organizations across chats and library documents, with revocation and resource-specific viewer/editor-style permissions. This is Birr AI's own sharing system, inspired by document-sharing products; it does not depend on Google Drive.
- Organization-shared chats and organization-shared library documents (deferred from D33/D34).
- In-app notification center with dedicated notification read state (deferred from D37).
- BYOK as an enterprise/power-user option (dropped from v2 in favor of model tiers — see D35).
- Billing integration (Chapa) + tier upgrade flow — the v2 tier plumbing (D35/D36) is admin-assigned only; self-serve payment is v3.

# Gumroad listing copy

**Title:** Verifiable Pick Ledger: prove your tips were never edited (Telegram bot + visual track record)

**Tagline:** Lock every pick before kickoff. Reveal it after. Give your followers a ledger they can check themselves.

**Price:** $49 (single licence). Optional $99 tier with a 30-minute setup call. Use "pay what you want" with a $49 minimum so buyers can tip above it.
Why $49: it is less than one month of most premium tip subscriptions, and it is the cost of one clean, checkable record you can show for years.

**Description**
Followers have heard "trust me" a thousand times. This gives them proof instead.

Every pick is sealed with a salted SHA-256 fingerprint and posted to your public Telegram channel before kickoff. Telegram stamps the time. At kickoff the bot reveals the pick automatically. Each fingerprint contains the one before it, so deleting or reordering a pick breaks the chain visibly.

**The part your followers will actually see**

- A calm, dark, read-only ledger page (one file, works offline, any phone or laptop)
- It re-checks every fingerprint inside the follower's own browser and shows a green "Chain intact" seal, or a red mark on the exact pick that fails
- Profit curve, record, units and ROI at a glance; every pick as a timeline card with its proof one tap away
- A ready-to-post share card (PNG) and a PDF
- Five Telegram-style how-to slides that teach followers to verify in under a minute

**One command**
`bash scripts/05-publish.sh` rebuilds everything from your live database. No editing step, nothing to hand-type.

**What you get**

- Telegram bot (Python, PostgreSQL): /pick, /verify, /settle, /stats
- Append-only database with triggers; nothing leaks before reveal
- Visual ledger, share card, PDF and follower guide generator
- Standalone verify.py (no dependencies) for the sceptics
- Guided bash installer, Docker Compose, tests, full README

**Honest limits (we say so up front, and so should you)**
Not a blockchain. It proves when a pick was committed and that it was not changed or removed. It does not prove odds were obtainable. Results are entered by you and are labelled self-reported. The channel history is the proof, so never delete posts.

**Requirements:** Docker, or Python 3.10+ and PostgreSQL. A Telegram bot token and a public channel. Chromium is optional (only for PNG/PDF).

**Running costs:** the bot runs on a small rented server (about US$5 to $7 a month, paid to the hosting company, not to you), or on any always-on Ubuntu computer you already own. No subscription for the ledger itself.

**Preview images (upload in this order):** listing/6-hero-3d.png (use as the cover), 0-ledger-cover.png, 1-share-card.png, 2-lock.png, 3-reveal.png, 4-red-flags.png, 5-one-command.png. They use clearly labelled sample data.

**Before publishing:** Gumroad restricts some gambling-related products. Check the current policy and local laws first. If unsure, describe it as a "verifiable prediction and timestamp ledger" only where that is accurate, and ask Gumroad support.

## DISCLAIMER
This is a generic, self-hosted record-keeping tool: it timestamps and hash-chains entries so they can be verified later. The seller does not provide tips, betting advice or financial advice, and does not operate any service you run with it. Gambling and tipster laws vary by jurisdiction, and you, the buyer, are solely responsible for legal compliance. The software is provided "as is" without warranty of any kind.

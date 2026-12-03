# Gumroad listing copy

**The Tipster Lie Detector — Verifiable Pick Ledger (Telegram bot + visual track record)**

*Lock every pick before kickoff. Auto-reveal after. Give your followers proof, not promises.*

## The problem

Every tipster has seen it. The pick loses — and the post quietly disappears. The screenshot "wins" that were edited after the match. The record that's *never* quite verifiable.

Followers have heard "trust me" a thousand times. **Now you can show them proof instead.**

## The fix

Every pick is sealed with a salted SHA-256 fingerprint and **posted to your public Telegram channel before kickoff**. Telegram stamps the time — you can't fake it. At kickoff, the bot reveals the pick automatically. Every fingerprint contains the one before it, so deleting or editing *any* pick breaks the chain — **visibly, forever**.

Deleting a losing pick doesn't hide it anymore. It exposes you.

That's what keeps the record honest. That's what keeps *you* honest — provably.

## What your followers actually see

- A clean, dark, read-only ledger page — one file, works offline, any phone
- It re-verifies every fingerprint **in their own browser** — green "Chain intact" seal, or a red mark on the exact tampered pick
- Profit curve, record, units, ROI at a glance — every pick a timeline card with proof one tap away
- Ready-to-post share card (PNG) + PDF + 5 follower-guide slides that teach verification in under a minute

## One command

```bash
bash scripts/05-publish.sh
```

Rebuilds the entire ledger from your live database. No editing. Nothing to hand-type. Nothing to fake.

## What you get

- Telegram bot (Python + PostgreSQL): `/pick`, `/verify`, `/settle`, `/stats`
- Append-only database — nothing leaks before reveal, nothing changes after
- Visual ledger, share card, PDF + follower guide generators
- Standalone `verify.py` (zero dependencies) — for the skeptics
- Click-by-click Setup Guide (zero tech skills needed), Docker Compose, tests, full README

## Honest limits — we say it up front

Not a blockchain. It proves **when** a pick was committed and that it was **never changed or removed**. It doesn't prove odds were obtainable. Results are entered by you and labelled self-reported. The channel history is the proof — so never delete posts.

A tool that's honest about its limits fits a product about honesty. Buyers notice.

## Requirements

Docker (or Python 3.10+ / PostgreSQL). A Telegram bot token and a public channel. An always-on host — any small rented server (~US$5–7/mo) or your own always-on PC. This isn't optional: the auto-reveal fires at kickoff whether you're online or not — that's the whole proof. Chromium is optional (PDF/PNG only).

**No subscription to us. Ever.**

## Pricing

**Minimum $49 — pay more if it's worth more to you.** Single licence, lifetime updates on this version. Less than one month of a premium tips subscription, for a record you can point to for years.

**+$50 setup call:** a booked 30-minute guided install (we get your bot, channel and first pick live together), coordinated via Telegram **@maestrolabshq**. Answers within a day, not a promise of 24/7 support — you get my help when it counts, on a schedule we agree.

## Preview images (upload in this order)

`listing/6-hero-3d.png` (use as the cover), then `0-ledger-cover.png`, `1-share-card.png`, `2-lock.png`, `3-reveal.png`, `4-red-flags.png`, `5-one-command.png`. They use clearly labelled sample data.

## Stay tuned

**Bigger things are coming.** Follow for the next build — transparency tooling for tipsters is just getting started.

**Questions, setup help, or the $50 call:** Telegram **@maestrolabshq**

## DISCLAIMER

This is a generic, self-hosted record-keeping tool: it timestamps and hash-chains entries so they can be verified later. The seller does not provide tips, betting advice or financial advice, and does not operate any service you run with it. Gambling and tipster laws vary by jurisdiction, and you, the buyer, are solely responsible for legal compliance. The software is provided "as is" without warranty of any kind.

## Before publishing

Gumroad restricts some gambling-related products. Check the current policy and local laws first. If unsure, describe it as a "verifiable prediction and timestamp ledger" only where that is accurate, and ask Gumroad support.

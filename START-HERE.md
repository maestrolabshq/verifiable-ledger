# Start Here: Set Up Your Ledger From Zero

**No tech skills needed.** If you can use Telegram and copy and paste, you can do this. Allow about **45 minutes** the first time. Every step says what you should see, and what to do if you don't.

> **The one rule:** you only ever *copy and paste*. Wherever you see a gold box, copy it exactly, paste it, and press **Enter**.

## What you are building

| Piece | What it does |
|---|---|
| **A Telegram bot** | You send it a pick. It locks the pick with a digital fingerprint (a *hash*). |
| **A public channel** | The bot posts the fingerprint here before kickoff, then the full pick at kickoff. Your followers see both. |
| **A small rented computer (server)** | Runs the bot 24/7, so it works while your own computer is off. |

Because Telegram stamps the time on the fingerprint, nobody can say you edited a pick after the game started. That is the trust.

## Before you begin: what you need

- ☐ A Telegram account on your phone
- ☐ A computer with a web browser (Windows, Mac or Linux all work)
- ☐ A card for a small server, about **US$5 to $7 a month** (cancel any time)

*Why a server?* The bot must stay on 24/7 to post each reveal at kickoff. On your own laptop it would stop whenever the laptop sleeps. You pay the hosting company directly; the ledger itself has no subscription. Already have an always-on computer (a spare PC, Raspberry Pi or home server running Ubuntu)? Use it and skip the rental.
- ☐ The file you downloaded: `verifiable-ledger-v4.zip`

---

## Part 1: Telegram (10 minutes, phone is fine)

### Step 1. Create your bot and get its token

1. In Telegram, search for **@BotFather** (it has a blue tick) and open it.
2. Send `/newbot`.
3. It asks for a **name** (shown to people, for example `My Verified Tips`), then a **username** that must end in `bot` (for example `my_verified_tips_bot`).
4. BotFather replies with a long **token** that looks like `123456789:AAH-xxxxxxxxxxxxxxxxxxxxxxxx`.

**Copy the token into a note on your phone.** You need it in Part 3.

> **Treat the token like a password.** Anyone with it controls your bot. Never post it. If it leaks, send `/revoke` to @BotFather for a new one.

### Step 2. Create your public channel

1. Telegram menu > **New Channel**. Name it (for example `My Verified Ledger`).
2. Choose **Public** and pick a link such as `my_verified_ledger`. Your channel is now `@my_verified_ledger`.
3. **It must be Public.** That is how your followers can check it.

### Step 3. Add your bot to the channel as an admin

1. Open your channel > its name at the top > **Administrators** > **Add Administrator**.
2. Search for your bot's username and select it.
3. Make sure **Post Messages** is switched **on**, then save.

### Step 4. Find your Telegram ID

1. Search for **@userinfobot** and press **Start**.
2. It replies with a number, for example `123456789`. This is your **ID**. Add it to the same note.

You now have **3 things** written down:

1. The bot **token** (long, with a colon)
2. The channel name (`@my_verified_ledger`)
3. Your **ID** (a number)

---

## Part 2: Rent your small server (10 minutes)

A server is just a computer in a data centre that stays on. You control it through a **web page**, so you never install anything on your own computer.

### Step 5. Create the server

1. Pick any well-known provider: **DigitalOcean, Vultr, Linode or Hetzner**. They all work the same way. Create an account.
2. Choose **Create Server** (some call it a *Droplet* or *Instance*) with these settings:
    - **Operating system: Ubuntu 24.04** (this matters; other systems will not work)
    - **Size:** the smallest plan with **at least 1 GB of memory** (about $5 to $7 a month)
    - **Location:** anywhere near you
    - **Login:** choose a **password** if offered, and save it
3. Press **Create**. After about a minute the server shows as running.

### Step 6. Open the server's console

On your server's page, look for a button named **Console**, **Launch Console** or **Access**. Click it. A black window opens with a blinking cursor. This is the *terminal*. Log in with the username `root` and your password when it asks. (When you type a password nothing appears on screen. That is normal. Just type it and press Enter.)

**You should see** a line ending with `#` or `$`. You are in.

---

## Part 3: Install the ledger (15 minutes)

### Step 7. Get the zip onto the server

Choose the easiest of these.

**Option 1: Paste a download link (easiest).**

1. On your computer, open your Gumroad library, find the ledger, and **right-click the download button > Copy link address**.
2. In the server console, type `wget -O ledger.zip` then a space, then a double quote `"`, paste the link, type another double quote `"`, and press Enter.
3. If it prints `saved`, you're done. If it shows an error, use Option 2.

**Option 2: Upload the file.**

Many providers have an **Upload** button in the console. If yours doesn't, use the free app **WinSCP** (Windows) or **Cyberduck** (Mac). Connect with your server's address, username `root` and password, then drag `verifiable-ledger-v4.zip` across.

### Step 8. Unpack it

Copy and paste these two lines (change the zip name if yours is different):

```bash
apt-get update && apt-get install -y unzip
unzip -o ledger.zip && cd verifiable-ledger
```

> If you uploaded the file with its original name, use `unzip -o verifiable-ledger-v4.zip && cd verifiable-ledger`.

### Step 9. Run the installer

```bash
bash install.sh
```

The installer walks you through everything with plain questions. It looks like this:

| It asks | You do |
|---|---|
| **Ready to begin?** | Press **Enter** |
| Installing Docker (a helper program) | Wait a few minutes |
| **Paste your bot token** | Paste the token from Step 1 and press Enter. *Nothing appears as you paste. That's normal and keeps it private.* |
| **Channel** | Type `@my_verified_ledger` (your own) and press Enter |
| **Admin user id** | Type the number from Step 4 and press Enter |

**You should see** green ticks. The installer checks your token and posts then deletes a small test message in your channel. If any check fails, it tells you what to fix in plain words. Fix it, then run `bash install.sh` again. Finished steps are skipped, so you won't lose anything.

When it finishes it says **"Your ledger is live."**

---

## Part 4: Your first pick (5 minutes)

The installer shows a ready-made test pick with a kickoff 8 minutes away.

1. Open your bot in Telegram and press **Start**.
2. Copy the `/pick ...` line the installer showed and send it to your bot.
3. Look at your channel. A **🔒 Committed** post appears with a long fingerprint. The details stay secret.
4. Wait for the kickoff time. A **🔓 Revealed** post appears with the full pick.
5. Back in the console, press **Enter** to continue. Copy the whole 🔓 Revealed message from your channel, paste it into the console, then press **Enter** on an empty line. The installer checks the fingerprint and prints **VALID**.

**You just made your first verifiable pick.**

### Sending real picks

```text
/pick "Arsenal v Chelsea" "Match Odds" Arsenal 2.10 2 2026-12-05T15:00:00Z
```

In order: **fixture**, **market**, **selection**, **odds** (decimal), **stake** (units), **kickoff time**.

- Keep the **quotes** around anything with spaces.
- The kickoff time must be in **UTC** (world standard time), written `YEAR-MONTH-DAY`, then `T`, then `HOUR:MINUTE:00Z`. Look up the current UTC time at **time.is/UTC** and convert from your own.
- It must be at least 5 minutes away.

Afterwards: `/settle 1 win` records the result (win, loss, void or push), and `/stats` shows your record.

---

## Part 5: Show it off (2 minutes)

Run this on the server any time:

```bash
bash scripts/05-publish.sh
```

It creates a beautiful read-only ledger page, a PDF and a share card in a folder called `ledger-out`. Post the card, pin your channel link, and tell followers: *"Every pick is locked before kickoff. Check it yourself."*

---

## Everyday commands

| I want to | Copy and paste |
|---|---|
| Open the folder again | `cd verifiable-ledger` |
| Stop the bot | `bash scripts/stop.sh` |
| Start it again | `bash scripts/03-start.sh` |
| See what the bot is doing | `docker compose logs -f bot` (press Ctrl+C to leave) |
| Back up and update | `bash scripts/update.sh` |

The bot restarts by itself if the server reboots. Your picks are stored safely and are never lost when you stop or restart.

---

## If something goes wrong

| What you see | What it means and how to fix it |
|---|---|
| `command not found: unzip` | Run `apt-get update && apt-get install -y unzip` |
| `Telegram rejected the token` | The token was copied wrongly. Open @BotFather > `/mybots` > your bot > **API Token** and copy it again. |
| `The bot cannot post to @channel` | The bot is not an admin yet. Redo Step 3, make sure **Post Messages** is on, and check the channel spelling. |
| `You are not authorised to commit picks` | The ID is wrong. Redo Step 4, then `bash scripts/02-configure.sh` |
| `Kickoff rejected` | The time is in the past, less than 5 minutes away, or not UTC. Use the format in Part 4. |
| `Unbalanced quotes` | A quote mark is missing. Retype the pick. |
| Anything else | Read the red `ERROR` line and the `→` hint under it. Fix it and run the same command again. It is always safe to re-run. |

## Your tipster checklist

**Before you tell followers**

- ☐ Pin a post in your channel explaining how followers can verify picks
- ☐ Run `bash scripts/05-publish.sh` and post the share card
- ☐ Send a test pick and confirm the installer printed **VALID**

**Every pick**

- ☐ Send `/pick` **before** kickoff, never after
- ☐ Commit **every** pick, winners and losers
- ☐ After the reveal, record the result with `/settle <id> win|loss|void|push`

**Every so often**

- ☐ Run `bash scripts/update.sh` (it backs up your database first)
- ☐ Never delete channel posts, and never share your token or `.env`

---

## Keep it safe

- **Never share** the token or the `.env` file.
- **Never delete posts** from your public channel. The channel *is* your proof.
- Use **one ledger, in order**. Committing many picks and only showing the winners is visible to anyone who checks the chain.
- Gambling and tipster rules differ by country. Check yours.

**Stuck?** Re-read the step you are on. Every step can be repeated safely.

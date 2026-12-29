# CS50x Final Project — 2m 45s Demo Video Teleprompter & Shot Checklist

**Strict CS50x Limit:** Must be **≤ 3 minutes** (target **2:35–2:50**). Use **dummy accounts only** (never expose real emails, phone numbers, or passwords). Upload as **Public** or **Unlisted** on YouTube.

---

## Pre-Recording Setup (Takes 2 Minutes)
1. Open [cs50x_opening_slide.html](file:///d:/CS50-Final-Project/docs/cs50x_opening_slide.html) in Chrome Tab 1, click `[Enter Your edX Username]` to type your exact edX username, and verify today's date.
2. Open `https://neighbor-grid.onrender.com/` in Chrome Tab 2 (logged out).
3. Open a second browser window (Incognito) at `https://neighbor-grid.onrender.com/register` or signed in as a dummy neighbour (`demo_helper`).
4. Start OBS / `Win + G` at `1080p` and follow the script below cleanly:

---

### `0:00–0:10` — Point 1: Mandatory Opening Slide (Tab 1, Fullscreen `F11`)
> "Hello CS50! My name is **Syed Hassan Ibtesam**, my GitHub username is **Ibtesam1901**, my edX username is **[your edX username]**, and I am recording this from **Davangere, India** on **[date]**. This is **NeighborGrid**, my CS50x final project."

### `0:10–0:28` — Point 2: The Problem & Live Home Page (`/`)
*(Switch to Chrome Tab 2 showing `https://neighbor-grid.onrender.com/`)*
> "Urban neighbours often need a step ladder for two hours or tutoring help, but commercial apps flood feeds with ads and risk personal phone and address privacy. NeighborGrid is a free, strictly non-monetary mutual-aid platform for Davangere. Notice our clear notice at the bottom reminding users that emergencies always go to 112, 100, or 108."

### `0:28–0:52` — Point 3: Registration & Offline Recovery Codes (`/register` → `/recovery-codes`)
*(Click **Join your locality**, fill dummy username e.g. `demo_aarav_dvg`, dummy email, `Vidyanagar, Davangere`, PIN `577005`, strong password → submit → land on `/recovery-codes`)*
> "To remove third-party email delivery failures during signup, registration immediately generates 8 single-use hashed recovery codes—users copy or download them once so they can always recover their account on `/forgot-password` without needing email OTP."

### `0:52–1:22` — Point 4: Creating a Post + Automated Guardrails (`/post/new`)
*(Click **New post**)*
1. *(Enter title `"Ladder for Rs 500"`, submit → point out red inline Non-Commercial banner with fields preserved)*  
   > "Watch what happens if someone tries to sell something—our server-side regex filter blocks prices, currencies, and payment terms cleanly right on the form."
2. *(Fix title to `"Need a 6-step ladder"`, enter `"Flat 402"` in Public Meeting Point → submit → point out Residential Address Privacy Notice)*  
   > "And if someone accidentally enters a flat or house number, our privacy guard warns them to pick a public landmark like Bapuji College Gate instead."
3. *(Replace location with `"Bapuji College Gate"`, click **Publish Post**)*

### `1:22–1:50` — Point 5: Feed Filters & Davangere Privacy Map (`/feed`, `/map`)
*(Click **Feed**, filter by category/urgency, then click **Map**)*
> "Neighbours can filter requests and offers by category, urgency, and locality—or switch to our interactive Leaflet map centered on Davangere. Every coordinate is rounded to roughly 100 meters of privacy jitter so exact house locations stay hidden."

### `1:50–2:25` — Point 6: Matching, 3-Second Live Chat & Ratings (`/post/<id>`, `/dashboard`)
*(Show Window B Incognito window)*
> "Here in a second browser, another neighbour submits an offer to help. Back in the original account, clicking **Accept** transitions the post from `open` to `in_progress` and unlocks private 1-to-1 chat—strictly showing only usernames while emails and phones stay hidden."
*(Send a chat message in Window A, show it appear automatically within 3 seconds in Window B without refreshing, then click **Mark as Completed** and submit a 5-star rating)*

### `2:25–2:45` — Point 7: Profile Security, Mobile Responsive Drawer & Wrap-up (`/profile/edit`)
*(Click your username → `/profile/edit`, scroll briefly, open mobile responsive drawer showing **Log out**)*
> "Residents also have `/profile/edit` with a 30-day username cooldown, session-version revocation on password changes, security logs, and a responsive mobile drawer with CSRF-protected POST logout. Backed by Flask, PostgreSQL and SQLite, strict non-inline CSP, and 32 passing pytest tests. My name is Syed Hassan Ibtesam, and this was NeighborGrid!"

---

## After Recording
1. Upload to YouTube as **Unlisted** or **Public**.
2. Submit the URL at `https://forms.cs50.io/65ba090e-aba1-41de-a8f3-13f7701f399b`.
3. Replace `<TODO: Paste your YouTube URL...>` in `README.md`, commit, and run `submit50 cs50/problems/2026/x/project`.
4. Verify the green completion banner at `https://cs50.me/cs50x`.

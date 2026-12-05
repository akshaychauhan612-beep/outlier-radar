# Outlier Radar

Every morning at 9:00 AM IST this checks the creators you follow and searches your niche for small
creators who just blew up. Then it updates your dashboard and, if you want, sends a Telegram summary.

- **Your creators (Idea 1):** each new video, Short or Reel is compared with that creator's *normal*:
  the median of their last 20 posts of the same format. 5x and 10x outliers are highlighted.
- **Small creators (Idea 2):** searches YouTube for your keywords (last 4 days), keeps channels under
  5,000 subscribers, and flags videos doing 5x+ their usual views.
- **Shorts vs long videos** are scored separately, so Shorts views don't hide long-video hits.
- **History:** every day is saved, so you can open older reports from the date menu on the dashboard.

Cost: free. YouTube's free API allowance is 10,000 units a day; this uses about 2,500–3,500.

---

## Setup (about 15 minutes, one time)

### 1. Put the project on GitHub
1. Sign in at github.com and click **New repository**. Name it `outlier-radar` and set it to **Public**
   (free GitHub Pages needs a public repository. Your API keys still stay private; see the note at the end).
2. On the new repository page, click **uploading an existing file**, drag in **everything inside this folder**
   (including the hidden `.github` folder: on a Mac press `Cmd+Shift+.` in Finder to show it), and click
   **Commit changes**.

   Tip: if dragging the `.github` folder doesn't work, click **Add file → Create new file**, type the name
   `.github/workflows/daily.yml`, paste the contents of that file and commit.

### 2. Add your YouTube API key as a secret
Repository → **Settings → Secrets and variables → Actions → New repository secret**
- Name: `YOUTUBE_API_KEY`, value: the key from Google Cloud Console.

### 3. Turn on the dashboard
Repository → **Settings → Pages** → under *Build and deployment*, set **Source** to **GitHub Actions**.

### 4. Run it for the first time
Repository → **Actions** tab → if asked, click **I understand my workflows, go ahead and enable them** →
**Daily run** → **Run workflow**. It takes 1–3 minutes.

Your dashboard is then at: `https://YOUR-GITHUB-USERNAME.github.io/outlier-radar/`
(bookmark it, or add it to your phone's home screen). From now on it updates by itself every morning.

---

## Optional: Telegram morning message
1. In Telegram, message **@BotFather** → `/newbot` → follow the steps → copy the token.
2. Send your new bot any message (e.g. "hi").
3. Open `https://api.telegram.org/botYOUR_TOKEN/getUpdates` in a browser and find `"chat":{"id":123456789`.
   That number is your chat ID.
4. Add two secrets on GitHub: `TELEGRAM_BOT_TOKEN` and `TELEGRAM_CHAT_ID`.

## Optional: Instagram
Instagram's official API reads other **Business/Creator** accounts only, and you need your own
Business/Creator account to ask.
1. Switch your Instagram to a Professional account and link it to a Facebook Page
   (Instagram → Settings → Account type and tools).
2. At developers.facebook.com create an app (type **Business**) and add the **Instagram** product
   (Instagram API with Facebook Login).
3. In **Graph API Explorer**, pick your app, add permissions `instagram_basic`, `pages_show_list`,
   `pages_read_engagement`, `business_management`, and click **Generate Access Token**.
4. Exchange it for a long-lived token (valid 60 days) with the **Access Token Debugger** → *Extend Access Token*.
5. In Graph API Explorer, run `me/accounts?fields=instagram_business_account` and copy the
   `instagram_business_account` id.
6. Add GitHub secrets `IG_USER_ID` (that id) and `IG_ACCESS_TOKEN` (the long-lived token).

The token expires after 60 days. When it does, the dashboard's "Needs a look" box tells you, and you
repeat steps 3–4. Pages that are personal accounts or age-restricted will show as errors and are skipped.

---

## Changing what it tracks
All of this is in the `config` folder. Edit the files directly on GitHub (click the file → pencil icon).
The next run picks up the change.

| File | What it controls |
|---|---|
| `youtube_watchlist.txt` | Creators you follow. Paste any channel, video or Short link, one per line. |
| `instagram_watchlist.txt` | Instagram pages you follow. |
| `keywords.txt` | Niche searches for small creators. Each keyword = 1 search per day. |
| `settings.json` | The numbers below. |

Main settings:
- `small_creator_max_subs` (5000): what counts as a small creator.
- `discovery_days` (4): how recent a video must be for the small-creator search.
- `discovery_min_views` (3000): ignore small-creator videos below this many views.
- `lookback_days` (7): how far back to look for your own creators. The dashboard filters 1–7 days.
- `store_min_score` (3): lowest multiplier saved. The dashboard shows 3x, 5x or 10x and up.
- `max_searches_per_day` (30): safety cap on keyword searches (each uses 100 of the 10,000 daily units).
- `discovery_region`: leave empty for worldwide, or `IN` to favour India.

## How "normal" is worked out
For each creator and format, the median view count of their last 20 posts that are at least
2 days old (younger ones haven't finished collecting views), with the post being judged left out.
A creator needs at least 4 such posts to be scored. Medians under 100 views are treated as 100, so
tiny channels don't produce silly multipliers.

## Notes
- **Privacy:** the dashboard page is public to anyone who has its link (it isn't listed anywhere). It
  only shows public view counts. Your keys stay in GitHub Secrets and are never in the page or the code.
- **Quota:** if YouTube's daily limit runs out, whatever was collected so far is still saved. The limit
  resets around 1 PM IST.
- **Test offline:** `python -m tests.test_run` runs the whole pipeline against a fake API.

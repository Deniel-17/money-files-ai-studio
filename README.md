# The Money Files — automated Shorts pipeline

This is a real cloud-rendering starter, not a slideshow app. Once configured, GitHub Actions can:
1. Read a business/brand story from RSS feeds.
2. Turn its headline and summary into a short narrated script.
3. Generate English voiceover with Edge TTS.
4. Fetch relevant vertical-friendly stock footage from Pexels.
5. Render a 9:16 MP4 with subtitles using FFmpeg.
6. Upload it to YouTube using your own OAuth token.

## What is and isn't automatic
- Topic discovery, script templating, voice, footage search, rendering and upload run in GitHub Actions.
- The script is a simple editorial template, not an AI fact-checker or a human editor. Review early outputs before relying on auto-publishing.
- Pexels and YouTube require your own credentials. Their free access, quotas and terms can change.
- GitHub Actions has usage limits. This does not guarantee unlimited daily uploads or earnings.
- Stock footage is illustrative; it may not depict the exact company/event.

## One-time setup (iPhone or computer)
1. Download this ZIP and extract it.
2. In your GitHub repository `Deniel-17/money-files-ai-studio`, upload **all files and folders inside** this extracted folder to the repository root. Keep the `.github/workflows/daily-short.yml` path exactly.
3. In the repo, open **Settings → Secrets and variables → Actions → New repository secret** and add:
   - `PEXELS_API_KEY` — your Pexels API key.
   - `YOUTUBE_TOKEN_JSON` — the complete JSON contents of a Google OAuth token file (details below).
4. Open **Actions → The Money Files — Daily Short** and enable workflows if GitHub asks.
5. Use **Run workflow** once to test. Scheduled runs are set for 13:30 UTC (7:00 PM India time).

## YouTube OAuth token
You must authorise your own Google/YouTube account. Do not paste credentials into this chat or commit them to the repo.
- Create a Google Cloud project, enable **YouTube Data API v3**, and configure an OAuth consent screen.
- Create an OAuth client suitable for a Desktop app and use Google's OAuth flow locally to obtain a token JSON containing `access_token`, `refresh_token`, `client_id`, `client_secret`, and `token_uri`.
- Put the full token JSON into the GitHub Actions secret `YOUTUBE_TOKEN_JSON`.
- YouTube may require extra verification or quota approval for API uploads. If upload is rejected, the MP4 artifact will still be available in the Actions run.

## Pexels
Create a Pexels API key from your Pexels account and save it as `PEXELS_API_KEY`. Never put the key in source code.

## Test safely
The workflow defaults to **private** YouTube visibility (`YOUTUBE_PRIVACY=private`). Change the variable in the workflow to `public` only after reviewing several outputs. It also uploads the rendered MP4 as a GitHub Actions artifact for 7 days.

## Manual trigger inputs
- `privacy`: private / unlisted / public
- `force`: set true to allow another run even if today's story was already processed

## Notes
- The feed selection and narration are intentionally conservative. A story with weak/empty summaries is skipped.
- Review copyright, source accuracy, footage licensing and YouTube policies. This tool does not guarantee monetisation; repetitive or low-value content can be ineligible.

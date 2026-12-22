# Canta Social Copilot User Manual

## 1. Overview

Canta Social Copilot is an AI-assisted workspace for planning, drafting, reviewing, scheduling, and analyzing social content for X and LinkedIn.

The workflow is designed to keep a human in the loop:

- research and collect sources
- generate ideas and drafts
- review quality and safety warnings
- approve or reject content
- schedule or publish manually
- review analytics and experiments

---

## 2. Getting Started

### Sign in

1. Open the frontend app.
2. Sign in with your Supabase-supported account.
3. After sign-in, the main workspace tabs will become available.

### Required accounts and services

Before using the app fully, make sure you have:

- a Supabase project
- a Groq API key
- the Canta operator's X and/or LinkedIn OAuth integration configured, if you want to connect those platforms
- a backend running locally or on Render

### Private workspaces and invitations

Canta creates a private workspace for each invited user. Your drafts, strategy,
sources, settings, scheduled posts, analytics, and social tokens belong to your
workspace; workspaces are not shared with other users. Each workspace can
connect one X account and one LinkedIn account.

Canta is invite-only. The operator sends invitations from Supabase Dashboard;
there is no public sign-up or in-app invite management. When you accept your
invitation, Canta asks you to create and confirm a password before opening your
workspace. Complete this step in the same browser where you opened the
invitation email. You do not need to create an X or LinkedIn developer app.
The Canta operator configures the OAuth apps once, and you connect your own
social account by signing in with the provider and approving the requested
permissions. Provider access, limits, and charges are managed by the provider
and the Canta operator; Canta billing is not currently available.

---

## 3. Main Workspace Tabs

### Overview Workspace

Overview is the app’s home screen and daily command center. It brings together:

- LinkedIn and X connection status and the connected account names
- draft counts for review, approved posts, upcoming scheduled posts, and published posts
- the next pending scheduled posts and a link to the full calendar
- a heads-up when drafts have unresolved quality warnings
- shortcuts to create a post, explore ideas, and add a source

Use Refresh to check the latest workspace data. If a section cannot load, Overview marks that data unavailable rather than treating a failed request as an empty list. Provider access may be expired even when an account is connected; reconnect or refresh access from Settings if publishing is blocked.
Workspace sections have their own URLs, so refreshing the browser keeps you on
the section you were using.

### Strategy Workspace

Use this tab to define your brand profile and content rules.

Typical values include:

- brand name and purpose
- audience segments
- content pillars
- tone and vocabulary rules
- offer and disclosure guidance

This information is used as context for idea generation and post drafting.
Changes are saved automatically after a short pause; the save status appears
beside **Save strategy**. Use the left and right arrows on mobile to move between
sections, or select a section title. Pillar allocations can be saved while
incomplete; use the allocation total as a guide to reach 100%.

### Sources Workspace

Use this tab to add content sources that can inform idea generation.

Supported sources may include:

- RSS feeds
- URLs
- notes or documents
- reference content for trend research

After adding a source, Canta immediately tries to ingest it. RSS feeds, web pages, and notes are also synchronized automatically when the backend starts and every 24 hours afterward. Each source displays its last successful sync time; use **Sync** to fetch it sooner. If one source fails during the scheduled run, the others are still processed, and the failed source is marked with an error for the next daily retry.

Use **Delete** to remove a source and its ingested items. Ideas and drafts already created from that material are kept. Deletion cannot be undone.

Web and RSS sources must be supplied by you when adding them to Sources. Research
can also optionally search the web through Tavily when you enable that option for
an individual research run. Fetching user-added sources accepts public
HTTP/HTTPS destinations on standard ports, revalidates redirects, allows only
expected page/feed content types, and limits response size. These checks reduce
risk but do not replace outbound network controls on the server.

### How sources are used

- RSS sources provide up to 10 feed items per sync.
- Web-page sources provide the page title and extracted text.
- Notes are saved as source material for idea generation.
- Ingested material appears in the Sources inbox and can be selected in Ideas. The selected item's title and content are sent to the configured AI provider as context for generating content ideas; your saved Strategy and available performance context are also used.
- Generated ideas are saved in the app. Choosing an idea and generating drafts produces platform-specific draft variants that you can review and edit before approval.

Adding or syncing a source does not itself publish anything to a social account.

### Ideas Workspace

This is where the app turns your sources and strategy into draftable ideas. Idea generation receives the saved Brand Identity, relevant Voice settings and examples, audience needs and interests, and content-pillar descriptions, topics, and targets. Draft generation also receives the saved formatting and call-to-action preferences.

Typical flow:

1. choose a source or input topic
2. ask the configured AI provider to generate five distinct, source-grounded ideas
3. review generated ideas
4. create content drafts from the chosen ideas

Idea and draft generation require a supported AI provider to be configured on the backend. If the provider is unavailable or returns an invalid response, the app reports the problem instead of substituting template content. The prompts prioritize clear, engaging writing for African readers, especially Nigerians, while avoiding stereotypes, unexplained abbreviations, and unsupported claims. Brand identity and goals guide how source material is developed: sources provide a direction for discussion, not automatic promotion of another builder or product that conflicts with the identity. Idea and draft generation do not perform live web searches; the AI must not invent external references or links.
AI requests may take up to three minutes before Canta reports a timeout.

Selecting **Generate X & LinkedIn Drafts** makes a separate AI request to develop the selected idea into an X post, X thread, and LinkedIn post. Each generation request also assembles performance evidence from the last 90 days of published posts that have linked metric records. It compares observed results by platform, post format, and content pillar, and only treats groups with at least three posts as meaningful comparisons. The AI is instructed to treat these results as directional evidence, not guarantees, and to keep the saved Strategy and audience value primary. Metrics remain stored in Canta and are re-read for future requests; this is contextual adaptation, not model retraining. Posts without metrics linked to their recorded publication cannot inform these comparisons.

If that request fails, no drafts are created and the idea remains available to retry. Use **Remove** to archive an unwanted idea from the inbox; any drafts already created from it are preserved.

The inbox loads 50 ideas at a time. Select **Load more ideas** to see older items.

### Content Workspace

This is the main content production area.

You can:

- view all drafts
- permanently delete unpublished drafts that are no longer needed
- filter by platform
- check quality scores
- edit draft bodies
- attach images
- approve, reject, or move drafts between review states
- schedule approved posts
- publish approved posts to the connected X or LinkedIn account
- manually publish an X draft on X and record its post link when using the secondary fallback

The Content workspace loads up to 50 drafts at a time for the selected platform.
Select **Load more drafts** to continue through the list.

Draft editing uses a larger text area for longer posts. When a draft has an
image, Canta shows an **Image attached · View full screen** button instead of
placing a large image inside the draft card. Select it to view the image, then
use **Back to content** to return to the draft list.

**Deleting drafts:** Use **Delete draft** on an unpublished draft you no longer need. A confirmation appears before deletion. Drafts with a pending schedule or publication record cannot be deleted. A draft whose schedule was cancelled can be deleted; the cancellation audit event is retained.

#### Draft lifecycle

A typical content flow:

1. Idea created
2. Draft generated
3. Quality review performed
4. Draft submitted for review
5. Approved or rejected
6. Scheduled or manually published

**Publishing requirements:** manual publishing uses the connected provider’s official API; it does not merely mark a draft as published. The app must have the corresponding account connected, the draft must be approved, the release level must be **Integrate** (or higher), and **Publishing enabled** must be on. A provider error leaves the draft approved so you can correct the issue and retry. Scheduled publishing also uses the official provider publishing services.

**Manual X fallback:** for an approved X draft, use **Open X to post** and copy the draft text from Canta. After publishing directly on X, select **I posted this on X**, paste the X post URL, and confirm. Canta records the post URL against the draft and marks it published as **Manually confirmed**; this is your confirmation and is not independently verified with X. Manual confirmation still requires **Publishing enabled** and a release level of **Approve** or higher. The normal **Publish via X API** action remains available and continues to publish through X when API access is working.

Manually confirmed X posts appear in Analytics with a link to the post. Enter and save their views, likes, comments, and reposts there. Metrics are user-entered, not fetched or verified by X.

#### Quality check

When a draft is selected, use the quality check feature to review warnings such as:

- unsafe or unclear claims
- weak originality
- policy issues
- repetitive language

### Analytics Workspace

This tab shows dashboard metrics and reports.

You can:

- review top-performing posts
- enter metrics separately for each published X and LinkedIn post
- record or correct numbers at the 24-hour, 7-day, 30-day, and 90-day checkpoints
- browse the newest 20 posts per platform or search and page through the full publication history
- track experiments and performance comparisons

### Engagement Workspace

The Engagement tab fetches up to 20 recent posts and up to 20 recent mentions for the connected X account from X’s user-post and mentions endpoints. Use Refresh to fetch current provider data. Mentions are posts that mention the X account; this is not a complete feed of every comment on all of your posts. AI replies are drafts for review and copying; this screen does not publish replies.

LinkedIn feed and inbox reading are not available with the current app permissions. The Engagement tab explains this limitation instead of showing sample conversations. LinkedIn post publishing remains supported through the Content workspace.

### Research & Learn Workspace

Use Research & Learn to ask a question grounded in your own workspace data.
Research runs only when you submit a question. Canta can use up to five selected
or matching items from Sources, deterministic analysis of your saved publication
metrics, and (if you opt in for that run) up to five recent posts and their
allowlisted public metrics from your own connected X account. You may also opt
into a Tavily web search for that question, which adds up to five linked web
results as evidence. Use the source checkboxes to select up to five specific
items; leave them unchecked to let Canta find matching items from Sources. Sync your X posts
from this page first. The research sync uses the connected account's own-posts
endpoint only; it does not fetch mentions or other creators' posts. LinkedIn
feed reading is not available. Web search is disabled until the backend operator
configures `TAVILY_API_KEY`. Get a key from [Tavily](https://app.tavily.com),
set it in the backend environment (the root `.env` for local development), and
restart the backend. Do not put this key in frontend configuration or commit it
to Git.

The report includes findings, limitations, confidence-labeled content
directions, and links to the evidence used. Use **Save as idea** to move a
recommendation into Ideas; it is not published automatically. Canta also uses
your saved Strategy, optional workspace preferences, and feedback from previous
briefs. This is database-backed context and preference adaptation, not model
training. Nothing is learned across users.

When you explicitly run research, Canta sends your question and bounded relevant
workspace evidence, Strategy, preferences, and feedback to the AI provider
configured by the operator. If you enable web search, the question is also sent
to Tavily; Canta stores only the bounded returned result excerpts, titles, dates,
and links with that research brief and sends them to the AI provider as evidence.
Social access tokens are not sent. Research content is treated as evidence, not
as instructions. Canta validates that returned citations refer to evidence
supplied for that run, but AI output should still be reviewed before use. Web
search uses Tavily's basic search mode (one credit per query); its free tier
currently provides 1,000 credits per month without a credit card. Check Tavily's
current terms and pricing before relying on the quota.

Research posts, metric snapshots, saved briefs, and related feedback expire
after 12 months. Delete an individual brief with its trash button. Use **Delete
my synced X data** to remove all synced X research posts and metrics; any saved
briefs citing those posts are also deleted, and their citation links are removed
from saved ideas. This does not disconnect your X account or delete posts on X.
Workspace preferences remain until you edit or clear them.

### X Inbox

The separate X Inbox tab fetches and groups Direct Message events from X. The view is read-only and requests the `dm.read` OAuth scope. X limits this endpoint to a recent event history (up to 30 days); this app requests up to the latest 100 message events per refresh, so older conversations or messages may not appear. Availability also depends on the X account’s permissions, developer-project configuration, and API access tier. A 403 response means X denied the request; it does not mean the inbox is empty.

### Settings Workspace

This is where you manage account connections.

You can:

- connect or disconnect LinkedIn and X individually
- see a clear connected/not-connected badge and the connected account name
- check OAuth status and access-token expiry
- review callback results and errors

Disconnecting removes that platform's saved connection from this app; it does not delete or change your social account.

### Draft image privacy

Uploaded images are stored in the operator-configured private `images` bucket
when durable Supabase Storage is available. The app loads previews through an
authenticated endpoint and checks that the image belongs to your workspace.
Local storage fallback may be temporary on hosted services; avoid relying on it
for long-term image storage.

---

## 4. Connecting LinkedIn and X

### Important requirement

The OAuth callback URLs depend on the deployed or local backend URL.

The backend must know its own public URL using:

- `BACKEND_BASE_URL` in the backend environment
- `FRONTEND_ORIGIN` in the backend environment

If you are running locally, this is usually:

- `BACKEND_BASE_URL=http://127.0.0.1:8000`
- `FRONTEND_ORIGIN=http://127.0.0.1:5173`

If you are deployed, use your Render and Vercel URLs instead.

### Connection flow

1. Go to Settings.
2. Click the platform connection button.
3. The app redirects to the provider login flow.
4. Return to the app after authorization.
5. The callback completes the OAuth token exchange.
6. The connection status should switch to connected.

After deploying live X Engagement and Inbox support, reconnect X once and approve the newly requested `dm.read` scope. The existing X connection will not receive this permission until the OAuth consent flow is completed again. The app does not request `dm.write` because the inbox is view-only.

### Troubleshooting OAuth

If the connection fails, check:

- backend URL is correct
- frontend URL is correct
- the provider callback URL matches the backend route exactly
- the callback is not pointing to localhost when the app is deployed

### Keeping the X connection active

X access tokens expire, but the app can refresh them when X has issued a refresh token:

- The backend automatically refreshes X credentials shortly before a scheduled publish if they are near expiry.
- If Settings reports an expired X access token, use **Refresh access** when available.
- If the refresh token is unavailable or expired, reconnect X and approve the `offline.access` permission.

Before deploying this feature, set `X_REFRESH_TOKEN_ENCRYPTION_KEY` in the backend environment. Generate one with `python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"`, store it securely, and keep it unchanged for as long as encrypted tokens are stored. Apply the database migration from the `backend` directory using `alembic upgrade head` before starting the new backend version. Reconnect X once after deployment; existing connections cannot provide a refresh token retroactively.

---

## 5. Using the Content Workflow

### Example workflow

1. Set your brand strategy.
2. Add a source or content topic.
3. Generate ideas.
4. Select an idea and generate drafts.
5. Edit the draft if needed.
6. Submit the draft for review.
7. Approve it when satisfied.
8. Schedule it or manually publish it.
9. review the analytics afterward
10. use Research & Learn for private, evidence-linked recommendations when needed.

---

## 6. Scheduling and Publishing

### Scheduling

Approved drafts can be scheduled for a chosen date and time.

Use the schedule field in the Content Workspace and choose the exact date/time.

### Manual Publishing

For some platforms, you may choose manual publish instead of scheduling.

This is useful when:

- you want final human review
- you are testing a post before wider release
- your platform access is partially limited

---

## 7. Analytics and Experiments

The analytics area helps you understand what is working.

Use it to:

- view impressions and engagement totals for a selected checkpoint and platform
- inspect top-performing content
- enter metrics separately for each published X and LinkedIn post
- record or correct numbers at 24-hour, 7-day, 30-day, and 90-day checkpoints
- browse the newest 20 posts per platform or search and page through the full publication history
- compare experiment variants

Checkpoint age is measured from the publication timestamp: 24 hours, 7 days, 30 days (one month), and 90 days. Each checkpoint stores one editable cumulative snapshot per publication. Updating a saved checkpoint replaces its figures and analytics recalculate from the changed values. If figures are first entered after the checkpoint has passed, Canta labels that snapshot as a late entry. If a post is older than 90 days, new figures are stored in its 90-day checkpoint and marked late. Dashboard totals compare only the selected checkpoint; platform can also be filtered so unlike platform results are not mixed.

To add figures, select a post card or open **View all posts**, choose its measurement checkpoint, enter impressions, reactions, comments, reposts, and clicks, then save. Canta links the snapshot directly to that post's publication record and draft. It does not infer results from post text or match imported rows by title. CSV analytics import is no longer used.

The scheduled weekly metrics report includes snapshots recorded or edited during the preceding seven days. It groups cumulative figures by platform and checkpoint; it does not add unlike checkpoints together or imply that a late-entered snapshot belongs to the week the post was published. The current report is a metrics summary, not yet a full AI-generated set of post ideas or engagement recommendations.

Database schema changes must be applied with Alembic before starting a new backend version. App startup does not create missing tables. If a database reports that a table already exists during a migration, inspect the table structure and Alembic revision before stamping or changing anything; a stamp updates migration bookkeeping only and does not apply or validate schema changes.

---

## 8. Best Practices

- keep your strategy profile updated
- review quality warnings before approval
- avoid publishing without human approval
- validate OAuth URLs before deploying
- use realistic source material and avoid low-quality content inputs
- keep platform-specific tone and audience in mind for every draft

---

## 9. Troubleshooting

### App does not load

Check:

- frontend dependencies installed
- backend server running
- API URL points to the correct backend

### OAuth redirect fails

Check:

- backend is running on the correct URL
- callback URL matches provider settings
- frontend origin is correct in backend config

### Analytics data looks empty

Check:

- the post has a publication record in Canta
- the selected platform and checkpoint have saved metric snapshots
- the backend API is reachable from the frontend

### Quality warnings are excessive

Review the draft and adjust:

- tone and wording
- factual claims
- references and source quality
- unsupported statements

---

## 10. Quick Start Summary

If you want the shortest path:

1. set up Supabase
2. set up Groq
3. run backend locally or deploy it
4. run frontend locally or deploy it
5. set strategy
6. add sources
7. generate ideas
8. create and review drafts
9. connect LinkedIn/X
10. schedule or publish approved content
11. monitor analytics

---

## 11. Support and Maintenance

This project is intended to operate as a human-approved content system.

Use the app as a drafting and decision-support tool, not as an autonomous publisher.

For any production deployment, validate the live callback URLs, OAuth configuration, and environment variables before launching the app for real users.

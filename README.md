<div align="center">

# 🎵 Canta Social Copilot

**Your AI-powered social media strategy engine for X and LinkedIn.**

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Python](https://img.shields.io/badge/Python-3.11+-3776AB?logo=python&logoColor=white)](https://python.org)
[![React](https://img.shields.io/badge/React-18+-61DAFB?logo=react&logoColor=black)](https://react.dev)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.115+-009688?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com)

</div>

---

## Overview

**Canta Social Copilot** is an AI-driven content operations platform that helps creators and professionals research, draft, review, schedule, and analyze social media content for **X (Twitter)** and **LinkedIn** — all from a single, unified workspace.

Every public action is gated behind an approval and policy layer. Canta never publishes, comments, or engages on your behalf without explicit human authorization.

## ✨ Features

### Strategy & Voice Engine
- Brand identity, voice tone, audience segments, and content pillar configuration
- AI learns your writing style and adapts drafts to match

### Content Studio
- AI-powered idea generation from RSS feeds, URLs, notes, and documents
- Platform-specific draft generation (X posts, X threads, LinkedIn articles)
- Quality scoring with warnings for unsupported claims, repetition, and policy violations
- Image attachment support with cloud storage

### Publishing & Scheduling
- Full content lifecycle: **Idea → Draft → Review → Approved → Scheduled → Published**
- LinkedIn OAuth integration for direct API publishing
- X assisted-manual publishing workflow
- Content calendar with scheduled job management

### Analytics & Experiments
- Per-publication manual metric entry for X and LinkedIn
- Separate 24-hour, 7-day, 30-day, and 90-day metric checkpoints
- Performance comparisons limited to matching platforms and checkpoints
- Searchable, paginated history of all published posts
- A/B experiment tracking with variant-level metric comparison
- Automated weekly performance reports powered by AI

### Research & Learning
- User-initiated research grounded in sources you add, saved performance analysis, optionally your own connected X posts, and opt-in Tavily web search
- Workspace-specific preference memory and usefulness feedback shape later research requests
- Evidence-linked findings and content recommendations can be saved as ideas
- No background web browsing, LinkedIn feed reading, collection of other creators' posts, cross-user model training, or autonomous publishing
- Research posts, metric snapshots, reports, and related feedback expire after 12 months; users can delete them sooner
- Only bounded relevant evidence is sent to the configured AI provider for an explicit run; platform tokens are never sent
- URL/RSS ingestion is limited to user-provided sources and applies public-destination, content-type, redirect, and response-size checks; deployment egress controls are still recommended

### Engagement Assistant
- Context-aware reply drafting for conversations
- Voice-consistent response suggestions
- Manual approval required for every engagement action

### Security & Compliance
- Supabase Auth with JWT-verified API endpoints
- Full audit trail for every generated, edited, approved, and published item
- Release-level controls (Observe → Draft → Approve → Integrate → Schedule)
- Global publishing kill switch

## 🏗️ Architecture

```
┌──────────────────────────────────┐
│       React + TypeScript UI      │  ← Vercel
│         (Vite + Supabase Auth)   │
└──────────────┬───────────────────┘
               │ HTTPS + JWT
┌──────────────▼───────────────────┐
│       FastAPI Backend            │  ← Render
│  ├── Strategy & Voice Service    │
│  ├── Content Generation (Groq)   │
│  ├── Quality & Policy Engine     │
│  ├── Scheduling (APScheduler)    │
│  ├── Platform Adapters           │
│  │   ├── LinkedIn (OAuth API)    │
│  │   └── X (Manual + API)        │
│  └── Analytics & Reporting       │
└──────────────┬───────────────────┘
               │
┌──────────────▼───────────────────┐
│     Supabase (PostgreSQL)        │
│  ├── Database                    │
│  ├── Auth                        │
│  └── Storage (Images)            │
└──────────────────────────────────┘
```

## 🚀 Getting Started

### Prerequisites

- Python 3.11+
- Node.js 18+
- A [Supabase](https://supabase.com) project (free tier works)
- A [Groq](https://groq.com) API key (free tier available)

### Backend Setup

```bash
cd backend
python -m venv ../.venv
..\.venv\Scripts\Activate.ps1
pip install -e "../backend[dev]"

# Run database migrations
..\.venv\Scripts\alembic.exe upgrade head

# Start the development server
..\.venv\Scripts\uvicorn.exe app.main:app --reload --port 8000
```

Alembic is the only supported schema-upgrade mechanism; application startup does
not create or alter database tables. Run migrations against the intended
`DATABASE_URL` before starting a new backend version. If a table already exists
while Alembic reports an older revision, inspect its columns, constraints,
indexes, and foreign keys before considering `alembic stamp`; stamping changes
revision metadata without applying or validating a migration.

### Frontend Setup

```bash
cd frontend
npm ci
npm run dev
```

Open `http://127.0.0.1:5173` in your browser for local development.

### Quality Checks

Run the same checks locally that CI runs:

```bash
cd backend
python -m ruff check app tests
python -m pytest -q

cd ../frontend
npm ci
npm run lint
npm run build
```

GitHub Actions runs these backend and frontend checks on pushes and pull requests.

### Environment Configuration

This project supports both local development and deployed hosting. Use the split below:

- Backend values go into `.env.example`
- Frontend values go in .env.local.example`

**Backend** (`.env.example`):

| Variable | Description |
|---|---|
| `DATABASE_URL` | PostgreSQL connection string for Supabase or your deployed database |
| `SUPABASE_URL` | Supabase project URL |
| `SUPABASE_KEY` | Supabase anon/public key |
| `SUPABASE_SERVICE_ROLE_KEY` | Optional, preferred backend-only Storage key. Keep it secret and never expose it to the frontend. When set, Canta uses it for image uploads instead of `SUPABASE_KEY`. |
| `SUPABASE_JWKS_URL` | Optional URL for the Supabase project's public signing keys; defaults to `<SUPABASE_URL>/auth/v1/.well-known/jwks.json`. Backend access tokens must use ES256 (ECC P-256). |
| `BACKEND_BASE_URL` | Public base URL of the FastAPI backend, e.g. `http://127.0.0.1:8000` or your Render URL |
| `FRONTEND_ORIGIN` | Frontend origin used for CORS and redirect handling, e.g. `http://127.0.0.1:5173` or your Vercel URL |
| `INFERENCE_PROVIDER` | AI provider (`openai_compatible`) |
| `INFERENCE_BASE_URL` | Groq API base URL |
| `INFERENCE_API_KEY` | Your Groq API key |
| `INFERENCE_MODEL` | Model name (e.g. `gpt-oss-120b`) |
| `TAVILY_API_KEY` | Optional backend-only key for user-triggered web search in Research & Learn |
| `LINKEDIN_CLIENT_ID` | LinkedIn OAuth app client ID |
| `LINKEDIN_CLIENT_SECRET` | LinkedIn OAuth app client secret |
| `X_CLIENT_ID` | X OAuth app client ID |
| `X_CLIENT_SECRET` | X OAuth app client secret |
| `X_REFRESH_TOKEN_ENCRYPTION_KEY` | Fernet key used to encrypt X refresh tokens at rest. Generate with `python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"` and store only in the backend environment. |

**Frontend** (`.env.local.example`):

| Variable | Description |
|---|---|
| `VITE_SUPABASE_URL` | Supabase project URL |
| `VITE_SUPABASE_ANON_KEY` | Supabase anon/public key |
| `VITE_API_URL` | Backend API base URL, e.g. `http://127.0.0.1:8000` or your Render backend URL |

> OAuth callbacks use the backend public URL and the frontend origin configured in the backend env values.

Before deploying OAuth refresh-token support, set `X_REFRESH_TOKEN_ENCRYPTION_KEY` in the backend environment and run `alembic upgrade head` from the `backend` directory against the configured database. Keep the encryption key stable and backed up: changing or losing it makes saved X refresh tokens unreadable. Then reconnect X once to grant `offline.access` and save a refresh token. Existing X connections do not acquire a refresh token automatically; until reconnected, the app will prompt to reconnect when the access token expires.

The backend verifies Supabase access tokens with the project's published ES256 signing keys. Set `SUPABASE_URL` to the same Supabase project used by the frontend. `SUPABASE_JWKS_URL` is normally left blank so the backend derives the project's JWKS endpoint. When deploying this change, remove the obsolete `SUPABASE_JWT_SECRET` variable from Render, set or confirm `SUPABASE_URL`, and redeploy the backend. No frontend auth environment variable changes are required.

### Multi-user workspaces

Each authenticated Supabase user gets a private Canta workspace. User data and
social connections are scoped to that workspace; the initial product supports
one X and one LinkedIn connection per user, with no shared/team workspaces.
OAuth app credentials (`X_CLIENT_ID`/`X_CLIENT_SECRET` and
`LINKEDIN_CLIENT_ID`/`LINKEDIN_CLIENT_SECRET`) belong to the Canta operator and
are configured once on the backend. Invited users authorize their own social
accounts through the provider consent screen; they do not create developer
apps. Provider app approval, permissions, quotas, and provider-side charges
remain the operator's responsibility.

Access is invite-only: disable public sign-ups in Supabase Auth and invite
people through the Supabase Dashboard. Canta does not currently provide an
in-app invite or billing system. The invitation link must lead to Canta's
password-setup flow. In Supabase Dashboard, set the Auth **Site URL** to the
frontend URL, allow that URL in **Redirect URLs**, then open
**Authentication → Email Templates → Invite user** and set the invitation
button/link to:

```html
<a href="{{ .SiteURL }}/?token_hash={{ .TokenHash }}&amp;type=invite">
  Accept invitation and set your password
</a>
```

Keep the `token_hash` and `type=invite` query values intact. Canta verifies that
single-use invitation token, requires the invited user to choose and confirm a
password (at least 8 characters), and then opens their workspace. Do not use
the default `{{ .ConfirmationURL }}` link for this invitation template; that
link does not carry the token in the format Canta's password-setup flow expects.
The invited user should complete setup in the same browser where they opened
the email link. Test the customized template with a spare address before
inviting real users.

The Dashboard may gate template editing behind **Pro** when using Supabase's
built-in email service. The Invite user page also offers **Set up SMTP** as an
alternative: configure an external SMTP provider, then edit the template. This
is also the appropriate route for sending invitations to users outside the
Supabase organization team; Supabase's default SMTP service is restricted to
team addresses and has low sending limits. If considering Pro only to unlock
template editing, verify recipient eligibility for your project before
upgrading. **Configure Send Email hook** is a separate, more advanced option
for handling email delivery in your own workflow.

Before deploying the workspace migration, take and verify a PostgreSQL backup
and test the upgrade against a staging copy. Find the existing owner's UUID in
Supabase Dashboard → **Authentication → Users**, set it as
`CANTA_LEGACY_OWNER_USER_ID`, and keep the existing
`X_REFRESH_TOKEN_ENCRYPTION_KEY` unchanged and backed up. From `backend`, run
`alembic upgrade head` against the intended database. The migration assigns
existing records to that owner's workspace and encrypts any legacy social
tokens. Remove `CANTA_LEGACY_OWNER_USER_ID` after a successful upgrade. This
migration is intentionally not reversible because a downgrade would merge
private user data and decrypt credentials.

The migration enables and forces PostgreSQL row-level security, while the
backend also scopes ORM access by workspace. Verify the deployed database role
and PostgreSQL policy behavior in staging; RLS is not an effective boundary if
the runtime role can bypass it. Do not apply this migration to production until
the owner UUID, stable encryption key, and tested backup are confirmed.

The workspace research migration (`df4a8c21b6e3`) depends on the private
workspace migration (`c91f8e6a2d40`). It creates the research evidence, memory,
history, and feedback tables and adds citation metadata to ideas. Before
deploying the research feature, confirm that both migrations are included in
the target database's Alembic upgrade path, test them on a staging restore,
and verify workspace RLS with the actual runtime role. Do not apply them to
production until the owner UUID, stable token-encryption key, verified backup,
and staging checks are confirmed. The application does not migrate the database
automatically at startup.

### Supabase image storage

Draft images are private. In the Supabase Dashboard, select the project matching the backend's `SUPABASE_URL`, open **Storage**, and create a bucket named exactly `images`. Keep the bucket **Private** and configure its file-size and allowed MIME-type limits. The backend reads and writes images through the Supabase Storage API; Canta serves previews from an authenticated, workspace-checked endpoint rather than exposing public image URLs.

For durable private image storage, set the project's **service role key** as `SUPABASE_SERVICE_ROLE_KEY` in the backend environment. It bypasses Storage RLS, so keep it only in the trusted backend environment; never put it in a `VITE_` variable or frontend code. Do not add a public read policy or broad anonymous upload policy. If Supabase Storage is unavailable, the backend falls back to workspace-specific local `data/uploads` folders and the frontend reports that fallback. Render's local filesystem may be ephemeral, so this is for continuity and diagnosis, not durable storage.

## 🛡️ Safety Model

Canta Social Copilot is designed with safety as a core principle:

- **No browser automation** against X or LinkedIn
- **No password collection** or session replay
- **No CAPTCHA solving** or bot-detection avoidance
- **No scraping** of restricted pages, profiles, or connections
- **No autonomous engagement** — every public action requires human approval
- **Official APIs only** where access has been explicitly granted
- **Full audit trail** of every action taken

## 📦 Deployment

This project is designed to run on a cloud deployment stack while still supporting local development:

| Component | Recommended Host |
|---|---|
| Frontend | [Vercel](https://vercel.com) |
| Backend | [Render](https://render.com) |
| Database | [Supabase](https://supabase.com) |
| AI Engine | [Groq](https://groq.com) |

For deployed use, set the backend `BACKEND_BASE_URL` and `FRONTEND_ORIGIN` to the live Render and Vercel URLs respectively, and point `VITE_API_URL` in the frontend to the deployed backend URL.

## 📄 License

This project is licensed under the **MIT License** — see the [LICENSE](LICENSE) file for details.

```
MIT License

Copyright (c) 2026 G. A. (Ner0)

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```

## ✍️ Author

**G. A. (Ner0)**

---

<div align="center">
  <sub>Built with ❤️ for creators who value authenticity over automation.</sub>
</div>

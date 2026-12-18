# Social Media Copilot: Build and Implementation Plan

## 1. Project Summary

Build a social media copilot for managing an owner's presence on X and LinkedIn.
The system researches relevant topics, uses the configured brand strategy and
performance evidence, generates platform-specific content, organizes a
publishing calendar, and prepares engagement drafts.

Every public action requires human approval. The application uses official
platform APIs only where access has been granted. It will not automate a platform
website, evade security controls, scrape restricted data, solve CAPTCHAs, store
platform passwords, or manufacture engagement.

The current deployment supports PostgreSQL (including Supabase) and the project
retains SQLite for local tests/development. Hosting, database, storage, and model
provider costs depend on the operator's selected services; zero cost is not
guaranteed.

## Current Implementation Status (2026-12-08)

This is the implementation baseline, not a claim that the release gates have
passed.

- **Implemented:** strategy and voice storage; source-backed idea and draft
  workflows; approval, scheduling, official platform integrations, audit events,
  image upload fallback, and per-publication analytics snapshots.
- **Implemented:** manual cumulative metric snapshots at 24-hour, 7-day, 30-day,
  and 90-day checkpoints; late-entry marking; platform/checkpoint dashboard
  filters; newest-20 post views; searchable, paginated publication history.
- **Implemented in this change:** private per-user workspaces, workspace-scoped
  application data and social connections, authenticated per-user OAuth, and
  workspace-aware scheduled/background processing. Supabase invitation links
  now lead to a first-login password setup flow. The initial product supports
  one X and one LinkedIn account per workspace and no team sharing.
- **Accepted operating model:** invite-only access managed in Supabase; the
  Canta operator configures the shared X/LinkedIn developer apps; users authorize
  their own accounts. Provider usage limits and charges remain provider-side;
  Canta billing is deferred.
- **Open release gate:** the workspace migration has not been applied to the
  deployed database. Confirm the legacy owner's Supabase UUID and stable token
  encryption key, back up and test restore, and validate PostgreSQL RLS with the
  actual runtime role before rollout.
- **Implemented in this change:** weekly reports based on metric snapshots
  recorded or edited during the preceding seven days. The report keeps
  checkpoint/platform groups separate and reports only evidence it can support.
- **Added; release verification in progress:** a user-initiated, workspace-
  personalized research workflow using sources the user adds, deterministic
  performance analysis, optional posts and public metrics from that user's own
  connected X account, saved workspace preferences, and feedback. Reports retain
  citations and can be saved as ideas. Research observations and reports are
  retained for 12 months and may be deleted sooner by the user.
- **Research boundaries:** no other creators' posts, LinkedIn feed reading, or
  open-web browsing; no autonomous publishing; no cross-user model training.
  Only bounded evidence relevant to an explicit research request is sent to the
  configured AI provider. Tokens are not included. User-added web/RSS sources
  use bounded public-HTTP fetching, but outbound network controls remain a
  deployment responsibility.
- **Open:** full release hardening, remaining feature gaps, and release checks
  listed in the delivery status and release checklist below.
- The configured PostgreSQL database was inspected on 2026-12-08: Alembic
  revision `8b2c4d6e9f10` is head and the checkpoint table matches that
  migration. Runtime schema creation has been removed; future schema changes
  must be made and applied through Alembic.

## 2. Objectives

1. Reduce the time required to research, write, adapt, and schedule content.
2. Produce posts that consistently match the owner's voice and business goals.
3. Improve content decisions using measurable audience and post-performance data.
4. Make daily engagement easier by preparing relevant, context-aware reply drafts.
5. Maintain a complete approval and activity history for accountability.
6. Support local development while making deployed service requirements and
   possible costs explicit.
7. Keep each invited user's content, settings, social credentials, and jobs
    private to their own workspace.

## 3. Success Criteria

The MVP is successful when it can:

- Maintain a reusable voice, audience, and content-strategy profile.
- Give each invited user a private workspace with independently connected X
  and LinkedIn accounts and no cross-workspace data access.
- Collect ideas from approved RSS feeds, URLs, notes, and (when implemented)
  imported documents.
- Generate distinct X and LinkedIn drafts from the same idea.
- Flag unsupported claims, repetition, risky language, and missing sources.
- Move content through idea, draft, review, approval, and published states.
- Publish to an approved official integration or provide a fast manual workflow.
- Record editable per-publication metric snapshots at 24-hour, 7-day, 30-day,
  and 90-day checkpoints, and produce checkpoint-aware weekly reports.
- Recommend topics and conversations using supplied or lawfully accessed data.
- Preserve an audit trail of every generated, edited, approved, and published item.
- Run locally for development where configured; hosted services may incur costs.

## 4. Scope

### MVP Scope

- Authenticated user access through the configured authentication provider
- Brand, voice, audience, and goal configuration
- Content pillars and campaign management
- RSS, URL, text note, and document ingestion
- Source-backed idea generation
- X post and thread drafting
- LinkedIn post drafting
- Draft editing, version history, and approval
- Content calendar and publishing queue
- LinkedIn OAuth connection and permitted posting
- Official X publishing where authorized, plus assisted manual publishing
- Manual per-publication analytics entry at four checkpoints
- Post and audience-performance dashboard
- Engagement opportunity inbox
- Comment and reply drafting with manual approval
- Notifications inside the application
- Audit log and publishing kill switch
- Data export and deletion (release work; verify before claiming complete)

### Deferred Scope

- X search and automatic analytics beyond the currently supported official API
  paths; budget and provider limits must be validated before expansion
- LinkedIn organization-page features requiring additional approval
- Mobile applications
- Multi-user teams and role-based access control
- Automatic image generation
- Paid analytics providers
- Autonomous replies, comments, reactions, follows, or direct messages

### Prohibited Scope

- Browser automation against X or LinkedIn
- CAPTCHA solving or bot-detection avoidance
- Proxy rotation, fingerprint spoofing, or cookie injection
- Password collection or replaying login sessions
- Scraping restricted pages, profiles, followers, or connections
- Automated engagement bait, mass messaging, or coordinated amplification
- Posting or commenting without the configured approval policy

## 5. Operating Model

All content follows this state machine:

```text
Idea -> Draft -> In Review -> Approved -> Scheduled -> Published
                         \-> Rejected
Published -> Metric Snapshots Recorded/Updated -> Evaluated
```

Public actions use one of two execution modes:

1. **Official API mode:** The platform has granted the required OAuth scopes and
   the action is supported by its API.
2. **Assisted manual mode:** The application prepares the content, records
   approval, copies it to the clipboard or opens the relevant platform page, and
   waits for the owner to publish it.

Comments and replies remain individually approved in the MVP regardless of API
availability.

## 6. Recommended Technical Architecture

### Application Stack

- Backend: Python 3.12 and FastAPI
- Frontend: React, TypeScript, and Vite
- Database: PostgreSQL (including Supabase deployments) or SQLite for local
  development/tests, managed with SQLAlchemy and Alembic
- Background work: APScheduler with database-backed job records
- AI: configurable supported provider; Ollama is optional, not a guaranteed
  template fallback
- Retrieval: source-backed context and performance context; full-text historical
  retrieval remains a release backlog item
- Authentication: Supabase-compatible JWT verification in the deployed workflow
- Secrets: backend environment configuration and encrypted platform tokens
- Testing: Pytest is present; frontend and end-to-end automation remain release
  checks
- Packaging: Docker Compose as an option, plus native local startup scripts

### Major Components

```text
Web UI
  |
FastAPI application
  |-- Strategy and identity service
  |-- Research and ingestion service
  |-- Draft generation service
  |-- Content quality and policy checks
  |-- Approval and scheduling service
  |-- Platform integrations
  |     |-- LinkedIn OAuth/publishing
  |     |-- X OAuth/engagement
  |     \-- X official publishing and assisted manual flow
  |-- Analytics and recommendation service
  \-- Audit and security service
        |
      PostgreSQL / SQLite
```

Platform-specific behavior must stay behind adapters so API availability or
policy changes do not require changes to the content workflow.

## 7. Core Data Model

### Identity and Strategy

- `users`: local application users
- `social_accounts`: platform identity and connection status
- `brand_profiles`: biography, offers, expertise, positioning, and constraints
- `voice_profiles`: tone rules, vocabulary, examples, and forbidden patterns
- `audience_segments`: target roles, needs, interests, and desired actions
- `content_pillars`: strategic topics and target publishing ratios
- `campaigns`: bounded objectives, dates, offers, and measurement criteria

### Research and Content

- `sources`: feeds, URLs, notes, and uploaded documents
- `source_items`: normalized research material and metadata
- `ideas`: proposed content angles tied to sources and pillars
- `posts`: canonical content records and workflow state
- `post_variants`: X, X thread, and LinkedIn versions
- `post_versions`: immutable edit history
- `citations`: claims linked to supporting source material
- `media_assets`: locally stored images and attachment metadata

### Workflow and Integrations

- `approvals`: reviewer decisions, timestamps, and notes
- `scheduled_jobs`: intended actions and execution state
- `platform_publications`: platform IDs, URLs, and publication results
- `oauth_connections`: encrypted tokens and granted scopes
- `engagement_items`: supplied conversations and proposed responses
- `notifications`: warnings and tasks requiring attention
- `audit_events`: security-sensitive and public-action history

### Analytics

- `publication_metric_snapshots`: one editable cumulative record per publication
  and checkpoint (`24h`, `7d`, `30d`, `90d`)
- `metric_imports` and `post_metrics`: legacy tables; not used by the current
  analytics workflow and not automatically migrated because their checkpoint
  is unknown
- `audience_snapshots`: aggregate audience data at a point in time
- `weekly_reports`: generated findings and recommended experiments
- `experiments`: hypothesis, content variation, outcome, and conclusion

## 8. Functional Workstreams

### Workstream A: Strategy and Voice

Build an onboarding workflow that captures:

- Account purpose and business objectives
- Target audience segments
- Content pillars and desired proportions
- Examples of successful and unsuccessful writing
- Tone, vocabulary, formatting, and call-to-action preferences
- Sensitive topics, prohibited claims, and required disclaimers
- Publishing frequency and preferred time windows

Create a test screen that generates sample posts and lets the owner correct them.
Store those corrections as versioned voice examples.

### Workstream B: Research and Ideas

Implement connectors for:

- RSS and Atom feeds
- Individual web pages explicitly supplied by the owner
- Pasted notes
- Markdown, text, PDF, and DOCX uploads
- Manual conversation and post URLs

Normalize each item into title, author, publication date, source URL, extracted
text, tags, and ingestion timestamp. Deduplicate items using canonical URLs and
content hashes.

Generate an idea inbox containing:

- Proposed angle
- Target audience
- Content pillar
- Why the topic matters
- Supporting sources
- Suggested platform and format
- Freshness and relevance score

#### Workspace research and learning (first-release addition)

The Research & Learn workspace runs only when a user submits a question. It
retrieves up to five matching or selected user-added source items, deterministic
workspace performance analysis, and optionally a limited set of posts and
allowlisted public engagement metrics from that user's own connected X account.
It does not collect other creators' content, read LinkedIn feeds, or browse the
open web. The configured LLM receives only the question, bounded relevant
evidence, the saved brand strategy, workspace preferences, and prior feedback;
platform tokens are never included. Returned findings and recommendations must
cite evidence IDs supplied to that run. Recommendations can be saved as ideas,
but are never published automatically.

The workspace provides editable preference memory, usefulness feedback, saved
research history, and deletion controls. Research posts, metric snapshots,
reports, and related feedback expire after 12 months; users can delete them
earlier. This is database-backed retrieval and preference adaptation, not model
training, cross-user learning, or an autonomous agent with publishing authority.
User-added URL/RSS fetching validates public HTTP destinations and bounds
redirects, content types, and response size. Production egress/DNS controls are
still required to mitigate infrastructure-level risks such as DNS rebinding.

### Workstream C: Drafting and Quality Control

The generation pipeline will:

1. Retrieve the strategy, voice examples, relevant sources, and recent posts.
2. Create several hooks and select a recommended angle.
3. Produce separate X and LinkedIn variants.
4. Extract factual claims and verify that each has source support.
5. Compare the draft against recent posts for semantic repetition.
6. Run quality, safety, and platform-policy checks.
7. Save the output as a draft with generation metadata.

Draft checks will include:

- Unsupported or outdated claims
- Excessive similarity to source text
- Duplicate or repetitive content
- Tone mismatch
- Sensitive information
- Excessive hashtags or mentions
- Engagement bait and unsolicited promotional language
- Length and formatting constraints
- Missing disclosure or attribution

### Workstream D: Review, Calendar, and Publishing

Create:

- Kanban workflow for content states
- Calendar with drag-and-drop scheduling
- Side-by-side X and LinkedIn editor
- Source and claim inspection panel
- Approve, reject, revise, schedule, and cancel actions
- Conflict detection for duplicate times or excessive posting frequency

The scheduler must revalidate approval, connection status, and current content
before executing any job. An edit after approval must invalidate that approval.

### Workstream E: Platform Integrations

#### LinkedIn

- Register an application and configure OAuth redirect URLs.
- Request only the scopes needed for approved member posting.
- Implement authorization-code OAuth with state and PKCE where supported.
- Encrypt refresh/access tokens at rest.
- Publish only approved content through supported endpoints.
- Record API request IDs, platform post IDs, status, and errors.
- Fall back to assisted manual publishing when permission is unavailable.

#### X

- The application has X OAuth/engagement and official publishing paths, plus
  assisted manual publishing.
- Never collect the user's X password or browser session.
- Enable public actions only with granted scopes and recorded human approval.
- Verify provider limits and spending controls before production use; a hard
  monthly budget guard remains a release check.

### Workstream F: Engagement Assistant

Users can add conversations by pasting text, URLs, or importing permitted data.
The system will:

- Summarize the context and identify the author's likely point.
- Check whether a response adds information, experience, or a useful question.
- Draft multiple response options in the owner's voice.
- Flag conflict, sensitive claims, and insufficient context.
- Require the owner to review and publish each response.

The recommendation score should prioritize relevance and relationship value, not
raw posting volume.

### Workstream G: Analytics and Learning

Record editable metric snapshots against individual published posts, with separate
24-hour, 7-day, 30-day, and 90-day checkpoints. Provide a searchable, paginated
publication history so results can be entered and corrected per post.

The current UI displays the newest 20 posts per platform and provides an archive
for older publications. Each saved snapshot is cumulative for that checkpoint;
editing it replaces that checkpoint's figures. Late entries are labeled, and
posts older than 90 days are recorded at the 90-day checkpoint as late. CSV
analytics import was removed by product decision.

The scheduled weekly report selects snapshots whose `recorded_at` timestamp was
created or updated in the preceding seven days. It groups results by platform and
checkpoint, reports cumulative values without adding different checkpoints
together, and does not treat the update window as the post's publication period.
Only groups with at least three non-late publications can support directional
format or pillar comparisons. The report is currently metrics-only; it does not
claim audience themes, reply opportunities, or AI-generated post ideas.

Implemented calculations:

- Impressions, tracked interactions, and rates grouped by platform/checkpoint
- Directional format and pillar comparisons where the minimum sample is met
- A saved weekly snapshot-update report

Still planned:

- Click/conversion goals and follower/connection growth over time
- Comparisons by hook, length, and publishing time
- Audience-question themes and repeat/high-value engagement signals
- Three evidence-linked post recommendations
- Five engagement opportunities
- One measurable content experiment for the next week
- A user-facing weekly report history and clear controls for generating or
  reviewing reports

Any future recommendation must explain its evidence, measurement checkpoint,
platform, and sample size. Do not mix platform/checkpoint groups or present
observational comparisons as causal findings.

## 9. Security and Privacy Requirements

- Use OAuth instead of platform passwords.
- Encrypt tokens and sensitive configuration at rest.
- Never write tokens, full post bodies, or personal data to application logs.
- Validate OAuth state and redirect targets.
- Apply CSRF protection to state-changing browser requests.
- Derive workspace access only from verified Supabase identity; enforce
  workspace ownership on reads, writes, foreign-key references, and background
  jobs, with PostgreSQL RLS as defense in depth.
- Restrict uploaded file types and sizes.
- Sanitize rendered source and post content.
- Bind the local server to localhost by default.
- Require reauthentication for exports, token changes, and destructive actions.
- Provide one control to disable all scheduled publishing.
- Make all public actions idempotent to prevent duplicate posts after retries.
- Support complete local export and deletion of stored user data.
- Use Alembic as the sole schema-upgrade mechanism. Application startup must not
  create or mutate application tables; deployers apply migrations explicitly
  before starting a new version.

## 10. Delivery Plan

### Phase 0: Foundation and Policy Guardrails — Implemented; verify release gates

**Duration:** 2-3 days

- Confirm platform accounts and intended use.
- Create repository, development standards, and environment templates.
- Record allowed, approval-required, and prohibited actions.
- Create the adapter contracts and workflow state machine.
- Add automated checks preventing unapproved public actions.

**Exit criteria:** The architecture, action policy, and MVP acceptance tests are
documented and agreed.

### Phase 1: Application Foundation — Core implemented; hardening remains

**Duration:** 1 week

- Maintain the FastAPI/React application and SQLAlchemy/Alembic migrations for
  PostgreSQL deployments and SQLite development/tests.
- Implement authenticated access and settings.
- Add the primary navigation and application layout.
- Implement brand, voice, audience, pillar, and campaign configuration.
- Add audit events and structured application logging.

**Exit criteria:** A user can configure and persist a complete strategy profile.

### Phase 2: Research and Content Studio — Core implemented; document ingestion/search remain

**Duration:** 1-2 weeks

- Implement source ingestion and deduplication.
- Add full-text retrieval for sources and historical content.
- Maintain explicit provider errors; do not imply an available template fallback.
- Build idea generation and source-backed drafting.
- Add platform variants, editing, and version history.
- Implement first-pass quality and repetition checks.

**Exit criteria:** A source can become reviewed X and LinkedIn drafts with traceable
supporting material.

### Phase 3: Approval and Scheduling — Core implemented; failure/recovery verification remains

**Duration:** 1 week

- Implement workflow transitions and permissions.
- Build the content calendar and scheduled-job engine.
- Invalidate approval after material edits.
- Add retries, idempotency, failure handling, and the kill switch.
- Implement the X assisted-manual workflow.

**Exit criteria:** Approved content can be scheduled, safely prepared for manual
publication, and fully audited.

### Phase 4: Platform Integrations — Implemented; verify live-account release requirements

**Duration:** 1 week, excluding external approval time

- Configure the developer application and OAuth flow.
- Store tokens securely.
- Implement permitted publishing and error handling.
- Record publication results.
- Add manual fallback for missing scopes or API failures.

**Exit criteria:** An approved post can be published to a connected test account
through an official integration, or safely routed to manual publishing.

The application currently contains X OAuth/engagement and publishing paths as
well as LinkedIn integration. Confirm granted scopes, provider policy, spending
limits, and test-account behavior before enabling production publishing.

### Phase 5: Analytics, Engagement, and Workspace Learning — Core implemented; release verification remains

**Duration:** 1-2 weeks

- Implement manual per-publication checkpoint entry and searchable publication history.
- Build metric calculations and dashboards.
- Add conversation intake and response drafting.
- Generate weekly reports from checkpoint snapshots and explain supported comparisons.
- Add experiment tracking.
- Add user-triggered, evidence-linked research that combines user-added sources,
  the workspace's saved performance context, own-account X posts when selected,
  saved preferences, and user feedback.
- Retain research data for 12 months, enforce workspace isolation, provide
  deletion controls, and limit AI context to relevant evidence for each run.

**Exit criteria:** Saved checkpoint snapshots feed dashboards and the weekly
metrics report; users can prepare context-aware replies without autonomous
engagement and run private, evidence-linked research without autonomous
publishing. Validate the new migration, PostgreSQL RLS, retention/deletion,
provider boundaries, and source-fetch egress controls before production rollout.

### Phase 6: Hardening and Release — Open

**Duration:** 1 week

- Add end-to-end tests for all critical workflows.
- Perform token, upload, injection, and duplicate-action security tests.
- Test backup, restore, export, and deletion.
- Validate the private-workspace migration and row-level security using a
  staging database and the deployed runtime database role.
- Verify desktop and mobile layouts.
- Package local startup and upgrade scripts.
- Run a two-week pilot with publishing approvals enabled.

**Exit criteria:** No critical defects, no duplicate public actions, and all
security and workflow acceptance tests pass.

The original duration estimate is historical; remaining effort depends on the
open checklist and external platform approvals.

## 11. Testing Strategy

### Unit Tests

- State transitions and approval invalidation
- Draft quality rules
- Metric calculations
- Source deduplication
- Scheduling and retry rules
- Adapter request construction
- Encryption and token-expiry handling

### Integration Tests

- Database migrations and rollback tests; PostgreSQL schema/revision verification
- OAuth callback and token refresh
- LinkedIn sandbox or test-account publishing
- Per-publication checkpoint metric recording and late-entry handling
- Weekly reports use only snapshots recorded/edited in the seven-day report
  window and never combine checkpoints/platforms
- Local model timeout and fallback behavior
- Scheduler restart and recovery

### End-to-End Tests

- Configure strategy -> ingest source -> generate draft -> approve -> publish
- Edit approved post -> verify approval is removed
- Cancel scheduled post -> verify no platform action occurs
- Simulate timeout -> verify no duplicate publication
- Disable publishing globally -> verify all jobs stop
- Save/edit checkpoint snapshots -> generate the weekly snapshot-update report
- Disconnect platform -> verify tokens are removed

## 12. Deployment and Cost

The app supports local development and hosted deployment. The configured
production database is PostgreSQL through Supabase; SQLite is retained for local
development and isolated tests. Images use a private Supabase Storage bucket
when configured and otherwise fall back to workspace-specific backend-local
storage.

Deployments may use hosted app, database, storage, and inference services and may
incur costs. Free tiers and provider availability are subject to change. X and
LinkedIn API permissions and usage limits are controlled by the providers.
Backend-local image fallback storage may be ephemeral on hosted platforms and
must not be treated as durable storage.

All schema changes are applied explicitly from the backend directory with
`alembic upgrade head` before deploying the matching application version.
Application startup does not create tables. Backups and restore procedures are
still a release requirement.

## 13. Release Controls

Use progressive release levels:

1. **Observe:** Research, analytics, and suggestions only.
2. **Draft:** Generate content but perform no publishing actions.
3. **Approve:** Enable assisted manual publication.
4. **Integrate:** Enable individually approved official API publication.
5. **Schedule:** Enable pre-approved scheduled posts with strict limits.

Comments, replies, reactions, follows, and direct messages do not progress beyond
individual approval in the initial product. The initial multi-user model is
private, invite-only workspaces, with no collaboration or in-app billing.

## 14. Key Risks and Mitigations

| Risk | Mitigation |
| --- | --- |
| Platform permission changes | Isolated adapters and manual fallbacks |
| Account restriction | Official APIs, conservative limits, and human approval |
| Hallucinated claims | Source retrieval, claim extraction, and review flags |
| Repetitive content | Similarity checking against recent publication history |
| Duplicate posting | Idempotency keys and stored publication state |
| Token theft | OS credential storage, encryption, and redacted logs |
| Model outage, cost, or quality | Configurable provider, explicit errors, and evidence-based prompts |
| Misleading analytics | Visible formulas, sample sizes, and confidence warnings |
| Scheduler unavailable | Startup recovery and visible missed-job alerts |
| Scope expansion | Fixed MVP acceptance criteria and deferred-feature register |

## 15. Remaining Backlog

### Priority 0 — Release confidence

- Verify migrations/rollback and backup/restore procedures in isolated test
  databases before future production schema changes.
- Complete end-to-end publishing, retry/idempotency, kill-switch, OAuth, and
  upload security tests against approved test accounts.
- Complete export/deletion and reauthentication controls.
- Finish the supervised pilot and document its findings.
- Before the workspace rollout, take and verify a production PostgreSQL
  backup; test the migration and restore against staging.
- Confirm the existing owner's Supabase Auth UUID and stable Fernet key; apply
  the workspace migration only after preflight and remove the one-time owner
  environment variable afterward.
- Verify PostgreSQL RLS policies using the actual runtime role and confirm
  that role cannot bypass RLS; run cross-workspace API and worker isolation
  checks against PostgreSQL.
- Disable public Supabase sign-ups, test invitation onboarding, and verify
  users can connect and disconnect only their own X and LinkedIn accounts.

### Priority 1 — Product completion

- Markdown/text/PDF/DOCX source ingestion and safe extraction.
- Source/history full-text retrieval.
- User-facing weekly report history, error/status display, and evidence-linked
  recommendations.
- Audience themes, engagement opportunities, measurable experiments, and
  metrics for follower growth/conversions where data exists.
- Durable backup, restore, export, and deletion workflows.

### Priority 2 — Deferred scope

- Campaign experiments
- Media library
- Improved recommendation ranking
- Organization-page support
- Expanded X API search/analytics subject to provider access, cost, and limits
- Mobile support

## 16. Definition of Done

A feature is complete only when:

- Its success and failure paths are implemented.
- Its platform and security constraints are enforced in code.
- Relevant unit and integration tests pass.
- Public actions are idempotent and audited.
- Errors are visible and actionable in the interface.
- User documentation and configuration examples are updated.
- Any hosted or paid dependency is documented, configured only in the backend,
  and has an explicit operational cost/availability note.

## 17. Current Release Checklist

Status reflects repository and configured-database checks on 2026-12-08.

### Completed in this implementation pass

- [x] Implement per-user workspace ownership, workspace-scoped ORM access and
  OAuth, and workspace-aware publishing/source/report workers.
- [x] Add workspace isolation, OAuth callback, and private image retrieval tests.
- [x] Add the invited-user password-setup flow and document the required
  Supabase invitation email template.
- [x] Inspect the configured PostgreSQL checkpoint table, its constraints/index,
  and Alembic revision. It matches revision `8b2c4d6e9f10`, which is the current
  head.
- [x] Remove runtime `Base.metadata.create_all()` from application startup.
- [x] Make the weekly report select snapshots recorded or edited during the
  preceding seven days and keep checkpoint/platform groups separate.
- [x] Replace the legacy `PostMetric` weekly-report aggregation path.
- [x] Add focused tests for the reporting window, checkpoint separation, late
  entries, and the no-data case.
- [x] Update setup and analytics documentation to match explicit Alembic
  upgrades and manual checkpoint entry.

### Open release gates

- [x] Complete backend tests (61 passed), frontend lint, and production build.
- [ ] Run documented deployment smoke tests on the release candidate.
- [x] Verify the full Alembic chain, including the private-workspace migration,
  upgrades a clean isolated SQLite database.
- [ ] Verify migration rollback behavior in an isolated test database.
- [ ] Back up the deployed PostgreSQL database and test restoring that backup
  before any future production schema change.
- [ ] Exercise the complete approval, publish, failure/retry, and duplicate
  prevention paths against approved platform test accounts.
- [ ] Complete upload, OAuth/token, access-control, and log-redaction security
  checks.
- [ ] Verify responsive desktop/mobile behavior and actionable UI errors.
- [ ] Complete a supervised pilot and document its findings before enabling
  scheduled production publishing.
- [ ] Before the workspace rollout, take and verify a production PostgreSQL
  backup; test the migration and restore against staging.
- [ ] Confirm the existing owner's Supabase Auth UUID and stable Fernet key,
  apply the workspace migration only after preflight, and remove the one-time
  owner environment variable afterward.
- [ ] Verify PostgreSQL RLS policies using the actual runtime role and confirm
  that role cannot bypass RLS; run cross-workspace API and worker isolation
  checks against PostgreSQL.
- [ ] Disable public Supabase sign-ups, test invitation onboarding, and verify
  the customized invite email verifies, allows password setup and later
  sign-in, and gives users access only to their own workspace and social
  connections.

### Remaining product work

- [ ] Add Markdown/text/PDF/DOCX source uploads and safe extraction.
- [ ] Add source/history full-text retrieval and measure its relevance.
- [ ] Implement and test complete data export/deletion and backup/restore flows.
- [ ] Expand reports with evidence-linked post ideas, engagement opportunities,
  recurring audience themes, and measurable experiments; do not infer missing
  evidence.
- [ ] Add a user-facing weekly report history and clear report status/errors.
- [ ] Add follower/connection growth and click/conversion measurements where
  the data is available.
- [ ] Measure first-load performance and consider lazy-loading workspace
  screens; the current Vite build passes but warns that its main JavaScript
  chunk exceeds the default 500 kB threshold.

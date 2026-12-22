export interface BrandProfile {
  display_name: string;
  account_purpose: string;
  biography: string;
  expertise: string[];
  offers: string[];
  business_goals: string[];
  sensitive_topics: string[];
  required_disclosures: string[];
}

export interface VoiceProfile {
  tone: string[];
  preferred_vocabulary: string[];
  avoided_vocabulary: string[];
  formatting_preferences: string;
  call_to_action_style: string;
  writing_examples: string[];
}

export interface AudienceSegment {
  id?: number;
  name: string;
  description: string;
  needs: string[];
  interests: string[];
  desired_action: string;
}

export interface ContentPillar {
  id?: number;
  name: string;
  description: string;
  target_percentage: number;
  example_topics: string[];
}

export interface Strategy {
  brand: BrandProfile;
  voice: VoiceProfile;
  audiences: AudienceSegment[];
  pillars: ContentPillar[];
}

export type ReleaseLevel =
  | "observe"
  | "draft"
  | "approve"
  | "integrate"
  | "schedule";

export interface AppSettings {
  release_level: ReleaseLevel;
  publishing_enabled: boolean;
}

export interface SourceData {
  id: number;
  name: string;
  source_type: "rss" | "url" | "note";
  uri_or_content: string;
  status: string;
  last_fetched_at?: string;
  created_at: string;
  updated_at: string;
}

export interface SourceItemData {
  id: number;
  source_id?: number;
  title: string;
  author: string;
  url: string;
  content: string;
  canonical_url: string;
  content_hash: string;
  published_at?: string;
  ingested_at: string;
}

export interface ResearchFindingData {
  statement: string;
  evidence_ids: string[];
  limitation: string;
}

export interface ResearchRecommendationData {
  title: string;
  rationale: string;
  draft_brief: string;
  evidence_ids: string[];
  confidence: "low" | "moderate" | "high";
}

export interface ResearchEvidenceData {
  id: string;
  kind: string;
  title: string;
  url?: string;
  excerpt: string;
  published_at?: string | null;
  observed_metrics?: Record<string, number>;
  metrics_observed_at?: string | null;
}

export interface ResearchRunData {
  id: number;
  question: string;
  summary: string;
  findings: ResearchFindingData[];
  recommendations: ResearchRecommendationData[];
  evidence_catalog: ResearchEvidenceData[];
  created_at: string;
  expires_at: string;
}

export interface WorkspaceMemoryData {
  content: string;
  updated_at: string | null;
}

export interface ContentIdeaData {
  id: number;
  title: string;
  summary: string;
  status: string;
  source_type: string;
  source_ref: string;
  pillar_id?: number;
  audience_id?: number;
  relevance_score: number;
  proposed_angle: string;
  created_at: string;
  updated_at: string;
}

export interface ContentDraftData {
  id: number;
  idea_id: number;
  platform: string;
  variant_type: string;
  title: string;
  body: string;
  image_path?: string;
  experiment_id?: number;
  experiment_variant?: string;
  status: string;
  quality_score: number;
  warnings: string[];
  citations: Array<{ claim: string; source_url: string }>;
  version: number;
  created_at: string;
  updated_at: string;
}

export interface ContentOverviewSummaryData {
  pending_review_count: number;
  approved_count: number;
  published_count: number;
  attention_count: number;
  upcoming_jobs_count: number;
  upcoming_jobs: Array<{
    id: number;
    draft_id: number;
    platform: string;
    scheduled_at: string;
    title: string;
    body: string;
  }>;
}

export const emptyStrategy: Strategy = {
  brand: {
    display_name: "",
    account_purpose: "",
    biography: "",
    expertise: [],
    offers: [],
    business_goals: [],
    sensitive_topics: [],
    required_disclosures: [],
  },
  voice: {
    tone: [],
    preferred_vocabulary: [],
    avoided_vocabulary: [],
    formatting_preferences: "",
    call_to_action_style: "",
    writing_examples: [],
  },
  audiences: [],
  pillars: [],
};

export interface ScheduledJob {
  id: number;
  draft_id: number;
  platform: string;
  scheduled_at: string;
  status: string;
  execution_log: Record<string, unknown>;
  created_at: string;
}

export interface AnalyticsTopPost {
  platform_post_id: string;
  platform: string;
  title: string;
  impressions: number;
  reactions: number;
}

export interface AnalyticsDashboardData {
  total_impressions: number;
  total_reactions: number;
  top_posts: AnalyticsTopPost[];
  pillar_performance: Array<{
    name: string;
    impressions: number;
    reactions: number;
  }>;
}

export type MetricCheckpoint = "24h" | "7d" | "30d" | "90d";

export interface PublicationMetricSnapshot {
  checkpoint: MetricCheckpoint;
  impressions: number;
  reactions: number;
  comments: number;
  reposts: number;
  clicks: number;
  recorded_at: string;
  is_late: boolean;
}

export interface PublishedPublicationData {
  publication_id: number;
  draft_id: number;
  platform_post_id: string;
  platform: string;
  title: string;
  published_at: string;
  platform_post_url?: string;
  metrics: Partial<Record<MetricCheckpoint, PublicationMetricSnapshot>>;
}

export interface PublishedPublicationsPage {
  items: PublishedPublicationData[];
  total: number;
  offset: number;
  limit: number;
}

export interface DraftReplyData {
  draft_reply: string;
}

export interface XPublicMetrics {
  like_count?: number;
  repost_count?: number;
  reply_count?: number;
}

export interface XAccountData {
  id?: string;
  name: string;
  username: string;
}

export interface XPost {
  id: string;
  text: string;
  created_at?: string;
  conversation_id?: string;
  public_metrics?: XPublicMetrics;
  url?: string;
}

export interface XMention extends XPost {
  author: {
    id?: string;
    name?: string;
    username?: string;
    profile_image_url?: string;
  };
}

export interface XEngagementData {
  account: XAccountData;
  posts: XPost[];
  mentions: XMention[];
}

export interface XDirectMessage {
  id: string;
  sender_id: string;
  sender_name: string;
  sender_username: string;
  is_me: boolean;
  text: string;
  created_at?: string;
}

export interface XDirectMessageConversation {
  id: string;
  participant: string;
  participant_username: string;
  messages: XDirectMessage[];
}

export interface XDirectMessagesData {
  account: XAccountData;
  conversations: XDirectMessageConversation[];
  limited_to_recent_events: boolean;
}

export interface OAuthConnectionData {
  connected: boolean;
  platform: string;
  account_name?: string;
  expires_at?: string;
  token_expired?: boolean;
  refresh_token_available?: boolean;
}

export interface AABExperimentData {
  id: number;
  name: string;
  hypothesis: string;
  start_date: string;
  end_date?: string;
  status: string;
  created_at: string;
  metrics?: Record<string, { impressions: number; reactions: number; posts: number }>;
}

export interface WeeklyReportData {
  id: number;
  week_start: string;
  week_end: string;
  total_impressions: number;
  total_reactions: number;
  top_pillar_id?: number;
  top_post_id?: string;
  insights_text: string;
  created_at: string;
}

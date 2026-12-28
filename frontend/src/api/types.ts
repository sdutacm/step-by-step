export interface OrgSummary {
  org_id: number
  slug: string
  name: string
  role: 'org_admin' | 'member' | string
  status: string
  display_name: string
  student_id: string
}

export interface RemoteBindingSummary {
  platform: string
  handle: string | null
  auth_mode: string
  is_valid: boolean
  last_synced_at: string | null
}

export interface CurrentUser {
  id: number
  sdut_username: string
  sdut_user_id: number | null
  nickname: string
  avatar_url: string | null
  status: string
  is_superadmin: boolean
  last_login_at: string | null
  organizations: OrgSummary[]
  remote_bindings: RemoteBindingSummary[]
}

export interface OrgItem {
  id: number
  slug: string
  name: string
  description: string
  is_active: boolean
  member_count: number
  plan_count: number
  list_count: number
  my_role: string | null
  created_at: string
}

export interface OrgList {
  items: OrgItem[]
  total: number
  page: number
  page_size: number
}

export interface MemberPlatformBinding {
  platform: string
  handle: string | null
  is_valid: boolean
}

export interface OrgMember {
  user_id: number
  sdut_username: string
  nickname: string
  user_status: string
  role: 'org_admin' | 'member'
  status: 'active' | 'pending' | 'rejected'
  display_name: string
  student_id: string
  joined_at: string
  bindings: MemberPlatformBinding[]
}

export interface OrgMemberList {
  items: OrgMember[]
  total: number
  page: number
  page_size: number
}

export interface OrgInvite {
  id: number
  org_id: number
  code: string
  require_approval: boolean
  max_uses: number | null
  used_count: number
  expires_at: string | null
  is_enabled: boolean
  created_at: string
}

export interface ImportRowPreview {
  row_number: number
  sdut_username: string
  display_name: string
  student_id: string
  reason: string | null
}

export interface ImportPreview {
  preview_token: string
  to_create: ImportRowPreview[]
  to_link: ImportRowPreview[]
  skipped: ImportRowPreview[]
}

export interface ImportCommitResult {
  created_count: number
  linked_count: number
  skipped_count: number
}

export interface ProblemListSummary {
  id: number
  org_id: number | null
  slug: string | null
  title: string
  description: string
  is_builtin: boolean
  cloned_from_id: number | null
  item_count: number
  updated_at: string
}

export interface ProblemListItem {
  id: number
  problem_id: number
  platform: string
  source_label: string
  remote_problem_key: string
  title: string
  source_url: string
  specialty: string
  topic: string
  position: number
}

export interface ProblemListDetail {
  id: number
  org_id: number | null
  slug: string | null
  title: string
  description: string
  is_builtin: boolean
  cloned_from_id: number | null
  updated_at: string
  items: ProblemListItem[]
}

export interface SampleCase {
  input: string
  output: string
}

export interface ProblemStatement {
  description_html: string
  input_html: string
  output_html: string
  samples: SampleCase[]
  hint_html: string
}

export interface ProblemDetail {
  id: number
  platform: string
  source_label: string
  remote_problem_key: string
  title: string
  source_url: string
  supports_direct_submit: boolean
  time_limit_ms: number | null
  memory_limit_kb: number | null
  statement_status: string
  statement_error: string | null
  statement_fetched_at: string | null
  statement: ProblemStatement | null
}

export interface LanguageOption {
  id: string
  name: string
  compiler: string | null
}

export interface RemoteBindingDetail {
  platform: string
  label: string
  supports_direct_submit: boolean
  auth_modes: string[]
  is_bound: boolean
  handle: string | null
  auth_mode: string | null
  is_valid: boolean
  last_synced_at: string | null
  last_sync_error: string | null
}

export interface SubmissionItem {
  id: number
  user_id: number
  problem_id: number
  platform: string
  remote_run_id: string
  source: 'site' | 'remote_sync' | string
  verdict: string
  raw_verdict: string
  language: string | null
  time_ms: number | null
  memory_kb: number | null
  compile_info: string | null
  remote_url: string | null
  submitted_at: string
  can_view_code: boolean
  code: string | null
}

export interface SubmissionFeedItem {
  id: number
  user_id: number
  sdut_username: string
  display_name: string
  student_id: string
  problem_id: number
  platform: string
  source_label: string
  remote_problem_key: string
  problem_title: string
  remote_run_id: string
  source: 'site' | 'remote_sync' | string
  verdict: string
  raw_verdict: string
  language: string | null
  time_ms: number | null
  memory_kb: number | null
  remote_url: string | null
  submitted_at: string
  can_view_code: boolean
}

export interface SubmissionFeedResponse {
  items: SubmissionFeedItem[]
  page_size: number
  next_cursor: string | null
  has_more: boolean
}

export interface ScrapeLogItem {
  id: number
  category: 'problem_fetch' | 'remote_submit' | 'submission_sync' | 'plan_sync' | 'steps_sync' | string
  platform: string
  target: string
  status: 'success' | 'failed' | string
  duration_ms: number | null
  summary: string
  error: string | null
  detail_json: Record<string, unknown> | null
  user_id: number | null
  sdut_username: string | null
  created_at: string
}

export interface ScrapeLogListResponse {
  items: ScrapeLogItem[]
  total: number
  page: number
  page_size: number
}

export interface HeatmapDayItem {
  date: string
  count: number
  ac_count: number
}

export interface ProfileRecentSubmission {
  id: number
  problem_id: number
  platform: string
  source_label: string
  remote_problem_key: string
  problem_title: string
  verdict: string
  language: string | null
  submitted_at: string
}

export interface CFRatingPoint {
  contest_id: number
  contest_name: string
  rank: number
  old_rating: number
  new_rating: number
  updated_at: string
}

export interface CFProfileStats {
  handle: string
  rating: number | null
  max_rating: number | null
  rank: string | null
  max_rank: string | null
  history: CFRatingPoint[]
}

export interface UserProfile {
  id: number
  sdut_username: string
  sdut_user_id: number | null
  nickname: string
  avatar_url: string | null
  status: string
  last_login_at: string | null
  created_at: string
  organizations: {
    org_id: number
    slug: string
    name: string
    role: string
    display_name: string
    student_id: string
  }[]
  bindings: {
    platform: string
    handle: string | null
    is_valid: boolean
  }[]
  total_solved: number
  total_submissions: number
  solved_by_platform: Record<string, number>
  active_days: number
  current_streak: number
  longest_streak: number
  heatmap_start: string
  heatmap_end: string
  available_years: number[]
  heatmap_days: HeatmapDayItem[]
  recent_submissions: ProfileRecentSubmission[]
  codeforces: CFProfileStats | null
}

export interface PlanSummary {
  id: number
  org_id: number
  title: string
  description: string
  start_at: string | null
  end_at: string | null
  include_all_members?: boolean
  hide_others_progress: boolean
  status: string
  last_synced_at: string | null
  list_count: number
  member_count: number
  problem_count: number
  solved_pairs: number
  submission_count: number
  pass_rate: number
  updated_at: string
}

export interface PlanDetail {
  id: number
  org_id: number
  title: string
  description: string
  start_at: string | null
  end_at: string | null
  include_all_members?: boolean
  hide_others_progress: boolean
  status: string
  last_synced_at: string | null
  lists: { list_id: number; title: string; item_count: number }[]
  member_ids: number[]
  updated_at: string
}

export interface MatrixProblemColumn {
  problem_id: number
  list_id: number
  list_title: string
  specialty: string
  topic: string
  platform: string
  source_label: string
  remote_problem_key: string
  title: string
  source_url: string
  solved_count: number
  on_time_count: number
  attempted_count: number
}

export interface MatrixMemberRow {
  user_id: number
  sdut_username: string
  display_name: string
  student_id: string
  solved_count: number
  on_time_count: number
  late_count: number
  attempted_count: number
}

export interface MatrixCell {
  status: 'ac_on_time' | 'ac_late' | 'attempted'
  attempts: number
  first_ac_at: string | null
  last_verdict: string
}

export interface PlanMatrix {
  plan: {
    id: number
    org_id: number
    title: string
    description: string
    start_at: string | null
    end_at: string | null
    hide_others_progress: boolean
    status: string
    last_synced_at: string | null
    total_member_count: number
  }
  problems: MatrixProblemColumn[]
  members: MatrixMemberRow[]
  cells: Record<string, MatrixCell>
}

export interface PlatformStatItem {
  platform: string
  problem_count: number
  submission_count: number
  ac_count: number
}

export interface DailySubmissionPoint {
  date: string
  total: number
  ac: number
}

export interface VerdictStatItem {
  verdict: string
  count: number
}

export interface PublicStatsOverview {
  total_users: number
  total_organizations: number
  total_problems: number
  total_problem_lists: number
  total_plans: number
  total_submissions: number
  total_ac_submissions: number
  total_time_ms: number
  total_memory_kb: number
  total_solved_pairs: number
  active_users_7d: number
  submissions_7d: number
  submissions_30d: number
  platforms: PlatformStatItem[]
  daily_submissions: DailySubmissionPoint[]
  verdicts: VerdictStatItem[]
  generated_at: string
}

export interface ScheduledJobItem {
  job_key: string
  name: string
  description: string
  enabled: boolean
  interval_seconds: number
  status: 'idle' | 'running' | string
  last_run_at: string | null
  last_status: 'success' | 'failed' | null | string
  last_duration_ms: number | null
  last_summary: string
  last_error: string | null
  next_run_at: string | null
  run_requested_at: string | null
  updated_at: string
}

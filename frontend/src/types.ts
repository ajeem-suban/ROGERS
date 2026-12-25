export interface TechStack {
  frontend: string;
  backend: string;
  database: string;
  ai: string;
}

export interface Architecture {
  description: string;
  components: string[];
}

export interface FileOperation {
  path: string;
  operation: 'create' | 'modify';
  content: string;
  before_content?: string | null;
}

export interface ValidationResult {
  status: 'passed' | 'failed';
  command: string;
  output: string;
  error?: string | null;
}

export interface TestResult {
  status: 'not_run' | 'running' | 'passed' | 'failed' | 'timeout' | 'no_tests' | 'blocked' | 'error';
  exit_code?: number | null;
  stdout: string;
  stderr: string;
  duration_seconds: number;
  tests_total: number;
  tests_passed: number;
  tests_failed: number;
  tests_skipped: number;
  failure_summary?: string | null;
}

export interface FailureAnalysis {
  root_cause: string;
  affected_files: string[];
  explanation: string;
  proposed_fix: string;
  confidence: number;
}

export interface RepairAttempt {
  attempt_number: number;
  snapshot_id?: string | null;
  summary: string;
  changes: FileOperation[];
  validation: ValidationResult;
  test_result: TestResult;
  failure_analysis?: FailureAnalysis | null;
}

export interface MissionLogEntry {
  timestamp: string;
  level: 'info' | 'success' | 'warning' | 'error';
  stage: string;
  message: string;
}

export interface TaskImplementationResult {
  status: 'success' | 'verified' | 'completed' | 'failed';
  task_id: string;
  summary: string;
  files_changed: string[];
  changes: FileOperation[];
  validation: ValidationResult;
  snapshot_id?: string | null;
  test_result?: TestResult | null;
  repair_attempts?: RepairAttempt[];
  mission_logs?: MissionLogEntry[];
  verified?: boolean;
  security_checks?: Record<string, boolean>;
  review_result?: ReviewResult | null;
}

export interface ReviewFinding {
  severity: 'critical' | 'high' | 'medium' | 'low' | 'info';
  file: string;
  explanation: string;
  recommendation: string;
}

export interface ReviewResult {
  approved: boolean;
  summary: string;
  architecture_compliant: boolean;
  security_compliant: boolean;
  findings: ReviewFinding[];
  reviewer_provider?: string | null;
  reviewer_model?: string | null;
}

export type OperatingMode = 'local' | 'online' | 'hybrid';
export type AIRole = 'architect' | 'developer' | 'reviewer' | 'security' | 'tester' | 'researcher' | 'documentation' | 'repair';

export interface RoleAssignment {
  role: AIRole;
  provider_id: string;
  model_id: string;
  is_local?: boolean;
  enabled?: boolean;
  verified?: boolean;
  last_verified_at?: string | null;
  verification_error?: string | null;
}

export interface HybridPrivacyPolicy {
  allow_cloud_source_code: boolean;
  allow_cloud_requirements: boolean;
  allow_cloud_test_output: boolean;
  redact_secrets_before_cloud: boolean;
}

export interface AITeamConfig {
  operating_mode: OperatingMode;
  roles: Record<string, RoleAssignment>;
  privacy: HybridPrivacyPolicy;
  num_ctx?: number;
  sequential_local_unload?: boolean;
  max_repair_attempts?: number;
}

export interface TeamValidationResult {
  valid: boolean;
  operating_mode: OperatingMode;
  distinct_models_count: number;
  local_models_count: number;
  cloud_models_count: number;
  errors: string[];
  warnings: string[];
  role_statuses: Record<string, Record<string, any>>;
}

export interface AICommunicationRecord {
  request_id: string;
  project_id: string;
  task_id: string;
  assigned_role: string;
  provider_id: string;
  model_id: string;
  operating_mode: OperatingMode;
  execution_status: 'completed' | 'failed' | 'blocked' | 'timeout';
  summary: string;
  error_details?: string | null;
  usage?: Record<string, number> | null;
  duration_ms: number;
  handed_off_to?: string | null;
  timestamp: string;
}

export interface DevelopmentTask {
  id?: string;
  title: string;
  description: string;
  priority: 'high' | 'medium' | 'low' | string;
  depends_on?: string[];
  status?: 'pending' | 'inspecting' | 'implementing' | 'validating' | 'testing' | 'repairing' | 'completed' | 'verified' | 'failed' | string;
  implementation_result?: TaskImplementationResult | null;
}

export interface Blueprint {
  summary: string;
  requirements: string[];
  tech_stack: TechStack;
  architecture: Architecture;
  development_tasks: DevelopmentTask[];
  next_steps: string[];
}

export interface StageData {
  name: string;
  label: string;
  status: 'pending' | 'running' | 'waiting_approval' | 'approved' | 'modified' | 'skipped' | 'failed' | string;
  output?: Record<string, any> | null;
  user_modifications?: Record<string, any> | null;
  guidance?: string | null;
  updated_at: string;
}

export interface Project {
  id: string;
  name: string;
  idea: string;
  status: 'created' | 'generating' | 'waiting_approval' | 'completed' | 'failed' | string;
  current_stage?: string;
  stages?: Record<string, StageData>;
  blueprint?: Blueprint | null;
  base_blueprint?: Blueprint | null;
  package_metadata?: DeliveryPackageMetadata | null;
  publishing_history?: PublishingHistoryEntry[];
  mission_state?: MissionState | null;
  ai_team_config?: AITeamConfig | null;
  ai_communications?: AICommunicationRecord[];
  created_at: string;
  updated_at: string;
}

export interface ProjectCreatePayload {
  name: string;
  idea: string;
}

export interface BlueprintResponse {
  project_id: string;
  status: string;
  blueprint: Blueprint;
}

export interface StageActionPayload {
  guidance?: string;
  modifications?: Record<string, any>;
}

export interface ScaffoldResponse {
  project_id: string;
  project_dir: string;
  files_created: string[];
  message: string;
}

export interface DeliveryPackageMetadata {
  project_id: string;
  project_name: string;
  package_filename: string;
  package_path: string;
  package_size_bytes: number;
  sha256_checksum: string;
  files_count: number;
  verification_status: 'verified' | 'completed' | 'unverified' | 'failed' | string;
  created_at: string;
  download_url: string;
}

export interface VerificationSummary {
  total_tasks: number;
  verified_tasks: number;
  completed_tasks: number;
  failed_tasks: number;
  pending_tasks: number;
  tests_discovered: number;
  tests_passed: number;
  tests_failed: number;
  pass_rate_percent: number;
  status: 'verified' | 'completed' | 'unverified' | 'failed' | string;
}

export interface MissionReport {
  project_id: string;
  project_name: string;
  idea: string;
  status: string;
  current_stage?: string | null;
  stages_summary: Record<string, any>;
  blueprint_summary?: Record<string, any> | null;
  verification_summary: VerificationSummary;
  security_audit: Record<string, boolean>;
  files_modified: string[];
  package_metadata?: DeliveryPackageMetadata | null;
  generated_at: string;
  recommended_next_steps: string[];
  tagline: string;
}

export interface RemoteConfig {
  name: string;
  fetch_url: string;
  push_url: string;
}

export interface GitFileChange {
  path: string;
  status: 'modified' | 'added' | 'deleted' | 'untracked' | 'renamed' | 'conflicted' | string;
  is_staged: boolean;
  has_secret_risk: boolean;
  risk_reason?: string | null;
}

export interface GitStatusResponse {
  git_installed: boolean;
  initialized: boolean;
  branch?: string | null;
  head_commit?: string | null;
  is_clean: boolean;
  is_detached: boolean;
  changes: GitFileChange[];
  remotes: RemoteConfig[];
  ahead_count: number;
  behind_count: number;
  diverged: boolean;
  error?: string | null;
}

export interface GitDiffResponse {
  diff: string;
  truncated: boolean;
  file_count: number;
}

export interface GitCommitResponse {
  success: boolean;
  commit_hash?: string | null;
  branch?: string | null;
  files_committed: string[];
  message: string;
}

export interface GitPushResponse {
  success: boolean;
  remote_name: string;
  branch_name: string;
  commit_hash?: string | null;
  message: string;
  error_detail?: string | null;
}

export interface PublishingHistoryEntry {
  id: string;
  project_id: string;
  commit_hash?: string | null;
  commit_message: string;
  branch: string;
  remote_name?: string | null;
  files_committed: string[];
  verification_status: string;
  push_status: 'committed_local' | 'pushed' | 'push_failed' | string;
  timestamp: string;
  error_detail?: string | null;
}

// --- Slice 7: Autonomous Multi-Task Mission Types ---

export type MissionStatus = 'ready' | 'running' | 'paused' | 'blocked' | 'failed' | 'cancelled' | 'completed';
export type TaskExecutionState = 'pending' | 'eligible' | 'running' | 'verified' | 'failed' | 'blocked' | 'skipped';

export interface TaskPlanItem {
  task_id: string;
  title: string;
  priority: string;
  depends_on: string[];
  state: TaskExecutionState;
  order_index: number;
  blocked_by: string[];
}

export interface ExecutionPlan {
  project_id: string;
  project_name: string;
  is_valid: boolean;
  total_tasks: number;
  execution_order: string[];
  tasks: TaskPlanItem[];
  has_cycles: boolean;
  missing_dependencies: Record<string, string[]>;
  validation_errors: string[];
}

export interface TaskProgressItem {
  task_id: string;
  title: string;
  status: string;
  depends_on: string[];
  verified: boolean;
  snapshot_id?: string | null;
  tests_passed: number;
  tests_total: number;
  repair_attempts_count: number;
  error_message?: string | null;
}

export interface MissionState {
  project_id: string;
  status: MissionStatus;
  current_task_id?: string | null;
  current_task_title?: string | null;
  execution_order: string[];
  completed_task_ids: string[];
  failed_task_ids: string[];
  blocked_task_ids: string[];
  skipped_task_ids: string[];
  tasks_progress: Record<string, TaskProgressItem>;
  active_worker_id?: string | null;
  error_message?: string | null;
  started_at?: string | null;
  updated_at?: string | null;
  completed_at?: string | null;
}

export interface MissionExecutionReport {
  project_id: string;
  project_name: string;
  status: MissionStatus;
  total_tasks: number;
  completed_count: number;
  failed_count: number;
  blocked_count: number;
  skipped_count: number;
  duration_seconds: number;
  tasks: TaskProgressItem[];
  started_at?: string | null;
  completed_at?: string | null;
  summary: string;
}

// --- Slice 8: Multi-Agent Parallel Execution Types ---

export type AgentRole = 'researcher' | 'architect' | 'developer' | 'tester' | 'reviewer';
export type AgentStatus = 'idle' | 'busy' | 'completed' | 'failed';
export type ParallelMissionStatus = 'ready' | 'running' | 'paused' | 'blocked' | 'failed' | 'cancelled' | 'completed';

export interface AgentInfo {
  agent_id: string;
  role: AgentRole;
  name: string;
  specialization: string;
  status: AgentStatus;
  current_task_id?: string | null;
  current_task_title?: string | null;
  tasks_completed: number;
  recent_logs: string[];
}

export interface AgentLogEntry {
  timestamp: string;
  agent_id: string;
  role: AgentRole;
  task_id?: string | null;
  message: string;
  level: 'info' | 'success' | 'warning' | 'error';
}

export interface ParallelPlanItem {
  task_id: string;
  title: string;
  priority: string;
  depends_on: string[];
  stage_index: number;
  assigned_role: AgentRole;
  estimated_files: string[];
}

export interface ParallelExecutionPlan {
  project_id: string;
  project_name: string;
  is_valid: boolean;
  total_tasks: number;
  parallel_batches: string[][];
  tasks: ParallelPlanItem[];
  validation_errors: string[];
}

export interface ParallelMissionState {
  project_id: string;
  status: ParallelMissionStatus;
  config: {
    max_concurrent_agents: number;
  };
  agents: AgentInfo[];
  file_locks: Record<string, string>;
  running_task_ids: string[];
  completed_task_ids: string[];
  failed_task_ids: string[];
  blocked_task_ids: string[];
  parallel_batches: string[][];
  logs: AgentLogEntry[];
  error_message?: string | null;
  started_at?: string | null;
  updated_at?: string | null;
  completed_at?: string | null;
}

export interface ParallelMissionReport {
  project_id: string;
  project_name: string;
  status: ParallelMissionStatus;
  total_tasks: number;
  completed_count: number;
  failed_count: number;
  blocked_count: number;
  concurrent_limit: number;
  duration_seconds: number;
  agents_summary: AgentInfo[];
  summary: string;
  started_at?: string | null;
  completed_at?: string | null;
}


// --- Slice 9: Intelligent Deployment Automation Types ---

export type DeploymentPlatform = 'docker' | 'render' | 'vercel' | 'netlify' | 'railway' | 'local_container';
export type DeploymentStatus = 'pending' | 'deploying' | 'healthy' | 'failed' | 'rolled_back';
export type HealthCheckStatus = 'pending' | 'passing' | 'failing' | 'skipped';
export type DeploymentReadinessStatus = 'ready' | 'ready_with_warnings' | 'blocked' | 'failed';

export interface ProjectStackDetection {
  language: string;
  framework: string;
  package_manager: string;
  build_command?: string | null;
  start_command?: string | null;
  default_port: number;
  output_dir?: string | null;
  detected_configs: string[];
  required_env_vars: string[];
}

export interface ReadinessCheckItem {
  id: string;
  title: string;
  status: 'pass' | 'warning' | 'blocked';
  severity: 'info' | 'warning' | 'critical';
  details: string;
  recommendation?: string | null;
}

export interface DeploymentReadinessReport {
  overall_status: DeploymentReadinessStatus;
  can_deploy: boolean;
  score: number;
  checks: ReadinessCheckItem[];
  blockers: string[];
  warnings: string[];
  recommendations: string[];
  checked_at: string;
}

export interface GeneratedConfigFile {
  filename: string;
  path: string;
  content: string;
  file_type: string;
}

export interface DeploymentPlan {
  plan_id: string;
  project_id: string;
  platform: DeploymentPlatform;
  environment: string;
  build_command?: string | null;
  start_command?: string | null;
  target_port: number;
  health_check_path: string;
  env_vars: Record<string, string>;
  generated_configs: GeneratedConfigFile[];
  steps: string[];
  risks: string[];
  is_approved: boolean;
  approved_by?: string | null;
  approved_at?: string | null;
  created_at: string;
}

export interface DeploymentRecord {
  deployment_id: string;
  project_id: string;
  platform: DeploymentPlatform;
  environment: string;
  status: DeploymentStatus;
  deployment_url?: string | null;
  health_status: HealthCheckStatus;
  health_status_code?: number | null;
  health_message?: string | null;
  logs: string[];
  snapshot_id?: string | null;
  duration_seconds: number;
  error_message?: string | null;
  created_at: string;
  completed_at?: string | null;
}

export interface DeploymentState {
  project_id: string;
  active_deployment?: DeploymentRecord | null;
  current_plan?: DeploymentPlan | null;
  readiness?: DeploymentReadinessReport | null;
  stack?: ProjectStackDetection | null;
  history: DeploymentRecord[];
}

export type SupportedProvider =
  | 'openai'
  | 'gemini'
  | 'anthropic'
  | 'huggingface'
  | 'groq'
  | 'openrouter'
  | 'cloudflare'
  | 'other';

export interface UserProfilePublic {
  id: string;
  email: string;
  display_name: string;
  picture_url?: string | null;
  status: string;
  created_at: string;
  last_login_at?: string | null;
  connected_providers: string[];
}

export interface UserPreferences {
  user_id: string;
  theme: 'dark' | 'light' | 'system';
  default_ai_provider: string;
  default_model: string;
  ai_team?: AITeamConfig | null;
  privacy_notice_acknowledged_at?: string | null;
  updated_at: string;
}

export interface AuthMeResponse {
  authenticated: boolean;
  google_configured: boolean;
  user?: UserProfilePublic | null;
  preferences?: UserPreferences | null;
  csrf_token?: string | null;
}

export type VerificationDiagnostic =
  | 'authentication_successful'
  | 'model_response_successful'
  | 'invalid_credentials'
  | 'quota_exceeded'
  | 'model_unavailable'
  | 'network_failure'
  | 'provider_error'
  | 'unsupported';

export interface ProviderCapabilityInfo {
  id: SupportedProvider;
  display_name: string;
  requires_account_id: boolean;
  supports_live_verification: boolean;
  consumes_inference_usage: boolean;
  default_model?: string | null;
  required_fields: string[];
  optional_fields: string[];
}

export interface CredentialVerificationRecord {
  tested_at: string;
  verification_status: 'accepted' | 'rejected' | 'unknown';
  diagnostic_code: VerificationDiagnostic;
  check_type: 'auth' | 'model';
  model_id?: string | null;
  response_time_ms?: number | null;
  message: string;
}

export interface CredentialMetadata {
  id: string;
  provider: SupportedProvider;
  label: string;
  masked_key: string;
  has_account_id?: boolean;
  provider_field_keys?: string[];
  key_version: number;
  created_at: string;
  updated_at: string;
  last_tested_at?: string | null;
  last_verification_status?: 'accepted' | 'rejected' | 'unknown' | null;
  last_diagnostic_code?: VerificationDiagnostic | null;
  last_verification_message?: string | null;
  last_verified_model?: string | null;
  last_response_time_ms?: number | null;
  verification_history?: CredentialVerificationRecord[];
}

export interface CredentialTestResponse {
  credential_id: string;
  provider: string;
  verification_status: 'accepted' | 'rejected' | 'unknown';
  diagnostic_code?: VerificationDiagnostic;
  check_type?: 'auth' | 'model';
  model_id?: string | null;
  response_time_ms?: number | null;
  valid_format: boolean;
  message: string;
  tested_at: string;
}

export interface PrivacyDataSummary {
  user_id: string;
  stored_categories: string[];
  active_sessions_count: number;
  encrypted_credentials_count: number;
  owned_projects_count: number;
  audit_events_count: number;
  backup_retention_policy: string;
  legal_notice: string;
}

export type WorkspaceId =
  | 'command'
  | 'design'
  | 'development'
  | 'testing'
  | 'hulk'
  | 'live_progress'
  | 'ai_verification'
  | 'ai_team'
  | 'archive'
  | 'settings';

export interface MissionEvent {
  id: string;
  seq: number;
  project_id: string;
  timestamp: string;
  event_type: string;
  stage: string;
  message: string;
  agent?: string | null;
  provider?: string | null;
  model?: string | null;
  metadata: Record<string, any>;
}

export type SirenSeverity = 'CRITICAL' | 'HIGH' | 'MEDIUM' | 'LOW';
export type SirenStatus = 'DETECTED' | 'UNDER_REPAIR' | 'VALIDATING' | 'RESOLVED';

export interface RedSirenIssue {
  id: string;
  project_id: string;
  title: string;
  description: string;
  severity: SirenSeverity;
  affected_component: string;
  task_id?: string | null;
  assigned_developer: string;
  detection_source: string;
  detected_at: string;
  status: SirenStatus;
  repair_info?: string | null;
  validation_result?: string | null;
  validation_passed: boolean;
  resolved_at?: string | null;
}

export interface TestRunResponse {
  project_id: string;
  validation: ValidationResult;
  test_result: TestResult;
  issues: RedSirenIssue[];
}

export interface RepairIssueResponse {
  issue: RedSirenIssue | null;
  validation: ValidationResult | null;
  test_result: TestResult | null;
  task_result: TaskImplementationResult | null;
}

// ─── ROGERS 2.0: Avengers Multi-Agent System Types ───────────────────────────

export type AvengerId =
  | 'steve_rogers'
  | 'tony_stark'
  | 'bruce_banner'
  | 'natasha_romanoff'
  | 'clint_barton'
  | 'thor';

export type AgentExecutionStatus =
  | 'PENDING'
  | 'RUNNING'
  | 'COMPLETED'
  | 'FAILED'
  | 'BLOCKED'
  | 'REQUIRES_APPROVAL';

export type AvengersTaskType =
  | 'full_lifecycle'
  | 'documentation'
  | 'architecture'
  | 'feature'
  | 'security'
  | 'calculation'
  | 'infrastructure'
  | 'repair';

export interface AvengerIdentitySpec {
  agent_id: AvengerId;
  codename: string;
  character_name: string;
  functional_role: string;
  department_name: string;
  color_identity: string[];
  accent_hex: string;
  secondary_hex: string;
  legacy_role_key: string;
  responsibilities: string[];
  required_outputs: string[];
}

export interface AvengerTaskOutput {
  agent_identity: AvengerId;
  task_id: string;
  execution_status: AgentExecutionStatus;
  analysis: string;
  actions_performed: string[];
  files_changed: string[];
  evidence: Record<string, any>;
  outstanding_issues: string[];
  recommendations: string[];
  next_required_action: string;
  provider_id?: string | null;
  model_id?: string | null;
  duration_ms: number;
  timestamp: string;
}

export interface AvengersAgentRuntimeState {
  agent_id: AvengerId;
  status: AgentExecutionStatus;
  current_task_id?: string | null;
  current_task_title?: string | null;
  assigned_provider?: string | null;
  assigned_model?: string | null;
  last_output?: AvengerTaskOutput | null;
  errors: string[];
  warnings: string[];
  requires_approval: boolean;
  approval_reason?: string | null;
}

export interface AvengersWorkflowState {
  project_id: string;
  workflow_id: string;
  status: AgentExecutionStatus;
  task_type: string;
  active_agent?: AvengerId | null;
  selected_agents: AvengerId[];
  skipped_agents: Record<string, string>;
  agents: Record<string, AvengersAgentRuntimeState>;
  steps: Array<{
    step_id: string;
    agent_id: AvengerId;
    task_id: string;
    phase: string;
    status: AgentExecutionStatus;
    error?: string | null;
    started_at?: string | null;
    completed_at?: string | null;
  }>;
  history: AvengerTaskOutput[];
  pending_approvals: Array<Record<string, any>>;
  repair_attempts: number;
  max_repair_attempts: number;
  cancelled: boolean;
  final_verdict?: string | null;
  error_message?: string | null;
  started_at?: string | null;
  updated_at: string;
  completed_at?: string | null;
}


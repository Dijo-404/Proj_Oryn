/* Generated from the frozen Edge OpenAPI shape in plan/shared-contracts.md until Plan 1 publishes OpenAPI. */
export type ArtifactRef = {
  id?: string;
  kind?: string;
  uri: string;
  sha256: string;
  content_type?: string;
  size_bytes?: number;
};
export type RunStep = {
  id: string;
  step_type: string;
  state: string;
  attempt_count: number;
  provider?: string;
  model?: string;
  started_at?: string;
  finished_at?: string;
  error_code?: string;
};
export type RunView = {
  id: string;
  project_id: string;
  repository_full_name: string;
  github_release_id: number;
  tag_name: string;
  commit_sha: string;
  state: string;
  state_version: number;
  policy_version: string;
  progress: { completed_steps: number; total_steps: number };
  steps: RunStep[];
  artifacts: ArtifactRef[];
  candidate_manifest: ArtifactRef | null;
  candidate_payload_sha256: string | null;
  final_manifest: ArtifactRef | null;
  approval: { reviewer_id: string; decided_at: string } | null;
  failure: { code: string; safe_message: string } | null;
  estimated_cost_microusd: number;
  actual_cost_microusd: number;
  created_at: string;
  updated_at: string;
};
export type ProblemDetails = {
  title: string;
  status: number;
  code: string;
  detail: string;
  request_id?: string;
};

"use client";
import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { api } from "../../../lib/api/client";
import { RunActions } from "../../../components/RunActions";

export default function RunDetail({ params }: { params: { runId: string } }) {
  const query = useQuery({
    queryKey: ["run", params.runId],
    queryFn: () => api.run(params.runId),
    refetchInterval: 2500,
  });
  if (query.isLoading) return <main aria-busy="true">Loading run…</main>;
  if (query.isError || !query.data)
    return <main role="alert">Unable to load this run.</main>;
  const run = query.data;
  return (
    <main>
      <Link href="/runs">← All runs</Link>
      <h1>
        {run.repository_full_name} {run.tag_name}
      </h1>
      <p aria-live="polite">
        State: {run.state} (version {run.state_version})
      </p>
      <p>
        Commit: <code>{run.commit_sha}</code>
      </p>
      <p>
        Progress: {run.progress.completed_steps}/{run.progress.total_steps}
      </p>
      {run.failure && (
        <p role="alert">
          {run.failure.code}: {run.failure.safe_message}
        </p>
      )}
      <h2>Timeline</h2>
      <ol>
        {run.steps.map((step) => (
          <li key={step.id}>
            {step.step_type}: {step.state} ({step.attempt_count} attempts)
            {step.provider ? ` — ${step.provider}` : ""}
          </li>
        ))}
      </ol>
      <h2>Candidate</h2>
      <code>{run.candidate_payload_sha256 ?? "Not yet prepared"}</code>
      <RunActions run={run} />
      <h2>Artifacts</h2>
      <ul>
        {run.artifacts.map((artifact) => (
          <li key={artifact.uri}>
            {artifact.kind ?? "artifact"}: {artifact.sha256}
          </li>
        ))}
      </ul>
    </main>
  );
}

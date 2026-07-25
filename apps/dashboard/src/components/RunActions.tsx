"use client";
import { useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import type { RunView } from "../lib/api/generated/client";
import { ApiError, api } from "../lib/api/client";

export function RunActions({ run }: { run: RunView }) {
  const client = useQueryClient();
  const [reason, setReason] = useState("");
  const [message, setMessage] = useState("");
  const refresh = () => client.invalidateQueries({ queryKey: ["run", run.id] });
  const approve = useMutation({
    mutationFn: () =>
      api.approve(run.id, run.state_version, run.candidate_payload_sha256!),
    onSuccess: refresh,
    onError: (e) => {
      setMessage(
        e instanceof ApiError && e.problem.status === 409
          ? "This review is stale; the run was refreshed."
          : "Approval failed safely.",
      );
      refresh();
    },
  });
  const reject = useMutation({
    mutationFn: () => api.reject(run.id, run.state_version, reason),
    onSuccess: refresh,
    onError: () => {
      setMessage("Rejection failed safely.");
      refresh();
    },
  });
  if (run.state !== "AWAITING_APPROVAL" || !run.candidate_payload_sha256)
    return null;
  return (
    <section aria-label="Review actions">
      <p aria-live="polite">{message}</p>
      <button disabled={approve.isPending} onClick={() => approve.mutate()}>
        Approve candidate
      </button>
      <label>
        Rejection reason{" "}
        <input
          value={reason}
          onChange={(event) => setReason(event.target.value)}
          required
        />
      </label>
      <button
        disabled={!reason.trim() || reject.isPending}
        onClick={() => {
          if (confirm("Reject this release candidate?")) reject.mutate();
        }}
      >
        Reject candidate
      </button>
    </section>
  );
}

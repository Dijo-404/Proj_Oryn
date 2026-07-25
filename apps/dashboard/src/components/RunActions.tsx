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
    <section className="review-panel" aria-labelledby="review-title">
      <div className="review-copy">
        <p className="eyebrow">
          <span /> Human checkpoint
        </p>
        <h2 id="review-title">Ready for your final word.</h2>
        <p>
          Approving binds this candidate to its signed manifest and begins
          immutable publication.
        </p>
        <p className="action-message" aria-live="polite">
          {message}
        </p>
      </div>
      <div className="review-actions">
        <button
          className="button button-primary button-large"
          disabled={approve.isPending}
          onClick={() => approve.mutate()}
        >
          {approve.isPending ? "Approving…" : "Approve candidate"}
          <span aria-hidden="true">↗</span>
        </button>
        <label className="reason-field">
          <span>Or send it back with a note</span>
          <input
            value={reason}
            onChange={(event) => setReason(event.target.value)}
            required
            placeholder="What should change?"
          />
        </label>
        <button
          className="button button-outline"
          disabled={!reason.trim() || reject.isPending}
          onClick={() => {
            if (confirm("Reject this release candidate?")) reject.mutate();
          }}
        >
          {reject.isPending ? "Sending back…" : "Request changes"}
        </button>
      </div>
    </section>
  );
}

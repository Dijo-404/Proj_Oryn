"use client";
import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { api } from "../../lib/api/client";

export default function Runs() {
  const query = useQuery({
    queryKey: ["runs"],
    queryFn: api.runs,
    refetchInterval: (state) =>
      state.state.data?.items.some(
        (run) =>
          !["PUBLISHED", "REJECTED", "FAILED", "CANCELLED"].includes(run.state),
      ) && document.visibilityState === "visible"
        ? 2500
        : false,
  });
  if (query.isLoading) return <main aria-busy="true">Loading releases…</main>;
  if (query.isError)
    return <main role="alert">Unable to load releases. Please try again.</main>;
  if (!query.data?.items.length)
    return (
      <main>
        <h1>Release runs</h1>
        <p>No release runs match the current filters.</p>
      </main>
    );
  return (
    <main>
      <h1>Release runs</h1>
      <table>
        <thead>
          <tr>
            <th>Repository</th>
            <th>Tag</th>
            <th>Commit</th>
            <th>State</th>
            <th>Progress</th>
            <th>Cost</th>
          </tr>
        </thead>
        <tbody>
          {query.data.items.map((run) => (
            <tr key={run.id}>
              <td>
                <Link href={`/runs/${run.id}`}>{run.repository_full_name}</Link>
              </td>
              <td>{run.tag_name}</td>
              <td>
                <code>{run.commit_sha.slice(0, 7)}</code>
              </td>
              <td>{run.state}</td>
              <td>
                {run.progress.completed_steps}/{run.progress.total_steps}
              </td>
              <td>${(run.actual_cost_microusd / 1_000_000).toFixed(2)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </main>
  );
}

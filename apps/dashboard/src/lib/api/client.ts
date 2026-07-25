import type { ProblemDetails, RunView } from "./generated/client";

const baseUrl =
  process.env.NEXT_PUBLIC_ORYN_EDGE_BASE_URL ?? "http://localhost:8080";

export class ApiError extends Error {
  constructor(readonly problem: ProblemDetails) {
    super(problem.title);
  }
}
const csrf = () =>
  document.cookie
    .split("; ")
    .find((item) => item.startsWith("oryn_csrf="))
    ?.split("=")[1] ?? "";

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const response = await fetch(`${baseUrl}${path}`, {
    credentials: "include",
    ...init,
    headers: {
      Accept: "application/json",
      "X-CSRF-Token": csrf(),
      "X-Request-ID": crypto.randomUUID(),
      ...init.headers,
    },
  });
  if (!response.ok)
    throw new ApiError((await response.json()) as ProblemDetails);
  return response.status === 204
    ? (undefined as T)
    : (response.json() as Promise<T>);
}
export const api = {
  runs: () => request<{ items: RunView[]; next_cursor?: string }>("/v1/runs"),
  run: (id: string) => request<RunView>(`/v1/runs/${id}`),
  approve: (
    id: string,
    state_version: number,
    candidate_payload_sha256: string,
  ) =>
    request<RunView>(`/v1/runs/${id}/approve`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        "Idempotency-Key": crypto.randomUUID(),
      },
      body: JSON.stringify({ state_version, candidate_payload_sha256 }),
    }),
  reject: (id: string, state_version: number, reason: string) =>
    request<RunView>(`/v1/runs/${id}/reject`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        "Idempotency-Key": crypto.randomUUID(),
      },
      body: JSON.stringify({ state_version, reason }),
    }),
  verify: (id: string, state_version: number) =>
    request(`/v1/runs/${id}/verify`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        "Idempotency-Key": crypto.randomUUID(),
      },
      body: JSON.stringify({ state_version }),
    }),
};

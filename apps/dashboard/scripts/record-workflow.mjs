import { chromium } from "@playwright/test";
import path from "node:path";
import { fileURLToPath } from "node:url";

const scriptDirectory = path.dirname(fileURLToPath(import.meta.url));
const dashboardDirectory = path.resolve(scriptDirectory, "..");
const recordingDirectory = path.join(dashboardDirectory, "recordings");

const candidate = {
  id: "run-1",
  project_id: "project-1",
  repository_full_name: "acme/constellation",
  github_release_id: 101,
  tag_name: "v2.4.0",
  commit_sha: "a7f92d1b6a2c4ef830107672331d0b9acbce921d",
  state: "AWAITING_APPROVAL",
  state_version: 7,
  policy_version: "release-v2",
  progress: { completed_steps: 6, total_steps: 7 },
  steps: [
    ["parse_release", "COMPLETED", "Oryn", "release-parser"],
    ["generate_storyboard", "COMPLETED", "GMI Cloud", "storyboard-v1"],
    ["generate_media", "COMPLETED", "Flux", "flux-pro"],
    ["assemble_video", "COMPLETED", "Oryn", "ffmpeg"],
    ["prepare_provenance", "COMPLETED", "Oryn", "Ed25519"],
    ["human_review", "RUNNING", "Oryn", "control-plane"],
  ].map(([step_type, state, provider, model], index) => ({
    id: `step-${index + 1}`,
    step_type,
    state,
    attempt_count: index === 2 ? 2 : 1,
    provider,
    model,
    started_at: `2026-07-25T08:0${index}:00.000Z`,
    finished_at:
      state === "COMPLETED"
        ? `2026-07-25T08:0${index}:40.000Z`
        : undefined,
  })),
  artifacts: [
    {
      id: "artifact-1",
      kind: "hero_image",
      uri: "b2://drafts/run-1/hero.webp",
      sha256: "22b92bfab4e95c37eaec69a5fb85f8b1589b73ad6739167493f3e37f84992910",
      content_type: "image/webp",
      size_bytes: 245000,
    },
    {
      id: "artifact-2",
      kind: "release_video",
      uri: "b2://drafts/run-1/release.mp4",
      sha256: "8d3bde7fc8ba18258f83dfd0a25657fb482935a430c927de9f72dc98b99b4578",
      content_type: "video/mp4",
      size_bytes: 4500000,
    },
    {
      id: "artifact-3",
      kind: "signed_manifest",
      uri: "b2://drafts/run-1/manifest.json",
      sha256: "dba68f41bf712e6a9f2f6a182ace5646897ac09b276c3e8c845d0188730d9a08",
      content_type: "application/json",
      size_bytes: 5200,
    },
  ],
  candidate_manifest: null,
  candidate_payload_sha256:
    "f0a5c23914264ef68128c8f5d0f291906802cc43058d0f1b9c41d6365465642b",
  final_manifest: null,
  approval: null,
  failure: null,
  estimated_cost_microusd: 420000,
  actual_cost_microusd: 387000,
  created_at: "2026-07-25T08:00:00.000Z",
  updated_at: "2026-07-25T08:03:40.000Z",
};

const published = {
  ...candidate,
  id: "run-2",
  repository_full_name: "acme/design-system",
  tag_name: "v1.8.2",
  commit_sha: "c2a9d146b5516576fc33eec2ed989d95a645981a",
  state: "PUBLISHED",
  state_version: 9,
  progress: { completed_steps: 7, total_steps: 7 },
  candidate_payload_sha256: null,
  updated_at: "2026-07-24T14:20:00.000Z",
};

const browser = await chromium.launch({ headless: true, slowMo: 100 });
const context = await browser.newContext({
  viewport: { width: 1440, height: 900 },
  recordVideo: {
    dir: recordingDirectory,
    size: { width: 1440, height: 900 },
  },
});
const page = await context.newPage();
const video = page.video();
let activeRun = candidate;

await page.route("http://localhost:8080/v1/runs**", async (route) => {
  const request = route.request();
  const url = new URL(request.url());

  if (request.method() === "OPTIONS") {
    await route.fulfill({
      status: 204,
      headers: {
        "access-control-allow-origin": "http://127.0.0.1:3100",
        "access-control-allow-credentials": "true",
        "access-control-allow-methods": "GET, POST, OPTIONS",
        "access-control-allow-headers":
          "Accept, Content-Type, Idempotency-Key, X-CSRF-Token, X-Request-ID",
      },
    });
    return;
  }

  if (request.method() === "POST" && url.pathname.endsWith("/approve")) {
    activeRun = {
      ...activeRun,
      state: "PUBLISHING",
      state_version: 8,
      progress: { completed_steps: 7, total_steps: 7 },
      approval: {
        actor: "reviewer@oryn.dev",
        approved_at: "2026-07-25T08:04:00.000Z",
      },
      updated_at: "2026-07-25T08:04:00.000Z",
    };
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      headers: {
        "access-control-allow-origin": "http://127.0.0.1:3100",
        "access-control-allow-credentials": "true",
      },
      body: JSON.stringify(activeRun),
    });
    return;
  }

  const payload =
    url.pathname === "/v1/runs"
      ? { items: [activeRun, published] }
      : activeRun;
  await route.fulfill({
    status: 200,
    contentType: "application/json",
    headers: {
      "access-control-allow-origin": "http://127.0.0.1:3100",
      "access-control-allow-credentials": "true",
    },
    body: JSON.stringify(payload),
  });
});

const pause = (milliseconds = 1200) => page.waitForTimeout(milliseconds);

await page.goto("http://127.0.0.1:3100/login");
await page.getByRole("heading", {
  name: "Make every release worth watching.",
}).waitFor();
await pause(1800);

await page.goto("http://127.0.0.1:3100/runs");
await page.getByRole("heading", {
  name: "Every release, made visible.",
}).waitFor();
await page.getByText("acme/constellation").first().waitFor();
await pause(1500);

await page.getByRole("link", { name: /Explore releases/ }).click();
await pause(1500);

await page.getByRole("link", { name: /Review candidate/ }).click();
await page.getByRole("heading", { name: "acme/constellation" }).waitFor();
await pause(1600);

await page.getByRole("heading", { name: "From tag to story" }).scrollIntoViewIfNeeded();
await pause(1800);

await page.getByRole("heading", { name: "Ready for your final word." }).scrollIntoViewIfNeeded();
await pause(1600);

await page.getByRole("button", { name: /Approve candidate/ }).click();
await page.getByText("Publishing", { exact: true }).waitFor();
await pause(1800);

await page.getByRole("heading", { name: "Release artifacts" }).scrollIntoViewIfNeeded();
await pause(1800);

await page.getByRole("link", { name: "All releases", exact: true }).first().click();
await page.getByRole("heading", {
  name: "Every release, made visible.",
}).waitFor();
await pause(1800);

await page.close();
await video.saveAs(path.join(recordingDirectory, "oryn-workflow.webm"));
await context.close();
await browser.close();

console.log(path.join(recordingDirectory, "oryn-workflow.webm"));

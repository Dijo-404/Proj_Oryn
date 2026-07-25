import { expect, test, type Page } from "@playwright/test";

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
    {
      id: "step-1",
      step_type: "parse_release",
      state: "COMPLETED",
      attempt_count: 1,
      provider: "Oryn",
      model: "release-parser",
      started_at: "2026-07-25T08:00:00.000Z",
      finished_at: "2026-07-25T08:00:12.000Z",
    },
    {
      id: "step-2",
      step_type: "generate_storyboard",
      state: "COMPLETED",
      attempt_count: 1,
      provider: "GMI Cloud",
      model: "storyboard-v1",
      started_at: "2026-07-25T08:00:13.000Z",
      finished_at: "2026-07-25T08:00:40.000Z",
    },
    {
      id: "step-3",
      step_type: "generate_media",
      state: "COMPLETED",
      attempt_count: 2,
      provider: "Flux",
      model: "flux-pro",
      started_at: "2026-07-25T08:00:41.000Z",
      finished_at: "2026-07-25T08:02:11.000Z",
    },
    {
      id: "step-4",
      step_type: "assemble_video",
      state: "COMPLETED",
      attempt_count: 1,
      provider: "Oryn",
      model: "ffmpeg",
      started_at: "2026-07-25T08:02:12.000Z",
      finished_at: "2026-07-25T08:03:34.000Z",
    },
    {
      id: "step-5",
      step_type: "prepare_provenance",
      state: "COMPLETED",
      attempt_count: 1,
      provider: "Oryn",
      model: "Ed25519",
      started_at: "2026-07-25T08:03:35.000Z",
      finished_at: "2026-07-25T08:03:39.000Z",
    },
    {
      id: "step-6",
      step_type: "human_review",
      state: "RUNNING",
      attempt_count: 1,
      started_at: "2026-07-25T08:03:40.000Z",
    },
  ],
  artifacts: [
    {
      id: "artifact-1",
      kind: "hero_image",
      uri: "b2://drafts/run-1/hero.webp",
      sha256:
        "22b92bfab4e95c37eaec69a5fb85f8b1589b73ad6739167493f3e37f84992910",
      content_type: "image/webp",
      size_bytes: 245000,
    },
    {
      id: "artifact-2",
      kind: "release_video",
      uri: "b2://drafts/run-1/release.mp4",
      sha256:
        "8d3bde7fc8ba18258f83dfd0a25657fb482935a430c927de9f72dc98b99b4578",
      content_type: "video/mp4",
      size_bytes: 4500000,
    },
    {
      id: "artifact-3",
      kind: "signed_manifest",
      uri: "b2://drafts/run-1/manifest.json",
      sha256:
        "dba68f41bf712e6a9f2f6a182ace5646897ac09b276c3e8c845d0188730d9a08",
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
  updated_at: "2026-07-24T14:20:00.000Z",
  candidate_payload_sha256: null,
};

async function routeJson(page: Page, url: string, payload: unknown) {
  await page.route(url, async (route) => {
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
}

test("sign-in screen introduces the product and secure GitHub entry", async ({
  page,
}) => {
  await page.setViewportSize({ width: 1440, height: 1000 });
  await page.goto("/login");

  await expect(
    page.getByRole("heading", { name: "Make every release worth watching." }),
  ).toBeVisible();
  await expect(
    page.getByRole("link", { name: /Continue with GitHub/ }),
  ).toBeVisible();
  await page.screenshot({
    path: "/tmp/oryn-login-desktop.png",
    fullPage: true,
  });
});

test("release overview renders the editorial dashboard", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 1000 });
  await routeJson(page, "http://localhost:8080/v1/runs", {
    items: [candidate, published],
  });

  await page.goto("/runs");

  await expect(
    page.getByRole("heading", { name: "Every release, made visible." }),
  ).toBeVisible();
  await expect(page.getByText("acme/constellation").first()).toBeVisible();
  await expect(page.getByText("Ready for your review")).toBeVisible();
  await page.screenshot({
    path: "/tmp/oryn-overview-desktop.png",
    fullPage: true,
  });
});

test("release detail renders pipeline, proof, and review controls", async ({
  page,
}) => {
  await page.setViewportSize({ width: 1440, height: 1000 });
  await routeJson(page, "http://localhost:8080/v1/runs/run-1", candidate);

  await page.goto("/runs/run-1");

  await expect(
    page.getByRole("heading", { name: "acme/constellation" }),
  ).toBeVisible();
  await expect(
    page.getByText("A signed story, down to the last byte."),
  ).toBeVisible();
  await expect(
    page.getByRole("button", { name: /Approve candidate/ }),
  ).toBeVisible();
  await page.screenshot({
    path: "/tmp/oryn-detail-desktop.png",
    fullPage: true,
  });
});

test("mobile layout keeps the navigation and release list usable", async ({
  page,
}) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await routeJson(page, "http://localhost:8080/v1/runs", {
    items: [candidate, published],
  });

  await page.goto("/runs");
  await page.getByLabel("Open navigation menu").click();

  await expect(
    page.locator(".mobile-menu-panel").getByRole("link", {
      name: "Review queue",
    }),
  ).toBeVisible();
  await expect(page.getByText("acme/constellation").first()).toBeVisible();
  await page.getByLabel("Open navigation menu").click();
  await page.screenshot({
    path: "/tmp/oryn-overview-mobile.png",
    fullPage: true,
  });
});

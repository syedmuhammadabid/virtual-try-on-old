import { readFileSync } from "node:fs";

import { expect, test } from "@playwright/test";

const TINY_PNG = Buffer.from(
  "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==",
  "base64",
);

test("upload shows a failed job when the provider cannot run", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByTestId("mannequin-select")).toContainText("Men");
  await page.getByTestId("category-select").selectOption("polo");
  await page.getByTestId("provider-select").selectOption("none");
  await page.getByTestId("garment-input").setInputFiles("e2e/garment.png");
  await page.getByTestId("submit-job").click();
  await expect(page.getByTestId("job-status")).toContainText("failed");
  await expect(page.getByTestId("job-error")).toContainText("unavailable");
  await expect(page.getByTestId("gallery")).toHaveCount(0);
  await expect(page.getByTestId("history")).toContainText("failed");
});

test("a mocked completed job shows previews, the report, and a zip download", async ({ page }) => {
  const job = {
    id: "abc123abc123abc123abc123abc123ab",
    status: "review_required",
    provider: "fixture",
    mannequin_id: "men",
    category: "polo",
    product_name: "midnight_pique",
    error: null,
    review: null,
  };
  const artifacts = [
    { role: "mannequin", filename: "midnight_pique_mannequin.png", url: "/api/v1/jobs/job/artifacts/mannequin" },
    { role: "transparent", filename: "midnight_pique_transparent.png", url: "/api/v1/jobs/job/artifacts/transparent" },
    { role: "overlay", filename: "midnight_pique_overlay.png", url: "/api/v1/jobs/job/artifacts/overlay" },
    { role: "quality_report", filename: "midnight_pique_quality_report.json", url: "/api/v1/jobs/job/quality-report" },
  ];
  await page.route("**/api/v1/mannequins", async (route) => {
    await route.fulfill({
      json: [{ id: "men", label: "Men", width: 1122, height: 1402, available: true }],
    });
  });
  await page.route("**/api/v1/jobs", async (route) => {
    const path = new URL(route.request().url()).pathname;
    if (path !== "/api/v1/jobs") {
      await route.fallback();
      return;
    }
    if (route.request().method() === "GET") {
      await route.fulfill({ json: [job] });
      return;
    }
    await route.fulfill({ status: 201, json: job });
  });
  await page.route("**/api/v1/jobs/job/results", async (route) => {
    await route.fulfill({ json: { id: job.id, artifacts } });
  });
  await page.route("**/api/v1/jobs/*/results", async (route) => {
    await route.fulfill({ json: { id: job.id, artifacts } });
  });
  await page.route("**/quality-report", async (route) => {
    await route.fulfill({
      json: {
        machine_status: "PASS",
        visual_status: "REVIEW_REQUIRED",
        review_status: "REVIEW_REQUIRED",
        synthetic_fixture: true,
        checks: [{ name: "opaque_rgb", status: "PASS", detail: "matched" }],
      },
    });
  });
  await page.route("**/artifacts/**", async (route) => {
    await route.fulfill({ body: TINY_PNG, contentType: "image/png" });
  });

  await page.goto("/");
  await page.getByTestId("mannequin-select").selectOption("men");
  await page.getByTestId("garment-input").setInputFiles({
    name: "midnight_pique.png",
    mimeType: "image/png",
    buffer: TINY_PNG,
  });
  await page.getByTestId("detail-input").setInputFiles({
    name: "collar.png",
    mimeType: "image/png",
    buffer: TINY_PNG,
  });
  await page.getByTestId("submit-job").click();
  await expect(page.getByTestId("job-status")).toContainText("review_required");
  await expect(page.getByTestId("preview-mannequin")).toBeVisible();
  await expect(page.getByTestId("preview-transparent")).toBeVisible();
  await expect(page.getByTestId("preview-overlay")).toBeVisible();
  await expect(page.getByTestId("side-by-side")).toBeVisible();
  await page.getByTestId("background-dark").click();
  await page.getByTestId("zoom").fill("2");
  await expect(page.getByTestId("quality-report")).toContainText("REVIEW_REQUIRED");
  const downloadPromise = page.waitForEvent("download");
  await page.getByTestId("download-all").click();
  const download = await downloadPromise;
  expect(download.suggestedFilename()).toContain(".zip");
  const path = await download.path();
  expect(path).toBeTruthy();
  const bytes = readFileSync(path as string);
  expect(bytes.subarray(0, 2).toString()).toBe("PK");
});

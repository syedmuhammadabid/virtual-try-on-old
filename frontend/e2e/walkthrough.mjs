import { chromium } from "@playwright/test";
import path from "node:path";
import { mkdir } from "node:fs/promises";

const out = path.resolve("walkthrough");
await mkdir(out, { recursive: true });

const browser = await chromium.launch({ headless: true });
const page = await browser.newPage({ viewport: { width: 1280, height: 900 } });

async function shot(name) {
  await page.screenshot({ path: path.join(out, name), fullPage: true });
}

await page.goto("http://127.0.0.1:3460/", { waitUntil: "networkidle" });
await page.getByTestId("mannequin-select").waitFor();
await page.getByText("Reference is available.").waitFor();
await shot("01-dashboard.png");

await page.getByTestId("category-select").selectOption("shorts");
await shot("02-category-shorts.png");

await page.getByTestId("provider-select").selectOption("none");
await shot("03-provider-none.png");

await page.getByTestId("submit-job").click();
await page.getByText("Choose one garment image.").waitFor();
await shot("04-missing-garment.png");

await page.getByTestId("garment-input").setInputFiles(
  path.resolve("../assets/products/07_men_shorts/forest_technical.png"),
);
await page.getByTestId("detail-input").setInputFiles(
  path.resolve("../assets/products/07_men_shorts/stone_chino.png"),
);
await shot("05-files-chosen.png");

await page.getByTestId("submit-job").click();
await page.getByTestId("job-error").waitFor();
await shot("06-failed-job.png");

await page.getByTestId("history").scrollIntoViewIfNeeded();
await shot("07-history.png");

await page.goto("http://127.0.0.1:8765/docs", { waitUntil: "networkidle" });
await shot("08-api-docs.png");

await browser.close();

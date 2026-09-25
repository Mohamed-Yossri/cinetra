// Run against a local test instance. Creates one uniquely named account and a short narrated lesson.
import puppeteer from "../revideo/node_modules/puppeteer/lib/puppeteer/puppeteer.js";
import { randomBytes } from "node:crypto";
import fs from "node:fs";
const base = process.env.CINETRA_TEST_URL || "http://127.0.0.1:8080";
const email = `browser-${Date.now()}@example.com`,
  password = randomBytes(24).toString("base64url");
const browser = await puppeteer.launch({
  headless: true,
  args: ["--no-sandbox", "--disable-dev-shm-usage"],
});
fs.mkdirSync("data/browser", { recursive: true });
try {
  const page = await browser.newPage();
  await page.setViewport({ width: 1440, height: 1000 });
  const errors = [];
  page.on("pageerror", (error) => errors.push(error.message));
  const nav = async (action) => {
    await Promise.all([
      page.waitForNavigation({ waitUntil: "networkidle0" }),
      action(),
    ]);
  };
  await page.goto(base + "/signup/", { waitUntil: "networkidle0" });
  await page.type("#id_first_name", "Studio Tester");
  await page.type("#id_username", email);
  await page.type("#id_password1", password);
  await page.type("#id_password2", password);
  await nav(() =>
    page.click('.auth-card button[type="submit"], .auth-card button.button'),
  );
  if (!page.url().endsWith("/studio/"))
    throw new Error("Signup did not reach dashboard");
  await page.screenshot({
    path: "data/browser/dashboard-empty.png",
    fullPage: true,
  });
  await page.goto(base + "/studio/new/lesson/", { waitUntil: "networkidle0" });
  await page.type("#id_title", "Why the Moon orbits Earth");
  await page.type("#id_subject", "The Moon's orbit around Earth");
  await page.type("#id_script", "Why does the Moon orbit Earth? Gravity pulls it inward while its motion carries it forward. Together, those effects curve its path. Imagine swinging a ball on a string. The string changes the ball's direction; gravity plays a similar role in space.");
  await page.select("#id_density", "accessible");
  await page.select("#id_length", "short");
  await page.screenshot({ path: "data/browser/create.png", fullPage: true });
  await nav(() => page.click(".form-bottom button"));
  const jobUrl = page.url();
  await page.screenshot({
    path: "data/browser/storyboard.png",
    fullPage: true,
  });
  await nav(() => page.click('form[action$="/approve/"] button'));
  const cookies = (await page.cookies())
    .map((c) => `${c.name}=${c.value}`)
    .join("; ");
  const deadline = Date.now() + 240000;
  let status;
  while (Date.now() < deadline) {
    status = await (
      await fetch(jobUrl + "status/", { headers: { Cookie: cookies } })
    ).json();
    if (status.status === "complete") break;
    if (status.status === "failed") throw new Error("Lesson render failed");
    await new Promise((r) => setTimeout(r, 2000));
  }
  if (status.status !== "complete") throw new Error("Render timed out");
  await page.goto(jobUrl, { waitUntil: "networkidle0" });
  await page.screenshot({ path: "data/browser/result.png", fullPage: true });
  const download = await page.evaluate(async (url) => {
    const r = await fetch(url);
    return {
      status: r.status,
      bytes: (await r.arrayBuffer()).byteLength,
      type: r.headers.get("content-type"),
    };
  }, jobUrl + "video/?download=1");
  if (
    download.status !== 200 ||
    download.bytes < 1000 ||
    download.type !== "video/mp4"
  )
    throw new Error("Download invalid");
  await page.goto(base + "/studio/", { waitUntil: "networkidle0" });
  await page.screenshot({ path: "data/browser/dashboard.png", fullPage: true });
  await page.setViewport({ width: 390, height: 844 });
  await page.screenshot({
    path: "data/browser/mobile-dashboard.png",
    fullPage: true,
  });
  if (
    await page.evaluate(() => document.documentElement.scrollWidth > innerWidth)
  )
    throw new Error("Mobile horizontal overflow");
  await page.setViewport({ width: 1440, height: 1000 });
  await nav(() => page.click('.user-menu form[action="/signout/"] button'));
  const unauth = await page.goto(jobUrl + "video/", {
    waitUntil: "networkidle0",
  });
  if (!page.url().includes("/signin/"))
    throw new Error("Video available after logout");
  await page.type("#id_username", email);
  await page.type("#id_password", password);
  await nav(() => page.click(".auth-card button.button"));
  if (page.url().includes("/signin/")) throw new Error("Sign-in failed");
  if (errors.length) throw new Error("Browser JS errors: " + errors.join(", "));
  fs.writeFileSync(
    "data/browser/result.json",
    JSON.stringify(
      {
        email,
        jobUrl,
        download,
        checks: [
          "signup",
          "create",
          "review",
          "approve",
          "real render",
          "download",
          "mobile",
          "logout",
          "signin",
        ],
        errors,
      },
      null,
      2,
    ),
  );
  console.log(
    JSON.stringify({ jobUrl, download, checks: 9, jsErrors: errors.length }),
  );
} finally {
  await browser.close();
}

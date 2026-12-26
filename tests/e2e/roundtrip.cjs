// Browser smoke test. Never creates a paid assignment or touches existing saves.
const { chromium } = require("playwright");
const { readFileSync } = require("node:fs");
const { homedir } = require("node:os");
const { join } = require("node:path");
const assert = require("node:assert/strict");
const { randomUUID } = require("node:crypto");
const home = process.env.APSIS_HOME || join(homedir(), ".local/share/apsis");

async function main() {
  const browser = await chromium.launch({ channel: process.env.BROWSER_CHANNEL || undefined });
  try {
    const page = await browser.newPage({ ignoreHTTPSErrors: true });
    const click = name => page.getByRole("button", { name, exact: true }).click();
    const name = "QA " + randomUUID().slice(0, 8);
    const url = `https://localhost:${Number(process.env.APSIS_TEST_PORT || 8443)}`;
    await page.goto(url);
    assert.equal((await page.request.get(url + "/api/v1/computers")).status(), 401);
    await page.locator("#password").fill(readFileSync(join(home, "private/.secrets/owner"), "utf8").trim());
    await click("Sign in");
    await click("New computer");
    await page.locator("input[name=name]").fill(name);
    await page.locator("select[name=mode]").selectOption("temporary");
    await click("Create computer");
    await page.getByRole("heading", { name, exact: true }).waitFor();
    for (const width of [390, 1280]) {
      await page.setViewportSize({ width, height: 844 });
      assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
    }
    await click("Computer settings");
    await page.locator(".mcp-setup summary").click();
    await page.evaluate(() => Object.defineProperty(navigator, "clipboard", {
      value: { writeText: async text => { window.lastCopy = text; } }, configurable: true
    }));
    await click("Copy setup prompt");
    assert.match(await page.evaluate(() => window.lastCopy), /list_computers/);
    await click("Copy Codex command");
    assert.equal(await page.evaluate(() => window.lastCopy), "./infra/apsis-mcp --codex");
    await page.evaluate(() => Object.defineProperty(navigator, "clipboard", { value: null }));
    await click("Copy setup prompt");
    assert.match(await page.locator(".mcp-setup textarea").inputValue(), /list_computers/);
    const permission = page.locator("input[name=terminal_access]");
    for (const enabled of [true, false]) {
      assert.equal(await permission.isChecked(), !enabled);
      await permission.setChecked(enabled);
      await click("Save changes");
      await permission.waitFor({ state: "detached" });
      await click("Computer settings");
      assert.equal(await permission.isChecked(), enabled);
    }
    await click("Archive computer");
    await click("Confirm archive");
    await page.locator("summary").click();
    const item = page.locator("details > div").filter({ hasText: name });
    await item.getByText("Manage or delete").click();
    await click("Delete computer");
    assert.ok(await page.getByText("Delete permanently").isDisabled());
    await page.locator("dialog input").fill("DELETE " + name);
    await click("Delete permanently");
    await item.waitFor({state:"detached"});
    // Exercise the real viewer layout without creating a cloud assignment.
    // Stub only the selected profile and refuse the desktop ticket.
    await page.route("**/api/v1/computers/local/desktop-ticket", route =>
      route.fulfill({status: 409, json: {detail: "Layout fixture"}}));
    await page.route("**/api/v1/computers/local", async route => {
      const data = await (await route.fetch()).json();
      await route.fulfill({json: {...data, state: "ready", launch_supported: true}});
    });
    await page.reload();
    await click("Fill window");
    for (const width of [1440, 820, 390]) {
      await page.setViewportSize({width, height: 850});
      assert.deepEqual(await page.locator(".viewer").evaluate(viewer => {
        const {x, y, width, height} = viewer.getBoundingClientRect();
        return [x, y, width, height, document.documentElement.scrollWidth];
      }), [0, 0, width, 850, width]);
    }
    await click("Stream settings");
    await page.getByLabel("Image quality").selectOption("Detail");
    await page.getByLabel("Desktop size").selectOption("actual");
    await page.keyboard.press("Escape");
    await click("Exit fill window");
    await page.unrouteAll({behavior: "wait"});
    await click("Sign out");
    await page.locator("#password").waitFor();
    console.log("Authenticated library and responsive layout passed.");
  } finally {
    await browser.close();
  }
}
main().catch(error => { console.error(error); process.exitCode = 1; });

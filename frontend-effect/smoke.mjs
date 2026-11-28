import { chromium } from "playwright"

const browser = await chromium.launch({ channel: "msedge", headless: true })
const page = await browser.newPage({
  viewport: { width: 1440, height: 1000 },
  deviceScaleFactor: 1
})

const consoleErrors = []
page.on("console", (message) => {
  if (message.type() === "error") consoleErrors.push(message.text())
})
page.on("pageerror", (error) => consoleErrors.push(`pageerror: ${error.message}`))

await page.goto("http://127.0.0.1:8010", { waitUntil: "networkidle" })
await page.waitForSelector("text=Flagsmith state")

await page.getByRole("button", { name: "Reset" }).click()
await page.waitForSelector('button:has-text("Run scenario"):not([disabled])', {
  timeout: 10000
})
await page.waitForTimeout(300)
await page.screenshot({ path: "effect-ui-initial.png", fullPage: true })

await page.getByRole("button", { name: "Run scenario" }).click()
await page.waitForSelector("text=The write capability is disabled", {
  timeout: 15000
})
await page.waitForSelector('.incident-card', { timeout: 5000 })
await page.waitForTimeout(300)

const result = {
  url: page.url(),
  title: await page.title(),
  incident: (await page.locator(".incident-card p").first().textContent())?.trim(),
  writeAccess: (await page
    .locator('.flag-row:has-text("agent_tool_write_access") strong')
    .textContent())?.trim(),
  eventCount: await page.locator(".event-row").count(),
  denied: await page.getByText("The write capability is disabled").count(),
  consoleErrors
}

await page.screenshot({ path: "effect-ui-scenario.png", fullPage: true })

// A different identity must be evaluated from its own traits.
await page.getByRole("button", { name: "Free user" }).click()
await page.waitForSelector('button:has-text("Run scenario"):not([disabled])', {
  timeout: 10000
})
await page.waitForTimeout(300)
result.freeUserWriteAccess = (await page
  .locator('.flag-row:has-text("agent_tool_write_access") strong')
  .textContent())?.trim()

await page.getByRole("button", { name: "Refund £49" }).click()
await page.waitForSelector("text=The write capability is disabled", {
  timeout: 10000
})
result.freeUserDenied = await page
  .getByText("The write capability is disabled")
  .count()

await page.screenshot({ path: "effect-ui-free-user.png", fullPage: true })
await browser.close()

// Leave the demo in a clean state for the next person who opens it.
await fetch("http://127.0.0.1:8010/api/reset", { method: "POST" })

console.log(JSON.stringify(result, null, 2))

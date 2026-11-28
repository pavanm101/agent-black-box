import { chromium } from "playwright"
import { resolve } from "node:path"

const browser = await chromium.launch({ channel: "msedge", headless: true })
const page = await browser.newPage({ viewport: { width: 1920, height: 1080 }, deviceScaleFactor: 1 })
const file = "file:///" + resolve("../demo/slides.html").replaceAll("\\", "/")
for (let i = 0; i < 7; i += 1) {
  await page.goto(`${file}?slide=${i}&capture=1`, { waitUntil: "domcontentloaded" })
  await page.waitForTimeout(700)
  await page.screenshot({ path: `../demo/slide-${i}.png` })
}
await browser.close()
console.log("slides captured")

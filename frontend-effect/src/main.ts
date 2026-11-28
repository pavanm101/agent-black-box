import { BrowserHost } from "@effect/ui/html"
import { Effect, Layer } from "effect"
import { BlackBox } from "./BlackBox.ts"

const existing = sessionStorage.getItem("black_box_session")
const sessionId = existing ?? (crypto.randomUUID ? crypto.randomUUID() : `s-${Date.now()}`)
if (!existing) sessionStorage.setItem("black_box_session", sessionId)

const Main = BrowserHost.mount(
  BlackBox,
  { sessionId },
  document.getElementById("root")!
)
Effect.runFork(Layer.launch(Main) as unknown as Effect.Effect<void>)

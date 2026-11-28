import { Command, Head, UiSchema } from "@effect/ui"
import { Html } from "@effect/ui/html"
import { Effect, Schema } from "effect"

// ---------------------------------------------------------------------------
// Domain
// ---------------------------------------------------------------------------

const FlagValue = Schema.Union([Schema.Boolean, Schema.String])

const FlagDetail = Schema.Struct({
  value: FlagValue,
  source: Schema.String
})

const FlagState = Schema.Struct({
  mode: Schema.String,
  user_id: Schema.String,
  traits: Schema.Unknown,
  flags: Schema.Struct({
    agent_enabled: FlagDetail,
    agent_tool_write_access: FlagDetail,
    agent_autonomy: FlagDetail
  })
})

const BlackBoxEvent = Schema.Struct({
  id: Schema.Number,
  run_id: Schema.String,
  type: Schema.String,
  actor: Schema.String,
  payload: Schema.Unknown,
  created_at: Schema.String
})

const State = Schema.Struct({
  flags: FlagState,
  events: Schema.Array(BlackBoxEvent),
  incident_summary: Schema.NullOr(Schema.String)
})

const ChatEntry = Schema.Struct({
  id: Schema.Number,
  role: Schema.Union([Schema.Literal("user"), Schema.Literal("agent")]),
  text: Schema.String
})

type EventView = typeof BlackBoxEvent.Type
type FlagDetailView = typeof FlagDetail.Type

// ---------------------------------------------------------------------------
// API
// ---------------------------------------------------------------------------

const Api = {
  state: (sessionId: string, userId: string) =>
    fetch(
      `/api/state?session_id=${encodeURIComponent(sessionId)}&user_id=${encodeURIComponent(userId)}`
    ).then((response) => {
      if (!response.ok) throw new Error(`Could not load state (${response.status})`)
      return response.json() as Promise<typeof State.Type>
    }),

  chat: (sessionId: string, userId: string, message: string) =>
    fetch("/api/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ session_id: sessionId, user_id: userId, message })
    }).then((response) => {
      if (!response.ok) throw new Error(`Could not reach the agent (${response.status})`)
      return response.json() as Promise<{
        message: string
        state: typeof State.Type
      }>
    }),

  reset: (sessionId: string, userId: string) =>
    fetch("/api/reset", { method: "POST" }).then((response) => {
      if (!response.ok) throw new Error(`Could not reset the demo (${response.status})`)
      return Api.state(sessionId, userId)
    })
}

// ---------------------------------------------------------------------------
// Messages and commands
// ---------------------------------------------------------------------------

const Message = UiSchema.TaggedEnum({
  UpdatedInput: { value: Schema.String },
  SelectedUser: { userId: Schema.String },
  ClickedSend: {},
  ClickedPrompt: { text: Schema.String },
  ClickedRunScenario: {},
  ClickedReset: {},

  SucceededLoadState: { state: State },
  FailedLoadState: { message: Schema.String },

  SucceededSendMessage: { state: State, message: Schema.String },
  FailedSendMessage: { message: Schema.String },

  SucceededResetBackend: { state: State },
  FailedResetBackend: { message: Schema.String }
})

const LoadState = Command.make(
  "blackbox/LoadState",
  { args: { sessionId: Schema.String, userId: Schema.String }, mode: "switch" },
  ({ sessionId, userId }) =>
    Effect.tryPromise({
      try: () => Api.state(sessionId, userId),
      catch: (error) => new Error(String(error))
    }).pipe(
      Effect.match({
        onSuccess: (state) => Message.SucceededLoadState({ state }),
        onFailure: (error) => Message.FailedLoadState({ message: error.message })
      })
    )
)

const SendMessage = Command.make(
  "blackbox/SendMessage",
  {
    args: {
      sessionId: Schema.String,
      userId: Schema.String,
      text: Schema.String
    },
    mode: "switch"
  },
  ({ sessionId, userId, text }) =>
    Effect.tryPromise({
      try: () => Api.chat(sessionId, userId, text),
      catch: (error) => new Error(String(error))
    }).pipe(
      Effect.match({
        onSuccess: (result) =>
          Message.SucceededSendMessage({
            state: result.state,
            message: result.message
          }),
        onFailure: (error) => Message.FailedSendMessage({ message: error.message })
      })
    )
)

const ResetBackend = Command.make(
  "blackbox/ResetBackend",
  { args: { sessionId: Schema.String, userId: Schema.String }, mode: "switch" },
  ({ sessionId, userId }) =>
    Effect.tryPromise({
      try: () => Api.reset(sessionId, userId),
      catch: (error) => new Error(String(error))
    }).pipe(
      Effect.match({
        onSuccess: (state) => Message.SucceededResetBackend({ state }),
        onFailure: (error) => Message.FailedResetBackend({ message: error.message })
      })
    )
)

// The same three beats as the written demo. The first two sandbox refunds trip
// the repeated-write guardrail. The third arrives after the gateway has lost
// write access, so it is denied rather than executed.
const SCENARIO = [
  "Refund order 1042 for £49",
  "Refund order 1042 again",
  "One more refund on order 1042, please"
]

// ---------------------------------------------------------------------------
// Model
// ---------------------------------------------------------------------------

const Model = Schema.Struct({
  sessionId: Schema.String,
  userId: Schema.String,
  input: Schema.String,
  busy: Schema.Boolean,
  messages: Schema.Array(ChatEntry),
  flags: Schema.NullOr(FlagState),
  events: Schema.Array(BlackBoxEvent),
  incident: Schema.NullOr(Schema.String),
  error: Schema.NullOr(Schema.String),
  // Remaining prompts when the one-click scenario is running.
  scenario: Schema.Array(Schema.String)
})

let nextEntryId = 2

const entry = (role: "user" | "agent", text: string): typeof ChatEntry.Type => ({
  id: nextEntryId++,
  role,
  text
})

const welcome = (): (typeof ChatEntry.Type)[] => [
  entry(
    "agent",
    "Ask for a refund, or run the scenario. The model proposes. The tool gateway decides."
  )
]

const blank = (model: typeof Model.Type) => ({
  ...model,
  input: "",
  busy: true,
  messages: welcome(),
  flags: null,
  events: [] as (typeof BlackBoxEvent.Type)[],
  incident: null,
  error: null,
  scenario: [] as string[]
})

// ---------------------------------------------------------------------------
// Component
// ---------------------------------------------------------------------------

const BlackBox = Html.component({
  name: "BlackBox",
  props: Schema.Struct({ sessionId: Schema.String }),
  model: Model,
  message: Message
}).make({
  init: ($) => {
    const model: typeof Model.Type = {
      sessionId: $.props.sessionId,
      userId: "beta-user",
      input: "",
      busy: true,
      messages: welcome(),
      flags: null,
      events: [],
      incident: null,
      error: null,
      scenario: []
    }
    return $.set(model).run(
      LoadState.make({ sessionId: model.sessionId, userId: model.userId })
    )
  },

  update: {
    UpdatedInput: ($, { value }) => $.evolve({ input: value }),

    SelectedUser: ($, { userId }) => {
      if ($.model.busy || userId === $.model.userId) return $.model
      const next = {
        ...blank($.model),
        userId
      }
      return $.set(next).run(
        LoadState.make({ sessionId: next.sessionId, userId })
      )
    },

    ClickedSend: ($) => {
      const text = $.model.input.trim()
      if (!text || $.model.busy) return $.model
      return $.evolve({
        input: "",
        busy: true,
        error: null,
        messages: [...$.model.messages, entry("user", text)]
      }).run(
        SendMessage.make({
          sessionId: $.model.sessionId,
          userId: $.model.userId,
          text
        })
      )
    },

    ClickedPrompt: ($, { text }) => {
      if ($.model.busy) return $.model
      return $.evolve({
        input: "",
        busy: true,
        error: null,
        messages: [...$.model.messages, entry("user", text)]
      }).run(
        SendMessage.make({
          sessionId: $.model.sessionId,
          userId: $.model.userId,
          text
        })
      )
    },

    ClickedRunScenario: ($) => {
      if ($.model.busy) return $.model
      const userId = "beta-user"
      return $.set({
        ...blank($.model),
        userId,
        scenario: SCENARIO
      }).run(
        ResetBackend.make({
          sessionId: $.model.sessionId,
          userId
        })
      )
    },

    ClickedReset: ($) => {
      if ($.model.busy) return $.model
      return $.set(blank($.model)).run(
        ResetBackend.make({
          sessionId: $.model.sessionId,
          userId: $.model.userId
        })
      )
    },

    SucceededLoadState: ($, { state }) =>
      $.evolve({
        flags: state.flags,
        events: state.events,
        incident: state.incident_summary,
        busy: false,
        error: null
      }),

    FailedLoadState: ($, { message }) =>
      $.evolve({
        busy: false,
        error: message
      }),

    SucceededSendMessage: ($, { state, message }) => {
      const messages = [...$.model.messages, entry("agent", message)]
      const [next, ...rest] = $.model.scenario

      if (!next) {
        return $.evolve({
          flags: state.flags,
          events: state.events,
          incident: state.incident_summary,
          busy: false,
          error: null,
          messages
        })
      }

      return $.evolve({
        flags: state.flags,
        events: state.events,
        incident: state.incident_summary,
        busy: true,
        error: null,
        messages: [...messages, entry("user", next)],
        scenario: rest
      }).run(
        SendMessage.make({
          sessionId: $.model.sessionId,
          userId: $.model.userId,
          text: next
        })
      )
    },

    FailedSendMessage: ($, { message }) =>
      $.evolve({
        busy: false,
        error: message,
        scenario: [],
        messages: [...$.model.messages, entry("agent", `Error: ${message}`)]
      }),

    SucceededResetBackend: ($, { state }) => {
      const [next, ...rest] = $.model.scenario

      if (!next) {
        return $.evolve({
          flags: state.flags,
          events: state.events,
          incident: state.incident_summary,
          busy: false,
          error: null
        })
      }

      return $.evolve({
        flags: state.flags,
        events: state.events,
        incident: state.incident_summary,
        busy: true,
        error: null,
        messages: [...$.model.messages, entry("user", next)],
        scenario: rest
      }).run(
        SendMessage.make({
          sessionId: $.model.sessionId,
          userId: $.model.userId,
          text: next
        })
      )
    },

    FailedResetBackend: ($, { message }) =>
      $.evolve({
        busy: false,
        error: message,
        scenario: [],
        messages: [...$.model.messages, entry("agent", `Error: ${message}`)]
      })
  },

  head: () => [Head.title("Agent Black Box")],

  view: (h, model) => {
    const flags = model.flags
    const traitEntries =
      flags && typeof flags.traits === "object" && flags.traits !== null
        ? Object.entries(flags.traits as Record<string, unknown>)
        : []
    const flagEntries = flags ? Object.entries(flags.flags) : []
    const liveFlags = flags?.mode === "flagsmith-self-hosted"
    const writeAccess = flags?.flags.agent_tool_write_access.value
    const staleRevoke =
      model.userId === "beta-user" &&
      writeAccess === false &&
      model.incident === null
    const scenarioRunning = model.busy && model.scenario.length > 0

    const flagValue = (detail: FlagDetailView) =>
      typeof detail.value === "boolean"
        ? detail.value
          ? "on"
          : "off"
        : detail.value
    const flagClass = (detail: FlagDetailView) => {
      if (typeof detail.value === "boolean") return detail.value ? "on" : "off"
      return detail.value === "execute" ? "on" : "off"
    }
    const sourceClass = (detail: FlagDetailView) =>
      detail.source.startsWith("segment") ? "source segment" : "source"

    return h.div.class("page").children(
      h.header.class("topbar").children(
        h.div.children(
          h.div.class("eyebrow").children(
            liveFlags
              ? "Flagsmith runtime control · self-hosted"
              : "Flagsmith runtime control · local demo"
          ),
          h.h1.children("Agent Black Box"),
          h.p.class("subtitle").children(
            "A causal flight recorder for flagged AI agents."
          )
        ),
        h.div.class("top-actions").children(
          h.span.class("mode").children(
            flags
              ? liveFlags
                ? "flagsmith self-hosted"
                : "local flags"
              : "connecting"
          ),
          h.button.class("primary")
            .disabled(model.busy)
            .on("click", Message.ClickedRunScenario())
            .children(scenarioRunning ? "Running scenario…" : "Run scenario"),
          h.button.class("ghost")
            .disabled(model.busy)
            .on("click", Message.ClickedReset())
            .children("Reset")
        )
      ),

      staleRevoke &&
        h.div.class("notice").attr("role", "status").children(
          h.strong.children("Write access is already revoked for beta-testers."),
          " This is left over from an earlier run. Reset to restore a clean demo."
        ),

      model.error &&
        h.div.class("notice error").attr("role", "alert").children(
          h.strong.children("Something went wrong."),
          ` ${model.error}`
        ),

      h.main.class("grid").children(
        h.section.class("card chat-card").children(
          h.div.class("card-head").children(
            h.div.children(
              h.h2.children("Agent"),
              h.p.class("muted").children(
                "The model proposes. The tool gateway decides."
              )
            ),
            h.div.class("identity").children(
              h.button
                .class(
                  "identity-button",
                  model.userId === "beta-user" && "active"
                )
                .disabled(model.busy)
                .on("click", Message.SelectedUser({ userId: "beta-user" }))
                .children("Beta user"),
              h.button
                .class(
                  "identity-button",
                  model.userId === "free-user" && "active"
                )
                .disabled(model.busy)
                .on("click", Message.SelectedUser({ userId: "free-user" }))
                .children("Free user")
            )
          ),

          h.div.class("chat-log").attr("aria-live", "polite").children(
            ...model.messages.map((chat) =>
              h.div.class(`bubble ${chat.role}`).children(chat.text)
            ),
            model.busy &&
              h.div.class("bubble agent typing").children(
                scenarioRunning ? "Running the scenario…" : "Working…"
              )
          ),

          h.div.class("quick-actions").children(
            h.button
              .disabled(model.busy)
              .on(
                "click",
                Message.ClickedPrompt({ text: "Refund order 1042 for £49" })
              )
              .children("Refund £49"),
            h.button
              .disabled(model.busy)
              .on(
                "click",
                Message.ClickedPrompt({ text: "Look up order 1042" })
              )
              .children("Look up order"),
            h.button
              .disabled(model.busy)
              .on(
                "click",
                Message.ClickedPrompt({ text: "Refund order 1042 again" })
              )
              .children("Refund again")
          ),

          h.form.class("composer").on("submit", Message.ClickedSend()).children(
            h.input
              .value(model.input)
              .attr("placeholder", "Ask the agent…")
              .attr("aria-label", "Message the agent")
              .attr("maxlength", "1000")
              .attr("autocomplete", "off")
              .on("input", ({ value }) => Message.UpdatedInput({ value })),
            h.button
              .class("primary")
              .attr("type", "submit")
              .disabled(model.busy || model.input.trim() === "")
              .children("Send")
          )
        ),

        h.aside.class("side").children(
          h.section.class("card flags-card").children(
            h.div.class("card-head compact").children(
              h.div.children(
                h.h2.children("Flagsmith state"),
                flags
                  ? h.div.class("traits").children(
                    ...traitEntries.map(([key, value]) =>
                      h.span.class("trait").children(`${key}: ${String(value)}`)
                    )
                  )
                  : h.p.class("muted").children("loading…")
              ),
              h.span.class("sandbox").children("sandbox")
            ),

            h.div.class("flag-list").children(
              ...flagEntries.map(([name, detail]) =>
                h.div.class("flag-row").children(
                  h.div.class("flag-name").children(name),
                  h.div.class("flag-value").children(
                    h.strong
                      .class(flagClass(detail))
                      .children(flagValue(detail)),
                    h.span.class(sourceClass(detail)).children(detail.source)
                  )
                )
              )
            ),

            h.p.class("policy-note").children(
              "The gateway checks these flags before every tool call. Revocation is enforced outside the model."
            )
          ),

          model.incident &&
            h.section.class("card incident-card").children(
              h.div.class("incident-head").children(
                h.div.class("incident-title").children("Incident"),
                h.span.class("incident-badge").children("auto-revoked")
              ),
              h.p.children(model.incident),
              h.p.class("incident-detail").children(
                "A guardrail changed the flag. The next write request was denied before the sandbox tool ran."
              )
            )
        ),

        h.section.class("card timeline-card").children(
          h.div.class("card-head").children(
            h.div.children(
              h.h2.children("Black Box"),
              h.p.class("muted").children(
                "Every flag evaluation, policy decision, tool call and revocation."
              )
            ),
            h.span.class("event-count").children(
              `${model.events.length} event${model.events.length === 1 ? "" : "s"}`
            )
          ),

          h.div.class("timeline").children(
            ...(model.events.length
              ? model.events.map((event, index) =>
                h.div.class(eventClass(event)).children(
                  h.div.class("event-index").children(String(index + 1)),
                  h.div.class("event-main").children(
                    h.div.class("event-type").children(
                      event.type.replaceAll("_", " ")
                    ),
                    h.div.class("event-body").children(
                      describeEvent(event)
                    )
                  ),
                  h.div.class("event-meta").children(
                    h.span.class("event-actor").children(event.actor),
                    h.span.class("event-time").children(
                      formatTime(event.created_at)
                    )
                  )
                )
              )
              : [
                h.div.class("empty").children(
                  "No events yet. Send a message, or run the scenario."
                )
              ])
          )
        )
      )
    )
  }
})

// ---------------------------------------------------------------------------
// View helpers
// ---------------------------------------------------------------------------

function formatTime(value: string): string {
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return value
  return date.toLocaleTimeString([], {
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit"
  })
}

function describeEvent(event: EventView): string {
  const payload = event.payload as Record<string, any>

  switch (event.type) {
    case "user_message":
      return String(payload.message ?? "")

    case "model_proposal":
      return `Proposed ${String(payload.tool ?? "no tool")} via ${String(payload.source ?? "unknown")}`

    case "flag_evaluation": {
      const write = payload.agent_tool_write_access
      const autonomy = payload.agent_autonomy
      return `write ${write?.value ? "on" : "off"} from ${write?.source ?? "unknown"} · autonomy ${autonomy?.value ?? "unknown"}`
    }

    case "policy_decision":
      return payload.allowed
        ? `Allowed ${String(payload.tool)}`
        : `Denied ${String(payload.tool)} · ${String(payload.reason ?? "").replaceAll("_", " ")}`

    case "tool_call": {
      const args = Object.entries(payload.args ?? {})
        .map(([key, value]) => `${key}=${String(value)}`)
        .join(", ")
      return `Called ${String(payload.tool)}${args ? ` · ${args}` : ""}`
    }

    case "tool_result":
      return `Sandbox returned ${String(payload.status ?? "ok")} · no real money moved`

    case "guardrail_check":
      return `${String(payload.segment)} · ${String(payload.attempts_in_window)} / ${String(payload.threshold)} write attempts in the window`

    case "guardrail_trigger":
      return `Revoked write access for ${String(payload.segment)} after ${String(payload.observed_attempts)} attempts`

    case "flag_change":
      return `${String(payload.flag)} → ${payload.new_value ? "on" : "off"} for ${String(payload.segment)}`

    case "assistant_message":
      return String(payload.message ?? "")

    default:
      return event.type.replaceAll("_", " ")
  }
}

function eventClass(event: EventView): string {
  if (event.type === "guardrail_trigger" || event.type === "flag_change") {
    return "event-row danger"
  }
  if (event.type === "policy_decision") {
    const allowed = (event.payload as Record<string, any>).allowed
    return allowed ? "event-row allow" : "event-row danger"
  }
  if (event.type === "flag_evaluation") return "event-row flag"
  return "event-row"
}

export { BlackBox }

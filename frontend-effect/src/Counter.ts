import { UiSchema } from "@effect/ui"
import { Html } from "@effect/ui/html"
import { Schema } from "effect"

const Model = Schema.Struct({ count: Schema.Number })
const Message = UiSchema.TaggedEnum({
  ClickedIncrement: {},
  ClickedReset: {}
})

export const Counter = Html.component({
  name: "Counter",
  model: Model,
  message: Message
}).make({
  init: () => ({ count: 0 }),
  update: {
    ClickedIncrement: ($) => $.evolve({ count: (count) => count + 1 }),
    ClickedReset: ($) => $.evolve({ count: 0 })
  },
  view: (h, model) =>
    h.main.class("shell").children(
      h.h1.children("Effect UI works"),
      h.p.children(`Count: ${model.count}`),
      h.div.class("row").children(
        h.button.on("click", Message.ClickedIncrement()).children("+1"),
        h.button.on("click", Message.ClickedReset()).children("Reset")
      )
    )
})

const chatLog = document.getElementById("chatLog");
const chatForm = document.getElementById("chatForm");
const messageInput = document.getElementById("messageInput");
const flagList = document.getElementById("flagList");
const identityLabel = document.getElementById("identityLabel");
const timeline = document.getElementById("timeline");
const incidentCard = document.getElementById("incidentCard");
const incidentSummary = document.getElementById("incidentSummary");
const modeBadge = document.getElementById("modeBadge");

let currentUser = "beta-user";
let sessionId = sessionStorage.getItem("black_box_session");
if (!sessionId) {
  sessionId = crypto.randomUUID ? crypto.randomUUID() : `s-${Date.now()}`;
  sessionStorage.setItem("black_box_session", sessionId);
}

const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

function escapeHtml(value) {
  return String(value)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
}

function addBubble(role, text) {
  const empty = chatLog.querySelector(".empty");
  if (empty) empty.remove();
  const bubble = document.createElement("div");
  bubble.className = `bubble ${role}`;
  bubble.textContent = text;
  chatLog.appendChild(bubble);
  chatLog.scrollTop = chatLog.scrollHeight;
}

function renderFlags(flags) {
  const rows = Object.entries(flags.flags).map(([name, detail]) => {
    const value = typeof detail.value === "boolean" ? (detail.value ? "on" : "off") : detail.value;
    const valueClass = detail.value === false || detail.value === "suggest" ? "off" : "on";
    const sourceClass = String(detail.source).startsWith("segment") ? "source segment" : "source";
    return `
      <div class="flag-row">
        <div class="flag-name">${escapeHtml(name)}</div>
        <div class="flag-value">
          <strong class="${valueClass}">${escapeHtml(value)}</strong>
          <span class="${sourceClass}">${escapeHtml(detail.source)}</span>
        </div>
      </div>`;
  }).join("");
  flagList.innerHTML = rows;
  identityLabel.textContent = `${flags.user_id} · ${JSON.stringify(flags.traits)}`;
}

function describeEvent(event) {
  const p = event.payload || {};
  switch (event.type) {
    case "user_message":
      return `<strong>${escapeHtml(p.message)}</strong>`;
    case "model_proposal":
      return `Proposed <code>${escapeHtml(p.tool || "no tool")}</code> via ${escapeHtml(p.source)}.`;
    case "flag_evaluation": {
      const write = p.agent_tool_write_access || {};
      const autonomy = p.agent_autonomy || {};
      return `For <code>${escapeHtml(p.user_id)}</code>: write access <strong>${write.value ? "on" : "off"}</strong> (${escapeHtml(write.source)}), autonomy <strong>${escapeHtml(autonomy.value)}</strong>.`;
    }
    case "policy_decision":
      return p.allowed
        ? `Allowed <code>${escapeHtml(p.tool)}</code>.`
        : `Denied <code>${escapeHtml(p.tool)}</code>: ${escapeHtml(String(p.reason).replaceAll("_", " "))}.`;
    case "tool_call":
      return `Called <code>${escapeHtml(p.tool)}</code> ${escapeHtml(JSON.stringify(p.args))}.`;
    case "tool_result":
      return `Tool returned <code>${escapeHtml(p.status || "ok")}</code>.`;
    case "guardrail_check":
      return `${escapeHtml(p.segment)} refund attempts: <strong>${p.attempts_in_window}</strong> / ${p.threshold} threshold.`;
    case "guardrail_trigger":
      return `Guardrail <code>${escapeHtml(p.guardrail)}</code> fired. ${escapeHtml(p.action)} for ${escapeHtml(p.segment)}.`;
    case "flag_change":
      return `<code>${escapeHtml(p.flag)}</code> → <strong>${p.new_value ? "on" : "off"}</strong> for ${escapeHtml(p.segment)}.`;
    case "assistant_message":
      return `<strong>${escapeHtml(p.message)}</strong>`;
    default:
      return escapeHtml(JSON.stringify(p));
  }
}

function eventClass(event) {
  if (event.type === "guardrail_trigger" || event.type === "flag_change") return "danger";
  if (event.type === "policy_decision") return event.payload.allowed ? "allow" : "danger";
  if (event.type === "flag_evaluation") return "flag";
  return "";
}

function renderTimeline(events) {
  if (!events.length) {
    timeline.innerHTML = '<div class="empty">No events yet. Send a message or run the demo.</div>';
    return;
  }
  timeline.innerHTML = events.map((event) => `
    <div class="event-row ${eventClass(event)}" data-event-id="${event.id}">
      <div class="event-type">${escapeHtml(event.type.replaceAll("_", " "))}</div>
      <div class="event-body">${describeEvent(event)}</div>
      <div class="event-time">${new Date(event.created_at).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", second: "2-digit" })}</div>
    </div>`).join("");
  timeline.scrollTop = timeline.scrollHeight;
}

async function refresh() {
  const response = await fetch(`/api/state?session_id=${encodeURIComponent(sessionId)}&user_id=${encodeURIComponent(currentUser)}`);
  if (!response.ok) return;
  const state = await response.json();
  renderFlags(state.flags);
  renderTimeline(state.events);
  if (state.incident_summary) {
    incidentCard.hidden = false;
    incidentSummary.textContent = state.incident_summary;
  } else {
    incidentCard.hidden = true;
  }
}

async function sendMessage(text) {
  if (!text.trim()) return;
  addBubble("user", text);
  messageInput.value = "";
  const sendButton = chatForm.querySelector("button");
  sendButton.disabled = true;
  try {
    const response = await fetch("/api/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ session_id: sessionId, user_id: currentUser, message: text }),
    });
    if (!response.ok) throw new Error(`Chat failed: ${response.status}`);
    const data = await response.json();
    addBubble("agent", data.message);
    renderFlags(data.state.flags);
    renderTimeline(data.state.events);
    if (data.state.incident_summary) {
      incidentCard.hidden = false;
      incidentSummary.textContent = data.state.incident_summary;
    }
  } catch (error) {
    addBubble("agent", `Error: ${error.message}`);
  } finally {
    sendButton.disabled = false;
    messageInput.focus();
  }
}

function setUser(userId) {
  currentUser = userId;
  document.querySelectorAll(".identity-button").forEach((button) => {
    button.classList.toggle("active", button.dataset.user === userId);
  });
  chatLog.innerHTML = '<div class="empty">New identity selected. Ask about an order or refund.</div>';
  refresh();
}

async function resetDemo(clearChat = true) {
  await fetch("/api/reset", { method: "POST" });
  if (clearChat) {
    chatLog.innerHTML = '<div class="empty">Choose a user, then ask about an order or a refund.</div>';
    incidentCard.hidden = true;
  }
  await refresh();
}

document.querySelectorAll(".identity-button").forEach((button) => {
  button.addEventListener("click", () => setUser(button.dataset.user));
});

document.querySelectorAll("[data-prompt]").forEach((button) => {
  button.addEventListener("click", () => sendMessage(button.dataset.prompt));
});

chatForm.addEventListener("submit", (event) => {
  event.preventDefault();
  sendMessage(messageInput.value);
});

document.getElementById("resetButton").addEventListener("click", () => resetDemo(true));

document.getElementById("demoButton").addEventListener("click", async () => {
  const button = document.getElementById("demoButton");
  button.disabled = true;
  try {
    setUser("beta-user");
    await resetDemo(true);
    await sleep(250);
    await sendMessage("Refund order 1042 for £49");
    await sleep(700);
    await sendMessage("Refund order 1042 for £49");
    await sleep(700);
    await sendMessage("Refund order 1042 again");
  } finally {
    button.disabled = false;
  }
});

document.getElementById("replayButton").addEventListener("click", async () => {
  const rows = [...timeline.querySelectorAll(".event-row")];
  rows.forEach((row) => row.classList.remove("active"));
  for (const row of rows) {
    row.classList.add("active");
    row.scrollIntoView({ behavior: "smooth", block: "nearest" });
    await sleep(650);
  }
});

async function boot() {
  const config = await fetch("/api/config").then((r) => r.json()).catch(() => ({}));
  if (config.flag_backend) modeBadge.textContent = `${config.flag_backend} flags`;
  await refresh();
}

boot();

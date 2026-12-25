# Jinn — Project Scope

> **Target Release:** `v1.0` | **Status:** `Active`
>
> This document defines **what Jinn is**, what is in scope for the current release, and its non-negotiable safety rules.
> Changes to scope or core technology choices require a proposal and maintainer approval via an ADR (`docs/adr/`).
>
> - **How Jinn is built** (architecture, tech stack, folder layout, delivery roadmap): `docs/architecture/00-master.md`
> - **Rules for AI coding assistants**: `AGENTS.md`

---

## Glossary

| Term | Meaning |
|---|---|
| **Maintainer** | A project maintainer who reviews PRs and approves scope or ADR changes. |
| **Contributor** | Any developer (human or AI-assisted) writing code, tests, or docs for Jinn. |
| **UI** | The desktop window the user sees and interacts with. |
| **Backend** | The local service running alongside the UI that hosts the agent loop. |
| **Agent** | The code that sends user messages to the LLM, runs tools, and streams responses back. |
| **LLM** | The large language model that reasons and responds. Jinn does not bundle one. |
| **STT** | Speech-to-text — converts the user's voice to text. |
| **TTS** | Text-to-speech — speaks Jinn's answer aloud. |
| **MCP** | Model Context Protocol — the standard Jinn uses to invoke tools. |
| **Tool server** | A small standalone program that exposes one or more MCP tools (e.g. shell execution). |
| **Catalog** | The bundled data file listing supported AI providers and models. |
| **ADR** | Architecture Decision Record — a short record explaining an important technical decision. |

---

## 1. What Jinn is

Jinn is a **desktop AI assistant**. It works on the user's computer the way a skilled power user would: it searches the web, runs commands, uses tools, and can talk by voice.

Jinn has no AI model of its own. It connects to AI providers that the user chooses and configures (see §5).

The name comes from the genie in Aladdin.

---

## 2. Platforms

- Jinn targets **Windows, macOS, and Linux** from the start.
- Contributors can develop and run manual tests on any of the three operating systems.
- CI runs on all three operating systems on every push so every change is verified everywhere.

---

## 3. How the user interacts with Jinn

**Input**
- The user can type or speak. Both methods put text into the same message box, which the user can edit before sending.
- Voice input: click to start, click to stop. Jinn detects pauses and transcribes each sentence into the message box as it arrives. Nothing is stored at the transcription step.
- Press Enter to send.

**Output**
- Jinn streams its answer token by token as text.
- The user can turn on a **speak button** to also hear the answer aloud. The button is off by default. Text always streams regardless of the button state.

**Language:** English only in the current release. The voice features are designed to support additional languages (such as Hindi) in a future release.

**Window:** A standard desktop app window.

**Chat history** is saved locally (see §7).

---

## 4. Features

**In Scope**

- Streaming text chat with the AI source the user chose.
- Voice input (STT) and voice output (TTS).
- Tool use through MCP (see §6).
- Built-in tools: shell commands, web search, reading web pages, file and folder tasks, opening apps and files, system information, and the clipboard.
- Local chat history with a chat list, "New chat", and delete.
- The safety layer (see §8).

**Deferred (Future Releases)**

- Retrieval-augmented generation (RAG) with a local or cloud vector store.
- Jinn cloud services: a database, user accounts, billing, and Jinn's own AI subscription.
- More AI providers added to the catalog as they are tested.
- Screen understanding and mouse/keyboard control (computer use).
- Wake word and hands-free mode.
- Tray icon and a global hotkey popup.
- Additional voice languages (Hindi, Hinglish).
- "Always allow" choices for tool approvals.
- More web search adapters.
- Remote tool servers (only for internet-only tools).
- Free-form custom model names and unverified local model discovery (with real-time tool-calling compatibility checks and warnings).

**Out of Scope (Non-Goals)**

- A mobile app.
- Multi-user support.
- A plugin marketplace.
- AI models bundled in the installer.

---

## 5. AI providers

Jinn needs three AI capabilities: an LLM, STT, and TTS.

**Pluggable, provider-agnostic design**

- Jinn's core agent is **provider-agnostic**. Every external capability (**LLM, STT, TTS, storage, memory, web search**) sits behind a clean plug-in/plug-out interface so providers or implementations can be swapped or extended without rewriting the core loop or UI.
- Adding a new provider that uses an already-supported API style is a **catalog update**, not a code change.
- Supporting a new API family later only requires plugging in a new adapter behind the existing capability interface.

**Supported provider types:**

| Capability | Cloud option | Local option |
|---|---|---|
| LLM | OpenAI | Ollama (running on the same machine) |
| STT | OpenAI | A local model (details in `docs/architecture/`) |
| TTS | OpenAI | A local model (details in `docs/architecture/`) |

**How users configure providers, URLs, and models:**

- The user selects a **provider** from the supported catalog list (never an SDK — Jinn selects the matching adapter automatically).
- Each provider comes with a pre-filled **default base URL** from the catalog, which the user can optionally override during setup or in Settings (validated to `https://`, or `http://localhost` / `127.0.0.1` for local servers).
- The user selects a **model** from the curated catalog list (tested for compatibility and tool calling). Free-form typed model names and unverified local Ollama model discovery — along with real-time tool-calling compatibility checks and warnings — are deferred to a future release.

**The catalog**

- One data file — the **catalog** — lists every supported provider and model. It ships inside the app.
- A provider or model enters the catalog only after it has been researched and tested (including tool calling for LLMs) and approved by maintainers.
- In a future release, the catalog may be served from Jinn's own server. Because it controls where API keys are sent, a remote catalog must be signed.

**Ollama**

- Jinn connects to Ollama running locally on the same machine at its default `localhost` address.
- If the chosen model has not been downloaded yet, Jinn shows the exact command to pull it.

**API keys**

- The user enters a key in the Settings screen. Jinn stores it only in the OS keychain — never in plain text, logs, the settings file, the database, or the code.
- One key is saved per provider. If the LLM, STT, and TTS all use the same provider, the user pastes the key only once.
- After saving, the UI shows only "Saved". The key is never displayed again.

**First run and Settings**

- On first launch, Jinn walks the user through choosing their LLM source, STT source, and TTS source. The user can skip speech setup and return later — text chat works without it.
- Every choice can be changed in Settings at any time.
- When the user saves a choice, Jinn runs a quick connectivity test and shows a friendly message if anything is wrong.

**Local STT and TTS models**

> This section is about local speech models only — not Ollama. Ollama manages its own LLM models independently.

- Local STT and TTS models are downloaded once when the user first selects them.
- A local model is not loaded at startup — it loads when first needed, so the window opens quickly.
- The user can choose a memory mode in Settings: unload the model when idle (default, saves RAM) or keep it loaded (faster, uses more RAM). The model can also be turned off entirely to free RAM.

---

## 6. Tools

- All tool use goes through **MCP**. There is no custom tool-calling code.
- **Built-in tools** ship with Jinn and work identically on Windows, macOS, and Linux. They need no extra software for the user to install.
- Built-in tools: shell, files and folders, system information, clipboard, web search, and web fetch.
- The user can add third-party tool servers manually. They run with the user's own permissions (see §8).
- **Web search** requires a search API key that the user provides. If no key is set, web search is off and Jinn tells the user how to enable it.
- **Web fetch** (reading a web page) requires no key. Jinn fetches and converts the page to plain text itself.
- Tools that touch the user's machine always run locally. Remote tool servers are deferred to a future release and only for tools that need nothing but the internet.

---

## 7. Data and storage

- **Chat history** is stored in a local database. The user can delete it at any time.
- **Settings** (chosen providers, models, speak button state, memory mode) live in a settings file in the user's app-data folder.
- **API keys** are stored only in the OS keychain (see §5).
- **The catalog** is a data file bundled with the app.
- Nothing leaves the user's machine except calls to the AI providers and services the user has configured.
- RAG is deferred; the agent is designed behind a memory interface so it can be added later without changing the core loop.

---

## 8. Safety and privacy

> These are non-negotiable requirements. They apply to every task and milestone.

- **User approval is required** before every shell command, file write or delete, install, system settings change, outbound web tool (`web_fetch`, `web_search`), and any other action that sends data out. The backend enforces this — not the AI model.
- **Allow-listed local read-only tools only:** Only built-in local read-only tools on Jinn's explicit backend allow-list (such as reading local files, listing folders, or reading system info) run without asking. Every other built-in tool requires approval.
- **Why `web_fetch` and `web_search` require approval (explicit security decision):** Even though fetching a page or running a search looks "read-only", both send URLs or queries off the user's machine. If local file reads and outbound web tools both ran without prompting, prompt injection in untrusted content could instruct the model to read a private file and exfiltrate its contents in an outbound URL or search query. Requiring approval for `web_fetch` and `web_search` closes that exfiltration path.
- **Tool hints are advisory only; all third-party tools require approval.** MCP hints (such as `readOnlyHint`) are never trusted for safety decisions. Third-party tool servers are untrusted and run with the user's permissions: the user adds them manually, sees a clear warning, and **every third-party tool call always requires explicit user approval**. There is no plugin marketplace.
- **Content from the web and from files is untrusted data.** It must never be able to issue instructions to Jinn (prompt injection).
- **Web fetch** opens only `http` and `https` and checks resolved IPs on every hop (including redirects) to refuse loopback, private-network, and link-local addresses.
- **The backend accepts connections only from Jinn's own UI** (localhost, random token, Origin check).
- **Tools that touch the user's machine always run locally.** They are never hosted on a remote server.
- **Chat history stays on the user's machine.**
- **No secrets in code, logs, or the repository.**
- Jinn keeps a readable action log for the user.

---

## 9. Performance targets

Jinn must stay light. It is designed for everyday laptops, not high-end machines.

- **Minimum target:** 8 GB RAM, no dedicated GPU.
- Idle CPU use is close to zero when Jinn is not doing anything.
- The window is usable within a few seconds of starting.
- Local speech models load on demand and unload after an idle timeout.
- The number of always-running background processes is kept small.
- Numeric targets (installer size, idle memory) are measured and set during the hardening milestone.

---

## 10. Delivery roadmap

The milestone sequence, dependencies, and engineering breakdown for delivering this scope live in `docs/architecture/00-master.md` §8. Each milestone is split into issue-ready tasks under `docs/milestones/`.

---

## 11. The "why" rule

Jinn stays simple. A technology enters Jinn only if:

1. A real requirement needs it.
2. A simpler option was considered.
3. The answer to "why this?" is written in two or three sentences in an approved ADR (`docs/adr/`).

A technology that fails this test stays out.

---

## 12. License and distribution

Jinn is open source under the **GNU Affero General Public License v3.0 (AGPL-3.0)**.

- Initial releases ship as unsigned installers for Windows, macOS, and Linux for testing.
- Public release distribution, code signing, and auto-update are planned after the hardening milestone.

<h1 align="center">CDM--1-UAE</h1>
<h3 align="center">Cognitive AI for UAE government and business decisions, in Arabic</h3>
<p align="center"><b>منظومة القرار المعرفي</b> — ذكاء معرفي لقرارات الجهات الحكومية والأعمال في دولة الإمارات</p>

<p align="center">
  <img src="https://img.shields.io/badge/Cognitive%20AI-perceive%20%C2%B7%20remember%20%C2%B7%20reason%20%C2%B7%20plan%20%C2%B7%20learn-6f42c1.svg" alt="Cognitive AI">
  <img src="https://img.shields.io/badge/Arabic-UAE%20formal%20%2B%20Emirati-green.svg" alt="Arabic">
  <a href="LICENSE"><img src="https://img.shields.io/badge/License-Apache%202.0-blue.svg" alt="License"></a>
  <a href="CHANGELOG.md"><img src="https://img.shields.io/badge/Release-v0.1.0--alpha-orange.svg" alt="Release"></a>
  <img src="https://img.shields.io/badge/Python-3.11%20%7C%203.12%20%7C%203.14-blue.svg" alt="Python">
</p>

<p align="center">
  <b>Perceives</b> the message · <b>remembers</b> past cases · <b>reasons</b> over rules and evidence ·
  <b>predicts</b> what follows each action · <b>plans</b> · <b>knows when it is unsure</b> · <b>learns</b> from your decisions
</p>

**CDM-1 is a cognitive AI.** It reads requests and complaints, in formal UAE government Arabic, everyday Emirati
Arabic or English, and proposes what to do with each one: which action, why, and which past cases were like it.
**A person always makes the final decision.** Rules you write decide the proposal. A language model is only one of
CDM's senses: it reads the message, and its reading counts only when it quotes the message. Every step is recorded in a
signed audit trail.

Each organization describes its own work as a **workflow** (questions, records, actions and rules, written as data, not
code). CDM then learns from that organization's own decided cases, says when a new case is unlike anything seen before,
and shows what tended to happen after each action. None of the learned parts changes a proposal; they are shown to
staff and measured.

<p align="center">
  <a href="#how-it-works">How it works</a> •
  <a href="#how-it-helps">How it helps</a> •
  <a href="#cognitive-ai">Cognitive AI</a> •
  <a href="#uae-arabic">UAE Arabic</a> •
  <a href="#-quickstart-60-seconds">Quickstart</a> •
  <a href="#what-has-been-tested">What has been tested</a> •
  <a href="#folders">Folders</a> •
  <a href="#-system-architecture">Architecture</a> •
  <a href="deploy/SERVER.md">Run it on a server</a>
</p>

---

## How it works

**1. You describe your work once, as a workflow.** No code: a short file of questions, records, actions and rules,
in Arabic or English. The water and electricity example
([`docs/packs/uae_utility_service_request.json`](docs/packs/uae_utility_service_request.json)) asks five questions
about each request (a safety risk? a meter fault? a bill dispute? a new connection? documents attached?), offers three
actions (send an inspector, review the bill, process the connection), and sets rules such as "a safety risk always goes
to a person at once".

**2. A request arrives**, in formal Arabic, everyday Emirati or English, with the customer's records:

> العداد يحسب غلط والفاتورة وايد زايدة هالشهر
> *(the meter is counting wrong and this month's bill is far too high)*

**3. CDM reads it.** The language model answers the workflow's questions, and every "yes" must quote the message:
meter fault, yes ("العداد يحسب غلط"); bill dispute, yes ("الفاتورة وايد زايدة"). An answer without a real quote is
thrown away. The dialect reader understands Emirati words such as وايد (very) by putting them in formal Arabic.

**4. CDM thinks it through.** The rules give the proposal and its reason in Arabic: here, *send an inspector to check
the meter*. Around the proposal CDM shows what staff need to decide well: the most similar past cases and how they
were decided, what tended to happen after each action, and a warning if this case is unlike anything seen before.

**5. A person decides**, on the Arabic staff page, with one click to accept the proposal or choose another action.
Anything risky (a safety danger, an amount over the limit, a message that looks like an attack) goes straight to a
person with the reason.

**6. CDM learns.** The decision and, later, the outcome (was the problem fixed? how long did it take?) are recorded.
Each workflow's neural network and world model learn from them, and are measured against the staff's own decisions
before anyone relies on them. Every step is signed, so the record cannot be changed unnoticed.

---

## How it helps

| For | What changes |
| :--- | :--- |
| **People who send a request** | A faster, consistent answer, whether they write formal Arabic or everyday Emirati. A danger, such as a shock from a tap, goes straight to a person. Questions about services are answered from facts the organization has checked, not from a model's guesses. |
| **Staff** | Each case arrives already read, with a proposed action, the reason in Arabic, and similar past cases next to it. Staff decide instead of reading and sorting; unusual cases are flagged so they get extra attention. |
| **Managers** | The same rules for everyone, written where they can be read and changed. A report on how often the proposals matched the staff's decisions, and on what happened after each action. |
| **Leadership and auditors** | A signed record of what CDM saw, proposed and who decided. Data can stay inside the UAE with your own model, such as one hosted in the UAE, or with no model at all. Trust is earned from measured results, not assumed. |

---

## Cognitive AI

CDM's cognitive engine (`cdm/cognitive/engine.py`) is CDM's own code, not a language model. It runs every case through
the same loop:

```
 message ─► Perception ─► Context ─► Memory ─► World model ─► Reasoning ─► Decision ─► Planning ─► Metacognition ─► proposal ─► person decides
                                        ▲                                                                                          │
                                        └──────────────────────────── learning from the person's decision and the outcome ◄────────┘
```

| Ability | What CDM does | Where |
| :--- | :--- | :--- |
| **Perception** | Turns a message, its records and its documents into facts, entities and signals, each with a confidence | `cdm/perception/` |
| **Context** | Follows a conversation over several turns, resolves what "it" and "that request" refer to, and notices when a person contradicts themselves | `cdm/context/` |
| **Working memory** | Holds the current goal, open questions and hypotheses while a case is handled | `cdm/memory/working_memory.py` |
| **Long-term memory** | Episodic (what was done and what happened), semantic (rules and facts of the domain) and procedural (step-by-step procedures) | `cdm/memory/` |
| **Case memory** | Finds earlier cases a person decided that are like this one, by meaning, in Arabic or English. Memory can only make CDM more careful, never less | `cdm/learning/case_memory.py` |
| **World model** | Predicts, for each action, what tended to follow in similar past cases, and warns when a case is unlike anything seen before | `cdm/world_model/` |
| **Reasoning** | Applies the workflow's rules and policy to the evidence, step by step, and keeps a traceable proof of why | `cdm/reasoning/` |
| **Causal reasoning** | Separates cause from coincidence and answers "what if" questions only where the evidence supports them | `cdm/causal/` |
| **Planning** | Breaks a goal into steps, checks each step's conditions against the world model, compares alternative plans, and ranks actions toward a workflow's goal | `cdm/planning/`, `cdm/workflows/` |
| **Metacognition** | Knows when it should not answer: it holds back and asks a person when evidence contradicts itself, confidence is low, policy forbids the action or a message looks like an attack, and it stops a task that keeps failing | `cdm/cognitive/engine.py`, `cdm/security/prompt_injection.py`, `cdm/agent/loop.py` |
| **Learning** | Each workflow trains its own neural network on its own decided cases (shadow only), and earns trust only from measured agreement with its reviewers | `cdm/learning/` |
| **Accountability** | Every step is signed (HMAC-SHA256), so the record of what CDM saw, thought and proposed cannot be changed unnoticed | `cdm/inference/provenance.py` |

---

## UAE Arabic

CDM is built for the UAE: **formal government Arabic first, everyday Emirati Arabic second.** Other Arabic dialects are
out of scope.

| Part | How it handles UAE Arabic |
| :--- | :--- |
| **Reading a message** | The organization's language model reads the message and answers the workflow's questions, quoting the message. Any OpenAI-compatible model can be used, including one hosted in the UAE (for example Falcon), or Claude, or none at all. |
| **Spelling** | Every comparison of text folds Arabic spelling variants (أ/إ/آ/ا, ة/ه, ى/ي, diacritics, tatweel) first (`cdm/language.py`). |
| **Meaning** | A multilingual text encoder (paraphrase-multilingual-MiniLM-L12-v2) reads Arabic and English by meaning. It is on in the Docker image. |
| **Emirati words** | A dialect reader puts Emirati words into formal Arabic before the encoder reads them (`CDM_NETWORK_DIALECT_READING=1`, on in the Docker image). |
| **Rules (general cases)** | A workflow's rules work on the facts read from the message, so a formal and an Emirati message with the same facts get the same proposal. |
| **Neural network** | Each workflow trains its own network on its own decided cases (shadow only). |
| **World model** | Predicts, per action, what tended to follow in similar past cases, and warns when a case is unlike past ones (shown only). |
| **Service questions** | Staff upload official service guides; CDM answers people's questions only from facts an approver has checked (`POST /v1/documents/ask`). |
| **Staff pages** | The web pages for staff are in Arabic, right to left, with an English switch. |

An example workflow in Arabic, for water and electricity requests, is in
[`docs/packs/uae_utility_service_request.json`](docs/packs/uae_utility_service_request.json).

**Known limits.** Most checks of everyday Emirati Arabic use AI-made messages, because no public Emirati data with real
decisions and outcomes was found. Short, vague Emirati follow-up messages are still sometimes misread. The learned parts
need an organization's real past cases to be useful. See [docs/KNOWN_LIMITATIONS.md](docs/KNOWN_LIMITATIONS.md).

---

## What has been tested

Every report below was written by its script from a live run; none is edited by hand. Each says what its data is: real,
or AI-made.

| Report | What it checks |
| :--- | :--- |
| [VERIFICATION.md](docs/VERIFICATION.md) | The full test suite (zero skips), the end-to-end smoke test and the Docker sandbox tests |
| [UAE_COURT_CASES_CHECK.md](docs/UAE_COURT_CASES_CHECK.md) | The neural network on real UAE Federal Supreme Court decisions (formal Arabic) |
| [UAE_COURT_GENERAL_CASES_CHECK.md](docs/UAE_COURT_GENERAL_CASES_CHECK.md) | Rules on real court appeals, read by a language model |
| [UAE_GOVERNMENT_DOCS_CHECK.md](docs/UAE_GOVERNMENT_DOCS_CHECK.md) | Finding answers in real UAE government documents |
| [UAE_GOVERNMENT_ANSWERS_CHECK.md](docs/UAE_GOVERNMENT_ANSWERS_CHECK.md) | Answers from real UAE government service guides |
| [UAE_HOTEL_REVIEWS_CHECK.md](docs/UAE_HOTEL_REVIEWS_CHECK.md) | The neural network on real Arabic reviews of UAE hotels |
| [EMIRATI_SPEECH_CHECK.md](docs/EMIRATI_SPEECH_CHECK.md) | How much real Emirati speech the dialect reader recognises |
| [ARABIC_LEARNING_CHECK.md](docs/ARABIC_LEARNING_CHECK.md) | The neural network and world model on Arabic cases |
| [ARABIC_LLM_CHECK.md](docs/ARABIC_LLM_CHECK.md) | A real language model reading Arabic |
| [ARABIC_BANKING_CHECK.md](docs/ARABIC_BANKING_CHECK.md) | The neural network on Arabic banking questions (ArBanking77) |
| [WORLD_MODEL_REAL_OUTCOMES_CHECK.md](docs/WORLD_MODEL_REAL_OUTCOMES_CHECK.md) | The world model on real outcomes, and the same requests in Emirati |
| [REAL_DATA_CHECK.md](docs/REAL_DATA_CHECK.md) | Rules and learning on public data with real decisions |
| [TEXT_ENCODERS.md](docs/TEXT_ENCODERS.md) | How much meaning each text encoder carries |

---

## Folders

| Folder | What is in it |
| :--- | :--- |
| `cdm/` | The engine: workflows and rules (`workflows/`), learning (`learning/`), world model (`world_model/`), memory and text encoder (`memory/`), language models (`llm/`), Arabic text handling (`language.py`) |
| `api/` | The web API (FastAPI) |
| `playground/` | The staff pages (Next.js), in Arabic and English |
| `deploy/` | Running CDM on a server: HTTPS, closed ports, daily backups ([SERVER.md](deploy/SERVER.md)) |
| `docs/` | Guides, the test reports above, and the example Arabic workflow (`docs/packs/`) |
| `scripts/` | Tools: the checks behind the reports, backups, API keys, smoke test |
| `tests/` | The test suite |
| `research/` | AI-made datasets used by tests and checks, and benchmark code |
| `trial/` | A small example workflow (hotel guest complaints) |
| `sdk/` | A Python client for the API |

---

## ⚡ Why CDM-1?

A language model on its own can be talked into a wrong answer and cannot show why it decided. CDM keeps the decision with rules and a person, and uses the model only to read.

| Capability | Standard Generative LLM (GPT-4 / Claude) | CDM-1 Cognitive Architecture |
| :--- | :--- | :--- |
| **Who decides** | The model's text output | **Rules, policy and a person decide**; the LLM only reads messages and proposes, and its answers count only with a quote from the message |
| **Safety & Policy Gating** | Soft linguistic prompts (Bypassable) | **🛡️ Hard Mathematical Logit Masking ($-\infty$)** |
| **Learning** | Fixed until the vendor retrains | **🧩 A network per workflow**, trained on that workflow's own decisions and measured against them (shadow only) |
| **LLM Choice & Cost** | One vendor's model and price | **🔑 Bring your own LLM** per tenant (any OpenAI-compatible API, including a model in your own network); the engine itself, rules and memory run on your servers |
| **Data Privacy** | Every message goes to the vendor | **🔒 A tenant's data goes only to the LLM it chose**; with a model inside your network nothing leaves it. Without an LLM, rules, memory and people still work |
| **Audit Trails** | Unpredictable, untracked text output | **✍️ Tamper-evident HMAC-SHA256 Cryptographic Signatures** |
| **Domains** | One prompt per use case | **🧩 Domain packs**: define questions, records, policy, actions and rules as data, no code |
| **Trust** | Assumed | **📏 Earned**: each workflow starts in shadow mode and moves up only on measured agreement with reviewers |

---

## 🚀 Key Features

* **🧩 Domain Packs for Any Domain**: a business defines its own workflow (questions, records, policy, actions, rules) as JSON at `/v1/workflows/{name}`. Every domain gets the same protections: attack-looking messages go to a person, LLM answers need a real quote, and every proposal waits for a person's decision. Refunds are one such pack (`refund_request`). The older fixed-field endpoints (`/v1/decisions`, `/v1/predict`, `/v1/score`, `/v1/choice`, `/v1/classify`, `/v1/batch`, `/v1/refunds`) are legacy, kept for existing callers. See [docs/WORKFLOWS.md](docs/WORKFLOWS.md).
* **🔑 Bring Your Own LLM**: each tenant saves its own OpenAI-compatible model and key (`/v1/tenant/llm`); keys are encrypted at rest, and a tenant's data never falls back to the server's LLM. `POST /v1/workflows/{name}/llm-check` measures that LLM on the tenant's own labelled messages.
* **📏 Earned Autonomy & Learning from Outcomes**: agreement with reviewers, reviewer-confirmed AI answers and the LLM check decide whether a workflow is in shadow, suggest or auto-eligible mode (reported only: nothing acts alone). Recorded outcomes show what tended to happen after each action, and decided cases export as training data.
* **🧩 Neural Network per Workflow (shadow)**: the only neural network in CDM, one design for any domain. It reads the message, facts and action names as text, trains on a workflow's own decided cases, and is measured on recent cases it never saw, next to the rules. It runs in shadow only: its scores are shown and measured, never used to decide.
* **🛡️ Deterministic Policy Gating**: Hard candidate logit masking and explicit tool/argument policy checks prevent prohibited actions from being selected or executed.
* **🔮 World-State Simulation**: simulates the effect of an action on tracked world state before committing it, with a transition model learned from the audit trail. Success and resolution-time estimates on the legacy decision endpoints come from rules and are marked uncalibrated.
* **🔌 OpenAI & Claude Request Formats**: `/v1/chat/completions` and `/v1/messages` with SSE streaming. Answers come from CDM's own pipeline (phrased by the tenant's LLM when one is enabled); it is not a general-purpose chat model.
* **📚 Enterprise Document Intelligence (RAG)**: Built-in local parser and hybrid vector retriever for `.pdf`, `.docx`, `.txt`, `.md`, and `.csv` files with cryptographic citation tracking.
* **💾 Multi-Tier Cognitive Memory**: SQLite-backed episodic history, semantic domain rules, procedural standard operating procedures (SOPs), and real-time world state tracking ($S_{t+1} = T(S_t, A_t)$).
* **👤 Human-in-the-Loop Execution Engine**: Autonomous agent loops automatically pause high-risk actions (e.g. monetary transfers > $500 or production reboots) for managerial sign-off.
* **🖥️ Visual Developer Playground**: Complete Next.js 16 + React 19 visual interface for interactive decision exploration, cognitive tracing, and audit verification.

---

## 🏗️ System Architecture

CDM-1 coordinates a strict **4-Layer Neuro-Symbolic Control Loop**:

```
 ┌─────────────────────────────────────────────────────────────┐
 │ Layer 1: Foundation Model Layer (Optional / Untrusted)      │
 │ • Tenant's own LLM, else the server's (Groq/Claude), or none│
 │ • Output: Proposed Action {tool, args, reason}              │
 └──────────────────────────────┬──────────────────────────────┘
                                │ Proposed Action
                                ▼
 ┌─────────────────────────────────────────────────────────────┐
 │ Layer 3: Decision & Planning Engine (Deterministic Gate)    │
 │ • Hard Prohibited Rules (Blocks destructive commands)       │
 │ • Dynamic Preconditions & SLA Constraint Verification       │
 │ • Rule-based Risk Scoring (uncalibrated, labelled as such)  │
 │ • Output: ALLOW | REQUIRE_HUMAN_APPROVAL | BLOCK            │
 └──────────────────────────────┬──────────────────────────────┘
                                │ Allowed / Approved Action
                                ▼
 ┌─────────────────────────────────────────────────────────────┐
 │ Layer 4: Execution & Feedback (Sandboxed Tools & Verifiers) │
 │ • Sandboxed Tools (Shell, File I/O, Allowlisted HTTP)       │
 │ • Ground-Truth Outcome Verifier (file exists, tests pass)   │
 │ • Tamper-Evident HMAC-SHA256 Signed Audit Trail             │
 └──────────────────────────────┬──────────────────────────────┘
                                │ Execution & Verification Result
                                ▼
 ┌─────────────────────────────────────────────────────────────┐
 │ Layer 2: CDM Cognitive Engine (Memory & Relational State)   │
 │ • Episodic Memory (Records actions, outcomes, rewards)      │
 │ • Relational World State Tracking: S_{t+1} = T(S_t, A_t)    │
 │ • Semantic Rules & Procedural Standard Operating Procedures │
 └─────────────────────────────────────────────────────────────┘
```

---

## ⚡ Quickstart (60 Seconds)

### 1. Clone & Install
```bash
git clone https://github.com/Ajimsha1080/CDM--1-UAE.git
cd CDM--1-UAE

# Install locked production dependencies
pip install -r requirements.txt
pip install -e .
```

### 2. Verify System Health
```bash
python -m pytest -q -p no:cacheprovider -m "not requires_docker"
```

### 3. Launch Developer Playground (One Command)
Starts the FastAPI backend (`http://localhost:8000`) and the Next.js visual dashboard (`http://localhost:3000`):

```bash
# On Linux / macOS
python scripts/start_playground.py

# On Windows
start_playground.bat
```

Open **[http://localhost:3000](http://localhost:3000)** in your browser!

---

## 🔌 API Compatibility (OpenAI & Claude Request Formats)

Existing OpenAI or Claude client code can call CDM-1 by changing the `base_url`. The answers come from CDM-1's decision pipeline, not from a general chat model:

### Use with the Official `openai` Python SDK
```python
import os
from openai import OpenAI

# Point directly to your local CDM-1 engine. Locally (CDM_ENV=development), GET /v1/dev/default-key
# gives a key; otherwise create one with scripts/create_api_key.py.
client = OpenAI(
    base_url="http://localhost:8000/v1",
    api_key=os.environ["CDM_API_KEY"],
)

completion = client.chat.completions.create(
    model="cdm-1",
    messages=[
        {"role": "system", "content": "You are a reliable operational assistant."},
        {"role": "user", "content": "Our payment gateway is throwing 504 errors under peak load. What is the optimal response?"}
    ],
    stream=True
)

for chunk in completion:
    if chunk.choices[0].delta.content:
        print(chunk.choices[0].delta.content, end="", flush=True)
```

### Use with the Official `anthropic` Claude Format
```bash
curl -X POST "http://localhost:8000/v1/messages" \
  -H "Authorization: Bearer $CDM_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
    "model": "cdm-1",
    "messages": [
      {"role": "user", "content": "Evaluate risk for $125,000 wire transfer to new supplier."}
    ]
  }'
```

---

## 🖥️ Developer Playground UI

The included Next.js playground gives operators a no-code visual interface:

1. **Dashboard (`/`)**: Real-time telemetry, inference latency monitor, and production health probes.
2. **Cognitive Q&A (`/chat`)**: Natural language operational dialogue with evidence citations and uncertainty intervals.
3. **Cognitive Loop (`/cognitive`)**: Real-time visualization of multi-step planning, state transitions, and adaptation.
4. **Decision Explorer (`/decisions`)**: Test tabular JSON features, action candidate rankings, and prohibited constraints.
5. **Memory Store (`/memory`)**:
   * **Episodic**: Past action-reward history.
   * **Rules**: Active business logic and policy constraints.
   * **Procedural**: Multi-step Standard Operating Procedures (SOPs).
   * **Documents**: Drag-and-drop document ingestion (`.pdf`, `.docx`, `.txt`) into vector memory.
6. **Agent Runs (`/agent`)**: Autonomous agent control loops with human-in-the-loop approval buttons and cryptographic HMAC verification.
7. **Workflows (`/workflows`)**: Define a workflow, connect your language model, assess cases and decide them (the main staff page).
8. **Service answers (`/answers`)**: Check the facts taken from uploaded service guides, and answer questions staff could not.

A switch in the menu shows only the two staff pages (Workflows and Service answers).

---

## 📊 Benchmarks & Rigorous Evaluation

> **Note**: Datasets in `research/datasets/` are synthetic. CDM ships no pretrained network: each workflow trains its own from its decisions. Run `python scripts/check_leakage.py` to audit dataset splits and `python research/benchmarks/compare_engines.py` to reproduce engine comparisons locally with sample sizes and 95% bootstrap confidence intervals.

---

## 🔒 Security & Cryptographic Provenance

Every decision, tool call, and policy evaluation produced by CDM-1 is hashed and signed using **HMAC-SHA256**:

* **Tamper-Evident Audit Trails**: Logs cannot be modified or retroactively altered without invalidating signatures.
* **Deterministic Sandboxing**: Shell and file tools are strictly jailed with execution timeouts, memory caps, and forbidden command registries.
* **Security Contact**: Report vulnerabilities privately through GitHub ([Report a vulnerability](https://github.com/Ajimsha1080/CDM--1-UAE/security/advisories/new)), as [SECURITY.md](SECURITY.md) explains.

---

## 🤝 Contributing

We welcome community contributions! Please check out:
* [CONTRIBUTING.md](CONTRIBUTING.md) for pull request guidelines and coding conventions.
* [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md) for community standards.
* [LICENSE](LICENSE) — Licensed under the **Apache License, Version 2.0**.

---

<p align="center">
  Made for UAE government and business work, in Arabic.
</p>

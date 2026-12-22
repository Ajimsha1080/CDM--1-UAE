# CDM-1 Known Operational Limitations

## 1. Scope and Architecture Boundaries

1. **Non-AGI / Specialized Domain Decision Engine**:
   - CDM-1 is a decision and control loop system: deterministic rules and policy gating, memory of past decisions, the tenant's own LLM, and a network learned per workflow (shadow only).
   - It is not an Artificial General Intelligence (AGI) and does not possess biological consciousness, intentionality, or unbounded autonomous agency.
   - There is no pretrained neural network. The built-in decision core is rules: its risk, priority and confidence are heuristic and marked uncalibrated (`used_neural_inference: false`).

2. **Dataset Composition Disclosure**:
   - `research/datasets/` holds 308 training records, 97.4% synthetic. They are used only for engine comparisons (`research/benchmarks/compare_engines.py`); no shipped network is trained on them.

3. **Domains and Learning**:
   - Every domain runs through tenant-defined domain packs (`/v1/workflows`): rules, policy, memory of past decisions and a person decide. Each workflow can train its own network on its decided cases (`/v1/workflows/{name}/neural`), which then retrains itself in the background as decisions arrive; it runs in shadow mode only, is shown and measured, and never changes a proposal. With few cases it learns little, and until a workflow has real decisions there is nothing to learn from.
   - Without a text encoder (`CDM_TEXT_ENCODER`: on in the Docker image, which includes a multilingual MiniLM; off when run outside Docker unless named) the network and memory read hashed words, not meaning: they learn wording they have seen, and can miss new phrasings. On AI-made messages of three domains, reading facts from an encoder's vectors scored 0.59-0.77 (mean over each domain's facts) against 0.46-0.56 from hashed words; on loan and access messages, whose test wording never appears in training, hashed words did no better than always giving the most common answer ([TEXT_ENCODERS.md](TEXT_ENCODERS.md)). The best encoder differed by domain. These are synthetic messages built from small phrase lists, not real customers.
   - The older endpoints `/v1/decisions`, `/v1/predict`, `/v1/score`, `/v1/choice`, `/v1/classify`, `/v1/batch` and `/v1/refunds` are legacy: they read fixed customer-support fields (urgency, sentiment, SLA hours) and are kept only for existing callers. Refunds run as the `refund_request` pack like any other domain.
   - Each workflow's world model (`assessment.predicted_outcomes`, `/v1/workflows/{name}/world-model`) shows what tended to follow each action on similar cases. It is a linear model of facts and records, learned from recorded outcomes, which a small neural network replaces only if it clearly beats it on held-out cases; it shows associations, not causes, uses the per-action average unless a case model clearly beat it, and never changes a proposal. It needs outcomes to be recorded: with none, it shows nothing, and the network is tried only from 100 cases. Its false-pass and pattern-finding rates were measured on made-up histories only (`scripts/measure_world_model_noise.py`). Rebuilding it after an outcome is recorded took about 1.3 s at 2,000 cases and 2.3 s at 5,000 on one laptop CPU, without a text encoder; below 500 decided cases that happens inside the next new case's request, from 500 in the background, while the previous model answers. Each server process keeps its own copy, so several processes each rebuild it.
   - Erasing a case (`POST /v1/workflows/{name}/cases/{id}/erase`) removes its content from the case store, the precedents other cases kept, past-case matching, the world model and every stored network of that workflow (their weights are deleted and a new network is trained without it), then rebuilds the database file so no old copy stays in it. That rebuild rewrites the whole file, so on a large database each erasure takes longer; if another connection blocks it, `file_compacted` is false and old copies may remain until the next one. It does not reach copies outside CDM: database backups, logs your own systems keep, or what an outside LLM provider retained of the message when it read it.
   - `assessment.familiarity` marks a case unlike past decided cases by its facts and records, and, with a text encoder on, by its message's meaning. Without an encoder, a familiar-looking case can still be new in what it says.
   - Each workflow starts at autonomy level 0 (shadow). Levels are reported only; no workflow acts without a person.
   - Meaning-based matching of past cases (`CDM_SEMANTIC_PRECEDENTS=1`, which needs a text encoder) is opt-in. Measured on those messages, the most similar past message gave the right answer to a fact 0.52-0.61 of the time with an encoder (mean per domain), against 0.46-0.48 for always giving the most common answer: one message often mixes several facts. It helps a little on synthetic messages and is not shown to help on real ones.

4. **Document Answers Match Words**:
   - Without the LLM for document answers (`CDM_LLM_COGNITION`) and semantic document search (`CDM_SEMANTIC_DOC_SEARCH`), a question finds passages by the words it shares with them, word forms folded ('sandboxed' matches 'sandbox'). A passage that answers in other words can be missed: on CDM's own documents, "Is network access allowed inside the sandbox container?" ranked a passage about Docker access above the one saying `--network none` ([REAL_DATA_CHECK.md](REAL_DATA_CHECK.md)).
   - Long service guides are a weak spot, above all for questions in Emirati. Each passage begins with its section's or page's name, and for an Arabic question the passage stating the kind of fact asked for (a fee, a time) comes first; still, it misses about a third of new everyday questions, above all those that describe a situation instead of naming the service ('my bill is high, I want to pay in parts'), and it shows a passage for some questions no document answers: see the **new questions** row in [UAE_GOVERNMENT_DOCS_CHECK.md](UAE_GOVERNMENT_DOCS_CHECK.md). Show people the passage next to any fee, deadline or number taken from it. Semantic document search did not help there.
   - The LLM's choice among the documents' service names and the staff corrections (`/v1/documents/questions/...`) are tested with scripted answers only, not yet with a real LLM. Missed questions are kept with emails and long numbers removed, but a name in a question stays in it. Staff see them on the playground's Service Answers page; nobody is alerted.
   - Only `/v1/documents/ask` confirms the service and answers from checked facts. The chat does not: it can still give a similar service's fee. A checked fact is as right as the person who typed it, and a fee that changes without the document changing must be updated by hand. Replacing a document gives it a new id, so its services must be checked again.
   - Documents uploaded before this change keep their old passages until they are uploaded again.
   - Some Arabic PDFs have letters missing in the file itself (three PDF readers gave the same gaps); upload the Word or text version instead.

5. **Arabic**:
   - Arabic messages are read by the LLM, and every check that compares text folds Arabic spelling variants first (`cdm/language.py`: tashkeel and tatweel removed, one alef, ي for ى, ه for ة, Arabic-Indic digits as 0-9). Quotes, `text_has` phrases, hashed words, past-case matching and the world model's categories use it.
   - The Docker image's encoder is multilingual and reads Arabic by meaning. Run outside Docker without an encoder, or with the English-only MiniLM, meaning-based matching of Arabic text is weak ([INSTALLATION.md](INSTALLATION.md)).
   - Each workflow's neural network and world model read Arabic messages only as well as their reader does: hashed words (exact words after folding) without an encoder, meaning with one. [ARABIC_LEARNING_CHECK.md](ARABIC_LEARNING_CHECK.md) (`scripts/arabic_learning_check.py`) measures both on made-up formal UAE and Emirati cases: with the multilingual encoder alone the network reads the two about equally, what is learned from formal letters carries only partly to Emirati messages, the optional dialect reader (`CDM_NETWORK_DIALECT_READING=1`) did better on Emirati without losing formal Arabic, and at these sizes (90 to 180 cases) the world model's text reading never beat the per-action average. The messages and the dialect reader's word list were written in this project, so confirm any gain on your own reviewed cases. On Arabic this project did not write ([ARABIC_BANKING_CHECK.md](ARABIC_BANKING_CHECK.md), `scripts/arabic_banking_check.py`: banking questions in formal Arabic, Saudi and Palestinian; no Emirati), the dialect reader's gain on dialect messages was real but smaller, and formal Arabic showed no clear change. On real UAE cases in official Arabic ([UAE_COURT_CASES_CHECK.md](UAE_COURT_CASES_CHECK.md), `scripts/uae_court_cases_check.py`: Federal Supreme Court appeals), the network learned well which department a case belongs to, and the dialect reader did far better than the encoder alone, but it predicted the court's decision no better than always guessing the most common one. Train on cases in the register your customers write in, and measure on your own reviewed cases.
   - The Arabic injection patterns and the refund pack's Arabic phrases cover Modern Standard Arabic, common Emirati forms and common Gulf and Egyptian forms. They are word lists: other dialects, Arabizi (Arabic in Latin letters, such as "3ayez refund") and other wording pass. As in English, they lower risk; the policy gate and a person remain the controls.
   - The cognitive engine (`/v1/cognitive`, chat) routes Arabic questions by intent, finds Arabic passages in uploaded documents (folded words and a light Arabic stem), reads Arabic urgency, distress and amounts, honours Arabic user constraints ("لا تستخدم issue_refund"), and checks an Arabic answer for invented numbers and claims that something was approved or executed. Its answers are composed in English; they are written in Arabic only when the LLM rewrites them (`CDM_LLM_COGNITION`), and an Arabic rewrite that fails a check falls back to the English draft.
   - Answers from Arabic documents are not always right: an everyday Emirati question can get "not found" although the guide holds the answer, and now and then the fee of a similar service. Measured on real guides, with every miss listed, in `docs/UAE_GOVERNMENT_ANSWERS_CHECK.md`. The answer names its document: check it there before relying on a fee. The questions were not written by a native speaker.
   - The playground's pages are in formal Arabic, right to left, with English available; demonstration inputs on some pages are in English.

6. **External LLM Dependency for General Language Reasoning**:
   - For unstructured open-domain dialogue or freeform text synthesis, CDM-1 uses the tenant's own OpenAI-compatible LLM, or the server's: Groq (`openai/gpt-oss-120b` by default) or Claude (`CDM_LLM_PROVIDER=anthropic`, `claude-opus-5-5` by default). Both are outside services that may process messages outside the UAE; to keep data in the UAE, a tenant adds a model hosted there. How well an LLM reads a domain's messages is measured per tenant with `POST /v1/workflows/{name}/llm-check`.
   - In offline environments where no external LLM API or local LLM server is accessible, autonomous plan proposal generation relies on pre-compiled tool schemas and structured cognitive templates.

---

## 2. Runtime and System Constraints

1. **Maximum Payload and Context Windows**:
   - The REST API enforces a global request body limit of **1 MB** (HTTP 413 Payload Too Large), except for
     document uploads: **10 MB**, or `CDM_MAX_UPLOAD_MB` (1 to 50).
   - Context narrative text is bounded to **8,192 characters**.
   - Tabular structured features are bounded to **100 key-value pairs**.
   - Candidate actions per decision cycle are bounded to **32 options**.

2. **Concurrency and Storage Model**:
   - Storage backends utilize SQLite with Write-Ahead Logging (WAL) enabled (`api_keys.sqlite`, `api_usage_meter.sqlite`, `cognitive_memory.db`, `agent_runs.sqlite`).
   - SQLite provides excellent single-node crash recovery, ACID transactions, and multi-process read concurrency.
   - In distributed multi-region deployments with thousands of concurrent write-heavy nodes, migration to distributed relational backends (e.g., PostgreSQL / CockroachDB) is recommended.

3. **Sandboxed Tool Execution Isolation**:
   - Sandboxed tools (shell, file I/O, network HTTP) run under strict process isolation, path restriction, and timeout limits.
   - Raw terminal interactive commands (e.g., curses, ncurses, interactive shells like `bash -i` or `vim`) are disallowed by design to prevent hanging execution loops.

4. **Per-Workflow Network Footprint**:
   - CDM loads no pretrained weights. Each workflow's network is small (hashed-word or text-encoder input, one 64-unit hidden layer) and trains on CPU, in a background thread of the server process when it retrains itself; an optional text encoder, if installed, adds its own memory cost.

---

## 3. Security and Deployment Recommendations

1. **Default Credentials and Secret Keys**:
   - In production mode (`CDM_ENV=production`), the application strictly refuses to start if default development keys (`dev_secret_key_...`) or unseeded HMAC signing keys are detected.
   - Operators must generate cryptographically strong keys using `scripts/create_api_key.py`.
   - The rate limit (120 requests a minute unless a key is created with `--rpm`) is counted per tenant, so all of a team's reviewers and systems share it; the playground makes several requests per click. For a team, create keys with a higher `--rpm`. Bulk loading should use `/v1/workflows/{name}/cases/import` (200 cases per request), not one request per case.

2. **Network Perimeter**:
   - While CDM-1 provides authenticated bearer token validation, tenant isolation, and durable rate limiting, deploying behind an enterprise reverse proxy or API Gateway (e.g., NGINX, Cloudflare, AWS ALB) with TLS termination is strongly advised for public-facing deployments.

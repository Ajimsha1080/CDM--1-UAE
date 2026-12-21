# CDM-1 End-to-End Verification Record

> [!NOTE]
> Generated from live command output. Verification scenarios use synthetic data. CDM ships no pretrained network:
> the decision core is rules, and each workflow's own network runs in shadow only.

## Environment Details
- **Date / Timestamp**: test suite 2026-12-21 03:00 +0530; smoke test 2026-12-21 04:10:47 +0530
- **Git Commit**: test suite on `8a5764a`; smoke test on `656121d` (differs from `8a5764a` in documentation only)
- **Branch**: `feat/general-only`
- **OS Platform**: Windows-11-10.0.26300-SP0
- **Python Version**: Python 3.14.0
- **Settings**: default (no text encoder, no dialect reader, no LLM key: the offline mock LLM).
- **Docker verification**: run separately on 2026-12-21 10:41 +0530 at `78dacc8`, Docker Engine 29.1.3 (section 3).
- **Not verified here**: the test suite with `CDM_TEXT_ENCODER` and `CDM_NETWORK_DIALECT_READING=1` on. The run was
  stopped because the host ran low on memory (7.4 GB) before it reported a result.

---

## 1. Test Suite (zero skips)

### Commands Executed
```bash
pytest -rs --strict-markers -m "not requires_docker" --junitxml=test-results.xml
python scripts/check_no_skips.py test-results.xml
```

### Verbatim Output (summary lines)
```text
1100 passed, 7 deselected, 7 warnings in 402.19s (0:06:42)
[+] TEST GATE PASSED: 0 skipped, 0 failed, 0 errors out of 1100 executed tests in test-results.xml.
```

---

## 2. In-Process End-to-End Verification Smoke Test

### Command Executed
```bash
CDM_ENV=development CDM_HMAC_SECRET=<throwaway local secret> python scripts/smoke_test.py
```

### Verbatim Output
```text
C:\Users\91730\AppData\Local\Programs\Python\Python314\Lib\site-packages\fastapi\testclient.py:1: StarletteDeprecationWarning: Using `httpx` with `starlette.testclient` is deprecated; install `httpx2` instead.
  from starlette.testclient import TestClient as TestClient  # noqa
2026-12-21 04:10:46,178 [INFO] [cdm.api] Starting the CDM decision core (rules; production_mode=False)...
2026-12-21 04:10:46,469 [WARNING] [cdm.llm] GROQ_API_KEY is not set: using the deterministic MOCK LLM. Agent actions are scripted, not model-generated. Set CDM_REQUIRE_REAL_LLM=1 to refuse to start instead.
2026-12-21 04:10:46,475 [INFO] [cdm.api] CDM decision core and cognitive engine started.
2026-12-21 04:10:46,482 [INFO] [httpx] HTTP Request: GET http://testserver/v1/ready "HTTP/1.1 200 OK"
2026-12-21 04:10:46,514 [INFO] [httpx] HTTP Request: POST http://testserver/v1/decisions "HTTP/1.1 200 OK"
2026-12-21 04:10:46,595 [ERROR] [cdm.execution.tools] Error executing tool 'read_file': File not found: status.txt
2026-12-21 04:10:46,595 [INFO] [cdm.agent.loop] Run run_d74e631cf9c143bb92b0fbcbb67ac527: Step 1 action 'read_file' failed. Triggering replanning...
2026-12-21 04:10:46,701 [ERROR] [cdm.execution.tools] Error executing tool 'read_file': File not found: status.txt
2026-12-21 04:10:46,701 [INFO] [cdm.agent.loop] Run run_d74e631cf9c143bb92b0fbcbb67ac527: Step 2 action 'read_file' failed. Triggering replanning...
2026-12-21 04:10:46,795 [WARNING] [cdm.agent.loop] Run run_d74e631cf9c143bb92b0fbcbb67ac527: Step 3 loop detected for action 'read_file'. Halting repeated action.
2026-12-21 04:10:46,813 [WARNING] [cdm.agent.loop] Run run_d74e631cf9c143bb92b0fbcbb67ac527: Metacognitive recurring failure threshold exceeded (3 failures).
2026-12-21 04:10:46,837 [INFO] [httpx] HTTP Request: POST http://testserver/v1/agent/runs "HTTP/1.1 200 OK"
======================================================================
CDM-1 END-TO-END VERIFICATION SMOKE TEST
======================================================================

[Step 1] Checking service readiness probe (/v1/ready)...
    [+] /v1/ready status: ready (mode=None)

[Step 2] Generating Tenant API Key via PersistentApiKeyManager...
    [+] Generated API Key: cdm_develope... (hash=222124823274023a...)

[Step 3] Submitting operational decision request to POST /v1/decisions...
    [+] Decision ID: dec_212b47c07ef74140918b75e69d7f317c
    [+] Decision:    YES (conf=0.7)
    [+] Score:       None | Risk: 0.3

[Step 4] Submitting multi-turn agent task to POST /v1/agent/runs...
    [+] Agent Run ID:     run_d74e631cf9c143bb92b0fbcbb67ac527
    [+] Final Status:     waiting_for_approval
    [+] Steps Executed:   4
    [+] Accumulated Cost: $0.0006
    [+] Recorded Steps in Run History: 4
        - Step 1: Action='None' | Gate='allow' | Success=False
        - Step 2: Action='None' | Gate='allow' | Success=False
        - Step 3: Action='None' | Gate='blocked_loop' | Success=False
        - Step 4: Action='None' | Gate='suspend_systemic_failure' | Success=False

[Step 5] Cryptographic HMAC Provenance Verification on Audit Trail...
    [+] HMAC Signature Verification: PASSED (All step signatures verified)

[Step 6] Full Provenance Chain:
    --- Step 1 Provenance ---
        Execution ID:   run_d74e631cf9c143bb92b0fbcbb67ac527_step_1_seq_1
        Tenant ID:      tenant_smoke_test
        Key ID:         cdm-prov-v1
        Model:          CDM-1-Control-Loop (v1.0.0)
        Payload Hash:   d26de7b0da6dca3b7facd7fbdad5ddd1b2d641a43f87861ed3b3420ba98db954
        HMAC Signature: 98e0863aac574335761ca84be6c57d075c910bc2b32574e123ca5147c67d55a3
        Timestamp:      1797806446.645942
    --- Step 2 Provenance ---
        Execution ID:   run_d74e631cf9c143bb92b0fbcbb67ac527_step_2_seq_2
        Tenant ID:      tenant_smoke_test
        Key ID:         cdm-prov-v1
        Model:          CDM-1-Control-Loop (v1.0.0)
        Payload Hash:   e8ff69828c6c20a4dc54b30a3db04ac88fe1c6af4e455530707f1e2db0670040
        HMAC Signature: 92ec01a4457e778b97ef10639467ff30121f047a5137caf06d7fde89aea093ed
        Timestamp:      1797806446.7475376

======================================================================
RESULT: PASS — All end-to-end smoke tests and HMAC verifications succeeded.
======================================================================
```

---

## 3. Docker Sandbox Tests

### Commands Executed
```bash
pytest -rs --strict-markers -m requires_docker --junitxml=test-results-docker.xml
python scripts/check_no_skips.py test-results-docker.xml
```

### Verbatim Output (summary lines)
```text
7 passed, 1100 deselected, 1 warning in 37.59s
[+] TEST GATE PASSED: 0 skipped, 0 failed, 0 errors out of 7 executed tests in test-results-docker.xml.
```

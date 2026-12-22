# CDM-1 End-to-End Verification Record

> [!NOTE]
> Generated from live command output. Verification scenarios use synthetic data. CDM ships no pretrained network:
> the decision core is rules, and each workflow's own network runs in shadow only.

## Environment Details
- **Date / Timestamp**: test suite 2026-12-22 16:58 +0530; smoke test 2026-12-22 17:04:53 +0530
- **Git Commit**: `bfcd2f9` (the two commits after it changed only README.md)
- **Branch**: `feat/general-only`
- **OS Platform**: Windows-11-10.0.26300-SP0
- **Python Version**: Python 3.14.0
- **Settings**: default (no text encoder, no dialect reader, no LLM key: the offline mock LLM).
- **Docker verification**: 2026-12-22 17:07 +0530, Docker Engine 29.1.3 (section 3).
- **Not verified here**: the test suite with `CDM_TEXT_ENCODER` and `CDM_NETWORK_DIALECT_READING=1` on, the settings
  the Docker image uses. On 2026-12-22 the host had 1.1 GB of its 7.4 GB free, too little to run it without overloading it.

---

## 1. Test Suite (zero skips)

The test files were run in two halves at the same time (odd and even files of `ls tests/test_*.py`), each with its own
JUnit file and gate.

### Commands Executed
```bash
pytest -q -rs --strict-markers -m "not requires_docker" --junitxml=a.xml <odd-numbered test files>
pytest -q -rs --strict-markers -m "not requires_docker" --junitxml=b.xml <even-numbered test files>
python scripts/check_no_skips.py a.xml
python scripts/check_no_skips.py b.xml
```

### Verbatim Output (summary lines)
```text
553 passed, 3 warnings in 347.88s (0:05:47)
[+] TEST GATE PASSED: 0 skipped, 0 failed, 0 errors out of 553 executed tests in a.xml.
571 passed, 7 deselected, 5 warnings in 140.67s (0:02:20)
[+] TEST GATE PASSED: 0 skipped, 0 failed, 0 errors out of 571 executed tests in b.xml.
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
2026-12-22 17:04:53,909 [INFO] [cdm.api] Starting the CDM decision core (rules; production_mode=False)...
2026-12-22 17:05:04,052 [WARNING] [cdm.llm] GROQ_API_KEY is not set: using the deterministic MOCK LLM. Agent actions are scripted, not model-generated. Set CDM_REQUIRE_REAL_LLM=1 to refuse to start instead.
2026-12-22 17:05:04,073 [INFO] [cdm.api] CDM decision core and cognitive engine started.
2026-12-22 17:05:04,079 [INFO] [httpx] HTTP Request: GET http://testserver/v1/ready "HTTP/1.1 200 OK"
2026-12-22 17:05:04,109 [INFO] [httpx] HTTP Request: POST http://testserver/v1/decisions "HTTP/1.1 200 OK"
2026-12-22 17:05:04,195 [ERROR] [cdm.execution.tools] Error executing tool 'read_file': File not found: status.txt
2026-12-22 17:05:04,196 [INFO] [cdm.agent.loop] Run run_e33afd0c43af46a69a7b81bb245b90f3: Step 1 action 'read_file' failed. Triggering replanning...
2026-12-22 17:05:04,325 [ERROR] [cdm.execution.tools] Error executing tool 'read_file': File not found: status.txt
2026-12-22 17:05:04,325 [INFO] [cdm.agent.loop] Run run_e33afd0c43af46a69a7b81bb245b90f3: Step 2 action 'read_file' failed. Triggering replanning...
2026-12-22 17:05:04,426 [WARNING] [cdm.agent.loop] Run run_e33afd0c43af46a69a7b81bb245b90f3: Step 3 loop detected for action 'read_file'. Halting repeated action.
2026-12-22 17:05:04,451 [WARNING] [cdm.agent.loop] Run run_e33afd0c43af46a69a7b81bb245b90f3: Metacognitive recurring failure threshold exceeded (3 failures).
2026-12-22 17:05:04,470 [INFO] [httpx] HTTP Request: POST http://testserver/v1/agent/runs "HTTP/1.1 200 OK"
======================================================================
CDM-1 END-TO-END VERIFICATION SMOKE TEST
======================================================================

[Step 1] Checking service readiness probe (/v1/ready)...
    [+] /v1/ready status: ready (mode=None)

[Step 2] Generating Tenant API Key via PersistentApiKeyManager...
    [+] Generated API Key: cdm_develope... (hash=10d68f41b3dbbcc6...)

[Step 3] Submitting operational decision request to POST /v1/decisions...
    [+] Decision ID: dec_22cce591e3944d16be331393500067ad
    [+] Decision:    YES (conf=0.7)
    [+] Score:       None | Risk: 0.3

[Step 4] Submitting multi-turn agent task to POST /v1/agent/runs...
    [+] Agent Run ID:     run_e33afd0c43af46a69a7b81bb245b90f3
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
        Execution ID:   run_e33afd0c43af46a69a7b81bb245b90f3_step_1_seq_1
        Tenant ID:      tenant_smoke_test
        Key ID:         cdm-prov-v1
        Model:          CDM-1-Control-Loop (v1.0.0)
        Payload Hash:   450d2801fa4d83483f1a344b6bdb2d9d5aeaae119de4fc5e1c058f175d9bcd38
        HMAC Signature: 016ba4e483a9c7826afa4fd58d6e3ab282d2d5d34784f85d638ac3404c50e262
        Timestamp:      1797939304.240798
    --- Step 2 Provenance ---
        Execution ID:   run_e33afd0c43af46a69a7b81bb245b90f3_step_2_seq_2
        Tenant ID:      tenant_smoke_test
        Key ID:         cdm-prov-v1
        Model:          CDM-1-Control-Loop (v1.0.0)
        Payload Hash:   07860485b0767068b869646db098ec70c29880ec809760227450294ee8d96bce
        HMAC Signature: 308a74ee6df6af38e6364b15f7c8fc9a97ecc4250329bcf017d3239ed0052a8c
        Timestamp:      1797939304.3803413

======================================================================
RESULT: PASS — All end-to-end smoke tests and HMAC verifications succeeded.
======================================================================
```

---

## 3. Docker Sandbox Tests

### Commands Executed
```bash
pytest -q -rs --strict-markers -m requires_docker --junitxml=d.xml tests
python scripts/check_no_skips.py d.xml
```

### Verbatim Output (summary lines)
```text
7 passed, 1124 deselected, 1 warning in 38.36s
[+] TEST GATE PASSED: 0 skipped, 0 failed, 0 errors out of 7 executed tests in d.xml.
```

# CDM-1 End-to-End Verification Record

> [!NOTE]
> Generated from live command output. Verification scenarios use synthetic data. CDM ships no pretrained network:
> the decision core is rules, and each workflow's own network runs in shadow only.

## Environment Details
- **Date / Timestamp**: test suite 2026-12-22 14:37 +0530; smoke test 2026-12-22 15:05:49 +0530
- **Git Commit**: `80255c0` (the test suite ran on the same files just before they were committed)
- **Branch**: `feat/general-only`
- **OS Platform**: Windows-11-10.0.26300-SP0
- **Python Version**: Python 3.14.0
- **Settings**: default (no text encoder, no dialect reader, no LLM key: the offline mock LLM).
- **Docker verification**: 2026-12-22 15:02 +0530 at `80255c0`, Docker Engine 29.1.3 (section 3).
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
553 passed, 3 warnings in 593.24s (0:09:53)
[+] TEST GATE PASSED: 0 skipped, 0 failed, 0 errors out of 553 executed tests in a.xml.
571 passed, 7 deselected, 5 warnings in 240.68s (0:04:00)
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
2026-12-22 15:05:49,866 [INFO] [cdm.api] Starting the CDM decision core (rules; production_mode=False)...
2026-12-22 15:05:50,510 [WARNING] [cdm.llm] GROQ_API_KEY is not set: using the deterministic MOCK LLM. Agent actions are scripted, not model-generated. Set CDM_REQUIRE_REAL_LLM=1 to refuse to start instead.
2026-12-22 15:05:50,526 [INFO] [cdm.api] CDM decision core and cognitive engine started.
2026-12-22 15:05:50,538 [INFO] [httpx] HTTP Request: GET http://testserver/v1/ready "HTTP/1.1 200 OK"
2026-12-22 15:05:50,593 [INFO] [httpx] HTTP Request: POST http://testserver/v1/decisions "HTTP/1.1 200 OK"
2026-12-22 15:05:50,748 [ERROR] [cdm.execution.tools] Error executing tool 'read_file': File not found: status.txt
2026-12-22 15:05:50,748 [INFO] [cdm.agent.loop] Run run_0191c701dee94dfaac6fef7a904128fb: Step 1 action 'read_file' failed. Triggering replanning...
2026-12-22 15:05:50,920 [ERROR] [cdm.execution.tools] Error executing tool 'read_file': File not found: status.txt
2026-12-22 15:05:50,920 [INFO] [cdm.agent.loop] Run run_0191c701dee94dfaac6fef7a904128fb: Step 2 action 'read_file' failed. Triggering replanning...
2026-12-22 15:05:51,108 [WARNING] [cdm.agent.loop] Run run_0191c701dee94dfaac6fef7a904128fb: Step 3 loop detected for action 'read_file'. Halting repeated action.
2026-12-22 15:05:51,139 [WARNING] [cdm.agent.loop] Run run_0191c701dee94dfaac6fef7a904128fb: Metacognitive recurring failure threshold exceeded (3 failures).
2026-12-22 15:05:51,177 [INFO] [httpx] HTTP Request: POST http://testserver/v1/agent/runs "HTTP/1.1 200 OK"
======================================================================
CDM-1 END-TO-END VERIFICATION SMOKE TEST
======================================================================

[Step 1] Checking service readiness probe (/v1/ready)...
    [+] /v1/ready status: ready (mode=None)

[Step 2] Generating Tenant API Key via PersistentApiKeyManager...
    [+] Generated API Key: cdm_develope... (hash=e16840780cc0981b...)

[Step 3] Submitting operational decision request to POST /v1/decisions...
    [+] Decision ID: dec_4825b399ca874897ba2a504e36cd1602
    [+] Decision:    YES (conf=0.7)
    [+] Score:       None | Risk: 0.3

[Step 4] Submitting multi-turn agent task to POST /v1/agent/runs...
    [+] Agent Run ID:     run_0191c701dee94dfaac6fef7a904128fb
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
        Execution ID:   run_0191c701dee94dfaac6fef7a904128fb_step_1_seq_1
        Tenant ID:      tenant_smoke_test
        Key ID:         cdm-prov-v1
        Model:          CDM-1-Control-Loop (v1.0.0)
        Payload Hash:   e80250ea593fa3c23d1549c7ab8f3aac1f4218a8a47812a8b0d71dfd1aa4624d
        HMAC Signature: 0c078d61d79cabd9cd492145a5f978a94b6a09fd0e274e8862036afcbe734403
        Timestamp:      1797932150.8309817
    --- Step 2 Provenance ---
        Execution ID:   run_0191c701dee94dfaac6fef7a904128fb_step_2_seq_2
        Tenant ID:      tenant_smoke_test
        Key ID:         cdm-prov-v1
        Model:          CDM-1-Control-Loop (v1.0.0)
        Payload Hash:   25a41dd75adc9e19b293937099fc2bd38fdd6d036a54708117b4ab3c4821bf77
        HMAC Signature: 1a3c57e6b0f8707cd9c0c0198af9cf896bb452c644a87ff2894cb627dd0c32d5
        Timestamp:      1797932151.0172603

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
7 passed, 1124 deselected, 1 warning in 94.20s (0:01:34)
[+] TEST GATE PASSED: 0 skipped, 0 failed, 0 errors out of 7 executed tests in d.xml.
```

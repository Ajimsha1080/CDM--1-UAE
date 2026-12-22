# CDM-1 End-to-End Verification Record

> [!NOTE]
> Generated from live command output. Verification scenarios use synthetic data. CDM ships no pretrained network:
> the decision core is rules, and each workflow's own network runs in shadow only.

## Environment Details
- **Version**: 1.2.0
- **Started**: 2026-12-22 23:02 +0530
- **Git Commit**: `ebdf193`, with no uncommitted changes (the commit after it adds only this record)
- **Branch**: `feat/general-only`
- **OS Platform**: Windows-11-10.0.26300-SP0
- **Python Version**: Python 3.14.0
- **LLM**: none. The offline mock was used; answers of a real LLM are not verified here.
- **Docker Engine**: 29.1.3 (section 4)
- **Not verified here**: the test suite inside the Docker image. Section 2 uses the image's text settings on the host.

---

## 1. Test Suite, Default Settings (zero skips)

No text encoder and no dialect reader. The test files were run in two halves at the same time (odd and even files of
`ls tests/test_*.py`), each with its own JUnit file and gate.

```bash
pytest -q -rs -rf --tb=line --strict-markers -m "not requires_docker" --junitxml=a.xml <odd-numbered test files>
pytest -q -rs -rf --tb=line --strict-markers -m "not requires_docker" --junitxml=b.xml <even-numbered test files>
python scripts/check_no_skips.py a.xml
python scripts/check_no_skips.py b.xml
```

### Verbatim Output (summary lines)
```text
555 passed in 424.99s (0:07:04)
[+] TEST GATE PASSED: 0 skipped, 0 failed, 0 errors out of 555 executed tests in default_a.xml.
571 passed, 7 deselected in 175.29s (0:02:55)
[+] TEST GATE PASSED: 0 skipped, 0 failed, 0 errors out of 571 executed tests in default_b.xml.
```

---

## 2. Test Suite, the Docker Image's Text Settings

The same halves with the multilingual MiniLM text encoder (revision `e8f8c211`) and `CDM_NETWORK_DIALECT_READING=1`, as the
Docker image sets them. `tests/conftest.py` clears these settings, so a small pytest plugin turned them back on after it.

### Verbatim Output (summary lines)
```text
FAILED tests/test_general_scorer.py::test_a_network_needs_the_encoder_it_was_trained_with
FAILED tests/test_general_scorer.py::test_a_new_text_encoder_makes_the_network_relearn_with_it
FAILED tests/test_general_scorer.py::test_the_dialect_reader_is_off_unless_turned_on
FAILED tests/test_general_scorer.py::test_with_the_dialect_reader_on_networks_relearn_with_it_and_older_ones_keep_scoring
4 failed, 551 passed in 386.44s (0:06:26)
[-] GATE FAILED: Found 4 failure(s):
FAILED tests/test_text_encoder.py::test_a_network_refuses_to_score_after_the_server_switches_encoder
1 failed, 570 passed, 7 deselected in 159.15s (0:02:39)
[-] GATE FAILED: Found 1 failure(s):
```

The failing tests expect a network's encoder name without `+dialect-reader-v1`, the name it has when the dialect reader is
off. Each stops at that comparison, so its later steps are not verified with the reader on. At `85383de`, the commit before
this release, the same five passed with the encoder on and the dialect reader off.

---

## 3. In-Process End-to-End Smoke Test

```bash
CDM_DATA_DIR=<empty folder> CDM_ENV=development CDM_HMAC_SECRET=<throwaway secret> python scripts/smoke_test.py
```

### Output (the home folder's path shortened to `~`)
```text
2026-12-22 23:18:52,122 [INFO] [cdm.api] Starting the CDM decision core (rules; production_mode=False)...
2026-12-22 23:18:52,167 [WARNING] [cdm.llm] GROQ_API_KEY is not set: using the deterministic MOCK LLM. Agent actions are scripted, not model-generated. Set CDM_REQUIRE_REAL_LLM=1 to refuse to start instead.
2026-12-22 23:18:52,184 [INFO] [cdm.api] CDM decision core and cognitive engine started.
2026-12-22 23:18:52,189 [INFO] [httpx2] HTTP Request: GET http://testserver/v1/ready "HTTP/1.1 200 OK"
2026-12-22 23:18:52,222 [INFO] [httpx2] HTTP Request: POST http://testserver/v1/decisions "HTTP/1.1 200 OK"
2026-12-22 23:18:52,290 [ERROR] [cdm.execution.tools] Error executing tool 'read_file': File not found: status.txt
2026-12-22 23:18:52,291 [INFO] [cdm.agent.loop] Run run_42375267bec94087837e302117112421: Step 1 action 'read_file' failed. Triggering replanning...
2026-12-22 23:18:52,365 [ERROR] [cdm.execution.tools] Error executing tool 'read_file': File not found: status.txt
2026-12-22 23:18:52,365 [INFO] [cdm.agent.loop] Run run_42375267bec94087837e302117112421: Step 2 action 'read_file' failed. Triggering replanning...
2026-12-22 23:18:52,511 [WARNING] [cdm.agent.loop] Run run_42375267bec94087837e302117112421: Step 3 loop detected for action 'read_file'. Halting repeated action.
2026-12-22 23:18:52,529 [WARNING] [cdm.agent.loop] Run run_42375267bec94087837e302117112421: Metacognitive recurring failure threshold exceeded (3 failures).
2026-12-22 23:18:52,555 [INFO] [httpx2] HTTP Request: POST http://testserver/v1/agent/runs "HTTP/1.1 200 OK"
======================================================================
CDM-1 END-TO-END VERIFICATION SMOKE TEST
======================================================================

[Step 1] Checking service readiness probe (/v1/ready)...
    [+] /v1/ready status: ready (mode=None)

[Step 2] Generating Tenant API Key via PersistentApiKeyManager...
    [+] Generated API Key: cdm_develope... (hash=562a2c8bbd2dc473...)

[Step 3] Submitting operational decision request to POST /v1/decisions...
    [+] Decision ID: dec_4b741ff3e03f4117ab2623777d66a570
    [+] Decision:    YES (conf=0.7)
    [+] Score:       None | Risk: 0.3

[Step 4] Submitting multi-turn agent task to POST /v1/agent/runs...
    [+] Agent Run ID:     run_42375267bec94087837e302117112421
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
        Execution ID:   run_42375267bec94087837e302117112421_step_1_seq_1
        Tenant ID:      tenant_smoke_test
        Key ID:         cdm-prov-v1
        Model:          CDM-1-Control-Loop (v1.0.0)
        Payload Hash:   c267f77cd9a6a9b3dc5401b1c871d1c82e23ef2d1156730190dde9a04251f631
        HMAC Signature: be4b9bd7059cd1cfad4f64fb0d322aa9a72564355e4d8047ff24cb82be0cf14f
        Timestamp:      1797961732.3117552
    --- Step 2 Provenance ---
        Execution ID:   run_42375267bec94087837e302117112421_step_2_seq_2
        Tenant ID:      tenant_smoke_test
        Key ID:         cdm-prov-v1
        Model:          CDM-1-Control-Loop (v1.0.0)
        Payload Hash:   c4e8c2cbbd2abf69bcda648ef2389ae6c9039dfeec6e291294a62b845419cb34
        HMAC Signature: 57daf75fac6bd90b8e5fb8d7d44928fe80a0a2fd70bc8ef9ef4fc0cd6e278e10
        Timestamp:      1797961732.3896785

======================================================================
RESULT: PASS — All end-to-end smoke tests and HMAC verifications succeeded.
======================================================================
```

---

## 4. Docker Sandbox Tests

```bash
pytest -q -rs -rf --tb=line --strict-markers -m requires_docker --junitxml=d.xml tests/test_docker_sandbox.py
python scripts/check_no_skips.py d.xml
```

### Verbatim Output (summary lines)
```text
7 passed, 4 deselected in 19.34s
[+] TEST GATE PASSED: 0 skipped, 0 failed, 0 errors out of 7 executed tests in docker.xml.
```

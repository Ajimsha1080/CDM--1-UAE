# General cases on official UAE Arabic, read by an LLM

Written by `scripts/uae_court_general_check.py`; do not edit by hand.

100 real Federal Supreme Court appeals, picked at random from 245 (2 more are over the 8,192-character limit for one case). LLM: `claude-haiku-5-5`. Formal Arabic only, and court appeals, not customer requests.

- **Right department: 73 of 100.** Always proposing the most common one (commercial): 33 of 100.
- A department was proposed for 93, right in 73; the other 7 were left to a person.
- Waiting for a person's decision: 100 of 100.
- Cases where the LLM answered at least one question with a quote from the text: 96 of 100.

| The court's department | cases | personal_status | administrative | commercial | civil | left to a person |
|---|---:|---:|---:|---:|---:|---:|
| personal_status | 17 | 16 | 0 | 0 | 0 | 1 |
| administrative | 26 | 0 | 18 | 4 | 0 | 4 |
| commercial | 33 | 0 | 0 | 29 | 3 | 1 |
| civil | 24 | 2 | 1 | 10 | 10 | 1 |

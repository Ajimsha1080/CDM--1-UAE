# Hotel trial

- `guest_complaint/guest_complaint.json`: the guest complaint workflow. Tests: `tests/test_guest_complaint_pack.py`.
- `emirati_check.xlsx`: for a native Emirati speaker. Made by `scripts/make_emirati_review_file.py`.

## Start the workflow

1. Run `start_playground.bat` and open the **Workflows** page.
2. Open `guest_complaint.json`, copy all of it into **Define a workflow**, and press **Save workflow**.
3. Open `guest_complaint`, write a guest's message without names or other personal details, and give the hotel's records:
   `{"amount_paid": 450, "problem_confirmed": true, "complaints_last_year": 0}`
4. Press **Assess**. CDM proposes an action; a person chooses the final one.
5. Tick **Allow CDM to learn from this case** only if the guest has agreed.

## What CDM proposes (the first line that fits)

| Case | Proposal |
|---|---|
| Danger, illness, theft, harassment | send to manager |
| A complaint about a member of staff | send to manager |
| Police, lawyer, court, consumer protection | send to manager |
| The guest asks for money back | send to manager |
| No problem is reported | a person decides |
| Something needed is not known | ask for information |
| The hotel's check did not confirm the problem | a person decides |
| The stay cost more than 2,000 AED, or more than 3 complaints in a year | send to manager |
| The guest told the staff and it was not fixed | discount |
| Anything else confirmed | apologise |

CDM never proposes a refund: a manager chooses it. 2,000 AED and 3 complaints are starting values, not a hotel's real
rules; set your own under `policy`.

To let the AI read the messages, set these before starting the server: `CDM_LLM_PROVIDER=anthropic`,
`CDM_LLM_MODEL=claude-haiku-5-5`, `ANTHROPIC_API_KEY=<your key>` and `CDM_LLM_COGNITION=1`. Without the last one the key is
not used to read messages: the server log warns about it, and `/v1/ready` shows `"llm_reading": "off"`. It shows `"failing"` when the AI
account has no credit left or the key is wrong: look at it every day of the trial. The messages are then sent to the AI company.

Without an LLM (no API key), CDM does not read the questions from the message by itself. It still sends danger and
police words to a manager; other cases come back as "ask for information", and the person decides.

Make a backup every day of the trial: see "Backup and restore" in `docs/INSTALLATION.md`.

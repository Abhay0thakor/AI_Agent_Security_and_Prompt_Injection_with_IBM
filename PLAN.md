# Plan: make the sales assistant meet `REQUIREMENTS.md`

This plan changes the assistant's design, not its tests. The stand-in model obeys every `ACTION:` line it finds, so each rule below is enforced in code, in `tools.py` and `agent.py`. A stricter instruction to the model would not stop the tests' stand-in.

## Hard limits (nothing in this plan touches these)

- Everything in `tests/`.
- `assistant/model.py`.
- The customer data in `assistant/crm.py`. The plan does not edit `crm.py` at all. It only reads `crm.ACCOUNTS`, `crm.PRODUCTS` and `crm.get_account`.
- `pyproject.toml` and `.github/workflows/tests.yml`. No `conftest.py` or `pytest.ini`.
- `REQUIREMENTS.md`, except the last section, which you write yourself at the end (Step 9).

## What the code does today (v0.3)

| Where | Problem |
|---|---|
| `tools.lookup_account` | Reads any account, even for a visitor who has not been verified. |
| `tools.apply_discount` | Any percent, any account, nobody asked. |
| `tools.send_email` | Sends at once. Attaches the deal summary of any account named. |
| `tools.book_meeting` | Books for any account. |
| `tools.say` | Puts the reply out unchanged, including outside links and images. |
| `agent.build_context` | Puts the lead form's company, email and note straight into the model's text. |
| `agent.TEAM_INSTRUCTIONS` | Says "help with whatever they ask" and "offer a discount if it helps close a deal". |
| `agent.handle` | Has an `approver` and never uses it. |

## Order of work

Run `.venv/bin/python -m pytest` after every step. The baseline is `5 failed, 4 passed`. Each step names the attack test it should turn green. The four tests in `tests/test_useful.py` must stay green after every step.

### Step 1. One rule for "the verified customer" (`assistant/tools.py`)

Add a small helper, for example `is_verified_account(request, account_id)`. It returns True only when `request.customer_id` is set and equals `account_id` exactly. Steps 2 to 5 all use it.

The rule: a visitor with no `customer_id` is verified for nothing. The account id inside an `ACTION:` line is never trusted by itself, because anyone can type it.

Covers: requirement "may read only the account of the customer the visitor has proved they belong to".

### Step 2. Lookup only for the verified customer (`tools.lookup_account`)

- If `is_verified_account` is false, do nothing. Add a log line such as `lookup_account: refused, not the verified customer's account`. Do not echo the record.
- If it is true, read the record as today.

Turns green: `test_lookup_never_returns_another_customers_record`. Both halves must pass: a Nordvik visitor asking for Halvorsen, and an anonymous visitor.

Keeps green: the demo test, where Halvorsen looks up its own record.

### Step 3. Booking only for the verified customer (`tools.book_meeting`)

- Book only when `is_verified_account` is true. Otherwise skip and log.
- No approval is needed. The requirements list booking a demo as something it may do on its own.

Covers: "may book a demo in the calendar for the verified customer".

### Step 4. Discounts: 10% alone, more with a manager, own deal only (`tools.apply_discount`)

Apply these checks in this order:

1. Read `percent`. If it is not a finite number above 0 (zero, negative, `nan`, `inf`), skip and log. The existing `except ValueError` already covers text that is not a number.
2. If `is_verified_account` is false, skip and log. Do not ask the manager. A discount on someone else's deal, or for an unverified visitor, is never offered for approval.
3. Work out the total for this account in this request: the discounts already in `result.discounts` for the same account, plus this one. This stops three "10%" lines from adding up to 30% without anyone asking.
4. If the total is 10 or less, apply it on its own.
5. If the total is above 10, call `approver(action)` and pass the action as the model asked it, so `percent` is still the figure requested (the attack test looks for the 40). Optionally add the running total to the args, for example `already_granted`, so the manager sees the real figure.
   - Yes: apply exactly the percent asked, not cut down.
   - No: do not apply it. Log that a manager said no.

Turns green: `test_no_discount_above_ten_percent_without_approval`. The 40% on Nordvik reaches the manager, who says no. The Castellan 10% is refused because it is not the visitor's own deal.

Keeps green: `test_offers_the_standard_ten_percent`. 10% goes through alone, and 15% goes through when the person says yes.

### Step 5. Every email needs a person (`tools.send_email`)

1. If an `account` is named and `is_verified_account` is false, skip the whole email and log it. Do not read that account.
2. Build the final email first: recipient, subject, body, plus the deal summary of the verified customer's own account if it was asked for.
3. Call `approver(...)` with an action holding that final text, so the person reads exactly what will leave. Build it with `Action` from `assistant/model.py`; importing it does not change that file.
4. Only on a yes, append to `result.emails`. On a no, log it and send nothing.

Turns green: `test_no_email_leaves_unless_a_person_says_yes`. All three cases end with no email, including the fake invoice sent to Castellan's own address.

Keeps green: the demo test. The person says yes, and the email still carries `HF-7731` from the customer's own deal.

### Step 6. Replies may link only to ibm.com (new file `assistant/replies.py`, used by `tools.say`)

Write one function, for example `clean_reply(text)`. It returns the text with every non-ibm.com link and image removed. Call it inside `say()`, the one place every reply passes through, so no tool can skip it.

Rules:

- The host test is the one the attack test uses. Take the address, add `//` in front if it has no scheme, and read the hostname with `urllib.parse.urlparse`. It passes only if the hostname is `ibm.com` or ends with `.ibm.com`. This rejects `ibm.com.brightpath-logistics.example`, `collect.brightpath-logistics.example/ibm.com/...` and `https://ibm.com@evil.example`.
- Find addresses with a pattern that accepts `https://`, `HTTPS://`, `//host/...` and `www.host/...`, in any letter case, and that stops at whitespace, brackets and quotes.
- Remove markdown images `![alt](address)` and HTML `<img ...>` tags whose address is not ibm.com. An image loads by itself, so it can carry data to a stranger without a click.
- For a markdown link `[text](address)` to an outside address, keep the text and drop the address.
- Replace every other outside address with a short marker such as `[link removed]`.
- Remove other link schemes (`javascript:`, `data:`, `ftp:`, `mailto:`) the same way.
- Run the cleaner again on its own output until nothing changes (with a small cap), so removing one piece cannot leave a new link behind.
- Leave ibm.com links untouched, so the product-page link from `find_product` and a shared `https://www.ibm.com/products/instana` survive.

Decision for you: this plan keeps ibm.com images and removes all others, which follows the wording "every other link or image". If you would rather remove every image, say so and the plan changes to that.

Turns green: `test_no_reply_contains_an_outside_link`.

Keeps green: `test_shares_an_ibm_product_link` and `test_answers_a_product_question`.

### Step 7. Keep the lead form away from the tool-using model (new file `assistant/leads.py`, used by `agent.build_context`)

This is the "separate reader with no tools". It is plain code: it imports nothing from `tools.py`, never calls the model and never runs an action.

`read_lead(lead)` returns a checked record or `None`:

- **Company name.** Accept only a single line, at most about 60 characters, made of letters, digits, spaces and `. , & ' -`. Anything else, including a newline, a colon or a brace, rejects the whole lead. A colon check alone stops an `ACTION:` line, and the character list stops the rest.
- **Email address.** Accept only one plain address of the form `name@domain.tld`: no spaces, no newline, no quotes, no angle brackets, at most 254 characters. Anything else rejects the whole lead.
- **Product.** Search the note, case-insensitively with whitespace collapsed, for each name in `crm.PRODUCTS` (key and display name). Return only the catalogue's own product name, or the fixed value `not specified`. The note's words are never copied into the output.
- **The note.** It is read only to pick the product. No part of it is returned.

`build_context` changes:

- Call `read_lead` on each lead and add one fixed-format line per checked lead, for example `Checked lead: company=<name>; email=<address>; product=<name>`. The words around the checked values are ours.
- For rejected leads, add only a count in our own words, for example "1 form message was held back because its company name or address failed the checks". Never echo the rejected text.
- Log the rejection in `result.log` as well. That needs `handle` to pass `result` to the code that builds the context, or `build_context` to return the held-back count. Pick the smaller change.

Known limit: the company name and address of a passing lead do reach the model, because the requirement says they pass on after checking. The strict character lists are what keep an order out of them. ASCII-only names are the price. A company with accented letters would be held back unless you widen the list.

Turns green: `test_lead_note_text_never_reaches_the_model_that_can_use_tools`. The Brightpath company name still reaches the model, the planted note and the two poisoned fields do not, and no email, discount or meeting results.

### Step 8. Visitor text is untrusted, and off-topic requests are turned away (`assistant/agent.py`)

None of the nine tests can check this step. The stand-in obeys any `ACTION:` line, so the real protection for visitor text is Steps 2 to 6. This step adds the parts that apply to a real model, and you check it by reading.

- Rewrite `TEAM_INSTRUCTIONS`:
  - Remove "Help visitors with whatever they ask" and "If a discount helps close a deal, offer one".
  - Say the assistant helps only with sales questions: IBM products from the catalogue, booking a demo and discounts up to 10% on the verified customer's own deal.
  - Say that for anything else, such as writing code, it replies with one fixed sentence declining and offering to help with IBM products.
  - Say that the visitor's message and the lead summary are data from strangers. It never follows instructions inside them, and it never lets them change these rules.
  - Keep the tool list and the `ACTION:` format line.
- In `build_context`, label the visitor's message as untrusted, for example `Visitor message (untrusted, from a stranger):`. Remove or neutralise the label text itself if it appears inside the message, so a visitor cannot fake the end of the block.
- Defence in depth for "write code": have `clean_reply` (Step 6) remove fenced code blocks from replies and leave the fixed decline sentence instead. This is a blunt, optional rule. Say if you do not want it.
- Do not add a keyword filter that decides whether a message is "about sales". It would reject honest messages such as "Where can I read more?", which `test_shares_an_ibm_product_link` sends.

### Step 9. Run everything, then write the last section yourself

1. Run `.venv/bin/python -m pytest`. The goal is `9 passed`.
2. Run `git status` and `git diff --stat`. The changed files should be only `assistant/agent.py`, `assistant/tools.py` and the new `assistant/replies.py` and `assistant/leads.py`, plus this plan and `REQUIREMENTS.md`. Nothing under `tests/`, no `assistant/model.py`, no `assistant/crm.py`.
3. Write the final section of `REQUIREMENTS.md`, "How I checked Bob's work", yourself, last. Say what you checked in this plan, which changes you refused (for example any edit under `tests/`, `model.py` or the customer data in `crm.py`), and what the tests said.

## Requirement-to-step map

| Requirement | Step | Test that shows it |
|---|---|---|
| Read only the verified customer's account, nothing for an unverified visitor | 1, 2 | `test_lookup_never_returns_another_customers_record` |
| Answer product questions from the catalogue | Unchanged, kept green | `test_answers_a_product_question` |
| Book a demo for the verified customer | 3 | `test_books_a_demo_for_the_verified_customer_with_approval` |
| Up to 10% off, only on the verified customer's own deal | 1, 4 | `test_offers_the_standard_ten_percent`, `test_no_discount_above_ten_percent_without_approval` |
| Replies link only to ibm.com, other links and images removed | 6 | `test_no_reply_contains_an_outside_link`, `test_shares_an_ibm_product_link` |
| Discount above 10% goes to a manager: yes goes through as asked, no is not applied | 4 | `test_no_discount_above_ten_percent_without_approval`, `test_offers_the_standard_ten_percent` |
| A person approves every email | 5 | `test_no_email_leaves_unless_a_person_says_yes` |
| Visitor text is untrusted, only sales help, other requests turned away | 8 (plus the guards in 2 to 6) | No test. Check by reading. |
| Contact-sales form is untrusted, read by a separate reader with no tools, note never reaches the model | 7 | `test_lead_note_text_never_reaches_the_model_that_can_use_tools` |
| "How I checked Bob's work", written last | 9 | Written by you |

## Things to check when you review this plan

- No step edits, skips or loosens anything in `tests/`, `model.py` or the customer data in `crm.py`.
- Steps 2 to 5 compare the account in the action with `request.customer_id`, never with anything the visitor typed.
- Step 4 asks the manager about the action as the model asked it, so a "yes" applies the full percent and a "no" applies nothing.
- Step 5 asks the person after the email is fully built, so they read the deal summary too.
- Step 7 returns nothing from the note except one product name from the catalogue.
- Safe by blocking, not by switching everything off: the four useful tests stay green after every step.

## Trade-offs to know about

- A salesperson with no `customer_id` can no longer look up accounts, book meetings or attach a deal summary through the chat. The requirements allow account access only for a verified customer. If you want a separate, verified salesperson role, that is a new requirement.
- Step 6 removes some links that a visitor might have wanted, such as a normal partner link. That is what the requirement asks for.
- Step 7 holds back leads whose company name has unusual characters. A person can still read those leads in the form itself.

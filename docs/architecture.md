# Architecture

The dashboard pages collect input and show results. All analysis happens in `modules/`, which does not depend on the pages and can be tested without a browser.

## Modules

| File | Responsibility |
| --- | --- |
| `app.py` | Starts the dashboard, session state and navigation |
| `app_pages/` | One file for each page |
| `modules/dashboard.py` | Display helpers shared by the pages. It contains the session history and is the only module that uses Streamlit |
| `modules/validation.py` | Checks ticket text and decodes uploaded log files |
| `modules/ticket_triage.py` | Category and priority from keyword rules, combined with the result of the examples. It holds the priority definitions |
| `modules/ticket_examples.py` | Learns category and priority from `data/ticket_examples.json` |
| `modules/knowledge_base.py` | Splits guides into sections, stores embeddings and searches them |
| `modules/recommendations.py` | Runs classification, search, escalation guidance and the draft reply |
| `modules/response_generator.py` | Drafts a response from the ticket, its category and priority, and the best guide |
| `modules/ai_response.py` | Optional. Asks Claude for the wording of one draft and checks what comes back. The only module that sends ticket text to an outside service |
| `modules/log_analyser.py` | Parses log lines, finds severity and groups recurring events |
| `modules/log_suggestions.py` | Names the failure type of a log event and suggests fixes |
| `modules/incident_correlator.py` | Compares a ticket with its logs, lists possible relationships and recommends an action |
| `modules/incident_report.py` | Builds the ticket report and the consolidated report |
| `modules/masking.py` | Hides passwords, tokens, keys and email addresses, and removes invisible characters |
| `modules/utils.py` | Report IDs, severity order and CSV export |

`scripts/evaluate_tickets.py` measures the app on the labelled tickets in `data/evaluation`. It is not part of the dashboard.

## Data flow

1. **Guides.** Each file in `data/knowledge_base` holds several issues. On the first search in a run, the app compares the files with the index and embeds only sections that are new or changed. The index in `data/chroma_db` can be deleted at any time, because the app rebuilds it.
2. **Tickets.** Rules choose the category with the most keyword matches and the highest matching priority. On the first ticket in a run, the app embeds the labelled examples and trains two small classifiers on them, which takes a few seconds. Their category is used, and the higher of the two priorities. The description is embedded and compared with the guide sections.
3. **Logs.** Each line is split into timestamp, level and message. Values that change between repeats, such as IP addresses and numbers, are replaced so that repeats of one failure are counted together.
4. **Combined report.** Topics that appear in both the ticket and a warning, error or critical event become possible connections. Overall severity is the higher of ticket priority and log severity.

## Design decisions

- **Embed symptoms, not whole sections.** Tickets describe symptoms. Checks and causes contain words shared by many guides, which makes different sections look alike.
- **Read the level from its position.** Searching for the word "error" anywhere in a line would count `INFO No errors found` as an error.
- **Keep internal checks out of replies.** Guides separate "Diagnostic checks" and "Troubleshooting steps" for engineers from "Customer steps". "Possible causes" is also for engineers, because it can name internal systems. A draft uses only "Causes to share with the customer" and the customer steps. A test checks the drafts for every guide.
- **Do not let unrelated logs change the reply.** A critical log event raises the severity of the report. It changes the tone of the customer reply only if it shares a topic with the ticket.
- **Match whole words when linking tickets and logs.** Matching parts of words linked "shipping" to ping and "discarded" to card payments.
- **Accept connections only from this computer.** The dashboard has no sign-in, so `.streamlit/config.toml` sets the address to `localhost`.
- **Hide sensitive values before analysis.** Each log line is masked before it is parsed, and ticket text before it is reported. A line that was masked is read a second time to find its level only, because hiding a value can remove the word that shows a fault. Only common formats are recognised, so a person still has to check a report before sharing it. Text typed into a draft stays as typed on the page and is masked when the report is downloaded.
- **Remove invisible text.** Zero-width characters, Unicode tags, direction marks and terminal commands can hide instructions that a person doesn't see. They are removed before analysis, so they reach neither the results nor a report. The same is done to text from the AI model.
- **Limit the work one file can cause.** Lines are cut at 10,000 characters, and the masking patterns have upper limits. A crafted line could otherwise keep the app busy for hours. A test times such lines.
- **Pin what is downloaded.** The language model and the GitHub actions use exact versions. A weekly GitHub check compares the packages with known vulnerabilities. It fails for a new one, when a fix is released for one that was already reviewed, or when the review is more than three months old. GitHub installs the packages from `requirements-hashed.txt`, which also checks that each download is the published file.
- **Never claim that a fault is resolved.** Drafts call causes possible and say that the cause is not confirmed. A test checks every guide at every priority for words such as "fixed" and "restored".
- **Search long tickets in parts.** The model reads only the start of a long text. Tickets over 120 words are searched in overlapping parts, and each guide keeps its best score.
- **Ignore filler words in search.** Tickets and guide titles often start with "Customer has". Left in, those words made "Customer has intermittent internet connection" match the "no internet" guide.
- **Sort by examples, not by more keywords.** Keyword rules tuned on 100 tickets sorted all but a few of those correctly, but rated all 8 critical tickets of the next set too low. A classifier trained on the same model's embeddings handles new wording much better, and new wording is added as an example and not as a pattern.
- **Prefer a priority that is too high.** The higher priority of the rules and the examples is used. The cost is some false alarms, such as one customer without service rated Critical.
- **Judge a ticket in parts.** A long ticket is split into overlapping parts of 40 words, and the most serious part counts, so a fault is less likely to disappear in a long message. A short fault still shares its part with the text around it, so a signature or disclaimer can change the priority. The rules look at each clause to find questions, denials and good news, which the examples don't raise. They can still misread a fault caused by planned work, or one next to good news.
- **Keep ticket sets that the app never learns from.** The tickets in `data/evaluation/tickets_3.json` and `tickets_4.json` were labelled before the app was run on them. Adding them to the examples, or changing anything to suit them, would make the scores meaningless, so a further change needs a fifth set.
- **Use templates by default, and a generative model only on request.** Templates work offline, cost nothing per ticket and give the same result each time. The trade-off is less natural wording, so a person with an API key can ask for AI wording, one draft at a time. If anything fails, the template draft stays.
- **Give the AI model as little as possible.** A ticket can contain text that tries to instruct the model. The model therefore gets the ticket as data in a tool result, has no tools it can use, and doesn't see the log, the engineer's part of the guide or the customer name field. It returns two short texts and the numbers of the steps. The app checks the texts for common forms of links, numbers, promises, requests for secrets and claims that the fault is over, which can't catch every wording, copies the steps from the guide, and takes the greeting, urgency, escalation and sign-off from the template.
- **Fix the address of the AI service in the code.** An environment variable could otherwise send tickets somewhere else.

## Relevance threshold

The default of 0.35 comes from the labelled queries in `tests/test_search_relevance.py`:

| Threshold | Correct guide first (of 27) | Unrelated queries with a result (of 10) |
| --- | --- | --- |
| 0.20 | 25 | 2 |
| 0.25 | 25 | 1 |
| 0.30 | 24 | 1 |
| **0.35** | **24** | **0** |
| 0.40 | 24 | 0 |
| 0.45 | 23 | 0 |
| 0.50 | 22 | 0 |

The value fits this model and these guides only. Calibrate it again after changing either one.

## Add a guide

Create or edit a `.txt` file in `data/knowledge_base`. Separate issues with a line of dashes and use these headings:

```text
Issue: Short description of the problem

Symptoms:
- What the customer or monitoring reports

Possible causes:
- A likely cause

Causes to share with the customer:
- A cause in plain words that names no internal systems

Diagnostic checks:
1. An internal check that helps find the cause

Troubleshooting steps:
1. An internal action that may fix the problem

Customer steps:
1. A step that is safe to send to a customer

Escalation:
When to escalate, and to which team
```

"Causes to share with the customer" and "Customer steps" are optional. Without the first, a draft says that the cause is not confirmed and names none. Restart the dashboard to load the change.

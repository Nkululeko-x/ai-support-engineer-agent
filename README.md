# AI Support Engineer Agent

A local dashboard that helps a support engineer work through tickets and technical logs. It classifies a ticket, finds relevant troubleshooting guides by meaning, analyses logs, compares the two, and drafts a response for a person to review.

This is a portfolio prototype. All tickets, logs and guides in this repository are synthetic.

![Dashboard overview with session totals, results by severity and history](screenshots/overview.png)

## The problem

When a customer reports a fault, a support engineer has to judge how urgent it is, search for the right troubleshooting guide, read through logs, and write a clear reply. Each step uses a different source, so it is easy to miss a link between what the customer describes and what the logs show.

This project puts those steps in one place. It does the first pass and shows its evidence. The engineer makes the decisions.

## Features

| Page | What it does |
| --- | --- |
| **Overview** | Shows totals for tickets, logs, critical incidents and errors, with the history of the current session |
| **Ticket analysis** | Finds the category and priority, matching guides and escalation guidance |
| **Log analysis** | Finds severity, repeated errors and failure types (network, authentication, application, database or infrastructure), and suggests fixes |
| **Combined analysis** | Compares a ticket with its log and builds one report with correlated findings and a recommended action |
| **Knowledge base** | Searches 25 troubleshooting issues by meaning and shows the source file of each result |
| **Support responses** | Drafts a response that a person must review before sending. [AI wording](#optional-ai-written-replies) is optional |
| **Incident reports** | Lists, filters and opens the reports from the session |

Reports download as JSON. Log entries and history also download as CSV.

## Architecture

```mermaid
flowchart LR
    T[Ticket] --> C[Classify by rules and examples]
    T --> S[Semantic search]
    G[Text guides] --> E[Embeddings in ChromaDB] --> S
    L[Log file] --> P[Parse levels and group events]
    C --> M[Correlate ticket and log]
    P --> M
    C --> R[Draft response and report]
    S --> R
    M --> R
```

[docs/architecture.md](docs/architecture.md) describes each module and the main design decisions.

### Where the AI is, and where it is not

**Semantic search uses a language model.** The Sentence Transformers model `all-MiniLM-L6-v2` turns text into a list of 384 numbers (an embedding), so that texts with similar meanings have similar numbers. The app embeds the title and symptoms of each guide section and stores them in ChromaDB. It embeds a new ticket in the same way and returns the closest sections. This is why "Terrible lag and high ping when gaming" finds the guide called "High latency or packet loss", although they share almost no words.

ChromaDB returns distances, and the app shows `1 - distance` as a similarity score. The score ranks the guides. It is not a confidence percentage. A result needs a score of at least 0.35, and at least 60% of the best result's score. To use another threshold, set the `KB_MIN_SIMILARITY` environment variable before you start the app.

**Ticket sorting uses the same model with labelled examples.** The app compares a ticket with the 334 examples in [data/ticket_examples.json](data/ticket_examples.json), and a small classifier picks the category and priority that similar examples have. Keyword rules run as well, and the higher of the two priorities is used, because missing a serious fault costs more than checking a small one. A long ticket is judged in parts, and its most serious part counts. The examples don't raise a ticket that only asks a question, denies an outage or says that a fault is over. To teach the app new wording, add examples to that file and restart the app.

| Priority | Meaning |
| --- | --- |
| Critical | Many customers have lost a service, or a system that everyone needs, such as sign-in, has stopped |
| High | One customer, a home or a business, has no service at all, many customers have a poor service, or an internal system has stopped |
| Medium | Something works badly or not as it should, or there is a problem with a payment, an account, an order or equipment |
| Low | A question, a request or a comment. Nothing is broken |

**Everything else uses rules.** Log severity, suggested fixes and links between tickets and logs come from keywords and patterns. Responses are templates filled with the customer steps of the best guide and the causes it marks as safe to share. Rules are easy to test and explain, and they can't invent a troubleshooting step.

**An online AI model is optional and off.** Without an API key, no ticket, log or draft leaves your computer. With a key, you can ask Claude to word one draft at a time, as described below.

### Accuracy

The first check uses made-up tickets that were written and labelled before the app was run on them, and that are not among its examples. These are the results on the newest set of 55:

| Measure on the [fourth ticket set](data/evaluation/README.md) | Before the sorting fix | Now |
| --- | --- | --- |
| Correct category for a fault or request | 22 of 46 (48%) | 41 of 46 (89%) |
| Correct priority for a fault or request | 5 of 46 (11%) | 42 of 46 (91%) |
| Critical tickets rated Critical | 0 of 10 | 10 of 10 |
| Search: the correct guide is the first result | 30 of 46 (65%) | 30 of 46 (65%) |

**Check the category and priority before you act on them.** On this set, 2 of the 55 tickets were rated too low and 2 too high. One of those two was a Medium ticket rated Critical. The third set, which was also unseen, gave a lower score: 86% for the category, 84% for the priority, and 9 of 10 critical tickets. The app rated the tenth, about a truck that cut a trunk fibre, Low.

**The search often finds nothing for informal wording.** It found the correct guide for 88% of the first ticket set, but for only 62% to 65% of the two newest ones.

The sets are small. An AI model that had seen the guides, rules and examples wrote them, and no person has checked the labels. The [notes on the ticket sets](data/evaluation/README.md) explain them.

The second check is the 37 queries in `tests/test_search_relevance.py`. The correct guide comes first for 24 of 27 support queries (89%), and all 10 unrelated queries return nothing. The [threshold was chosen](docs/architecture.md#relevance-threshold) using these queries, so this check catches a search that gets worse, but does not measure accuracy.

## Technology

| Tool | Used for |
| --- | --- |
| Python 3.13 | All analysis code |
| Streamlit | Dashboard |
| Sentence Transformers | Text embeddings on the local computer |
| ChromaDB | Storing and searching embeddings |
| pandas | Tables |
| Anthropic SDK | Optional AI wording of replies |
| unittest | Automated tests |

## Install

You need Git and Python 3.13, the version this project was built and tested with on Windows. The commands are for PowerShell.

```powershell
git clone https://github.com/Nkululeko-x/ai-support-engineer-agent.git
cd ai-support-engineer-agent
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

`requirements.txt` lists the exact version of every installed package. On Windows you can also make pip check that each download is the published file:

```powershell
.\.venv\Scripts\python.exe -m pip install --require-hashes -r requirements-hashed.txt
```

The file has no entries for the extra packages that Mac and Linux need, so use `requirements.txt` there.

## Run the dashboard

```powershell
.\.venv\Scripts\python.exe -m streamlit run app.py
```

Open <http://localhost:8501>. The first search downloads the language model from Hugging Face, so it needs an internet connection. After that, searches run on your computer.

To try it, open **Combined analysis**, enter "Customer reports intermittent internet connection and frequent disconnections." and upload [data/tickets/sample_logs.txt](data/tickets/sample_logs.txt). [This is the report it produces](docs/examples/consolidated_report.json).

## Optional AI-written replies

Drafts come from templates. If you want more natural wording, the app can ask Claude, an online AI model from Anthropic, to write the opening and the explanation of a reply and to choose which steps of the guide fit. This needs your own Anthropic API key and credit.

1. Copy `.env.example` to `.env`:

   ```powershell
   Copy-Item .env.example .env
   ```

2. Put your key after `ANTHROPIC_API_KEY=` in `.env`. Git ignores that file. Never put the key anywhere else in this folder. If you already have an `ANTHROPIC_API_KEY` environment variable, the app uses that one.
3. Restart the dashboard. Each draft now has a **Send ticket and write with AI** button.

**What is sent:** the ticket text, its category, and the possible causes and customer steps of the matching guide, to `api.anthropic.com`. Nothing is sent until you press the button. The log and the customer name field are never sent. Common formats of passwords, keys and email addresses are hidden first, but names, phone, ID, card and account numbers in the ticket are not, so use made-up tickets only. Anthropic keeps requests to this model for 30 days.

**What it costs:** an estimated 1 to 5 US cents for each reply, charged to your Anthropic account. This is calculated from the prices in December 2026 and has not been measured. The app allows 5 AI requests for each draft, and counts those that fail or are refused. Set a spending limit in the Claude Console.

**What the AI can't do:** send a reply, close a ticket, or change the category or priority. It has no tools, and the steps are copied from the guide, so it can't add one. The app refuses common forms of links, long numbers, promises, requests for passwords and claims that the fault is fixed, and then keeps the draft you had. These checks can't catch every wording, and a ticket can mislead the model, so read every reply before you use it. Every version of a draft is kept with your edits until you clear the history or close the tab.

The automated tests use a simulated model. The option has not been tried with a real key yet.

## Run the tests

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

The 263 tests cover the analysis modules, ticket sorting, the AI option with a simulated model, the accuracy check, the security checks and every dashboard page. They include empty tickets and logs, unknown severity labels, malformed entries, very long tickets, invalid uploads, unrelated searches and missing guides. The search quality tests are skipped if the language model has not been downloaded yet.

## Screenshots

| Ticket classification | Log analysis |
| --- | --- |
| ![Ticket category, priority and matching guides](screenshots/ticket_classification.png) | ![Log severity, recurring events and suggested fixes](screenshots/log_analysis.png) |

| Semantic knowledge-base search | Suggested support response |
| --- | --- |
| ![A search for lag and high ping finds the latency guide](screenshots/knowledge_base.png) | ![A draft response with a human review notice](screenshots/support_response.png) |

**Consolidated incident report**

![Severity, correlated findings and recommended action for a ticket and its log](screenshots/incident_report.png)

## Known limitations

- Category and priority are [wrong for some tickets](#accuracy) and work in English only. A serious fault described in an unusual way can be rated Low. So can one caused by planned work ("Planned maintenance knocked the entire town off the air") or one next to good news ("The whole town went dark at noon. My TV is working fine now"). Email signatures, disclaimers and quoted messages can make the priority too low or too high, so paste only the customer's own words. The rules understand a few ways to deny an outage or say that it is resolved, such as "there is no outage", but not every wording.
- Links between a ticket and a log are based on shared topics. They are possible relationships, not proof of the root cause, and timestamps are not compared.
- A log entry without a level gets one from its wording, which can be wrong. The dashboard marks these entries as "inferred", and warns you when it finds no problems but some entries have no recognisable level.
- Passwords, tokens, private keys and email addresses in common formats are hidden in results and reports. Unusual formats can be missed, and names and phone numbers are not hidden, so use synthetic data only and check a report before you share it.
- Invisible characters are removed from logs, tickets and drafts, with a notice, because they can hide instructions from the reader. Visible text is kept as it is, so if you give a report to an AI tool, check it for instructions first.
- Log files can be up to 5 MB and 50,000 lines. Lines over 10,000 characters are shortened, so an event described only after that point can be missed.
- History holds the newest 100 analyses and is lost when the browser tab is closed or reloaded. Long logs are kept in the history without their entries.
- There is no sign-in or access control, so the dashboard accepts connections only from your own computer. Don't change `address` in `.streamlit/config.toml` without adding access control.

## Future improvements

- Judge each sentence of a ticket on its own, so that signatures and disclaimers don't change the priority, and measure it on a fifth ticket set.
- Improve the search on informal wording.
- Sort tickets better with examples from real, anonymised tickets, and have a person check the labels.
- Compare timestamps when linking tickets and logs.
- Collect feedback on search results, and use it to recalibrate the threshold with real queries.
- Save history in a database.
- Add sign-in, so that a team can use it.

## Licence

This project is available under the [MIT License](LICENSE).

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
| **Support responses** | Drafts a response that a person must review before sending |
| **Incident reports** | Lists, filters and opens the reports from the session |

Reports download as JSON. Log entries and history also download as CSV.

## Architecture

```mermaid
flowchart LR
    T[Ticket] --> C[Classify by rules]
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

**Everything else uses rules.** Ticket classification, log severity, suggested fixes and links between tickets and logs come from keywords and patterns. Responses are templates filled with the customer steps of the best guide and the causes it marks as safe to share. Rules are easy to test and explain, and they can't invent a troubleshooting step. No text is sent to an online AI service.

### Accuracy

The first check uses 50 made-up tickets that were written and labelled before the app was run on them. The app has not been tuned on them, so this is the fairer of the two checks:

| Measure on [50 fresh tickets](data/evaluation/README.md) | Result |
| --- | --- |
| Search: the correct guide is the first result | 37 of 42 (88%) |
| Search: nothing is returned for an unrelated ticket | 8 of 8 |
| Rules: correct category for a fault or request | 13 of 42 (31%) |
| Rules: correct priority for a fault or request | 4 of 42 (10%) |

The search did well on this wording. The keyword rules did not: they miss most everyday phrases, and they rated two of three critical tickets as Low. Treat the category and priority as a first guess, and check them. The set is small, and an AI model that had seen the guides wrote it. The [notes on the ticket set](data/evaluation/README.md) explain the labels and their limits.

The second check is the 37 queries in `tests/test_search_relevance.py`. The correct guide comes first for 24 of 27 support queries (89%), and all 10 unrelated queries return nothing. The [threshold was chosen](docs/architecture.md#relevance-threshold) using these queries, so this check catches a search that gets worse, but does not measure accuracy.

## Technology

| Tool | Used for |
| --- | --- |
| Python 3.13 | All analysis code |
| Streamlit | Dashboard |
| Sentence Transformers | Text embeddings on the local computer |
| ChromaDB | Storing and searching embeddings |
| pandas | Tables |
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

## Run the tests

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

The 218 tests cover the analysis modules, the accuracy check, the security checks and every dashboard page. They include empty tickets and logs, unknown severity labels, malformed entries, very long tickets, invalid uploads, unrelated searches and missing guides. The search quality tests are skipped if the language model has not been downloaded yet.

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

- Classification depends on English keywords and [misses most everyday wording](#accuracy). It understands a few ways to deny an outage or say that it is resolved, such as "there is no outage", but not every wording.
- Links between a ticket and a log are based on shared topics. They are possible relationships, not proof of the root cause, and timestamps are not compared.
- A log entry without a level gets one from its wording, which can be wrong. The dashboard marks these entries as "inferred", and warns you when it finds no problems but some entries have no recognisable level.
- Passwords, tokens, private keys and email addresses in common formats are hidden in results and reports. Unusual formats can be missed, and names and phone numbers are not hidden, so use synthetic data only and check a report before you share it.
- Invisible characters are removed from logs, tickets and drafts, with a notice, because they can hide instructions from the reader. Visible text is kept as it is, so if you give a report to an AI tool, check it for instructions first.
- Log files can be up to 5 MB and 50,000 lines. Lines over 10,000 characters are shortened, so an event described only after that point can be missed.
- History holds the newest 100 analyses and is lost when the browser tab is closed or reloaded. Long logs are kept in the history without their entries.
- There is no sign-in or access control, so the dashboard accepts connections only from your own computer. Don't change `address` in `.streamlit/config.toml` without adding access control.

## Future improvements

- Improve category and priority on everyday wording, using new examples and not the fresh ticket set.
- Compare timestamps when linking tickets and logs.
- Collect feedback on search results, and use it to recalibrate the threshold with real queries.
- Save history in a database.
- Add sign-in, so that a team can use it.

## Licence

This project is available under the [MIT License](LICENSE).

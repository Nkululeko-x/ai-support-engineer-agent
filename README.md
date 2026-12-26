# AI Support Engineer Agent

A local dashboard that helps a support engineer work through tickets and technical logs. It classifies a ticket, finds relevant troubleshooting guides by meaning, analyses logs, looks for links between the two, and drafts a reply for a person to review.

This is a portfolio prototype. All tickets, logs and guides in this repository are synthetic.

![Combined analysis of a ticket and its log](docs/screenshots/combined_analysis.png)

## What it does

| Page | What you get |
| --- | --- |
| **Ticket analysis** | Category, priority, matching guides with their source file, escalation guidance, a draft reply and a JSON incident report |
| **Log analysis** | Severity, recurring failures, failure types (network, authentication, application, database or infrastructure), suggested fixes, filters by level, and JSON and CSV exports |
| **Combined analysis** | One report with overall severity, correlated findings, a recommended action, troubleshooting guides and escalation guidance |
| **Overview** | Totals, results by severity and the history of the current session, with CSV and JSON exports |

## Run it

You need Python 3.13, the version this project was built and tested with. The commands are for Windows PowerShell.

```powershell
git clone https://github.com/Nkululeko-x/ai-support-engineer-agent.git
cd ai-support-engineer-agent
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m streamlit run app.py
```

Open <http://localhost:8501>. The first ticket analysis downloads the language model from Hugging Face, so it needs an internet connection. After that, searches run on your computer.

To try it, open **Combined analysis**, enter "Customer reports intermittent internet connection and frequent disconnections." and upload [data/tickets/sample_logs.txt](data/tickets/sample_logs.txt). [This is the report it produces](docs/examples/consolidated_report.json).

## Where the AI is, and where it is not

**Semantic search uses a language model.** The Sentence Transformers model `all-MiniLM-L6-v2` turns text into a list of 384 numbers (an embedding), so that texts with similar meanings have similar numbers. The app embeds the title and symptoms of each guide section and stores them in ChromaDB. It embeds a new ticket in the same way and returns the closest sections by cosine similarity. This is why "Terrible lag and high ping when gaming" finds the guide called "High latency or packet loss", although they share almost no words.

ChromaDB returns distances, and the app shows `1 - distance` as a similarity score. The score ranks the guides. It is not a confidence percentage.

Two rules keep unrelated guides out. A match needs a similarity of at least 0.35, and it must reach at least 60% of the best match's similarity. To use another threshold, set the `KB_MIN_SIMILARITY` environment variable before you start the app. [docs/architecture.md](docs/architecture.md#relevance-threshold) shows how the default was chosen.

**Everything else uses rules.** Ticket classification, log severity, suggested fixes and links between tickets and logs come from keywords and patterns. Replies are templates filled with the possible causes and "Customer steps" of the best guide. Rules are easy to test and explain, and they can't invent a troubleshooting step. No text is sent to an online AI service.

### Search quality

`tests/test_search_relevance.py` checks the search with 37 labelled queries:

- For 24 of 27 support queries (89%), the first result is the correct guide.
- For all 10 unrelated queries, the search returns nothing.

The three misses are "I paid last week but my account still says overdue", "The OTP never arrives on my phone" and "Whole neighbourhood has no service". The threshold was chosen using these same queries, so expect lower accuracy on real tickets.

## How it fits together

```mermaid
flowchart LR
    T[Ticket] --> C[Classify by rules]
    T --> S[Semantic search]
    G[Text guides] --> E[Embeddings in ChromaDB] --> S
    L[Log file] --> P[Parse levels and group events]
    C --> R[Draft reply and report]
    S --> R
    P --> M[Find connections]
    C --> M
    M --> R
```

[docs/architecture.md](docs/architecture.md) describes each module and the main design decisions.

**Built with:** Python, Streamlit, Sentence Transformers, ChromaDB and pandas.

## Tests

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -t .
```

The 107 tests cover classification, log parsing, search, replies, reports, file checks and the dashboard pages, including empty files, malformed logs and unusual tickets. The search quality tests are skipped if the language model has not been downloaded yet.

## Screenshots

| Ticket analysis | Log analysis |
| --- | --- |
| ![Ticket classification, guides and draft reply](docs/screenshots/ticket_analysis.png) | ![Log severity, recurring events and suggested fixes](docs/screenshots/log_analysis.png) |

![Session overview with totals, a severity chart and history](docs/screenshots/overview.png)

## Known limitations

- Classification depends on English keywords. It does not understand negation, so "this is not a major outage" is rated Critical.
- Connections between a ticket and a log are based on shared topics. They are leads to check, not proof of the cause, and timestamps are not compared.
- A log entry without a level gets one from its wording, which can be wrong. The dashboard marks these entries as "inferred".
- Log files can be up to 5 MB and 50,000 lines.
- History is lost when the browser tab is closed or reloaded.
- There is no sign-in or access control, so run the app only on your own computer.
- Replies are drafts. A person must check them and fill in the parts in square brackets.

# Architecture

The dashboard pages collect input and show results. All analysis happens in `modules/`, which does not depend on the pages and can be tested without a browser.

## Modules

| File | Responsibility |
| --- | --- |
| `app.py` | Starts the dashboard, session state and navigation |
| `app_pages/` | One file for each page |
| `modules/dashboard.py` | Display helpers shared by the pages. The only module that uses Streamlit |
| `modules/validation.py` | Checks ticket text and decodes uploaded log files |
| `modules/ticket_triage.py` | Category and priority from keyword rules |
| `modules/knowledge_base.py` | Splits guides into sections, stores embeddings and searches them |
| `modules/recommendations.py` | Runs classification, search, escalation guidance and the draft reply |
| `modules/reply_generator.py` | Builds a draft reply for the ticket priority |
| `modules/log_analyser.py` | Parses log lines, finds severity and groups recurring events |
| `modules/log_suggestions.py` | Names the failure type of a log event and suggests fixes |
| `modules/combined_analysis.py` | Connects a ticket with its logs and builds one report |
| `modules/incident_report.py` | Builds the report for a single ticket |
| `modules/utils.py` | Report IDs, severity order and CSV export |

## Data flow

1. **Guides.** Each file in `data/knowledge_base` holds several issues. On the first search in a run, the app compares the files with the index and embeds only sections that are new or changed. The index in `data/chroma_db` can be deleted at any time, because the app rebuilds it.
2. **Tickets.** Rules choose the category with the most keyword matches and the highest matching priority. The description is embedded and compared with the guide sections.
3. **Logs.** Each line is split into timestamp, level and message. Values that change between repeats, such as IP addresses and numbers, are replaced so that repeats of one failure are counted together.
4. **Combined report.** Topics that appear in both the ticket and a warning, error or critical event become possible connections. Overall severity is the higher of ticket priority and log severity.

## Design decisions

- **Embed symptoms, not whole sections.** Tickets describe symptoms. Checks and causes contain words shared by many guides, which makes different sections look alike.
- **Read the level from its position.** Searching for the word "error" anywhere in a line would count `INFO No errors found` as an error.
- **Keep internal checks out of replies.** Guides have separate "Recommended checks" and "Customer steps". Only customer steps reach the draft.
- **Do not let unrelated logs change the reply.** A critical log event raises the severity of the report. It changes the tone of the customer reply only if it is likely to be connected to the ticket.
- **Use templates instead of a generative model.** The app runs offline after setup, costs nothing per ticket and gives the same result each time. The trade-off is less natural wording.

## Add a guide

Create or edit a `.txt` file in `data/knowledge_base`. Separate issues with a line of dashes and use these headings:

```text
Issue: Short description of the problem

Symptoms:
- What the customer or monitoring reports

Possible causes:
- A likely cause

Recommended checks:
1. An internal check for the support engineer

Customer steps:
1. A step that is safe to send to a customer
```

"Customer steps" is optional. Restart the dashboard to load the change.

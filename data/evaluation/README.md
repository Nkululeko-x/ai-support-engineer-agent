# Labelled ticket sets

These made-up tickets measure how well the app works on wording it has not seen. Each set was written and labelled before the app was run on it, and Git shows the order.

| File | Tickets | Use |
| --- | --- | --- |
| `tickets_1.json` | 50 | Seen. Used to build the sorting fix, and now among the app's examples |
| `tickets_2.json` | 60 | Seen. It showed that the first version of the fix did not work on new wording, and is now among the examples |
| `tickets_3.json` | 60 | **The current test.** Not among the examples |

Don't add the third set to `data/ticket_examples.json`, and don't change the rules, guides, examples or search threshold to raise its score. Once the app has learned from a set, the score no longer shows how it handles new tickets. To measure a further change, write a fourth set first.

Claude, an AI model, wrote the tickets and the labels, and no person has checked them. For the third set, Claude had seen the guides, the rules and the examples, so some wording may be closer to them than real tickets would be. Real tickets are also longer and messier.

## How the labels were chosen

**Guide:** the one guide an engineer should open first, or none when no guide fits. Every set covers all 25 guides. "Unrelated" below means a ticket that no guide fits. In the second and third sets, some of these are still about telecoms, such as a question about the debit date.

**Category:** the team that should own the ticket.

| Category | Used for |
| --- | --- |
| Connectivity | The line itself: no service, drops, speed, delay, DNS, IP addresses, VPN and outages |
| Billing | Charges, payments and refunds |
| Provisioning | New services and package changes that have not taken effect |
| App/Portal | The website, the app, sign-in and the servers behind them |
| Hardware/Router | The router, the fibre box and Wi-Fi coverage |
| Other | None of the above |

**Priority:** the definitions in the [main README](../../README.md#where-the-ai-is-and-where-it-is-not), which are the same as `PRIORITY_MEANINGS` in `modules/ticket_triage.py`.

## Results

Measured on 26 December 2026. "Published before" is the keyword-only version, without the sorting fix.

| Measure | First set, published before | Second set, published before | Second set, first version of the fix | Third set, published before | Third set, now |
| --- | --- | --- | --- | --- | --- |
| Correct guide first | 37 of 42 | 23 of 49 | 23 of 49 | 31 of 50 | 31 of 50 |
| Correct category, faults and requests | 13 of 42 | 11 of 49 | 30 of 49 | 18 of 50 | 43 of 50 |
| Correct priority, faults and requests | 4 of 42 | 3 of 49 | 25 of 49 | 5 of 50 | 42 of 50 |
| Critical tickets rated Critical | 1 of 3 | 0 of 8 | 0 of 8 | 0 of 10 | 9 of 10 |

On the third set, 2 of the 60 tickets are rated too low and 7 too high. Of the 10 unrelated tickets, 8 get no guide, 8 the correct category and 9 the correct priority.

- **The first version of the fix was not good enough.** It added keyword patterns that suited the first 100 tickets. On the second set it rated every critical ticket too low, so it was replaced by the labelled examples.
- **The app changed slightly after the first run on the third set.** That run gave 45 of 50 for the category and the same priority results. Eleven examples and one rule were then added, because the sample ticket in the README was rated High instead of Medium and "There are no outages affecting all customers" was rated Critical. They were not chosen to suit the third set, and the category score fell to 43.
- **The missed critical ticket is V03.** A truck cut a trunk fibre, and two towns "have both gone quiet". The app rated it Low.
- **The search is weaker than the first set suggested.** It found 88% there, but 47% and 62% on the later sets, which use more informal wording and fewer words from the guides. The search was not changed.
- **Some labels are debatable.** For example, a red light on the fibre box is labelled Hardware/Router in all sets, but it could also count as a line fault.

Run it again with the first command. The second one uses an older set, whose sorting scores are now too good because the app has learned from it:

```powershell
.\.venv\Scripts\python.exe -m scripts.evaluate_tickets
```

```powershell
.\.venv\Scripts\python.exe -m scripts.evaluate_tickets first
```

The first run needs an internet connection if the language model has not been downloaded yet.

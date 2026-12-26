# Labelled ticket sets

These made-up tickets measure how well the app works on wording it has not seen. Each set was written, labelled and committed before the app was run on it.

| File | Tickets | Use |
| --- | --- | --- |
| `tickets_1.json` | 50 | Seen. Used to build the sorting fix, and now among the app's examples |
| `tickets_2.json` | 60 | Seen. It showed that the first version of the fix did not work on new wording, and is now among the examples |
| `tickets_3.json` | 60 | Not among the examples. The app was corrected after it was measured, for reasons given below |
| `tickets_4.json` | 55 | **The current test.** Not among the examples, and written after the last change |

Don't add the third or fourth set to `data/ticket_examples.json`, and don't change the rules, guides, examples or search threshold to raise their scores. Once the app has learned from a set, the score no longer shows how it handles new tickets. To measure a further change, write a fifth set first.

Claude, an AI model, wrote the tickets and the labels, and no person has checked them. For the third and fourth sets, Claude had seen the guides, the rules and the examples. A few tickets are close paraphrases of examples, such as V31, V35 and V41, so real tickets may score lower. Real tickets are also longer and messier.

## How the labels were chosen

**Guide:** the one guide an engineer should open first, or none when no guide fits. Every set covers all 25 guides. "Unrelated" below means a ticket that no guide fits. From the second set on, some of these are still about telecoms, such as a question about the debit date.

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

Measured on 26 December 2026. "Before" is the keyword-only version, without the sorting fix. The first two sets are scored only with versions that had not learned from them.

| Measure | First set, before | Second set, before | Second set, first version of the fix | Third set, before | Third set, now | Fourth set, before | Fourth set, now |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Correct guide first | 37 of 42 | 23 of 49 | 23 of 49 | 31 of 50 | 31 of 50 | 30 of 46 | 30 of 46 |
| Correct category, faults and requests | 13 of 42 | 11 of 49 | 30 of 49 | 18 of 50 | 43 of 50 | 22 of 46 | 41 of 46 |
| Correct priority, faults and requests | 4 of 42 | 3 of 49 | 25 of 49 | 5 of 50 | 42 of 50 | 5 of 46 | 42 of 46 |
| Critical tickets rated Critical | 1 of 3 | 0 of 8 | 0 of 8 | 0 of 10 | 9 of 10 | 0 of 10 | 10 of 10 |
| All tickets rated too low | | | 23 of 60 | | 2 of 60 | | 2 of 55 |
| All tickets rated too high | | | 1 of 60 | | 7 of 60 | | 2 of 55 |

Of the 9 unrelated tickets in the fourth set, all 9 get no guide and the correct priority, and 8 the correct category.

- **The first version of the fix was not good enough.** It added keyword patterns that suited the first 100 tickets. On the second set it rated every critical ticket too low, so it was replaced by the labelled examples.
- **The app changed twice after the third set was measured.** First, eleven examples and one rule were added, because the sample ticket in the README was rated High instead of Medium and "There are no outages affecting all customers" was rated Critical. This lowered the category score from 45 to 43 of 50. Then a review found that polite or reassuring wording could hold a serious fault at Low, and that a short ticket could freeze the app. Fixing both left the scores on the third set as they were. Neither change was chosen to suit that set, but the fourth set was written to be sure.
- **The missed critical ticket is V03, in the third set.** A truck cut a trunk fibre, and two towns "have both gone quiet". The app rated it Low.
- **The search is weaker than the first set suggested.** It found 88% there, but 47%, 62% and 65% on the later sets, which use more informal wording and fewer words from the guides. The search was not changed.
- **Some labels are debatable.** For example, a red light on the fibre box is labelled Hardware/Router in all sets, but it could also count as a line fault.

Run it again with the first command. The second one uses an older set, whose sorting scores are now too good because the app has learned from it:

```powershell
.\.venv\Scripts\python.exe -m scripts.evaluate_tickets
```

```powershell
.\.venv\Scripts\python.exe -m scripts.evaluate_tickets first
```

The first run needs an internet connection if the language model has not been downloaded yet.

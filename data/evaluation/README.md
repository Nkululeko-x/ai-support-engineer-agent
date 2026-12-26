# Fresh ticket set

`fresh_tickets.json` holds 50 made-up support tickets that measure how well the app works on wording it was not tuned on.

The tickets and their labels were written before the app was run on them, and without reading the keyword rules or the search test queries. The author had seen the guides, the category names and the README. Don't change the rules, guides or search threshold to raise the score on this set: once the app is tuned on it, the score no longer shows how the app handles new tickets. If a rule needs work, write new examples for it.

One author wrote both the tickets and the labels, so the set shows that author's wording and judgement. Real tickets would be messier.

## How the labels were chosen

**Guide:** the one guide an engineer should open first. There are 42 tickets with a guide, covering all 25 guides, and 8 unrelated tickets for which the search should return nothing.

**Category:** the team that should own the ticket.

| Category | Used for |
| --- | --- |
| Connectivity | The line itself: no service, drops, speed, delay, DNS, IP addresses, VPN and outages |
| Billing | Charges, payments and refunds |
| Provisioning | New services and package changes that have not taken effect |
| App/Portal | The website, the app, sign-in and the servers behind them |
| Hardware/Router | The router, the fibre box and Wi-Fi coverage |
| Other | None of the above |

**Priority:**

| Priority | Used for |
| --- | --- |
| Critical | Many people are affected at once |
| High | One customer has no service at all, or an internal system has stopped |
| Medium | Something works badly, or a problem with money or account access |
| Low | A question or request with no fault |

# stamp-scanner — handoff for a new Claude Code session

Read this whole file before doing anything. Written 19 Dec 2026 at the end of the build session.
Contains no private data (no e-mail addresses, passwords or API keys).

---

## 1. How the owner wants to work (most important)

1. **If anything is unclear, ask first.** Don't guess, don't start building.
2. **Show a plan / preview for approval before building anything new**, then wait for a "yes".
   Bugs found along the way: say so clearly in the reply.
3. **Never hand over code without running the full test suite and fixing every failure.** Also do a
   **mutation check**: break each rule with a small text replacement, run the tests, confirm a
   failure, restore (see §8).
4. Base suggestions on the real code and data (read first). Verify outside facts; say clearly what
   could not be verified.
5. Present **facts** so the owner can decide; no recommendations dressed as facts.
6. **Free only:** no paid APIs or services.
7. **Delivery:** a zip with the repo's folder structure + `FILES_TO_DELETE.txt`, verified by applying
   it to a clean copy and running the tests (GitHub Actions uses **Python 3.11**). The owner may ask
   for a full zip or only the changed files. **Never put the bot's state files in a zip**
   (`data/sent_items.json`, `docs/data/runs.json`, `docs/data/health.json`,
   `docs/data/catalogue.json`): they would reset the live state.
8. Concise replies in English. Owner's time zone: Europe/Vienna.
9. The owner edits the want lists; **the scanner must never write to them**.

---

## 2. What it does

Once a day **four GitHub Actions workflows — one per job, as the owner asked** — search
**ebay.at** with the official
**eBay Browse API** and e-mails links to new listings that match. No match → no e-mail. Every run
is shown on a dashboard (GitHub Pages, `docs/`). Public repo. Built like the owner's
Portfolio-Manager (scripts + JSON state in the repo + SMTP e-mail + GitHub Secrets).

**Do not scrape** eBay or other sites (eBay's User Agreement forbids it). Delcampe was looked at and
dropped: its documented API (seller REST, deprecated, off on 5 Oct 2027) has no search of other
sellers' listings; the new Seller API docs (developers.delcampe.net) could not be read — the owner
declined allowing that host.

---

## 3. Jobs (`config/scanner.json`) — the owner wants these four, separate

| job | type | searches | e-mails |
|---|---|---|---|
| `romania` | `wantlist` | category **47169** (Briefmarken aus Rumänien) + `(postfrisch, MNH, mint, ungebraucht, Falz)` | exact sets from `data/wantlist/romania.csv`, ≤ max price |
| `motifs` | `theme` | **139790** (Fußball motifs) and **162069** (Olympic Games motifs), each + `(postfrisch, MNH, mint, ungebraucht)` | mint sets ≤ 5 €, no lots, no mass-issue countries, 50 cheapest per theme, Olympics first |
| `wanted` | `catalogue_wanted` | per country with wanted rows: the country's own category (`config/countries.json` `category_id`) + the mint words; optional extra word (`search`) | exact wanted sets of that country, ≤ max price |
| `newer` | `newer` | category of each country with `after_year` in `config/countries.json` + one search per later year (`2016 (postfrisch, …)`) | mint sets issued after that year, ≤ 5 €, except the owner's owned sets (`data/owned/<country>.csv`); `scripts/sslib/newer.py` |

- A former `europe` job (category 4742, ≤ 5 €, 100 cheapest) was **removed at the owner's request**; the
  scanner drops the saved state of jobs that are no longer in the config.
- Country categories known: **Romania 47169, Belgium 4744**. **Bosnia is a special case** approved
  by the owner: Europe category **4742** + word `Bosnien` (query `Bosnien (postfrisch, …)`).
  For a new country, ask the owner for the ebay.at category link (the number in it is the ID).
- eBay `q` syntax (verified in eBay docs): words in **one** pair of brackets separated by commas
  = OR; words separated by spaces = AND. eBay ignores symbols, so `**` cannot be searched.

---

## 4. Matching rules (owner's decisions)

**Want lists (romania, wanted)** — `scripts/sslib/matching.py`
- Michel numbers count only after a marker: `Mi`, `Mi.Nr.`, `MiNr`, `Michel`, `Michel-Nr.`, or
  `Block` / `Bl.`. Spellings: `303-307`, `303/307`, `303-07`, `303 bis 307`, lists `303-307, 320-328`.
- **Complete set only, exact range** (no single stamps, no bigger lots).
- Variant letter must be equal (X/Y, A/B, x); `Kleinbogen` and `Zf`/Zierfeld must be in the title
  exactly when the entry has them; Block entries match only Block references.
- Mint: romania accepts `**`, `*`, postfrisch, MNH, ungebraucht, Falz, mint; wanted job uses the theme
  rules (`**`, `*`, postfrisch, MNH, ungebraucht, mint; Falz/MH/MLH/"mounted mint" excluded). Used words exclude
  (gestempelt, used, `o`, FDC, Brief, …).
- The country is **not** checked in the title: the category search decides it; a listing is checked
  only against the list of the country whose search found it.
- Price in EUR (current bid for auctions) ≤ max price. Shipping ignored.
- The e-mail line per match shows: list entry, description, **Michel price from the owner's list**
  (owner's request), max price, and the matched title text.

**Max price** — `wantlist.max_price`: the list's max price; else Michel price under 2 € → Michel
price; else 25 % of the Michel price; **never under 1 €** (the owner's own max prices included).

**Motifs** — `scripts/sslib/theme.py`: mint (as above), a set (Satz, kompl., Serie, Set, Block,
"4v"/"4 Werte" ≥ 2, or a Michel range / Block), not a lot (Sammlung, Lot, Konvolut, Posten,
Restposten, Partie, Album, Steckkarte), no excluded country (`theme_rules.excluded_countries`:
general list of mass-issue countries the owner accepted — not official), theme from the category,
≤ 5 €, 50 cheapest per theme.

**General**: only listings created since the last successful run (1 h overlap); each job keeps its
own list of e-mailed item IDs (`data/sent_items.json`, job → id → date, kept 120 days), so a
listing can be in two jobs' e-mails, once each. A failed e-mail is retried next run.

---

## 5. Want lists (owner's data, read only)

- `data/wantlist/romania.csv` — made from the owner's Excel with
  `python scripts/import_wantlist.py LIST.xls --country Romania` (replaces the file completely;
  the sample Excel is `tests/fixtures/romania_sample.xls`; a test checks the CSV equals the import).
- `data/catalogue/<country>.csv` — columns `michel;year;title;price;michel_price;max_price;wanted`
  (**always fill in `year` when adding rows**, the owner asked for it; look it up if not on the page)
  (`price` is unused). The owner edits them on GitHub. Current: `belgien.csv` (2814, Block 70),
  `bosnien.csv` (446-447, 459, main Bosnia section). `tests/test_project.py` checks these rows.
- `data/owned/<country>.csv` — `michel;year;title`, sets the owner has, issued after the country's
  `after_year` (Belgium 2015; the owner gives the year per country). Job `newer` hides them.
- Years of the first rows were found by web search on 21 Dec 2026: Bosnia 446-447 and 459 = 2006
  (neofila.com list); Belgium 2814 / Block 70 = 1998 (confirmed by the owner).
- **Adding rows from the owner's Michel photos** (the owner's own catalogue pages):
  michel_price = the `**` value (set price for sets), title = Football / Olympic Games, max_price
  empty (rule above), wanted = yes, blocks as `Block N`, **no Kleinbogen rows**, Europe only.
  **Always show a preview table first** (country, numbers, prices, computed max) and ask when the
  page header (country / Michel section) is not visible. Then update the expected rows in
  `tests/test_project.py`.
- Do not extract whole catalogues (copyright; public repo). The owner once uploaded an "unlocked"
  Michel PDF — extracting it was declined.

---

## 6. Files

| path | what |
|---|---|
| `scripts/scan.py` | daily run: time gate, token, jobs, e-mail, health, run log |
| `scripts/import_wantlist.py` | Excel → `data/wantlist/<country>.csv` |
| `scripts/sslib/` | library, one module per concern, **max 400 lines each (test)**; see `scripts/sslib/README.md` |
| `config/scanner.json` | marketplace, words, theme rules, jobs |
| `config/countries.json` | country key → label, `category_id`, optional `search` word, `after_year`, `after_michel` |
| `data/wantlist/`, `data/catalogue/`, `data/owned/` | the owner's lists (read only) |
| `data/sent_items.json` | e-mailed item IDs per job (bot state) |
| `docs/index.html` + `docs/data/{runs,health,catalogue}.json` | dashboard + bot state |
| `.github/workflows/scan_romania.yml`, `scan_motifs.yml`, `scan_wanted.yml`, `scan_newer.yml` | one workflow per job (`JOB=romania/motifs/wanted/newer`), 15 min apart: 09:05 / 09:20 / 09:35 / 09:50 Vienna (crons at :05/:20/:35/:50 07 and 08 UTC; scan.py runs only the first at/after 09:00 Vienna, once a day **per job**); same concurrency group `stamp-scan-state` so they never commit at once; manual run always runs (`FORCE_RUN=1`); commits only `data/sent_items.json` and `docs/data/` |
| `.github/workflows/tests.yml` | pytest on push |

Secrets: `EBAY_CLIENT_ID` (Production App ID), `EBAY_CLIENT_SECRET` (Cert ID), `EMAIL_FROM`,
`EMAIL_PASSWORD`, `EMAIL_TO`. E-mail: `smtp.agentmail.to:465` SSL, same as Portfolio-Manager
(AgentMail: user = inbox address, password = API key, From must be that inbox).
**Logs are public:** never log keys, tokens, e-mail addresses or response bodies. eBay's short
token error code (e.g. `invalid_client`) is logged; the owner does **not** want the mail server's
reply logged.

---

## 7. Status on 21 Dec 2026 and open points

- eBay works: keys accepted; categories 47169, 139790, 162069, 4742 return results; category-only
  and OR searches work as documented. First real run (old search setup) found Romania 3, Motifs 100.
- **E-mail works** since the evening of 19 Dec 2026 (runs log `ok`, matches are marked as sent).
- First `newer` run (21 Dec 2026): 0 matches; one search read only the newest 2,000 of about 32,600
  Belgian listings, so it now searches per year and logs why listings are left out (`result:`).
- **Not verified:** a word plus an OR group in one query (`Bosnien (postfrisch, …)`) — check the
  first run's log for the Bosnia search; Bosnia in Europe can also return Serbian Republic /
  Croatian post (Mostar) listings with other Michel numbers (possible false matches; the e-mail
  shows the title).
- **Known limit:** the first run reads at most 10 pages × 200 newest listings per search (offset
  limit of the Browse API around 10,000 — not verified). Listings already online before the first
  run and beyond that are never checked ("only new listings" rule). Discussed with the owner:
  searching per Michel number would find older listings — not decided.
- The last full zip reset the state files (harmless then: nothing had been sent); never again.
- eBay developer account: production keyset needs the marketplace account-deletion exemption
  (no eBay user data stored).

---

## 8. Tests and mutation check

- `python -m pytest tests -q` — 172 tests. `tests/conftest.py` fails any test that uses the network
  (HTTP or SMTP) and redirects every state file `data/catalogue` and `data/owned` to a temp folder.
- Matching tests use invented titles in ebay.at style; replace with real seller titles over time.
- Mutation check used in the build session (83 mutations, all caught): a script with a list of
  `(file, old text, new text)` tuples; for each it replaces the text once (must occur exactly once),
  runs `pytest -x -q`, expects a failure, restores the file. Write a new one for new rules; it is
  not in the repo.

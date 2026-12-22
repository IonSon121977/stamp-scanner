# stamp-scanner — handoff for a new Claude Code session

Read this whole file before doing anything. Rewritten 22 Dec 2026.
Contains no private data (no e-mail addresses, passwords or API keys). Start with §0, then §1.

---

## 0. Where things stand (22 Dec 2026)

- **Working and scheduled:** four jobs (`romania`, `motifs`, `wanted`, `newer`), see §3.
- **Last delivery:** a zip with everything changed since the owner's last confirmed upload: sheets left out,
  one-time search for new wanted rows, Belgian 2016+ rows, the owner's collection list, this file.
  Ask the owner whether it has been uploaded, and compare with the live repo before building the next zip.
- **In progress:** the owner is loading album photos into `data/collection/my_collection.csv` (§5a).
- **Next job, NOT built and NOT approved:** Olympic stamps until 1974 that are missing from the
  collection (§5b). The owner said: decide about building later. Ask the open questions first.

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
9. The owner edits the want lists and the collection; **the scanner must never write to them**.
10. **Don't commit, push or open pull requests unless asked.** The owner uploads the zips and starts the
    workflows by hand.
11. Only **sets and blocks**; the owner does not want to buy sheets (Kleinbogen, minisheets).
12. No AI model names in repo files.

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
| `wanted` | `catalogue_wanted` | per country with wanted rows: the country's own category (`config/countries.json` `category_id`) + the mint words; optional extra word (`search`) | exact wanted sets of that country, ≤ max price; a new row (or changed max price) is searched once by its number in all listings online |
| `newer` | `newer` | category of each country with `after_year` in `config/countries.json` + one search per later year (`2016 (postfrisch, …)`) | **football and Olympic** mint sets (theme word in the title; owner's choice, not all sports) issued after that year, ≤ 5 €, except the owner's owned sets (`data/owned/<country>.csv`); `scripts/sslib/newer.py` |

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

**Sheets** (Kleinbogen, Sheet of 5, minisheet, ...: `theme_rules.sheets`) are left out of motifs, wanted and
newer, unless the title also says Block / Bloc / Blok / souvenir sheet.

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
- **Sets with a nominal value in EUR** (owner's rule, 22 Dec 2026): `michel_price` = nominal value,
  `max_price` = 85 % of it, always written in the row (the code's 25 % rule only applies when max_price is
  empty). Older sets keep the Michel price.
- Belgium 2016-2026 rows: found by web search, **not in the Michel catalogue**; the owner has none of them.
  **The owner collects sets and blocks, no sheets** (22 Dec 2026): most issues are sheets of the same stamp,
  so the row is the single stamp / pair and the nominal is per stamp: 2018 6.50/5; 2020 1.77; 2022 2 x 1.16;
  Paris 2.88 (derived from the tariff); Goal! 8.15/5. Blocks: Rio 5 x 1.35; Iconic 5 x 1.96 (derived);
  Euro 2020 11.10 (two different stamps; not known if Michel calls it a block). Rows with an
  empty `michel` are ignored until the owner fills in the number; 5063 (Tokyo): 2.13 = World rate of 2021,
  accepted by the owner, not confirmed by a source.
- **Adding rows from the owner's Michel photos** (the owner's own catalogue pages):
  michel_price = the `**` value (set price for sets), title = Football / Olympic Games, max_price
  empty (rule above), wanted = yes, blocks as `Block N`, **no Kleinbogen rows**, Europe only.
  **Always show a preview table first** (country, numbers, prices, computed max) and ask when the
  page header (country / Michel section) is not visible. Then update the expected rows in
  `tests/test_project.py`.
- Do not extract whole catalogues (copyright; public repo). The owner once uploaded an "unlocked"
  Michel PDF — extracting it was declined.

---

## 5a. The owner's collection (`data/collection/my_collection.csv`)

What the owner HAS, worldwide, read from photos of the albums. **No job uses it yet**; it is prepared for §5b.
`;`-separated, plain ASCII text, 156 rows on 22 Dec 2026 (137 Olympics, 17 Sport, 2 Football).
**It is in the public repo at the owner's request, so anyone can see it.**

| column | meaning |
|---|---|
| `country` | English name (`Germany (Bund)`, `USSR`, `Central African Republic`), **not** the key of `config/countries.json` (`belgien`) and not in that file for most countries: a job needs a mapping |
| `michel` | `189-196`, `622`, `3193-3195 Zf`, `Block 33`; always readable by `wantlist.parse_michel`. always the FULL set, also when stamps are missing. **Empty = number not found yet** (17 rows) |
| `variant` | letter of the Michel number: `A`, `B`, `a`, `II A`; empty = none known. Kept apart because `parse_michel` cannot read `189-196 A` or `Block 33 A` |
| `year` | year of issue |
| `title` | event; blocks without a number start with `Block` |
| `theme` | `Olympics`, `Football` or `Sport` |
| `stamps` | stamps the owner has of that set (block = 1) |
| `perforation` | `perforated` / `imperforate`; A and B are separate rows |
| `complete` | `no` = stamps of the set are missing (8 rows) |
| `check` | `yes` = number or year is uncertain (19 rows) |
| `note` | what is missing or uncertain, other catalogue numbers, "owned as sheet" |

- `tests/test_project.py::test_collection_list_can_be_used_by_a_job` checks every row.
- The numbers come from dealer listings, Colnect and the owner's album labels, **not from the Michel
  catalogue**. Confirmed by the owner: Italy 1198-1200, both Dominican Republic sets, Albania 823-826.
  An Italian war veterans stamp was left out at the owner's request.
- It is separate from `data/owned/` (used by `newer`): a set added here is **not** hidden by `newer`.
- Two rows can have the same number and variant (Mauritania 680-683 B: stamps, and four single blocks).
- **Adding rows from photos:** read every stamp (country, values, perforated or not), compare with the rows
  already there (pages get photographed twice), find the number by web search (extended mode; stamp sites
  themselves cannot be opened from the cloud session), check that the range length equals the number of stamps.
  Take numbers from results, never from memory. Not found: leave `michel` empty. Unsure: `check` = `yes`.
  Then show a table with sources, what is incomplete and what needs a look.
- Still open for the owner: Hungary 1980 medal block (album label says Block 130 A, found: 145 A);
  Central African Rep. Los Angeles set (852-857 or 961-966).

---

## 5b. Next job (idea, not built): Olympic stamps until 1974 missing from the collection

Owner's words: "a job that is going for olympic stamps until 1974 and give me all the sets that are not in my
list". The collection has 25 Olympic rows issued up to 1974, from 11 countries; 3 of them are incomplete sets.

**Ask before building:**
1. (A) search eBay for offers of Olympic sets until 1974 and leave out the owned ones, or (B) list every
   set that exists and is missing? B needs a complete list of all issues: none is in the repo, and
   copying one from the Michel catalogue is out (copyright, public repo).
2. Max price per set?
3. Which countries: all, or without the mass-issue countries (`theme_rules.excluded_countries`)? Some
   owned sets are from such countries (Ajman).
4. Owning the perforated set (A): is the imperforate one (B) still wanted, and the other way round?
5. Does an incomplete set (`complete` = `no`) count as owned or as missing?
6. Workflow time (the four jobs run at 09:05 / 09:20 / 09:35 / 09:50) and e-mail limit per run?

**Facts for the design (if A):**
- Category 162069 (Olympic Games motifs) is already searched by `motifs`; that job has no year limit, so the
  same listing can be in both e-mails.
- `newer.py` has the parts needed: `read_title` (year + Michel numbers), `is_owned`, `year_queries`; it only
  looks at years AFTER a limit and at one country per category.
- **Michel numbers repeat in every country.** In a worldwide category the country must be read from the title
  before comparing, in German and English (Rumänien / Romania, UdSSR / Sowjetunion / USSR). `newer` never
  needed this: its category gives the country.
- Titles without a country or a Michel number cannot be compared: a "please check" section, as in `newer`.
- Rows with an empty `michel` can only be compared by country, year and theme. All 17 are from 1979 or later,
  so they don't matter for a job until 1974.
- Compare `variant` separately (question 4); titles often leave the letter out.
- Read the file with `utf-8-sig`, and never commit it from a workflow (a test checks that).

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
| `data/collection/my_collection.csv` | what the owner has, from album photos (read only, not used by a job yet) |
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

## 7. History and open points

- eBay works: keys accepted; categories 47169, 139790, 162069, 4742 return results; category-only
  and OR searches work as documented. First real run (old search setup) found Romania 3, Motifs 100.
- **E-mail works** since the evening of 19 Dec 2026 (runs log `ok`, matches are marked as sent).
- First `newer` run (21 Dec 2026): 0 matches; one search read only the newest 2,000 of about 32,600
  Belgian listings, so it now searches per year and logs why listings are left out (`result:`). Second run: 835 listings read, 14 matches, but all themes;
  the owner wants football and Olympics only, so a theme filter was added.
- **Not verified:** a word plus an OR group in one query (`Bosnien (postfrisch, …)`) — check the
  first run's log for the Bosnia search; Bosnia in Europe can also return Serbian Republic /
  Croatian post (Mostar) listings with other Michel numbers (possible false matches; the e-mail
  shows the title).
- **Known limit:** the first run reads at most 10 pages × 200 newest listings per search (offset
  limit of the Browse API around 10,000 — not verified). For `romania` and `motifs`, older listings beyond
  that are never checked. `wanted` searches each new row once by its number in all listings online.
- The last full zip reset the state files (harmless then: nothing had been sent); never again.
- eBay developer account: production keyset needs the marketplace account-deletion exemption
  (no eBay user data stored).

---

## 8. Tests and mutation check

- `python -m pytest tests -q` — 196 tests. `tests/conftest.py` fails any test that uses the network
  (HTTP or SMTP) and redirects every state file `data/catalogue` and `data/owned` to a temp folder.
- Matching tests use invented titles in ebay.at style; replace with real seller titles over time.
- Mutation check used in the build session (78 mutations on 22 Dec 2026, all caught): a script with a list of
  `(file, old text, new text)` tuples; for each it replaces the text once (must occur exactly once),
  runs `pytest -x -q`, expects a failure, restores the file. Write a new one for new rules; it is
  not in the repo.

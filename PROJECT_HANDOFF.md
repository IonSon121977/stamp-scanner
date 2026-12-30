# stamp-scanner — handoff for a new Claude Code session

Read this whole file before doing anything. Rewritten 22 Dec 2026.
Contains no private data (no e-mail addresses, passwords or API keys). Start with §0, then §1.

---

## 0. Where things stand (28 Dec 2026)

- **Only `romania` (09:05) and `stickers` (09:40) are scheduled.** **All other jobs run on request only** (owner, 24 Dec 2026): their `schedule` is commented
  out, "Run workflow" starts them. To schedule one again: remove the `# ` in the workflow file (and update `ON_REQUEST` in
  `tests/test_project.py`). Do not start more than two at once: GitHub keeps one waiting run per concurrency group and cancels it for a newer one.
- **Last confirmed upload:** 29 Dec 2026, everything up to the job `romania_delcampe` (§5i), which the owner ran: "worked good". The next zips hold only what changed after that.
- **Built 29 Dec 2026, uploaded and run by the owner:** job `stickers`: prices for single players, new lot limits, albums, lots of Euro 88 / Euro 92 / USA 94 (§5f).
- **Fix, zip delivered 29 Dec 2026:** "BALTACHA N. 244 album CALCIATORI EURO 88 ... CON VELINA" was shown as an album (`_ONE_STICKER` in `sticker_more.py`), and "Mexico 86 ... Album Stickers BULGARIA team
  Pro Recovered" too: recovered stickers, "Album Stickers", or a team other than the host without a word about the state of the album are no albums.
- **Built 28 Dec 2026 after the first run on eBay, zip delivered:** three wrong matches the owner found ("Block 4+1", "Block 7 Werte", "... MNH OG Block 10"): quantities and values are no block numbers (all jobs), and column `year` in `romania.csv` (one year of tolerance).
- **Built 28 Dec 2026, zip delivered (with the fix above):** job `romania_delcampe` (§5i). Not run on GitHub yet.
- **Built 26 Dec 2026, zip delivered:** job `football_delcampe` (§5h), "Colombia" added for the football jobs (§5c), "obliteré" for the Delcampe jobs.
- **In progress:** the owner is loading album photos into `data/collection/my_collection.csv` (§5a).
- **Job `olympic` (§5b):** first real run on 23 Dec 2026: 37,477 listings, 761 matches, no errors, e-mail sent.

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

**GitHub Actions workflows — one per job, as the owner asked; `romania` once a day, the others on request** — search
**ebay.at** with the official
**eBay Browse API** and e-mails links to new listings that match. No match → no e-mail. Every run
is shown on a dashboard (GitHub Pages, `docs/`). Public repo. Built like the owner's
Portfolio-Manager (scripts + JSON state in the repo + SMTP e-mail + GitHub Secrets).

**Do not scrape** eBay (its User Agreement forbids it) or other sites. **One exception, approved by the owner on 23 Dec 2026:**
the public WWF category of delcampe.net (§5e). Delcampe's API is for a seller's own items only (paid API Pass), it cannot
search the offers of others.

---

## 3. Jobs (`config/scanner.json`) — one workflow each

| job | type | searches | e-mails |
|---|---|---|---|
| `romania` | `wantlist` | category **47169** (Briefmarken aus Rumänien) + `(postfrisch, MNH, mint, ungebraucht, Falz)` | exact sets from `data/wantlist/romania.csv`, ≤ max price |
| `motifs` | `theme` | **139790** (Fußball motifs) and **162069** (Olympic Games motifs), each + `(postfrisch, MNH, mint, ungebraucht)` | mint sets ≤ 5 €, no lots, no mass-issue countries, 50 cheapest per theme, Olympics first |
| `wanted` | `catalogue_wanted` | per country with wanted rows: the country's own category (`config/countries.json` `category_id`) + the mint words; optional extra word (`search`) | exact wanted sets of that country, ≤ max price; a new row (or changed max price) is searched once by its number in all listings online |
| `newer` | `newer` | category of each country with `after_year` in `config/countries.json` + one search per later year (`2016 (postfrisch, …)`) | **football and Olympic** mint sets (theme word in the title; owner's choice, not all sports) issued after that year, ≤ 5 €, except the owner's owned sets (`data/owned/<country>.csv`); `scripts/sslib/newer.py` |
| `olympic` | `sets` | category **260** (all stamps), `Olympia (postfrisch, …)` and 6 more Olympic words | exact sets of `data/olympic/europe.csv` the owner does not have, ≤ max price; sets without a price ≤ 5 € with the Michel price they need (§5b) |
| `football` | `sets` | category **260**, `Fußball (postfrisch, …)` and 10 more football words | exact sets of `data/football/world.csv` the owner does not have; ≤ max price and never over 6 € (§5c) |
| `wwf` | `sets` | category **260**, `WWF (postfrisch, …)` | sets of `data/wwf/wwf.csv`, ≤ 25 % of the list price (at least 1 €); rows without a number by country + year (§5d) |
| `wwf_delcampe` | `delcampe` | **delcampe.net**, category W.W.F. > Unused stamps, read page by page (no eBay) | the 3 cheapest offers of each set of `data/wwf/wwf.csv`, same max prices (§5e). Runs only when named in `JOB` |
| `olympic_delcampe` | `delcampe_olympic` | **delcampe.net**, one category for each Olympic Games (no eBay) | sets of `data/olympic/europe.csv`, by years, one seller, or everything new (§5g). On request; runs only when named in `JOB` |
| `football_delcampe` | `delcampe_football` | **delcampe.net**, one category for each World Cup and the general football ones (no eBay) | sets of `data/football/world.csv`, as `olympic_delcampe`, never over 6 € (§5h). On request; runs only when named in `JOB` |
| `romania_delcampe` | `delcampe_romania` | **delcampe.net**, 11 Romania categories (no eBay) | sets of `data/wantlist/romania.csv`, same max prices (§5i). On request; runs only when named in `JOB` |
| `stickers` | `stickers` | **ebay.at 9831** and **ebay.it 141755** (located in Italy), 24 searches each, all offers online every day | missing Panini stickers of `data/stickers/panini.csv` (§5f). Daily; runs only when named in `JOB` |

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

- `data/wantlist/romania.csv` — 178 rows, made on 28 Dec 2026 from the owner's Excel (3 sheets) **and corrected: do not import the Excel again**, it would bring back
  typing mistakes and drop the sets since 2011 (its third sheet has no Michel numbers, only Romfilatelia "LP" numbers). Edit the CSV. Facts:
  - Sheet 1 (94 rows) and 2 (32): the owner's max prices. Corrected: 1840-1841, 3083-3102 (was 3983-3102), 3933-3938. Left out, no usable number: Osaka block, UTC congress, `KB 4x2638`.
  - Sheet 3 (2011-2022, 50 sets): `nominal_ron` = face value, max price = the owner's EUR value (17 % of the RON value, at least 1 €). Numbers: romaniastamps.com up to 2015,
    later ones from dealers and eBay titles. Column `check`: 7 numbers worked out from the sets before and after them, Block 607 and 3083-3102 not confirmed; the e-mail shows it.
  - Left out: the 8 sheets of 8 stamps (owner does not want them); LP 2386 Order of Malta 2022 (number not found, between 8088 and 8092). Of LP 2396a only the four stamps are in the list, the number of the block is not known.
  - `Block 624` and `Block 896` have two types: one row for one of them (half the price), one for both (`I+II` must be in the title).
  - LP 2035, 2044a, 2046a: the owner's RON values look like shop prices (face values 21.90, 14.50, 14.50).
- **Auctions** (owner, 28 Dec 2026): `"auctions": true` in the config, only `romania`. eBay's documentation: without the filter `buyingOptions` only offers with a fixed price are returned.
  The current bid counts; an auction is e-mailed once.
- **Year check** (28 Dec 2026): column `year`, from the year headings of the owner's Excel; compared with about 18,000 Delcampe titles: 72 rows seen, all right within one year.
  A title with only "Block 10", without Michel and without a year, is left out (owner, 28 Dec 2026; `only_block`).
- **After a change** of a number or max price in the list, the next run looks at everything online once (`wantlist_job`, key in `runs.json`), at most the newest 10,000
  listings; the e-mail and the log say NOT COMPLETE when eBay has more.
- The importer, for other lists: `python scripts/import_wantlist.py LIST.xls --country NAME` (replaces the file completely;
  the sample Excel is `tests/fixtures/romania_sample.xls`; the tests use that Excel, not the CSV).
- `data/catalogue/<country>.csv` — columns `michel;year;title;price;michel_price;max_price;wanted`
  (**always fill in `year` when adding rows**, the owner asked for it; look it up if not on the page)
  (`price` is unused). The owner edits them on GitHub. Current: `belgien.csv` (2814, Block 70),
  `bosnien.csv` (446-447, 459, main Bosnia section). `tests/test_project.py` checks that they can be read.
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
  page header (country / Michel section) is not visible. No test needs to be changed for new rows.
- Belgium 4979 (Tokyo 2020, Team Belgium) and four collection numbers (Albania Block 152, Belarus 64-68, Moldova
  803-804, Portugal 2455-2458) come from V. E. Afanasyev's free Olympic catalogue (22 Dec 2026), not from Michel.
- Do not extract whole catalogues (copyright; public repo). The owner once uploaded an "unlocked"
  Michel PDF — extracting it was declined.

---

## 5a. The owner's collection (`data/collection/my_collection.csv`)

What the owner HAS, worldwide, read from photos of the albums. The jobs `olympic` (§5b) and `football` (§5c) read it.
`;`-separated, plain ASCII text, 310 rows on 23 Dec 2026 (198 Olympics, 95 Football, 17 Sport).
**It is in the public repo at the owner's request, so anyone can see it.**

| column | meaning |
|---|---|
| `country` | English name (`Germany (Bund)`, `USSR`, `Central African Republic`), **not** the key of `config/countries.json` (`belgien`) and not in that file for most countries: a job needs a mapping |
| `michel` | `189-196`, `622`, `3193-3195 Zf`, `Block 33`; always readable by `wantlist.parse_michel`. always the FULL set, also when stamps are missing. **Empty = number not found yet**, or not readable (`Block A 49`) (30 rows) |
| `variant` | letter of the Michel number: `A`, `B`, `a`, `II A`; empty = none known. Kept apart because `parse_michel` cannot read `189-196 A` or `Block 33 A` |
| `year` | year of issue |
| `title` | event; blocks without a number start with `Block` |
| `theme` | `Olympics`, `Football` or `Sport` |
| `stamps` | stamps the owner has of that set (block = 1) |
| `perforation` | `perforated` / `imperforate`; A and B are separate rows |
| `complete` | `no` = stamps of the set are missing (10 rows) |
| `check` | `yes` = number, year or price is uncertain (38 rows) |
| `price_eur` | price found while looking the set up, for mint stamps in this perforation, `12.80`; empty = none found. **Mostly a dealer's asking price, not the Michel value** (see `price_from`). No job uses it. Filled for 169 of 310 rows (23 Dec 2026): 42 of the 92 football rows added last, 127 of the 218 before them. The owner stopped the lookup there: do not go on with `briefmarkenjansen.com` (one page a minute, too slow for the owner); `freestampcatalogue.com` asks for a human check, `laribum.de` forbids automated reading |
| `price_from` | the shop: `kosel.com`, `freestampcatalogue.com`, `briefmarkenjansen.com`, `laribum.de` (the last one read only in search results, not on the shop's page). Football rows also: `Michel catalogue` (price of the want list `world.csv`), `album label` (written by the owner on the album page), `ebay.de` (Michel value named by a seller) |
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
- Answered by the owner on 22 Dec 2026: has both Hungary Block 130 A (1978 Football World Cup, per a dealer
  listing) and 145 A, and both Central African Rep. Los Angeles sets (852-857 and 961-966).

---

## 5b. Job `olympic`: Olympic sets of Europe the owner does not have (built 22 Dec 2026)

- **List** `data/olympic/europe.csv` (owner's file, read only), 1,069 rows since the owner's own edit of 22 Dec 2026
  (some countries and sets taken off on purpose, many real Michel prices typed in: do not add them back), `;`-separated:
  `wanted;country;year;michel;imperforate;title;type;stamps;nominal_eur;michel_price;price_from;max_price;check`.
  Country names are those of `my_collection.csv`. `price_from` empty = a Michel price typed in by the owner.
- **Left out:** everything in `data/collection/my_collection.csv`, checked in every run (same country, number and
  version). Owning the perforated set does not hide the imperforate one, nor the other way round (owner's answer).
  A row of the collection counts as owned even with `complete` = `no`. Romania and Belgium are left out (owner).
- **Sources:** issues, dates, numbers and nominals from V. E. Afanasyev's free Olympic catalogue (volumes 4-1, 4-2, Nov
  2023), read by script: it has mistakes. Not in it: issues after 2023 (**Paris 2024, Milan 2026**).
  Prices: **shop prices** for mint sets, used as "Michel price" at the owner's request (kosel.com first, then
  freestampcatalogue.com, read once on 22 Dec 2026). Imperforate sets were added from freestampcatalogue.com.
- **Max price** (owner's rule, 22 Dec 2026): `max_price`; else 80 % of `nominal_eur`; else 80 % of a price from
  freestampcatalogue.com (`shop_shares` in the config); else the Michel rule of section 4, also for kosel.com prices
  (25 %; under 2 EUR the full price); never under 1 EUR. No price at all (95 rows): sent up to 5 EUR with "good if Michel is X € or more" (owner's choice).
- **Search:** category **260** (all stamps), one search per Olympic word + the mint words. Not 4742: Germany, Austria and
  Switzerland are beside Europe on eBay, not inside it. First run and after a change of the list: everything online
  (at most 10,000 per word, `max_pages` 50); else new listings only. A set added to the collection starts no full search.
- **Country** of a listing: title, else the category names eBay sends (`categories[].categoryName`), with
  `config/olympic_countries.json`. Worked in the first real run (23 Dec 2026). To check again: the log line "eBay categories of the
  unclear ones" after the first run, and add names to the file when needed.
- 6 rows have a number that cannot be searched (`540YII`, `Block 467A-B`, ...); they are only counted.
- Listings without a Michel number or without an Olympic word in the title are missed.
- Rows imperforate without a letter exist only imperforate: since 23 Dec 2026 the title need not say it (bug: 11 rows were missed).
- Later, not asked for yet: other continents, with an editable list of the mass-issue countries.

## 5c. Job `football`: football sets worldwide the owner does not have (built 23 Dec 2026)

- **List** `data/football/world.csv`, same columns as §5b, 300 rows, 33 countries, most of them typed from 40 photos of the owner's Michel
  football catalogue (Aden to Aruba, and part of Jamaica to Liechtenstein). `michel_price` = the `**` set price. 25 % rule, no price: up to 5 EUR (owner: "same logic").
- **Football only** (owner, 23 Dec 2026): the title of the series decides, not the picture. No Olympic Games, Spartakiade,
  sport games, definitives. "European Championships" (Albania 1963) counts as football.
- **Removed by the owner** (23 Dec 2026): 50 rows in the owner's own edit, then Aden and all of Africa. Do not add them back.
- **Added 23 Dec 2026:** 46 sets of 2011 and later of Germany, Italy, France, Belgium, Portugal, Great Britain and the Czech Republic.
  Numbers from dealers (kosel.com, briefmarkenwelt-geier.de) or sellers, not from Michel (column `check`). Not complete, no number
  found: GB Football Heroes 2013 and clubs 2026, Germany World Cup 2026, Italy Milan 2011 and 2022, Belgium World Cup 2014, Czech
  Masopust 2021. Sporthilfe sets that are only partly football are left out. Paraguay: the owner does not want it for now.
- **Price rules** (owner, 23 Dec 2026): 80 % of a face value in EUR; 25 % of a Michel or kosel.com price; **60 %** of any other
  shop's price (`shop_shares`, key `other`). **Listings over 6 EUR are never e-mailed** (`email_max_eur`). Job `olympic`: unchanged.
- **Pages not photographed yet:** 10-11 (Egypt), 16-17 (Ajman), 32-33 (Algeria, Andorra), 36-42 (after Angola). Cut off, not in
  the list: Ajman 586 ff. (1970), Manama footballers 1972 and coin overprints 1970, Aden Kathiri overprint 1966, Egypt 2478-2482.
- **Second part (pages 270-345):** photographed 270-271, the Japan pages up to 279, 280-281, 288-291, 307 (right), 308-311, 334-337, 340-345 and one page each of
  Kazakhstan (301-302) and Liechtenstein. Everything else between 52 and 345 and after Liechtenstein is not photographed yet. Cut off,
  not in the list: Kenya 1978 ff., the country above Kazakhstan (Block 45), Libya, Liechtenstein 1998 and later.
- Comoros 478-484 exist with silver (`a`) and red (`b`) overprint: only the silver price is used, titles rarely say which.
- Two hosts of one Cup (2002, 2000, 2008, 2012) are both read as hosts (`_CO_HOSTS`).
- **Collection:** the owner's football stamps (20 album photos, 23 Dec 2026) are in `my_collection.csv`; 1 set of this list (Yemen North 504A-511A) is left out because of them. More photos go there too, not here.
- Same code as `olympic` (`setlist.py`, job type `sets`), but the country is read by `country_of_worldwide`
  (`countries.py`): host countries of a World Cup are not the issuer. Names: `config/football_countries.json` + the Olympic file.
  The mass-issue countries of `theme_rules` are left out unless the list has them (Ajman, Manama).
- Ajman / Manama blocks: A and B do not always mean perforated / imperforate (embossed or printed perforation).
- First real run 23 Dec 2026: 33,882 listings, 31 matches.
- **Bug until 26 Dec 2026:** "Colombia" was not in `config/football_countries.json` (only Kolumbien / Colombie), 12 sets could be missed. `full_search` in the config of the
  job was added so that the next run looks at everything online once more; another text there does the same again.

## 5d. Job `wwf`: WWF sets the owner does not have (built 23 Dec 2026)

- **List** `data/wwf/wwf.csv`, **180 rows**: only the sets the owner is missing, from the owner's Excel (539 rows 1983-2014).
  Own file on the owner's wish. Columns as in §5b. In the Excel **"T" = owned as a set, "MS" = owned as a mini sheet, "il am" = owned; no mark = missing**
  (corrected by the owner, 23 Dec 2026: before that, T and MS had been read as the kind of set and 539 rows were searched). The remarks below about
  numbers and prices were made on the longer list, some of those sets are not in it any more.
- **Max price** (owner): 25 % of the price, at least 1 EUR, also under 2 EUR (`price_share`; the other lists use the full price there).
  No price (5 rows): up to 5 EUR. No 6 EUR limit. Prices are the owner's, `price_from` = `WWF list`.
- **27 rows have no Michel number**, 16 more have a `?` (mostly 2008-2013): matched by country + exactly one year in the title, the year of issue + a WWF
  word (`match_by_year`, `title_words`; owner agreed). Own section in the e-mail, "check the set". Rows with a number need the number in the title.
- `type` = `sheet`: titles with Kleinbogen / sheet words are accepted too, for all other rows they are left out.
- Read differently from the Excel (column `check`): Nicaragua 2627-2630, Kyrgyzstan 750-753 (owner agreed).
- **Checked with dealers** (23 Dec 2026): the owner's prices are typically 1.33 x freestampcatalogue.de (240 sets) and 1.5 x
  briefmarken-versand-welt.de (40 sets); not checked in Michel, prices left as they are. 257 numbers confirmed there.
- **Numbers checked with a second source** (23 Dec 2026): 24 numbers had been corrected or added from freestampcatalogue.de. 19 confirmed
  elsewhere; Azerbaijan 2005 and Dominica 2005 went back to the owner's numbers, Northern Cyprus 2010 became 684-687; Malawi 2009 is
  disputed (819-822 or 814-817, so it has a `?`), Indonesia 2010 has one source only. Sources in column `check`; not checked in Michel.
  A `?` behind the number: found by the number **or** by country + year. At least 5 wrong numbers in the Excel were Stanley Gibbons
  numbers. birdtheme.org lists Michel and SG side by side (birds only); freestampcatalogue.de stops automatic reading after about 30 pages.
- **All bird sets compared with birdtheme.org** (23 Dec 2026): Antigua 2009 and Iran 2007 corrected, 21 missing numbers added with a `?`.
  Four Excel numbers were Scott numbers ("--2039", "678 a-d", "3654 a-d", "1482a-d"): Togo 2006, St. Kitts 2007, Grenada 2007, Turks and
  Caicos 2007 corrected. "Netherlands 1992, Antilles White-tailed Deer" is now Netherlands Antilles.
- **Two rows for three sets** (owner agreed): Falkland Islands 1991, Solomon Islands 1993 and St. Helena 1993 are part of a longer Michel
  set, so the full set (538-543, 835-840, 597-602) has a row of its own, same price.
- **Country names:** `config/wwf_countries.json` on top of the football and Olympic files; no host countries here. Mass-issue
  countries stay in (they are in the owner's list). `Kongo` without more = both Congos. Petite Martinique = Grenada Grenadines.
- First real run 24 Dec 2026: 9,987 listings, 48 matches.

---

## 5e. Job `wwf_delcampe`: the same list on Delcampe (built 23 Dec 2026)

- **Owner's wish:** the 3 cheapest offers of each set, whatever catalogue the seller uses; "search for year and country and be sure it
  is WWF". Separate e-mail, one block per set, new offers only. `scripts/sslib/delcampe.py` reads, `offers.py` matches.
- **Rules for reading, keep them:** robots.txt allows category pages and forbids the search pages (read again in every run); own honest
  User-Agent, no login, 5 s between pages, only when the owner starts it, cheapest first and stop above the highest max price (about 40 pages of 240).
  Delcampe shows only the first 10,000 offers of a list (empty page after that); sorted by price that was 18.80 EUR on 23 Dec 2026. 401 / 403 / 429 or a page without offers = stop at once, never work around a
  block. Delcampe's charter does not name programs, but 12.1 asks for written permission for use beyond the normal functions; the
  owner was told and decided to build it. If Delcampe blocks or objects, drop the job.
- **Prices:** Delcampe shows the currency of the visitor's country (dollars for GitHub). Converted with the ECB's daily rates
  (free, official); 1.5 % tolerance at the max price because Delcampe's rate differs a little.
- **Matching:** see the head of `offers.py`. Michel number exact, else country + exactly one year. Yvert / Scott / SG numbers are not
  compared, only the count of stamps in their range. Another Michel number = left out, unless the row's own number has a `?` or is empty.
- An offer with neither a Michel number nor "WWF" in the title counts only when the set has no surer offer, and the e-mail says so.
- Offers still online stay in `data/sent_items.json`, so an old offer is never "new" again. A lower price for the same offer is not e-mailed again.
- **"Send everything again"** (checkbox at Run workflow, `SEND_AGAIN=1`, only this job): e-mails all matches of this run; the list of
  e-mailed offers is kept, so the next normal run sends only new ones.
- Box "Only this seller" (owner, 25 Dec 2026; `delcampe_seller.py`, env `SELLER`): link of an offer, shop or member. The number of the member is read from
  that page, then the WWF category is read with the site's own filter `seller_ids[]` (robots.txt allows it; it forbids only the search pages). The page must have the
  filter box with that number, else stop. Over the max price = marked; no state is saved. Tried on the real site 25 Dec 2026.
- Words in many languages: `config/scanner.json` (job `wwf_delcampe`); country names: `config/delcampe_countries.json` (not used by eBay jobs).
- **Tried on the real site** (23 Dec 2026, from the build session, not from GitHub): 41 pages, 9,840 offers, no block, 261 matches,
  176 rows for 88 of the 180 rows of the list (first e-mail; later ones only have what is new). 70 rows do not say that the set is complete.
  Titles without a year or Michel number are not found. **Delcampe let GitHub's server in** on 23 Dec 2026 (owner's run with the old list: 862 matches).

---

## 5f. Job `stickers`: missing Panini stickers (built 24 Dec 2026)

`scripts/sslib/stickers.py` (titles), `sticker_job.py` (search, prices), `config/stickers.json` (sites, searches, limits, words), `data/stickers/panini.csv`.
**Owner's rules, 24 Dec 2026** (ask before changing):
- Euro 84, Mexico 86, Italia 90; daily on ebay.at and ebay.it; categories from the owner's links.
- Max per sticker: normal under 5 / 3 / 2.50 €; badges 10 €; important players 7 € (column `important`); lots with known numbers 4 / 2.50 / 2.50 € per
  sticker **the owner misses**; lots without numbers 2 / 1.90 / 1.20 € per sticker (owner, 29 Dec 2026; 1.50 before). Shipping is not counted.
- No "choose your sticker" offers. Only unused with back; not said in the title = shown as "BACK UNCLEAR".

Facts: the list comes from the owner's album photos (have / missing) and the ahenning.de checklists (names; clear spelling mistakes corrected; names of
stickers the owner has may still contain some). Euro 84 posters 9-17: names from listings, less certain. 258 / 427 / 448 stickers; other editions
(for example 345 stickers for Italia 90) have other numbers: the name check catches them only when a name is in the title.
- **Since 29 Dec 2026** (owner; `sticker_more.py`, settings `player_max_eur` and `more`): own prices for Platini, Maradona, Hagi (in the config, not in the owner's list); albums
  Euro 84, Mexico 86, Euro 88, Italia 90, Euro 92 up to 40 € (empty or partly filled, complete ones left out), WM 1974 under 150 € in any state; lots of Euro 88, Euro 92, USA 94 up to
  1.40 € per sticker without a list (the owner may upload one later: then add it like the three albums). Albums are searched without a category. The box "Only this seller" does not use these rules.
- "100 Sticker Konvolut": the German plural counts as a quantity only with a lot word, alone it may be sticker no. 100.
- The owner dropped the idea of grouping Delcampe offers by seller (29 Dec 2026): opening each offer takes too long.
- Every run reads all offers (no cutoff), so lower prices are seen; `sent_items.json` keeps offers out that were e-mailed, as long as they are online.
- The filter `buyingOptions` asks for auctions too. **The other eBay jobs do not send it; eBay then leaves out auctions without a fixed price** (its documentation, 28 Dec 2026), except `romania` since 28 Dec 2026.
- First real run 24 Dec 2026: 14,501 offers, 604 matches, no error: categories, filters and description call work. The owner found 4 wrong ones from the
  "France 84" and "Euro 84" searches. Now Euro / EM / Europei must stand at the year, another tournament's year leaves the offer out, card brands and
  autographs are excluded, titles with only a number have their own section, `max_pages` is 50 (one search had 5,670 offers).
- Box "Only this seller" (owner, 24 Dec 2026; `sticker_seller.py`, env `SELLER`): both sites, one search per album (`seller_query`), all categories, any location, everything the owner misses,
  over the limit = marked; no state is saved. The box takes the link of an offer (the
  API tells its seller), an eBay name, or a shop in `shops`. A shop name is often not the eBay name: eBay then ignored the filter and returned everybody's
  offers (24 Dec 2026), so one page is read first; name unknown = stop, name sure from an offer = read all and use only this seller.
- **Not verified:** the filter `sellers:{name}` with a right name, `get_item_by_legacy_id`, the shipping header `X-EBAY-C-ENDUSERCTX`, `itemGroupType` / `itemGroupHref` for offers with variations.
- Not found: titles without "Panini", without an album name + year, cities / stadiums / team photos without a number.

---

## 5g. Job `olympic_delcampe` (built 25 Dec 2026)

`scripts/sslib/delcampe_olympic.py`, reading and matching as `wwf_delcampe` (§5e), words from there (`words_from`) plus `more_exclude_words`.
- **Owner's wish:** like WWF on Delcampe: all, one seller, or a time interval ("1946-1960"). "Everything" is started only after short searches by years, and
  must use the last time these years were searched: `docs/data/olympic_delcampe.json` (bot state, never in a zip) has, for each Games, the
  years and time of the searches, and since when each row of the list is known. A Games is covered when every set near it was; then only the site's filter
  `started_days` is used. Written only after the e-mail went out; Games not reached or stopped by an error are not in it.
- Facts (25 Dec 2026): 128,164 offers in 64 categories, 480 per page possible, 14,494 unclassified. The page of all Games shows no offers itself; for one seller
  `.../olympic-games/search?seller_ids[]=` is used (robots.txt allows it, it forbids `/collectables/search`).
- Many sellers offer single stamps of a set: `per_unsure` 1 = only one offer that does not say it is complete, beside the 3 cheapest complete ones.
- The category in the link of an offer tells the Games: used to tell sets of one country and year apart (`narrow_games`).

## 5h. Job `football_delcampe` (built 26 Dec 2026)

Owner: "same way you done it for olympic games". The run is `olympic_job` in `delcampe_olympic.py`; `delcampe_football.py` has the categories, `football_titles.py` the
titles, `docs/data/football_delcampe.json` what was read when (bot state, never in a zip). Plan approved by the owner on 26 Dec 2026, with the 6 € limit.
- Facts (26 Dec 2026): 73,047 offers. Soccer has 23 World Cup categories (addresses `/stamps/soccer-world-cup/1970-mexico/`, only 2026 is in `/stamps/soccer/world-cup/`) and
  9 without a year that are read in every run. "Other & unclassified" has 13,992, only the 10,000 cheapest can be read.
- `number_only`: Ajman, Manama and North Yemen need the number. With country + year alone nearly all matches of a sample were wrong.
- Numbers without "Michel" count when they are exactly those of a set of the list, the year fits and no other catalogue is named (`own_number`); the e-mail says so.
- Hosts are not the issuing country (`hosts` in `country_of_worldwide`). World Cup / European Championship / Copa America: from the title, else from the category.
- A set about a club or person needs its name in the title and wins over sets without a name; "champion" of a country is never a World Cup set.
- **Tried on the real site** (26 Dec 2026, from the build session, approximate exchange rates, years 2006-2018): 28,590 offers in about 8 minutes, no block, about 65 sets of the
  whole list with an offer. "Other & unclassified" was not complete. Left out on purpose: "Croatia Zagreb ..." with the name of a match (77 offers, probably postmarks, not confirmed).
- **Not run on GitHub yet.** The first "everything" run reads about 73,000 offers less the two categories never read.

## 5i. Job `romania_delcampe` (built 28 Dec 2026)

Owner: "the same job for Delcampe", on request. `scripts/sslib/delcampe_romania.py`; categories with their years in the config; words of `wwf_delcampe` (`words_from`), but hinged is fine (`hinged_words`).
`docs/data/romania_delcampe.json` = what was read when, for which list (bot state, never in a zip).
- **Tried on real offers** (28 Dec 2026, from the build session, approximate exchange rates): 48,805 offers on 106 pages in about 15 minutes, no block; 54 of the 178 rows had an offer at or under the
  max price before French titles were left out. Filters `started_days` and `seller_ids[]` (`.../stamps/romania/search`, robots.txt allows it) work.
- About one title in four or five has a Michel number. Country + year is not used: too many sets a year.
- Without the word Michel, French titles were Yvert numbers in 3 of 4 cases ("Roumanie 1972 BL 100 Sauvez Venise"), so they are left out (`_FRENCH`).

## 6. Files

| path | what |
|---|---|
| `scripts/scan.py` | one run: time gate, token, jobs, e-mail, health, run log |
| `scripts/import_wantlist.py` | Excel → `data/wantlist/<country>.csv` |
| `scripts/sslib/` | library, one module per concern, **max 400 lines each (test)**; see `scripts/sslib/README.md` |
| `config/scanner.json` | marketplace, words, theme rules, jobs |
| `config/countries.json` | country key → label, `category_id`, optional `search` word, `after_year`, `after_michel` |
| `data/wantlist/`, `data/catalogue/`, `data/owned/` | the owner's lists (read only) |
| `data/collection/my_collection.csv` | what the owner has, from album photos (read only, used by `olympic`, `football`, `wwf` and `wwf_delcampe`) |
| `data/olympic/europe.csv`, `config/olympic_countries.json` | list and country names of job `olympic` |
| `data/football/world.csv`, `config/football_countries.json` | the same for job `football` |
| `data/wwf/wwf.csv`, `config/wwf_countries.json` | the same for jobs `wwf` and `wwf_delcampe` |
| `data/stickers/panini.csv`, `config/stickers.json` | list and rules of job `stickers` |
| `config/delcampe_countries.json` | French, Italian, Spanish, Dutch ... country names, job `wwf_delcampe` only |
| `data/sent_items.json` | e-mailed item IDs per job (bot state) |
| `docs/index.html` + `docs/data/{runs,health,catalogue}.json` | dashboard + bot state |
| `.github/workflows/scan_romania.yml`, `scan_motifs.yml`, `scan_wanted.yml`, `scan_newer.yml`, `scan_olympic.yml`, `scan_football.yml`, `scan_wwf.yml` | (only romania of these is scheduled, the others on request with their old times commented out) one workflow per job (`JOB=romania/motifs/wanted/newer`), 15 min apart: 09:05 / 09:20 / 09:35 / 09:50 Vienna (crons at :05/:20/:35/:50 07 and 08 UTC; scan.py runs only the first at/after 09:00 Vienna, once a day **per job**); same concurrency group `stamp-scan-state` so they never commit at once; manual run always runs (`FORCE_RUN=1`); checkout with `ref`, so a run that waited has the newest state files; commits only `data/sent_items.json` and `docs/data/` |
| `.github/workflows/scan_wwf_delcampe.yml` | job `wwf_delcampe`: on request, checkbox `send_again` (also in `scan_stickers.yml`); takes about 5 minutes; no eBay secrets |
| `.github/workflows/scan_stickers.yml` | job `stickers`: daily 09:40 Vienna, same pattern as `scan_romania.yml` |
| `.github/workflows/scan_olympic_delcampe.yml` | job `olympic_delcampe`: boxes years, seller, send again; no eBay secrets; up to 140 minutes |
| `.github/workflows/scan_football_delcampe.yml` | job `football_delcampe`: the same boxes and limits |
| `.github/workflows/scan_romania_delcampe.yml` | job `romania_delcampe`: boxes seller, send again; no eBay secrets; up to 60 minutes |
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
- **"never hinged" fixed** (23 Dec 2026): the eBay jobs other than `romania` threw out "mint never hinged", "ohne Falz" and "falzlos" as
  hinged. `matching.used_re` now reads them as unused; `tests/test_never_hinged.py`. Listings skipped before are not searched again.
- **Not verified:** a word plus an OR group in one query (`Bosnien (postfrisch, …)`) — check the
  first run's log for the Bosnia search; Bosnia in Europe can also return Serbian Republic /
  Croatian post (Mostar) listings with other Michel numbers (possible false matches; the e-mail
  shows the title).
- **Known limit:** the first run reads at most 10 pages × 200 newest listings per search (offset
  limit of the Browse API around 10,000 — not verified). For `motifs`, older listings beyond
  that are never checked. `wanted` searches each new row once by its number in all listings online.
- The last full zip reset the state files (harmless then: nothing had been sent); never again.
- eBay developer account: production keyset needs the marketplace account-deletion exemption
  (no eBay user data stored).

---

## 8. Tests and mutation check

- `python -m pytest tests -q` — 1181 tests. **The owner edits the lists by hand: no test may expect a certain price, row or
  number of rows in them** (owner, 23 Dec 2026). Whole runs use the fixed lists in `tests/conftest.py`; the real lists are only
  checked for being readable and for the price rules. `tests/conftest.py` fails any test that uses the network
  (HTTP or SMTP) and redirects every state file `data/catalogue` and `data/owned` to a temp folder.
- Matching tests use invented titles in ebay.at style; replace with real seller titles over time.
- Mutation check used in the build session (78 mutations, and 65 for job `olympic`, on 22 Dec 2026; 107 for `football` and `olympic` together and 92 for `wwf_delcampe` on 23 Dec 2026 and 30 for its seller box, 40 for `romania` and 62 for `romania_delcampe` on 28 Dec 2026, 50 for the albums and lots of `stickers` on 29 Dec 2026, 60 for `olympic_delcampe` on 25 Dec 2026, 89 for `football_delcampe` on 26 Dec 2026; 143 for `stickers` on 24 Dec 2026; all caught): a script with a list of
  `(file, old text, new text)` tuples; for each it replaces the text once (must occur exactly once),
  runs `pytest -x -q`, expects a failure, restores the file. Write a new one for new rules; it is
  not in the repo.

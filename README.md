# stamp-scanner

Searches **ebay.at** (and for WWF sets also **delcampe.net**) and e-mails direct links to new listings. No match, no e-mail.
Every run is shown on the dashboard (GitHub Pages). **One GitHub workflow per job**, each with its
own e-mail, log and "Run workflow" button.
- **Romania runs every day** at 09:05 Vienna time, **Panini stickers** at 09:40 (GitHub often starts them later).
- **All other jobs run only on request:** Actions > the job > Run workflow. They look at everything new since their last run.
- Start at most two at a time: one runs, one waits. GitHub cancels a waiting run when a third one is started.
- To run one every day again, remove the `# ` in front of `schedule:` and the lines under it in `.github/workflows/scan_<job>.yml`.

| job | ebay.at category | what | limit |
|---|---|---|---|
| `romania` | 47169 Briefmarken aus Rumänien, **auctions too** | sets on the Romania want list, at or under their max price | - |
| `motifs` | 139790 Fußball motifs, 162069 Olympic Games motifs | mint sets ≤ 5 €, no mass-issue countries | 50 cheapest per theme |
| `wanted` | each country's own category (`config/countries.json`), one search per country with wanted rows | rows marked wanted in the country lists | - |
| `newer` | category of each country with `after_year` | football and Olympic mint sets issued after that year, minus the ones you own | ≤ 5 € |
| `olympic` | 260 (all stamps) | Olympic sets of Europe you do not have (`data/olympic/europe.csv`) | max price per set; without a price ≤ 5 € |
| `football` | 260 (all stamps) | football sets worldwide you do not have (`data/football/world.csv`) | max price per set, never over 6 € |
| `wwf` | 260 (all stamps) | WWF sets worldwide you do not have (`data/wwf/wwf.csv`) | 25 % of the list price, at least 1 €; without a price ≤ 5 € |
| `wwf_delcampe` | not eBay: delcampe.net, W.W.F. > Unused stamps | the 3 cheapest offers for each set of the same list | the same |
| `olympic_delcampe` | not eBay: delcampe.net, Olympic Games | the 3 cheapest complete offers for each set of `data/olympic/europe.csv`; by years, one seller or everything | as `olympic` |
| `football_delcampe` | not eBay: delcampe.net, Soccer | the same for each set of `data/football/world.csv` | as `football`, never over 6 € |
| `romania_delcampe` | not eBay: delcampe.net, 11 Romania categories | the 3 cheapest offers for each set of the Romania want list | as `romania` |
| `stickers` | ebay.at 9831 Sammelbilder & Sammelsticker, **ebay.it** 141755 Album sportivi e figurine | Panini stickers you miss: Euro 84, Mexico 86, Italia 90 (`data/stickers/panini.csv`) | see below |

Every search asks eBay only for mint listings: the words `(postfrisch, MNH, mint, ungebraucht)`
in one search (eBay reads words in brackets, separated by commas, as "any of"); Romania also
`Falz`. eBay ignores symbols, so a title with only `**` and none of these words is not found.

The jobs only **read** your lists; they never write to them. Each job remembers what it
e-mailed, so a listing found by two jobs is in both e-mails, once each.

Built like Portfolio-Manager: Python scripts run by GitHub Actions, state as JSON in the repo,
e-mail via SMTP, credentials in GitHub Secrets. Uses only the official **eBay Browse API**
(scraping eBay pages is forbidden by eBay's User Agreement). Free: public repo, free eBay
developer account. The one exception is Delcampe's WWF category, see below.

## How a listing matches (job "romania")

1. Searches the Romania stamps category of ebay.at for the mint words, newest first. Only
   listings created since the last successful run are checked (1 hour overlap); listings already
   e-mailed are skipped. **After you change a number or max price in the list**, the next run checks everything online
   once (at most the newest 10,000 listings; the e-mail says NOT COMPLETE when there are more).
2. The title must have a mint word (`**`, `*`, postfrisch, MNH, ungebraucht, Falz, ...) and no
   used / cover word (gestempelt, used, `o`, FDC, Brief, ...). The country is not checked in the
   title: the category decides it.
3. A Michel reference in the title (after `Mi`, `Mi.Nr.`, `MiNr`, `Michel`, `Michel-Nr.`, or
   `Block` / `Bl.`) must be **exactly** the set's range: complete set, no single stamps, no bigger
   lots. Spellings: `303-307`, `303/307`, `303-07`, `303 bis 307`, lists `303-307, 320-328`.
4. Variant letter (X/Y, A/B, x) must be the same; `Kleinbogen` and `Zf` / Zierfeld must be in the
   title exactly when the entry has them; Block entries match only Block references.
   Not a block number: `Block 4+1` (four stamps and a label), `Block 7 Werte`, `Block 4 stamps`, `Block 10 LEI`, unless "Michel" stands before it.
   The year: when the title names years, one must be the row's `year` or one year beside it; else it is another stamp.
   Only `Block 10`, without "Michel" and without a year in the title, is left out: mostly it means ten stamps.
5. Price in EUR (current bid for auctions) at or under the entry's max price. Shipping is ignored. An auction is
   e-mailed once, with the price at that moment: it can still go up.

The e-mail shows title, price, auction / buy-it-now, end time, the link, and **why** it matched
(list entry, **the Michel price from your list** or the nominal value in RON for sets since 2011, max price, the text found in
the title). `CHECK:` = the Michel number of this row is not confirmed: compare the picture.

**Not found:** listings without a Michel number in the title, numbers without a Michel marker
(could be a year or price), titles without a mint word.

## How a listing matches (job "motifs")

Words are in `config/scanner.json` → `theme_rules` (a trailing `*` means "word starts with").
1. Mint: `**`, `*`, postfrisch, MNH, ungebraucht, mint; excluded: Falz / MH / MLH / "mounted mint"
   and the used words.
2. A set: Satz, kompl., Serie, Set, Block / Bl., "4v" / "4 Werte" (2 or more), or a Michel
   range / Block number. Single stamps are not sets.
3. Not a lot: Sammlung, Lot, Konvolut, Posten, Restposten, Partie, Album, Steckkarte. Not a sheet
   (Kleinbogen, Sheet of 5, ...), unless the title also says Block or souvenir sheet; the `wanted` and
   `newer` jobs leave out sheets too.
4. No excluded country in the title (North Korea, Laos, Djibouti, ... see config;
   a general list of mass-issue countries, not an official one). Titles naming no country are kept.
5. Theme: the category decides (Football / Olympics); found in both -> Olympics.
6. Price in EUR (current bid for auctions) ≤ 5 €. Cheapest first, then the limit.

## Country want lists (`data/catalogue/<country>.csv`)

Your own lists, one per European country (file names: `config/countries.json`, e.g.
`belgien.csv`, `bosnien.csv`). Typed in by you, or from photos of your Michel pages.
**The scanner only reads them**; the daily run never changes or commits these files.

| column | meaning |
|---|---|
| `michel` | `2234-2241`, `1738A-1749A`, `Block 54` |
| `year` | year of issue (shown in the e-mail; may be empty) |
| `title` | Football / Olympic Games / ... (shown in the e-mail) |
| `price` | not used by the scanner |
| `michel_price` | catalogue value (** column); for sets in EUR the nominal value |
| `max_price` | your max price |
| `wanted` | `yes` = search for this set (job `wanted`) |

Edit the CSV on GitHub (`;`-separated, `4,50` or `4.50`). A wanted row without `max_price` uses
the Romania rule; a wanted row with neither price is shown as an error on the dashboard.

Each country is searched in **its own ebay.at category** (`category_id` in `config/countries.json`,
the number in the category link, e.g. `ebay.at/b/Briefmarken-aus-Belgien/4744/...`), and a
listing is checked only against the list of the country whose search found it. Known: Romania
47169, Belgium 4744. **Bosnia** has no own category: it is searched in Europe (4742) with the
word "Bosnien" (`"search": "Bosnien"`). A country with wanted rows but no `category_id` is shown
as an error on the dashboard and not searched: add its category link first.
A new row (or a changed max price) is searched once, by its number, in all listings already online;
after that only in listings **new since the last run**. A row without a Michel number is ignored.

## Newer sets (job `newer`, `data/owned/<country>.csv`)

For years your want list does not cover. In `config/countries.json` give the country
`"after_year": 2015` (= the list is complete up to and including 2015) and its `category_id`.
Every football or Olympic mint set (≤ 5 €, no lots, no singles) with a later year in the title is e-mailed, except the
sets in your owned list. The first year in the title counts.
- **You own a set from the e-mail?** Add its Michel number to `data/owned/<country>.csv`
  (`michel;year;title`, only `michel` is needed: `4600-4603`, `Block 250`). It is not sent again,
  whoever sells it. The scanner only reads this file.
- No Michel number in the title: cannot be compared, listed under "please check".
- The title must have a football or Olympics word (`config/scanner.json` → `theme_rules` → `themes`).
- No year in the title: missed, unless you also give `"after_michel": 4500` (the last Michel number
  of that year) and the title has a higher number.
- eBay is searched once per year (`2016 (postfrisch, ...)`). A new country (or changed year) is first
  searched in all listings online (newest 2,000 per year), then only in new ones.
- The log line `result:` counts why listings were left out (too expensive, not a set, ...).

## Olympic sets you do not have (job `olympic`, `data/olympic/europe.csv`)

Looks for the sets of the list that are not in your collection, in all stamps of ebay.at. Add a set to
`data/collection/my_collection.csv` when you have it: it is not searched any more. Perforated and imperforate are
two different sets.
- `wanted`: `no` = do not look for it. `michel_price`: type the real Michel price (and empty `price_from`) when you know
  it, **otherwise 80 % is used instead of 25 %**. `max_price`: your own limit, wins over everything. Leave the other columns as they are.
- Max price: `max_price`; else 80 % of `nominal_eur`; else 80 % of a price from freestampcatalogue.com; else 25 % of
  `michel_price`, also from kosel.com (under 2 €: the full price); at least 1 €.
- No price in the row: listings up to 5 € are sent with "good if Michel is X € or more", in their own section.
- `price_from` = kosel.com or freestampcatalogue.com: a **shop price**, not the Michel value.
- Title without letter = perforated; "B", "ungezähnt", "geschnitten" or "imperf" = imperforate. A row with
  `imperforate` = `yes` and **no letter** exists only imperforate (Albania Block 24): the title need not say it.
- The country must be in the title or in eBay's category name; names: `config/olympic_countries.json`.
- After a change of the list, the next run looks at everything online again.
- Issues after 2023 are not in the list yet. List: facts from V. E. Afanasyev's free Olympic catalogue; it has mistakes.

## Football sets you do not have (job `football`, `data/football/world.csv`)

Same columns and matching as the Olympic list; worldwide. Prices are real Michel prices from your catalogue; the rows of Germany,
Italy, France, Belgium, Portugal, Great Britain and the Czech Republic (2011 and later) have face values or shop prices.
- Max price as in the Olympic list, but **60 %** of the price of every shop except kosel.com (25 %).
- **Only listings up to 6 € are e-mailed**, whatever the set is worth (`email_max_eur` in `config/scanner.json`).
- Football only: the **title of the series** in the catalogue decides, not the picture on the stamp. No Olympic sets.
- Football titles often name the host of the World Cup ("Albanien WM Mexiko 1970"): a country right after WM / EM /
  World Cup, or with only the year of the Cup ("Argentina 78"), is read as the host, not as the country of the stamp.
- New country in the list: add how sellers write it to `config/football_countries.json`.
- `Block A 10 B`, `A 106 A-F 106 A`: a letter in front of the number is part of the Michel number.
- `check`: what was blurry or unclear in the catalogue photo.

## WWF sets you do not have (job `wwf`, `data/wwf/wwf.csv`)

Made from your Excel list (1983-2014): only the sets without a mark, because T, MS and "il am" mean that you have them. Same columns as the football list. The Excel is not read again: edit the CSV.
- Max price: **25 % of `michel_price`, at least 1 €** (also for prices under 2 €). `max_price`, if you fill it in, wins. No price: up to 5 €.
- `michel` empty: found by country + year + "WWF" in the title, in its own section "check the set". Type in the number
  when you know it, then the match is exact. With a `?` behind it (`690-693?`) both ways are used.
- `type`: `set`; `sheet` = mini sheet (none in the list now): the mini sheet and the normal set are both e-mailed; `block`; `single`.
- Maximum cards, phone cards, coins and lots are left out (`exclude_words` in `config/scanner.json`).
- You have a set now: delete the row or set `wanted` to `no`.
- New country in the list: add how sellers write it to `config/wwf_countries.json`.

## The same WWF sets on Delcampe (job `wwf_delcampe`)

Reads Delcampe's public WWF category when you start it (about 40 pages, cheapest first, 5 seconds apart, about 5 minutes) and e-mails, for each set of
`data/wwf/wwf.csv`, the **3 cheapest offers** at or under your max price, cheapest first. After the first run only new ones.
- **Everything again**, for example after a change of the list: tick "Send everything again, also offers already e-mailed" at Run workflow.
- Found by the Michel number, or by country + year when the seller uses Yvert, Scott, Stanley Gibbons or no number.
  The e-mail says which. A different Michel number = left out.
- Left out: used, hinged, first day covers, maximum cards, proofs, lots; imperforate and sheets unless your list has them.
- Many sellers offer single stamps of a set without saying so (0.20 €). The e-mail says when "the title does not say that the
  set is complete"; when none of the three cheapest does, the cheapest one that does is added as a fourth.
- No year and no Michel number in the title: not found. Two different sets of your list from the same country and year: only
  found with a Michel number or the count of stamps in the title.
- Prices are converted to euros with the European Central Bank's rate of the day: a cent or two off. Shipping is not included. For an auction it is the price now.
- If Delcampe blocks the job, it stops at once and the run is marked as an error. It never tries to get around a block.
- **Only one seller:** at Run workflow paste the link of one of the seller's offers, or of the shop, in "Only this seller". One e-mail with every set of your list
  this seller has, also offers e-mailed before; those over your max price are marked. Reads about 4 pages, takes less than a minute; normal runs are not changed by it.
- Number of offers per set: `per_set` in `config/scanner.json`.

## The Olympic sets on Delcampe (job `olympic_delcampe`)

Same list and max prices as the job `olympic`. At Run workflow:
- **Years** (`1946-1960` or `1952`): the sets issued in these years. Reads the Olympic Games from 1 year before to 4 years after them, 5 seconds between two pages.
- **Empty = everything, but only what is new:** of the Games you searched by years before, only the offers added since then. Games that were not
  searched for all sets near them, and "other & unclassified" (about 14,500 offers), are read completely the first time. After 100 minutes the job
  stops, e-mails what it has and says NOT FINISHED: start it again, it goes on from there.
- **Only this seller:** link of an offer or of the shop, as in the WWF job; can be combined with years.
- **Read and send everything again:** forgets nothing, but reads all offers and also e-mails what was e-mailed before.
- A new set in the list or a new max price: its Games are read completely again in the next search of everything. Prices that went down are only seen by a search by years.
- Per set: the 3 cheapest offers that are complete (Michel number, "set", number of stamps), and the cheapest one that does not say so.
- Found by the Michel number, or by country + year of issue. More than one set of your list from this country and year: the category (which Games) decides
  if the title in the list names the city; else only the Michel number or the number of stamps helps.

## The football sets on Delcampe (job `football_delcampe`)

Same list and max prices as the job `football` (nothing over 6 €), same boxes at Run workflow as the Olympic job above. What is different:
- **Years:** reads the World Cups from 1 year before to 4 years after the years of issue. European Championship, clubs, unused stamps and the
  unclassified ones have no year on Delcampe, so they are read in every run. "Used stamps" and "Covers & Documents" are never read.
- Of "Other & unclassified" (about 14,000 offers) Delcampe shows only the 10,000 cheapest: the e-mail then says NOT COMPLETE and up to which price.
- **Ajman, Manama, North Yemen:** only with the number of the set in the title (`number_only` in `config/scanner.json`): they have too many sets of one year.
- "number ... in the title, the catalogue is not named": the number of your list is there, but the seller does not say Michel. Check the picture.
- Sets about a club or a person (Juventus, Mazzola) need the name in the title. "Juventus 2014/15" is read as champion of 2015.

## The Romania list on Delcampe (job `romania_delcampe`)

Same list and max prices as the job `romania`; on request only. It reads the unused stamps of your periods, airmail, blocks and the unclassified ones.
- **First run:** everything, about 15 minutes. **Later runs:** only the offers added since then. After a change of a number or max price in the list: everything once more.
- Per set: the 3 cheapest offers with the Michel number, and the cheapest one that only has the number ("the catalogue is not named: check the picture"; the year must be right).
- With hinge is fine, as on eBay; the e-mail says "with hinge" when the title does. Left out: used, covers, without gum `(*)`, lots, proofs, other catalogues (`YT Bloc 117`).
- **French titles without "Michel"** are left out: they mostly use Yvert numbers. Titles without any number are not found: about three of four on Delcampe.
- **Only this seller** and **Send everything again**: as in the other Delcampe jobs. A price that went down is only seen with "Send everything again".

## Panini stickers (job `stickers`, `data/stickers/panini.csv`)

Every day on ebay.at and ebay.it (there only offers located in Italy). The list has all 1,133 stickers of the three albums.
- **You got a sticker:** set `wanted` to `no`. `important` = `yes`: the higher limit for players. `max_price`: your own limit for this
  sticker, wins over everything. Leave the other columns as they are: names and the stickers you have are used to read the titles.

| max price per sticker | Euro 84 | Mexico 86 | Italia 90 |
|---|---|---|---|
| normal | under 5 € | 3 € | 2.50 € |
| `important` player | 7 € | 7 € | 7 € |
| badge | 10 € | 10 € | 10 € |
| lot, numbers known: price / stickers **you miss** | 4 € | 2.50 € | 2.50 € |
| lot, numbers not known: price / quantity in the title | 2 € | 1.90 € | 1.20 € |
| own price for one player | Platini 20 € | Maradona 70 €, Platini 10 € | Maradona 15 €, Hagi 10 € |

- **Own prices for players:** `player_max_eur` in `config/stickers.json` (album and number). `max_price` in the list wins over it.
- **Albums** (own sections at the end of the e-mail): Euro 84, Mexico 86, Euro 88, Italia 90, Euro 92 up to 40 €, empty or with stickers in them, not the complete ones;
  WM 1974 under 150 €, in any state. The e-mail says what the title tells: empty, not complete, complete, or not said. No reprints, and no single stickers "for the album" (a number like `N. 244`, `velina`, `figurina`, `recovered`, or a team without a word about the state of the album). Searched in all categories.
- **Lots of Euro 88, Euro 92 and USA 94:** up to 1.40 € per sticker, with the quantity in the title. There is no list of what you miss there: check the photo.
  Settings of both: `more` in `config/stickers.json`.
- The title must say "Panini" and one album (`Mexico 86`, `WM 1986`, `World Cup 86`, ...). The number decides; a name, country or "badge" in the
  title must fit it. No number: found by the name, or by badge + country, "check it".
- "France 84" alone is not Euro 84: the title must say Euro / EM / Europei. A title with the year of another tournament or season is left out.
- Only a number in the title, no name, country or "badge": section "check the photo", after the sure ones.
- **Everything again** (also offers e-mailed before): tick the box at Run workflow.
- **Only one seller:** at Run workflow paste the link of any offer of the seller (ebay.at or ebay.it) in "Only this seller".
  The eBay name works too; the name of a shop is often not the eBay name (known shops: `shops` in `config/stickers.json`). One e-mail with every sticker
  you miss from this seller, also offers e-mailed before; those over your limit are marked. The daily run is not changed by it.
- The log lists up to 40 titles of each unclear reason, to see whether good offers are missed.
- Left out: "choose your sticker" offers, recovered / glued stickers and those without back, albums, packets, reprints, other brands.
- The title does not say that the back is still there: shown as **BACK UNCLEAR**.
- Lots without numbers in the title: the job looks for them in the description. Not clear: section "check the photo". No quantity either: left out.
- Shipping is shown (from Italy: to Austria), not counted. For an auction the price is the one now. Each offer is sent once.
- Words, limits, searches and sites: `config/stickers.json`. To see offers from other countries on ebay.it too: remove `"located_in": "IT"`.

## Your collection (`data/collection/my_collection.csv`)

What you have, worldwide, made from photos of your albums. The jobs `olympic`, `football`, `wwf` and `wwf_delcampe` leave
out every set in it. It is not the owned list of `newer`: a set added here is still e-mailed
by `newer` unless it is also in `data/owned/`.

Columns: `country;michel;variant;year;title;theme;stamps;perforation;complete;check;price_eur;price_from;note`. The letter goes in
`variant` (`Block 33` + `A`, not `Block 33 A`). Leave `michel` empty when the number is not known.
`complete` = `no`: stamps are missing. `check` = `yes`: number or year uncertain.
`price_eur` is a price for mint stamps (`12.80`); `price_from` says where it is from: a shop, `album label` (your own
note) or `Michel catalogue`. Empty = none found.
**The repo is public: anyone can see this list.**

## Want list

`data/wantlist/romania.csv` (`;`-separated, opens in Excel), made from the owner's Excel list:

    python scripts/import_wantlist.py LIST.xls --country Romania

**Do not import the Romania Excel again:** `romania.csv` has corrections and the sets of 2011-2022, which would be lost. Edit the CSV on GitHub instead:
`michel`, `from`, `to` (the numbers) and `max_eur` are used for the search; `kind` = `Block` for a block; `nominal_ron` = face value of a new set;
`year` = year of issue (empty = not checked); `check` = your remark, shown in the e-mail (empty it when you have confirmed the number). To stop looking for a set, delete its row.

The country's CSV is replaced completely. Max price per row: the "Max Price to buy" column;
if empty, the Michel price when it is under 2 EUR; otherwise 25 % of the Michel price.
**A max price under 1 EUR becomes 1 EUR** (all want lists, your own max prices included).
Rows without a Michel number are skipped (the importer prints them).
**The repo is public: the want list, max prices and the dashboard are visible to anyone.**

## Setup (once)

1. eBay: create a free account at developer.ebay.com, create a **Production** keyset
   (App ID = Client ID, Cert ID = Client Secret).
2. Repo → Settings → Secrets and variables → Actions → add `EBAY_CLIENT_ID`,
   `EBAY_CLIENT_SECRET`, `EMAIL_FROM`, `EMAIL_PASSWORD`, `EMAIL_TO` (same e-mail values as
   Portfolio-Manager).
3. Repo → Settings → Pages → Deploy from a branch → `main`, folder `/docs`.
4. Actions → "Stamp scan - Romania" / "- Motifs" / "- Wanted" / "- Newer" / "- Olympic" / "- Football" → Run workflow (manual run, always
   runs) to check that it works.
   The log shows HTTP status codes and counts only.

## Files

| path | what |
|---|---|
| `scripts/scan.py` | one run |
| `scripts/import_wantlist.py` | Excel → want-list CSV |
| `scripts/sslib/` | library, one module per concern (max 400 lines, enforced by a test) |
| `config/scanner.json` | marketplace, words, theme rules, jobs (categories, limits, max price) |
| `data/wantlist/*.csv` | want lists |
| `data/collection/my_collection.csv` | what you have |
| `data/stickers/panini.csv`, `config/stickers.json` | Panini stickers: list and rules |
| `data/sent_items.json` | eBay item IDs already e-mailed (kept 120 days) |
| `docs/index.html`, `docs/data/runs.json`, `docs/data/health.json` | dashboard, run log, problems |

Health: an eBay error, or 0 listings for every search of a job, is e-mailed once when it
happens in 2 runs in a row (all jobs' new problems in one e-mail) and shown on the dashboard.

A job removed from `config/scanner.json` is also removed from the run log, health and sent list at
the next run.

Tests: `python -m pytest tests -q`. Tests never use the network or the real state files.

## Not verified yet (check with the first manual run)

developer.ebay.com and api.ebay.com could not be reached when this was built. To confirm:
the category IDs (taken from the owner's ebay.at links: 47169, 139790, 162069, 4742) and a
search with a category but no keywords, `X-EBAY-C-MARKETPLACE-ID: EBAY_AT`, `sort=newlyListed`,
`limit=200`, the `itemCreationDate` field in search results, the daily call limit and whether
production Browse API use needs extra approval. Matching tests use invented titles in ebay.at
style; replace them with real seller titles from the first runs.

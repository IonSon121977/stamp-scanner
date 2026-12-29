# sslib – module map

**Rule: new code gets its own module. A test fails if any module exceeds 400 lines.**

| module | what it does |
|---|---|
| `core` | logging, paths, JSON helpers, config + e-mail secrets, Vienna time |
| `ebay_api` | Browse API: application token, search newest first until the last run |
| `wantlist` | Excel import, max-price rule (with the 1 EUR floor), want-list CSV |
| `matching` | Michel / Block references in titles, mint / used words, match against the want list |
| `scanner` | one job: search every category / query, skip already e-mailed, match; want list changed = everything online once |
| `theme` | theme jobs: mint sets, lots, excluded countries, theme, cheapest N |
| `catalogue` | the owner's country want lists (read only), countries, wanted rows, dashboard counts |
| `newer` | sets issued after a country's `after_year`, minus the owner's owned list (read only) |
| `setlist` | jobs `olympic`, `football` and `wwf`: sets of a list the owner does not have: version, price (read only) |
| `delcampe` | reads one public category of delcampe.net slowly, stops when blocked; prices to EUR with the ECB rates |
| `offers` | job `wwf_delcampe`: match Delcampe titles in many languages, the 3 cheapest offers of each set |
| `stickers` | which Panini sticker(s) a title offers: album, number, name, back, lot |
| `sticker_job` | job `stickers`: search ebay.at and ebay.it, price limits, lines of the e-mail |
| `sticker_more` | job `stickers`: Panini albums, and lots of tournaments without a list |
| `sticker_seller` | box "Only this seller": one e-mail with everything one eBay seller has for the owner; saves nothing |
| `delcampe_olympic` | job `olympic_delcampe`: which Olympic Games to read for the years, what was read when |
| `delcampe_football` | job `football_delcampe`: the football categories of Delcampe; the run itself is in `delcampe_olympic` |
| `delcampe_romania` | job `romania_delcampe`: the Romania want list on Delcampe |
| `football_titles` | football titles on Delcampe: season, kind of tournament, numbers without the word "Michel" |
| `delcampe_seller` | box "Only this seller" of the four jobs on Delcampe: one e-mail with everything one Delcampe seller has for the owner; saves nothing |
| `countries` | the country of a listing from its title / eBay category names; host country of a World Cup (football) |
| `state` | e-mailed item IDs, run log (dashboard), "new since" time, once-a-day check |
| `notify`, `html_email` | SMTP sending (same setup as Portfolio-Manager), match e-mail HTML |
| `health` | eBay errors / 0 results: dashboard + e-mail once after 2 runs in a row |

# What arXiv offers, and how this extension uses it

Checked on 2026-12-25 with the `quant-ph` list of that day (108 new papers and
cross-listings) and 15 paper pages, picked by hand.

## Lists

| Source | What it gives | Used for |
|---|---|---|
| `rss.arxiv.org/atom/<categories>` | The latest announcement only. `published` holds the date of the list | Today |
| `export.arxiv.org/api/query` with `submittedDate:[… TO …]` | Papers by the time they were submitted | An earlier day |
| `export.arxiv.org/api/query` with `id_list=…` | These papers, without the ids arXiv doesn't have | A paper named in the chat, an exported file and a library paper with a number (100 per request) |
| `export.arxiv.org/api/query` with `doi:`, `ti:` and `au:` | Papers by what their authors entered | Which arXiv paper a library paper is, ten per request |

arXiv closes at 14:00 in New York and lists on the next weekday what came in until
then. So the list of a weekday holds the papers submitted between the closing times of the two
weekdays before it (`window` in `server.py`). For the checked day this search found 101 of
the 108 papers and no wrong one. The other 7 were held back by arXiv or cross-listed later.
arXiv lists nothing on its holidays, and the papers then follow a day later.

The feed takes any number of categories (78 on 2026-12-26) but holds 2000 entries, replaced
papers included. When it is full, `_announced` asks for each half of the categories. The
search gives 2000 papers per page, and `_listed_on` reads all pages.

The search answers with an empty page now and then. `parse_search` treats that as an
error, not as a day without papers.

## Papers of the library

`pairing.py` puts ten papers into one search. Each is asked for by its DOI, by the words of
its title, and by its first and last author with any one word of the title. A look at real
papers showed why:

- Not every author enters the DOI once the paper is out, so a DOI alone misses papers.
- A quoted title fails on a hyphen or a plural that differs. Single words don't.
- A journal may change the title altogether. *Atom-by-atom assembly of defect-free
  one-dimensional cold atom arrays* is *Cold Matter Assembled Atom-by-Atom* on arXiv. The same
  first and last author with two shared words still finds it, and the reader confirms it.
- A Greek letter can be all that sets two titles apart, and is TeX on arXiv and a plain letter
  elsewhere. It counts when titles are compared, but isn't searched for.
- arXiv answers a request for several numbers with an error if one can't exist, such as
  `2023.0415`. So only numbers with a real month and the right length are sent.
- One short, common title fills the answer with other papers. So a request takes up to 100
  results, and a title of fewer than four words needs its first author too.

## Google Scholar

Scholar has no interface for programs, and its `robots.txt` keeps them off the profile
photos. So the server never asks Scholar. The reader's browser shows the photo from
Google's address like any picture on a page. Suggestions come from
Wikidata, which holds the Scholar id of many researchers (property `P1960`) under a free license.
It answers 403 to a program that doesn't say its name. Gamma does so since extension API 2.2.

## Figures

- `https://arxiv.org/html/<id>` without a version always shows the newest one. It answers 404
  for a paper without a web page, about one in twenty.
- Any site may read these pages (`access-control-allow-origin: *`), so the reader's browser
  does it, one paper at a time as it comes on the screen. The server never downloads or keeps a page or
  a picture, only the address and caption of a figure that the AI chose.
- A figure is `figure.ltx_figure`. Its file is an `img` or, for SVG, an `object` (61% of
  them). SVG is shown in an `img`, where its scripts can't run.
- arXiv asks for 15 seconds between automatic page requests (`Crawl-delay` in `robots.txt`) and
  three seconds between feed or search requests. Keep to that in tests and scripts.
- arXiv doesn't allow others to serve its papers' content without the rights holder's
  permission. Don't add a copy of the pictures.

## Corresponding authors

The feed and the search name no corresponding author. The paper's page labels one in
about a third of the papers, in the note of an author or in a footnote (`pageContacts` in `ui.js`).
The last author was among them in every labelled paper, but often not alone. So the last author is shown as
“last author”, never as the corresponding one.

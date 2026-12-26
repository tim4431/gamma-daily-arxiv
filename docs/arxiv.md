# What arXiv offers, and how this extension uses it

Checked on 2026-12-25 and 2026-12-26 with the lists of those days and some 15 paper pages,
picked by hand.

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

On weekends and holidays the feed has no entries. `_submissions` then searches for the
last weekday that had a list. A new list comes out at midnight in New York on weekdays, which is `comesOut` in
`ui.js`.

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

## Who an author is

arXiv has names and no persons. `people.py` goes from the papers to a person:

1. **arXiv** gives the newest papers signed with a name, first within the reader's categories. A
   namesake mostly works in another field, and would otherwise be the one with the newest
   paper. `au:"First Last"` ignores accents but takes a hyphen at its word, so a name with one
   is asked for with and without. A middle initial in the query can miss papers, so it is left out too.
2. **ORCID** has a public search without a key (`pub.orcid.org/v3.0/expanded-search`). It finds the
   records that claim given papers (`doi-self`, `arxiv-self`). A name is compared here and not
   there, by the full name on the record, as an initial fits too many people. For a rare name one claimed
   paper is proof. For a common one (more than three records) the record needs at least three of the 25 papers,
   half of the published ones, a quarter of all, and twice as many as anybody else. Many records are empty or
   list only what a journal deposited.
3. **Wikidata** holds the Google Scholar id of many researchers (`P1960`) beside their ORCID number
   (`P496`), other spellings and a short description, under a free license. It refuses (429) after about
   ten quick requests, so there are two seconds between two and one request covers a batch.
   It answers 403 to a program that doesn't say its name. Gamma does so since extension API 2.2.
   Without an answer from Wikidata, ORCID alone decides, and the entry is marked `partial`.

What is not proven is a suggestion for the reader. The institutions in ORCID's search mix employers
with funders, so the employer comes from the record's `/employments`.

A name with fewer than five papers may be misspelled or a short form. `_spellings` then looks for the same
surname with a similar given name (Chris and Christopher, Misha and Mikhail). It also asks arXiv outside the
reader's categories. Someone found there who claims none of the papers within them is only a suggestion, as that
is mostly a namesake.

An answer for a member of a huge collaboration can be too large for Gamma (12 MiB), as each paper lists
thousands of authors. `_works` then asks for fewer names and papers at a time.

**Google Scholar** has no interface for programs, and its `robots.txt` keeps them off its search and the profile
photos. So the server never asks Scholar. The reader's browser shows the photo from
Google's address like any picture on a page.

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

The feed and the search name no corresponding author. Only the paper's page can tell, and
`corresponding` in `ui.js` reads it there. Of 13 pages picked by hand, 2 had no web version, and the other 11 said:

| On the page | Papers | What the card shows |
|---|---|---|
| “Corresponding author”, “correspondence to” or the like, in a note or a footnote | 2 | These authors, with an envelope |
| An email address for at most half of the authors | 4 | These authors, with an envelope and a note that only few give an address |
| Nothing, or an address for most authors | 5 | The last author, marked “last author” |

First authors often give their address as well, so the card starts with the last one of the marked authors
who isn't the first, or else with the last author. The last author isn't called corresponding without a sign of it. A language model would read the
same page and could only guess where it says nothing.

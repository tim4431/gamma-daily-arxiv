# What arXiv offers, and how this extension uses it

Checked on 2026-12-25 and 2026-12-26 with the lists of those days and some 15 paper pages,
picked by hand.

## Lists

| Source | What it gives | Used for |
|---|---|---|
| `rss.arxiv.org/atom/<categories>` | The latest announcement only. `published` holds the date of the list | Today |
| `export.arxiv.org/api/query` with `submittedDate:[… TO …]` | Papers by the time they were submitted | An earlier day |
| `export.arxiv.org/api/query` with `id_list=…` | Papers or specific numbered versions | Chat, exports and library papers (100 per request), and revision comparisons |
| `export.arxiv.org/api/query` with `doi:`, `ti:` and `au:` | Papers by what their authors entered | Which arXiv paper a library paper is, ten per request |
| `export.arxiv.org/api/query` with `ti:` and `cat:` | Papers sharing title terms in the selected categories | **Search arXiv too** under **More like this** |

arXiv closes at 14:00 in New York and lists on the next weekday what came in until
then. So the list of a weekday holds the papers submitted between the closing times of the two
weekdays before it (`window` in `server.py`). For the checked day this search found 101 of
the 108 papers and no wrong one. The other 7 were held back by arXiv or cross-listed later.
arXiv lists nothing on its holidays, and the papers then follow a day later.

The feed takes any number of categories (78 on 2026-12-26) but holds 2000 entries, replaced
papers included. When it is full, `_announced` asks for each half of the categories. The
search gives 2000 papers per page, and `_listed_on` reads all pages.

`parse_feed` takes `new` and `cross` announcements by default. With `includeUpdates` on,
it also takes `replace` and `replace-cross` and marks them with `revised: true`.
The announcement date lets a revision qualify on a later day. Within a day, all
categories and versions share one arXiv ID and one notification count. The same ID
also keeps likes, dislikes and saves together. A search by `submittedDate` cannot retrieve
past revision announcements, so turning on updates leaves earlier lists alone.
Summaries and figures stay with a specific version. For revisions without a
version number, the announcement day, title and abstract distinguish copies.

On weekends and holidays the feed has no entries. `_submissions` then searches for the
last weekday that had a list. A new list comes out at midnight in New York on weekdays, which is `comesOut` in
`ui.js`.

Gamma spaces search requests three seconds apart (`min_interval=3` in
`rate_group="arxiv.org"`). On a `ctx.FetchError`, `_search` checks `kind` and
`status`. It retries once after a timeout, an unreachable host, a broken
response or HTTP 429, 500, 502, 503 or 504. It waits the number of seconds in
`retry_after` if the action can wait that long (20 seconds for interactive
requests, 120 in the background). Otherwise it waits ten seconds. A call to
`ctx.progress()` each second lets Gamma stop the search during that wait.

A second transient failure raises `Unanswered` with a suggested wait of
`retry_after` or 60 seconds. If arXiv reports papers but returns an empty
page, `parse_search` raises `Unanswered` immediately because Gamma caches
that page for a minute. In both cases `scholar.search` leaves the names
eligible for another lookup and returns `wait` and `"why": "arxiv"`.
The view resumes the search after the wait.

## Feedback and related papers

Any dislike excludes the paper's ID and all revisions from future checks.
Both personalized modes also use the strongest close textual match to a
dislike. This requires two substantial shared words. The optional
`dislikeReason` controls the penalty in `ranking.py`.

| Reason | Penalty on a close match |
|---|---|
| `not_interested` or absent | Text similarity |
| `not_relevant` | 1.5 times text similarity |
| `too_old` | Text similarity only for revisions first submitted in the same month or earlier, by arXiv ID |
| `already_read` | None |

The ranking request to the AI model leaves out disliked papers and their
reasons. A separate chat request for marked papers can include reasons.

**More like this** uses the same text similarity and evidence threshold
to find up to eight papers in stored lists, likes and saves. It ignores
shared authors and skips disliked or muted papers. **Search arXiv too**
adds up to 100 candidates from one query for pairs of up to four title terms.
`similar.py` includes the categories when the category clause fits in 800
characters and always checks returned papers against them locally.

## Comparing versions

**What changed?** compares consecutive arXiv version numbers. For example,
v4 is compared with v3 even if the previous daily list showed v1. If the
version is unknown, `changes.py` looks up the latest by ID. It uses stored
versions when complete, otherwise requesting the numbered versions from arXiv.
It compares the title, authors, abstract, comment, journal reference and DOI.

**Compare excerpts with AI** is a separate request. The browser reads both
numbered HTML pages. With permission, the model receives the paper ID,
version numbers and up to 40,000 characters per version. The text can omit
sections, figures or equations. The browser caches pages in memory. Daily
arXiv stores no excerpts or AI comparison in the account.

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
   (`P496`), other spellings, a short description, a picture and a website, under a free license.
   `_wikidata` asks its query service (`query.wikidata.org`), where one request covers a batch. The
   other interface (`www.wikidata.org/w/api.php`) takes about ten requests a minute from a program that names
   no contact, and a batch needed two to four. One refusal there cost ten people their profile, so there is a second
   try after 15 seconds. Both answer 403 to a program that doesn't say its name. Gamma identifies itself.
   Without an answer from Wikidata, ORCID alone decides, and the entry is marked `partial`.

What is not proven is a suggestion for the reader. The institutions in ORCID's search mix employers
with funders, so the employer comes from the record's `/employments`.

A name with fewer than five papers may be misspelled or a short form. `_spellings` then looks for the same
surname with a similar given name (Chris and Christopher, Misha and Mikhail). It also asks arXiv outside the
reader's categories. Someone found there who claims none of the papers within them is only a suggestion, as that
is mostly a namesake.

An answer for a member of a huge collaboration can be too large for Gamma (12 MiB), as each paper lists
thousands of authors. `_works` then asks for fewer names and papers at a time.

## Google Scholar profiles

Scholar has no interface for programs. Its `robots.txt` keeps them off its search (`/scholar` and
`/citations?` with anything else) but has `Allow: /citations?user=`, so `scholar.py` reads single profiles, with
`user` first in the address. Such a page has the name, the affiliation, a homepage, the newest 100 papers
and up to 20 colleagues with their profiles, and says who has a photo.

From the profiles Wikidata knows, a walk leads to the others (`Walk`):

- A **trail** is what the papers of a missing person say: the coauthors with the number of shared papers, and the
  titles. Papers with more than 30 authors don't count.
- The next page is the one of the person with most papers shared with those who are missing. A profile
  with a missing name comes first.
- A profile is proven when somebody with at least two shared papers lists it under the person's name, up to
  initials (`_alike`), or when its own page has the papers: three of the latest and 15 %, or half of them. With
  fewer, it is a suggestion for the reader. A list with another given name, such as Yu Chen for Yu-Ao Chen,
  only makes the page worth reading. A name that starts with an initial goes by its first full given name, so
  J. Ignacio Cirac is Ignacio Cirac. The other names someone signs with count everywhere in the walk.

With 60 physicists from the reader's fields (December 2026), Wikidata knew 26 profiles and the walk found 52, after 98 pages.
When Wikidata's are known, 34 are there after 5 pages, 40 after 25 and 48 after 50. The two proofs never disagreed.
That test took six minutes, and then Google refused every page of that network with 429 for hours. Hence at most
40 pages an hour with five seconds between two, and an hour's break when Google refuses two in a row (`PAGES`, `PACE`,
`rest`). A refusal is an HTTP status other than 404 or 410, or a page without a profile, such as Google's test for robots
(`refused`). A time-out, a missing address, a broken-off answer or paper lookups that are off in Gamma aren't Google's:
the walk stops at that page, which stays to read, and raises the error when nothing else came of the step.
The count and the break are kept in each account's `scholar` value (`pace`, `recall`). After a restart, an account
knows only its own pages until the others search again.

About 27 % of the profiles have no photo. Google then answers with a grey figure that a browser can't tell from
a photo. An empty `photo` in the entry says so.

## Photos from websites

`portraits.py` reads the homepage from ORCID (`/person`), Google Scholar and Wikidata, or up to three pages the AI model names. The
model gets a list of the pictures with their address, description and the text around them, and answers with a
number, so it can't make one up. Otherwise it chooses links to open next, up to three times. So there are up to four rounds (`range(TURNS + 1)`), and
each can cost one AI request for the choice, besides the one that suggests websites. A page counts only
if it has the surname, and a picture only if it is a JPEG, PNG or WebP of more than 1.5 KB. Lazy pictures
(`data-src`, `srcset`, `<picture>`) count too. A photo on `scholar.googleusercontent.com` is kept unread, as
the browser loads it, and no other page there is read.

Without the model (no permission, or none set up), a picture counts only if its description or file name
has the surname and no other given name or initial right before it, and names no group or lab (`_alone`).
Dr Li and `a-li.jpg` count for Ada Li, Bo Li and `li-lab.jpg` don't.

Of 12 physicists without a photo on Google Scholar, 11 got the right portrait this way. Some sites write addresses that
expire after a day, so a small picture from such an address is kept itself. Wikidata's picture (`P18`) isn't always
a portrait: one was an atomic clock. So the model has to choose it as well.

## Questions for the AI model

Ranking, matching and the choice of a figure or a photo ask the reader's AI model through
`ctx.ai.decide`. Gamma routes these requests to the account's Decisions model or
the model selected for Daily arXiv. Summaries, excerpt comparisons and
suggestions of websites use Chat.
The view reads both current models from `state.ai`.

- **Typed answers.** Each question is a `choice` among listed values or a `score` on listed levels,
  and Gamma checks the answer. So the model answers with the number of a figure, a picture, a link or
  a person it was shown, and can't make one up. `False` stands for none of them. A refusal is an
  answer too: a refused rating counts as unrelated and isn't asked again, a refused match leaves the
  choice to the reader.
- **One request, many questions.** Up to 400 questions in one call count as one request. A rating asks a score from unrelated to
  central and which keyword is the subject, one question for each 254 keywords, as a choice takes
  255 values with `False`. The first keyword chosen counts. So a day of 1,000 papers takes 10
  requests instead of 1,000, and a check rates them all.
- **Limits.** The extension reads question and choice limits from `ctx.ai.limits`.
  Daily arXiv estimates each request's size including its questions, then splits
  it or shortens long lists to control cost and latency.

| Request | One request holds | Cut to fit |
|---|---|---|
| Ratings (`rating_requests`) | Up to 100 papers (`RATE_BATCH`), each with title, four authors and 500 characters of abstract | Fewer papers above 150,000 characters (`RATE_ROOM`) or 400 questions. Shorten the profile and keyword list if one paper and its questions cannot fit in 190,000 characters (`ASKING`) or the question limit |
| Matches (`matches`) | Every name of one lookup that is still to check: 5 from the page, 10 (`people.BATCH`) in the background | The papers per name go from all 20 to 10, 4 and none, until it fits 190,000 characters (`ASKING`) and 400 questions. Names whose options alone don't fit go in more requests |
| Photos (`portraits`) | A picture and a link question for each of up to 3 people (`portraits.BATCH`) | The lists of pictures and links go from all to 20, 8 and 2 |
| Figures (`figures`) | One question for each of up to 5 papers, with captions cut to 400 characters | A paper with one figure isn't asked |

The websites to look at for a photo are addresses the model has to name, which no choice can offer,
so `websites` still asks for JSON.

## Figures

- `https://arxiv.org/html/<id>` without a version always shows the newest one. It answers 404
  for a paper without a web page, about one in twenty.
- Any site may read these pages (`access-control-allow-origin: *`), so the reader's browser
  reads the HTML. The server stores the selected figure's address, label and caption.
  It never downloads the HTML or picture for selection.
- Near-screen cards get priority. With AI selection and read-ahead on, the unfiltered
  Feed reads up to ten cards ahead once ranking finishes. One worker shares cached
  reads and a two-request limit with visible cards. It stops when the view changes.
  A 403, 429 or 503 pauses page requests for at least 15 seconds and honors a longer
  visible `Retry-After`. A batch of five goes to Gamma immediately, a partial batch
  waits up to 600 ms for more, and only one figure request runs at a time.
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

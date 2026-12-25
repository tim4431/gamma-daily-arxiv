# Daily arXiv for Gamma

New arXiv papers from the people and topics you follow, plus recommendations
based on your likes and saves, inside [Gamma](https://github.com/tim4431/gamma).
Scroll the feed like social media or
scan it line by line. Like and save papers, add them to your library, and
let a daily check tell you when something new is out.

![The feed: posts with authors, abstracts, and Like and Save buttons. The followed people and topics are listed beside it](docs/feed.webp)

No arXiv account, API key or AI service is needed.

## Install

Daily arXiv is an official Gamma extension. Gamma lists it but doesn't
include it, so a server admin installs it once. The desktop app's own user is
its admin.

1. Open the account menu at the top right and choose **Extensions…**. On a
   phone, it is under **More**.
2. Select **Daily arXiv** and press **Install…**. Gamma shows the exact
   version it found here.
3. Press **Install on server**, then **Enable and open**.

Everyone else on that server presses **Enable and open** for themselves.

| No **Install…** button? | What to do |
|---|---|
| You see **Copy link for an admin** | You aren't an admin of this server. Send the link to someone who is |
| You see a note about `GAMMA_EXTENSION_INSTALL` | You run the server yourself. Set `GAMMA_EXTENSION_INSTALL=1` for it and restart Gamma. With Docker, see [below](#allow-installs-with-docker) |
| "This server does not allow GitHub installs" | Ask the person who runs the server to allow installs, as in the row above. Hosted servers, app store versions and the server inside the phone apps can't add extensions at all. There, connect to a server that can |
| It is there already, as version 0.2.1 | Gamma 0.5.2 and 0.5.3 include that older version, without the feed. Update Gamma, or [install it by hand](#install-by-hand) |
| There is no **Extensions…** in the menu | Your Gamma is too old for the marketplace. Update it first |

### Allow installs with Docker

In `docker-compose.yml`, add these lines to the Gamma service, or only the
second one if `environment:` is already there. Then run
`docker compose up -d`. Every admin of the server can then install extensions.

```yaml
    environment:
      GAMMA_EXTENSION_INSTALL: "1"
```

## Get started

1. Open **Daily arXiv** from the account menu. On a phone, it is under
   **More**.
2. Enter what you want to follow. Separate entries with commas.
   - **arXiv categories**: where to look, such as `quant-ph, cs.LG`. Replace
     the ones already there. You can enter up to ten.
   - **Keywords**: words or phrases in the title or abstract, such as
     `optical tweezers, Rydberg atoms`. One match is enough. With
     personalization on, `optical tweezers` also finds “optical-tweezer”.
   - **Followed authors**: such as `Ada Lovelace, A. Einstein`. Their papers
     come first, also without a keyword.
   - **Muted phrases**: such as `review, survey`. Papers with these phrases
     stay hidden, whoever wrote them.
3. Press **Find papers**.

Leave keywords and authors empty to start with the newest 25 papers in your
categories. As you like or save papers, related work moves up. You can change
this under **Preferences**, the sliders button at the top right.

## Personalize your feed

**Personalized recommendations** is on by default. Each refresh, including
the daily reminder, uses your current likes, saves and follows. Removing a
like or save takes effect on the next refresh. Older daily lists stay as
they were.

- Followed authors come first. A keyword in the title or repeated in the
  abstract carries more weight than a passing mention. A distinctive phrase
  counts more than one that appears throughout the feed.
- When papers score similarly, the feed favors tracked topics you haven't
  seen yet and spaces out papers with nearly identical titles.
- Up to five of the 25 picks per check can be close matches outside your
  author and keyword filters. All picks come from your chosen categories
  and respect muted phrases.
- Look below the abstract for the reason, such as “Similar to a paper you
  saved · optical tweezers”. In list view, expand the row to see it. For
  long abstracts, the feed can preview the passage around your keyword.
  Press **more** for the complete abstract from the beginning.
- To get only your explicit matches, turn off **Personalized recommendations**
  and press **Save and refresh**. This restores literal phrase matching
  and the original order. With no keywords or authors this gives you the
  newest papers first. Your likes and saves stay in place.

### How tracked keywords find related papers

Suppose you track **quantum error correction**. If two different papers
use **syndrome decoding** near that phrase, Daily arXiv can suggest another
paper titled *Faster syndrome decoding*. It looks for pairs of words that
are more common around your keyword than in other submissions. A suggested
paper must use the pair in its title or repeatedly in its abstract.

If a paper spells out “quantum error correction (QEC)”, the feed can also
connect **QEC** with the full phrase in either direction. It skips this
connection if it finds conflicting definitions. These clues come from the
current feed and your retained lists. Only direct mentions teach a link,
so suggestions can't keep reinforcing themselves. A **Related to** label
shows the connection. Pressing a keyword still filters to direct matches.

### Use papers already in your library

Gamma's extension API can't list your workspace papers. You can choose a
folder to use as a starting point, even before your first like.

1. In Gamma, export the folder with **Export → Bibliography → CSL JSON**.
2. In Daily arXiv, open **Preferences → Import library titles** and choose
   the JSON file. Expand **Library titles** to check the selection.
3. Press **Save and refresh** (or **Find papers** on first use).

The browser reads the file and keeps up to 100 distinct titles in file
order, within 16 KiB. It skips empty titles and titles over 400 characters.
Only the selected titles are saved in your private preferences. To update
this snapshot, use **Replace library titles**. To forget it, press **Remove
titles** and save. Neither action changes your library.

## Read your papers

Switch between two views at the top right. Each device remembers its own
choice, so a phone can show the feed while your computer shows the list.

- **Feed view** shows each paper as a post. Press **more** to read the whole
  abstract, or the small circles to see all authors.
- **List view** shows one paper per line. Press the small arrow, or the line
  beside the title, to open the abstract.

![The list: one paper per line with authors, category and actions, and one line open to show its abstract](docs/list.webp)

In both views:

| To do this | Do this |
|---|---|
| See only one author or topic | Press the name or topic, beside the feed or above the papers. Press it again to see everything |
| Search titles, authors and abstracts | Type in **Filter papers** |
| See an earlier day | Press the date and choose another one, or press **Show earlier papers** at the end |
| Look for new papers now | Press **Refresh** |
| Open the paper on arXiv | Press its title |

It works on phones and follows Gamma's theme and language (English and
Chinese).

![Three phones: the feed, the list, and saved papers in the dark theme](docs/phones.webp)

## Like, save or add to library

| Button | Use it for | Where the paper goes |
|---|---|---|
| **Like** | Papers you enjoyed | The **Liked** tab |
| **Save** | Papers to read later | The **Saved** tab |
| **Add to library** | Papers to read and annotate now | Your current Gamma workspace, as a PDF |

Gamma keeps your last 30 daily lists. Liked and saved papers stay until you
press the button again. Both are private to your account and the same on
all your devices. If your workspace is shared, a paper you add to the
library is visible to its members.

## Get a daily reminder

Under **Preferences**, turn on **Daily Inbox reminder**, choose a time and
time zone, such as `America/Los_Angeles`, and press **Save and refresh**.
Gamma then checks arXiv every day, also when no browser is open. You get one
Inbox message if there are new papers and none if there aren't. The Gamma
server has to be running for this.

## Export your data

Under **Preferences → Your data**, press **Export my data** to download one
JSON file. **Copy instead** puts the same text on the clipboard, for a phone
app that doesn't offer downloads.

![Preferences with the categories, keywords, authors, reminder and the export button](docs/preferences.webp)

The file holds everything the extension stores about you:

```json
{
  "format": "daily-arxiv-export",
  "formatVersion": 1,
  "exported": "2026-12-24T08:00:00.000Z",
  "preferences": { "categories": ["quant-ph"], "authors": [], "topics": [], "exclude": [], "personalized": true, "libraryTitles": [], "zone": "UTC", "schedules": {} },
  "papers": [
    { "id": "2612.01234", "title": "…", "authors": ["…"], "abstract": "…",
      "url": "https://arxiv.org/abs/2612.01234", "liked": "2026-12-24T07:30:00+00:00", "saved": "" }
  ],
  "lists": [
    { "date": "2026-12-24", "scanned": 239, "matched": 7, "papers": [{ "id": "2612.01234", "title": "…" }] }
  ]
}
```

`papers` holds the papers you liked or saved, with the time you did so. An
empty time means that you didn't. `lists` holds your daily lists with their
papers. The example leaves out some fields.

## Privacy

- To find papers, Gamma sends arXiv only your categories. A paper you open or
  add to your library is loaded from arXiv too.
- Ranking runs on your Gamma server using your account alone. Authors,
  keywords, muted phrases, likes, saves and imported titles stay private.
  No recommendation service receives them.
- Everything is stored in your own account on that server.
- To delete it, turn the extension off in **Settings → Extensions** and
  press **Clear data**. Papers in your library stay.

## Questions

**Why do I see few papers, or none?** arXiv publishes nothing on some days,
such as weekends. Otherwise try broader keywords or more categories. A paper
that was on an earlier list isn't shown again.

**How are recommendations chosen?** Daily arXiv reads new submissions and
cross-listings from the [arXiv news feed](https://info.arxiv.org/help/rss.html).
It compares each paper with your 200 most recently liked or saved papers,
up to 50 earlier papers by authors you currently follow, and any library
titles you imported. A like counts a little more than a save. Using both
gives one paper a small extra boost. Earlier work by followed authors and
imported titles are weaker signals.

The closest paper matters most. Another close match can add a small bonus.
Distinctive words, phrases in titles and shared authors help. A shared name
or word alone can affect the order. Discoveries need more evidence, such
as a second distinctive word or a [keyword connection](#how-tracked-keywords-find-related-papers).
Tracked keywords work even before your first like.

**Why is there a paper by someone I don't follow?** Look for a keyword or
recommendation below the abstract. Also, an initial matches every
first name that starts with it: `A. Einstein` also finds Anna Einstein.
Enter the first and last name to narrow it down.

**What if I miss a day?** arXiv's feed holds only the latest announcement,
so papers from a missed day don't show up later. Turn on the daily reminder
and the server checks for you.

**Why does a formula look like `$\foo{x}$`?** Common formulas are drawn. The
rest stay as their authors typed them.

**Why is it gone after I updated Gamma?** Gamma 0.5.2 and 0.5.3 included a
copy of Daily arXiv 0.2.1, and the update removed it with Gamma's other old
files. [Install it](#install) once and turn it on again. Your preferences and
lists are still there, and later updates of Gamma leave the extension alone.
A server that can't add extensions no longer has it.

**How do I get a button in the top bar?** In **Settings → Extensions**, turn
on **Show on the top bar** for Daily arXiv. It may be a pin without a label.

## Update or go back

An admin opens **Extensions…** and selects **Daily arXiv**.

- **Update:** press **Update…** when it is offered. Preferences, lists, likes
  and saves stay.
- **Go back:** open **Versions** and install an older one. Versions before
  0.3.0 have no feed, likes, saves or export. Your likes and saves are kept
  and return with 0.3.0.

## Install by hand

For Gamma 0.5.2 and 0.5.3, or to run your own changed copy. You need access
to the computer that runs the Gamma server. Extensions run as trusted code
there, so read the code first.

```sh
export GAMMA_EXTENSIONS_DIR="$HOME/gamma-extensions"
mkdir -p "$GAMMA_EXTENSIONS_DIR"
git clone https://github.com/tim4431/gamma-daily-arxiv.git "$GAMMA_EXTENSIONS_DIR/daily-arxiv"
```

Set `GAMMA_EXTENSIONS_DIR` for the Gamma server process and restart it. A
copy in this folder takes the place of any other copy of Daily arXiv.

**With Docker**, the container also has to see that folder. In
`docker-compose.yml`, add one line under the `volumes` of the Gamma service
and one under its `environment`. Then run `docker compose up -d`.

```yaml
    volumes:
      - ${HOME}/gamma-extensions:/opt/gamma-extensions:ro
    environment:
      GAMMA_EXTENSIONS_DIR: /opt/gamma-extensions
```

Then turn on **Daily arXiv** in **Settings → Extensions** and press **Open**
there. To update it later, run `git pull` in its `daily-arxiv` folder, restart
Gamma and reload the browser.

This version needs extension API 2, which Gamma 0.5.2 and later have. For
API 1, use commit `0c95daa`.

## Develop

There is nothing to build or install. `server.py` fetches papers and stores
lists, likes and saves. `ranking.py` combines BM25-style keyword scoring,
local phrase and acronym expansion, and TF-IDF cosine similarity to earlier
papers. Repeated abstract words have diminishing returns. Selection also
considers topic coverage and title overlap. All indexes are rebuilt on
refresh using the Python standard library. `ui.js` is a plain browser module that uses
Gamma's own React. `ui.css` styles only this view. `gamma.json` is the
manifest. Keep its id, `daily-arxiv`.

```sh
python3 -m unittest   # ranking, filtering, notifications and marks
node --test           # rendering, recommendation reasons, import and export
```

The tests use invented papers and no network. See
[how to build a Gamma extension](https://github.com/tim4431/gamma/blob/main/docs/extensions/README.md).

The idea came from [dailyarxiv_bot](https://github.com/AVKGitHub1/dailyarxiv_bot).
The code was written independently. Thank you to arXiv for use of its open
access interoperability. This extension isn't affiliated with or endorsed by
arXiv.

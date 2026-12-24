# Daily arXiv for Gamma

New arXiv papers from the people and topics you follow, in a feed inside
[Gamma](https://github.com/tim4431/gamma). Scroll it like social media or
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
     `optical tweezers, Rydberg atoms`. One match is enough.
   - **Followed authors**: such as `Ada Lovelace, A. Einstein`. Their papers
     come first, also without a keyword.
   - **Muted phrases**: such as `review, survey`. Papers with these phrases
     stay hidden, whoever wrote them.
3. Press **Find papers**.

Leave keywords and authors empty to see the newest 25 papers in your
categories. You can change all of this later under **Preferences**, the
sliders button at the top right.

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
  "preferences": { "categories": ["quant-ph"], "authors": [], "topics": [], "exclude": [], "zone": "UTC", "schedules": {} },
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
- Your authors, keywords, muted phrases, likes and saves never leave your
  Gamma server.
- Everything is stored in your own account on that server.
- To delete it, turn the extension off in **Settings → Extensions** and
  press **Clear data**. Papers in your library stay.

## Questions

**Why do I see few papers, or none?** arXiv publishes nothing on some days,
such as weekends. Otherwise try broader keywords or more categories. A paper
that was on an earlier list isn't shown again.

**How are papers chosen?** Daily arXiv reads the
[arXiv news feed](https://info.arxiv.org/help/rss.html) of your categories
and keeps new papers and cross-listings that match an author or a keyword.
Followed authors come first, then matches in the title, then the newest.
Each check adds up to 25 papers. There is no AI and no quality score.

**Why is there a paper by someone I don't follow?** An initial matches every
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

There is nothing to build or install. `server.py` fetches and picks papers
and stores likes and saves. `ui.js` is a plain browser module that uses
Gamma's own React. `ui.css` styles only this view. `gamma.json` is the
manifest. Keep its id, `daily-arxiv`.

```sh
python3 -m unittest   # picking, storing, likes and saves
node --test           # drawing names and formulas, and the export
```

The tests use invented papers and no network. See
[how to build a Gamma extension](https://github.com/tim4431/gamma/blob/main/docs/extensions/README.md).

The idea came from [dailyarxiv_bot](https://github.com/AVKGitHub1/dailyarxiv_bot).
The code was written independently. Thank you to arXiv for use of its open
access interoperability. This extension isn't affiliated with or endorsed by
arXiv.

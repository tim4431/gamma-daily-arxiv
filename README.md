# Daily arXiv for Gamma

New arXiv papers inside [Gamma](https://github.com/tim4431/gamma), in two ways. The
**Feed** recommends papers by what you follow, like and save. **Followed** has every
paper by the people and on the keywords you follow. Each paper starts with the head of
its group and says what it was selected for. Like and save papers, look up any earlier
day, and let a daily check tell you when something new is out.

![The feed: a post by a followed author with what it was selected for, an AI summary, a figure, and Like and Save buttons. The followed people and topics are listed beside it](docs/feed.webp)

No arXiv account, API key or AI service is needed. If you use an AI model in
Gamma, it can also [sum up papers and choose their figure](#figures-and-ai-summaries),
[rank them and tell who an author is](#rank-and-match-with-your-ai-model), and you can
[ask about them in the chat](#ask-in-the-chat).

Version 0.8 needs a Gamma newer than 0.5.5. On an older one, Gamma offers the
latest version that works there.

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
| You see **Allow installs** | You are an admin. Turn it on. It is also in **Settings → Extensions** |
| Installing isn't available on this server | Hosted servers, app store versions and the server inside the phone apps can't add extensions at all. There, connect to a server that can |
| It is there already, as version 0.2.1 | Gamma 0.5.2 and 0.5.3 include that older version, without the feed. Update Gamma, or [install it by hand](#install-by-hand) |
| There is no **Extensions…** in the menu | Your Gamma is too old for the marketplace. Update it first |

## Get started

1. Open **Daily arXiv** from the account menu. On a phone, it is under
   **More**.
2. Enter what you want to follow. Press Enter or a comma after each entry.
   - **arXiv categories**: where to look, such as `quant-ph, cs.LG`. Replace
     the ones already there.
   - **Keywords**: words or phrases in the title or abstract, such as
     `optical tweezers, Rydberg atoms`. One match is enough. With
     personalization on, `optical tweezers` also finds “optical-tweezer”.
   - **Followed authors**: such as `Ada Lovelace, A. Einstein`. Their papers
     count also without a keyword.
   - **Muted phrases**: such as `review, survey`. Papers with these phrases
     stay hidden, whoever wrote them.
3. Press **Find papers**.

Each list can be as long as you like. Gamma 0.5.7 and older keep 32 KiB of preferences,
which is room for more than a thousand names. Newer versions have no such limit.

**To move a list in or out**, paste names separated by commas, semicolons or
lines into a field, and each becomes its own entry. **Copy** puts the whole list on
the clipboard with commas. **Edit as text** turns it into plain text to change
many at once. Press the × on an entry to remove it.

Leave keywords and authors empty to start with the newest 25 papers in your
categories. As you like or save papers, related work moves up. You can change
this under **Preferences**, the sliders button at the top right.

## The feed and what you follow

| Tab | What is in it |
|---|---|
| **Feed** | The papers of one day that suit you best. It starts with 25, and **Show 25 more from this day** goes on |
| **Followed** | Every paper by the people and on the keywords you follow, from all your daily lists. **People** and **Keywords** show one kind |
| **Saved**, **Liked** | What you put there. It stays until you take it off |

Each paper says why it is there, below its authors:

- **Selected for: Ada Lovelace #optical tweezers** names the people and keywords you
  follow. Press one to see only its papers.
- **Similar to a paper you saved · optical tweezers** is a recommendation. So is
  **Your AI model rates it close to what you follow and read**, if you let it
  [rank](#rank-with-your-ai-model).
- **New in quant-ph** is a new paper of your categories that fills up the feed.

The line below the date counts them, such as *25 of 124 new papers · 13 from what you
follow*. Press the second number to see all of those.

**When you follow someone or something new**, your earlier lists don't have all of their
papers yet. The Followed tab then offers **Check them again**. This asks arXiv for each day
once more, which takes a few seconds per day.

### How the feed is chosen

**Personalized recommendations** is on by default. Each check, including
the daily reminder, uses your current likes, saves and follows. Removing a
like or save takes effect on the next check. **Check again** below the date
does it at once.

- At most half of the feed comes from what you follow, unless there is too little else. The
  rest is in the Followed tab.
- A followed author counts more than a keyword. A keyword in the title or repeated in the
  abstract carries more weight than a passing mention. A distinctive phrase
  counts more than one that appears throughout the feed.
- When papers score similarly, the feed favors tracked topics you haven't
  seen yet and spaces out papers with nearly identical titles.
- All papers come from your chosen categories and respect muted phrases.
- For long abstracts, the feed can preview the passage around your keyword.
  Press **more** for the complete abstract from the beginning.
- To get only papers from what you follow, turn off **Personalized recommendations**
  and press **Save and refresh**. This restores literal phrase matching
  and the original order. With no keywords or authors this gives you the
  newest papers first. Your likes and saves stay in place.
- To let your AI model rate the papers too, turn on [**Rank with your AI model**](#rank-with-your-ai-model).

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

Put them on your **Saved** list, and the feed learns from them at the next check,
even before your first like.

1. Press **Add from library…** in the **Saved** tab or under **Preferences**.
2. Choose papers, or **Select all**. You can filter by title, author or folder. arXiv
   answers ten papers without a number every few seconds, so a large library takes a while.
3. Press **Find on arXiv**. Each paper of your library is shown beside the one
   Daily arXiv found.
4. Check the pairs, then press **Save**.

![Papers of the library on the left, each with an arrow to the arXiv paper found for it, the reason they match, and a button to change it](docs/library.webp)

| Label | What it means | Ticked for you? |
|---|---|---|
| **Same arXiv number**, **Same DOI**, **Same title and author** | It is this paper | Yes |
| **Same title. Is it the same?** | Your library names no author, or another one | No, compare them first |
| **Similar. Is it the same?** | The title differs. Journals often change it | No, compare them first |
| **Same number, other title** | The number in your library may be wrong | No |
| **Not found on arXiv** | It isn't there, or its title is too different | Press **Enter it** and give its number or link |

**Change** replaces a wrong match. Your library itself stays as it is.

Reading your library directly needs a Gamma newer than 0.5.6. On Gamma 0.5.6, export a
folder with **Export → Bibliography → CSL JSON** and choose that file instead.

**To use only the titles**, without saving papers or asking arXiv, choose such a file with
**Preferences → Import titles only…**, then press **Save and refresh**. Daily arXiv
keeps them in your account. **Replace library titles…** and **Remove titles** change that list.

## Follow people

Press **Follow** next to a name. The small circles on a paper show all its
authors, each with their own button. **Following** stops it again. All names are listed
under **Preferences → Followed authors**, where you can also type one.

### The head of the group

A paper starts with the author you most likely know, not with the first one:

1. someone you follow,
2. or else the corresponding author, marked with an envelope, unless that is only the first author,
3. or else the last author, marked as such. In most fields this is the head of the group.

arXiv doesn't say who the corresponding author is. Daily arXiv reads the paper's page there
and takes the authors it calls corresponding. If it calls nobody so, but only a few of the
authors give an email address, those count. This uses no AI.

**To follow a group**, follow the professor. Daily arXiv looks at every
author of a paper, so a paper by a student counts too. Also without following anyone, a
like helps: a new paper with the same last author as one you liked moves up more than one
that shares another author.

### Match names to people

A name is only what stands on a paper. The same person may sign as *Chris* and as
*Christopher*, and two people can share one name. So let Daily arXiv find out who the people
you follow are:

1. Press **Match people…** in the **Followed** tab or under **Preferences**.
2. Press **Match**. It looks up five names about every half minute, and then their Google
   Scholar profiles. Press **Done** to read on meanwhile, and leave the tab open.
3. Look at the names under **To check** and **Not found**.
4. Press **Find photos** for those without one, if you like.

![The people you follow, each with what was found: matched by their papers on ORCID or Google Scholar, two people to choose from, and one chosen by your AI model with the other on offer](docs/people.webp)

| Label | What it means | What to do |
|---|---|---|
| **Same papers on ORCID** | The papers with this name are on this person's [ORCID](https://orcid.org/) record | Nothing. **Change** it if it is wrong |
| **Is it one of these?** | Several people have the name, the papers don't tell enough, or most papers are signed in a similar way | Press **It's them**, or **None of these** |
| **Chosen by your AI model** | It was one of these, and [your AI model chose](#settle-uncertain-matches) this person by the papers | **Keep** it, or press **It's them** on another one below **Or is it one of these?** |
| **Same papers on Google Scholar** | A Google Scholar profile lists the same papers, or a coauthor lists it under this person's name | Nothing. **Change** it if it is wrong |
| **Website your AI model found** | No public record claims the papers. The model named this website, which has the surname on it | Open it, and **Remove** it if it is somebody else |
| **No profile found for the author of these papers** | There are papers, but no public record that claims them | **Enter it** if you know the profile, or leave it |
| **No paper on arXiv is signed like this** | The name may be misspelled | Check the spelling |

**Enter it** and **Change** take the link to an ORCID or Google Scholar profile, to a website
or to a photo, or another name the person signs with. What you say here stays, unless you press
**Look again** for that name.

For a matched person, papers under their other names count too. A name in the preferences has a
**?** as long as it needs a look. Press a name there to see or change who it is.

The place in brackets helps: with `Sergio Boixo (Google)`, someone at Google is chosen
among people of that name. Initials such as `NIST` work too. arXiv itself knows only the name.

#### Google Scholar profiles

Google keeps programs off its search for people, but lets them read a single profile.
[Wikidata](https://www.wikidata.org/) knows the profiles of about four researchers in ten. For
the others, Daily arXiv reads the profiles of people they write papers with, as each lists
colleagues. A profile counts when somebody with whom the person wrote at least two papers lists it
under the same name, up to initials, or when it has the same papers. A list with `Ada M. Li` proves
the profile of `Ada Li`, but `Yu Chen` in a list doesn't prove `Yu-Ao Chen`: then the profile's own
page has to show the papers. The other names someone signs with count here too.

- **Match** does this for new names. **Find … on Google Scholar** does it for all others,
  also for people who were matched by their ORCID record. **Find Google Scholar** below a name
  is for one person.
- Google refuses a server that asks for many pages. So it is at most 40 pages an hour, five
  seconds apart, for all accounts of your Gamma together. The page says when it goes on, which it does by itself
  while the tab is open. Later it goes on where it stopped. The count and Google's break are kept with
  each account's data, so restarting Gamma doesn't reset them. Right after a restart, though, an account
  knows only its own pages, until the others search again. Only Google's refusals start a break. When
  the network is down, or **Paper lookups** are off in Gamma, the search stops and says so.
- When Wikidata doesn't answer, a name with nothing else to go on stays to do, with a note that says so.
  **Look again** tries later. Gamma 0.5.6 gets no answer from Wikidata, so there the search starts
  only from profiles you paste. Update Gamma, or paste the links.
- arXiv doesn't always answer, more so after the many requests of a long match. Daily arXiv then
  asks once more, about ten seconds later or when arXiv says. If it still gets no answer, the names
  it asked about stay to do, nobody counts as searched, and the page says **arXiv didn't answer** and
  when the search goes on. It does so by itself a minute later, or when arXiv says, while the tab is
  open. A lookup under **Match** stops with what happened, such as *arXiv refused the request (503)*.
- In a test with 60 physicists, Wikidata knew 26 profiles, and 26 more were found this way: 8 of
  them after 5 pages, 22 after 50. For the rest, **Search Google Scholar** opens Google's own search.
  Paste the link you find there.

#### Photos

The photo on Google Scholar is used if there is one. For the others, press **Find photo** below a
name or **Find … photos** for all. Daily arXiv reads the websites that ORCID, Google Scholar and Wikidata name,
and your AI model chooses the portrait. It gets the addresses and descriptions of the pictures, not
the pictures. If no website is known, the model may suggest one. Pages without the person's surname don't count.

- Without permission to use your AI model, or without one set up, only a picture counts that is
  named like the person, and the page says so. A picture named after another person of that surname,
  such as Bo Li for Ada Li, or after a group or a lab, doesn't count.
- The search stops after a while. Those it didn't get to stay to do. **Find … photos** tries them once
  more, and below a name the page says that the search ran out of time, so press the button again.
  If the AI model answers with an error, the search stops with the reason, and nobody is marked as searched.
- Three people take one request for websites to try, if they need them, and one for each round in which
  the model chooses, at most four. See [which model it is](#figures-and-ai-summaries).
- **Change** also takes the address of a picture or a website, looks for another photo or removes it.
- If you see a grey figure, Google has no photo of this person, and Daily arXiv doesn't know that yet. Press
  **Change**, then **Look for a photo on the web**.

Names are compared with care: `Jian-Wei Pan` also finds Jianwei Pan, and
`Eric Ma` also finds Eric Y. Ma. When two people sign with exactly the same name, arXiv
doesn't tell their papers apart, so you see both.

## Read your papers

Switch between two views at the top right. Each device remembers its own
choice, so a phone can show the feed while your computer shows the list.

- **Feed view** shows each paper as a post with a figure. Press **more** to read
  the whole abstract, or the small circles to see all authors.
- **List view** shows one paper per line. Press the small arrow, or the line
  beside the title, to open the abstract and the figure.

![The list: one paper per line with authors, category and actions, and one line open to show its summary and abstract](docs/list.webp)

In both views:

| To do this | Do this |
|---|---|
| See everything from what you follow | Open the **Followed** tab |
| See only one author or topic | Press the name or topic, beside the feed or above the papers. Press it again to see everything |
| Search titles, authors and abstracts | Type in **Filter papers** |
| See another day | Press the date and choose one, or use the arrows beside it. If that day wasn't looked up yet, press **Find papers** |
| Look for new papers now | Press **Refresh**, or **Check again** below the date of a day |
| Open the paper on arXiv | Press its title |

It works on phones and follows Gamma's theme and language (English and
Chinese).

![Three phones: the top of the feed, a figure further down, and saved papers in the dark theme](docs/phones.webp)

## Like, save or add to library

| Button | Use it for | Where the paper goes |
|---|---|---|
| **Like** | Papers you enjoyed | The **Liked** tab |
| **Save** | Papers to read later | The **Saved** tab |
| **Add to library** | Papers to read and annotate now | Your current Gamma workspace, as a PDF |
| **Ask AI** | Papers you have a question about | Gamma's AI chat, for [your question](#ask-in-the-chat) |

To do both at once, turn on **Preferences → Save papers I add to the library**.

Liked and saved papers never expire. They stay until you press the button again, however
many there are. Of the daily lists, Gamma keeps the last 60, as arXiv still has the older ones:
choose the day to get it back. All of this is private to your account and the same on
all your devices. If your workspace is shared, a paper you add to the
library is visible to its members.

## Figures and AI summaries

Both are under **Preferences → Cards**.

| Setting | What you get |
|---|---|
| **Figure: First one** | The first figure of the paper. This is the default and uses no AI |
| **Figure: AI's choice** | Your AI model reads the captions and picks the figure that says most |
| **Figure: None** | Text only |
| **AI summaries** | Two or three sentences about each new paper, instead of the start of its abstract. **Show abstract** opens the original |

Figures come from the paper's web page on arXiv. A few papers have no such page
and show no figure.

**Which model is it?** If you choose one for Daily arXiv in **Settings → Extensions →
Daily arXiv → Options → Permissions → Model**, it answers all of Daily arXiv's requests.
Otherwise summaries, and the websites to try for a photo, come from the model of Gamma's chat. Ranking, matching and the choice of
a figure or a photo are questions with set answers, which go to your **Decisions** model in
**Settings → AI → Models**. That is the chat's model too, unless you choose another there.
On a Gamma before extension API 2.4.0, the chat's model chooses figures and photos, and
ranking and matching don't work.

The model counts towards your own bill or subscription. Gamma asks you before Daily
arXiv may use it. In the same place you can change your answer and see today's number of
requests. [Finding photos](#photos) and, if you turn them on, [ranking and
matching](#rank-and-match-with-your-ai-model) use it too. The other features don't. One
request sums up five papers, so a list of 25 takes five. Only the papers in the feed get
one. With **AI's choice**, one request chooses the figures of up to five papers, and a paper
with a single figure takes none. From extension API 2.5.0, Gamma sets no limit on how many
requests an extension makes a day, and still counts each under **Requests today** there. An older
Gamma allows an extension 200 a day, for all of these together.

Once you allowed AI, there is also a **Summarize** button below each abstract that has
no summary yet. It reads the text of the paper too, not only its abstract, and works
with the daily summaries turned off.

An AI can be wrong. Check the abstract before you rely on a number.

## Rank and match with your AI model

Two switches under **Preferences** let your AI model help where the words and the public
records don't tell. Both are off until you turn them on, and Gamma asks you before Daily
arXiv may use the model. They need a Gamma with extension API 2.4.0. See [which model
answers](#figures-and-ai-summaries).

### Rank with your AI model

It is below **Personalized recommendations**, and only there while that is on.

At each check, your model rates every new paper of the day, from unrelated to central to what
you follow and read, and may name one of your keywords as its subject. A paper rated related or
central moves up and counts as recommended. An author you follow still counts more. The model
hides no paper.

- If nothing you follow is named in the paper and the model only recommends it, its reason reads
  **Your AI model rates it close to what you follow and read**.
- A keyword the model sorted the paper under is in **Selected for**, with a sparkle. The paper
  then counts as on that keyword, in the Followed tab and in the count below the date, also when
  its words differ. Press the keyword to see its papers. It goes when you stop following the keyword
  or turn either switch off, and comes back when you turn them on again. While it is gone, and nothing
  else you follow is in the paper, the reason reads **Your AI model relates it to “optical tweezers”**.
- Your model gets all your keywords, followed authors and muted phrases, the titles of your 30
  latest liked or saved papers and of up to 10 library titles. Every request repeats these, so
  the titles are a sample, and all of them still count in the usual ranking. For each new paper
  of the day, it gets the title, up to four authors and the first 500 characters of the abstract.
  Until you follow, like or save something, or import library titles, it has nothing to compare
  papers with and is asked nothing.
- A check rates every new paper of the day, in as many requests as that takes, and the list is
  there to read meanwhile, with **Your AI model is ranking the papers…** above it. One request
  rates up to 100 papers, fewer if you have many or long keywords. A day with 250 new papers takes 3 requests, a cs.LG day of 1,000 takes 10. Every
  keyword is offered: from 255 on, a paper gets a question for each 254 of them. Only a profile so
  long that no paper fits beside it in the 200,000 characters Gamma takes is cut.
- Each paper is rated once. Another check of the same day asks only about its new papers, and
  **Show 25 more** and **Check them again** ask nothing. The ratings stay when you turn the
  switch off, so turning it on again costs nothing for those days.
- If the model can't answer, the day keeps its usual order with a note that says why, such as
  *Update Gamma to rank papers with your AI model.* The ratings it gave before count. The next
  check tries again and goes on with the rest. Before extension API 2.5.0, Gamma gives an
  extension 200 AI requests a day, and the note says when they are used up.

### Settle uncertain matches

**Your AI model settles uncertain matches** is below **Followed authors**, next to
**Match people…**, once you follow someone.

When a name could be one of several people, your model gets the papers signed with it and what
is known of each person, and chooses one only if they clearly fit. Otherwise the choice stays
yours, under **To check**.

- Its choice reads **Chosen by your AI model**, with what ORCID says of this person. Press
  **Keep** to make it your own choice, **It's them** on another one below **Or is it one of
  these?**, or **Change**. If the model answers with an error, the name stays under **To check**.
- On a Gamma before extension API 2.4.0, the switch does nothing, and such names stay under **To check**.
- Your model gets the name, the titles of its 20 newest papers on arXiv with up to eight
  coauthors each, and for each possible person their name, employer and Wikidata description,
  up to five other names, how many of the papers their ORCID record claims, and their Google
  Scholar name and affiliation when known.
- One request covers a lookup that has such a name. Only names with too many possible people to
  fit into one take more. The page looks up five names at a time,
  [the matching after the daily check](#match-new-authors-after-each-check) ten. Names that
  ORCID settles cost nothing.

## Ask in the chat

**About a paper:** press **Ask AI** below it, the speech bubble on a phone. The chat
opens with the paper as a quote. Write your question and send it, for example *How does
this compare with last year's result?* Nothing is sent before you do. The AI gets the
title, authors and abstract, and can read the whole paper on arXiv when your question
needs it. To ask about several papers at once, press **Ask AI** on each, up to six. In
list view on a phone, open the row first.

**About your lists:** type `@` in the chat, choose **Daily arXiv**, and write what you want:

- *What is new today about error correction?*
- *Find the papers of last Tuesday and save the two on optical clocks.*
- *Follow Ada Lovelace and like her latest paper.*

It can read your lists, look up a day, like and save, follow and unfollow, and write
the summaries of a day. Before it changes anything, the chat asks you. Daily arXiv stays
attached for your next messages until you remove it.

![The chat beside the feed: an answer about two papers, and a card that asks before Daily arXiv follows someone](docs/chat.webp)

## Get a daily reminder

Under **Preferences**, turn on **Daily Inbox reminder**, choose a time and
time zone, such as `America/Los_Angeles`, and press **Save and refresh**.
Gamma then checks arXiv every day, also when no browser is open. You get one
Inbox message if there are new papers from what you follow, and none if there aren't. If you
follow nothing yet, any new paper counts. The Gamma server has to be running for this.

arXiv's new list comes out at midnight in New York, Monday to Friday. That is 13:00 in
Shanghai in winter and 12:00 in summer. A check before that time gets the list of the day
before. The preferences say when it is on your clock.

### Match new authors after each check

With the reminder on, **Match new authors after each daily check** is below it. Turn it on
and press **Save and refresh**.

A minute after the daily check, or when the check ends if it takes longer, Gamma looks up the
authors you follow whom nobody looked up yet, ten at a time, on arXiv, ORCID and Wikidata. Then
it looks for the Google Scholar profiles of those who have none and weren't searched yet.

- It goes on for at most about eight minutes, and stops earlier when Google wants a break.
  [Google Scholar's limit](#google-scholar-profiles) of 40 pages an hour holds here too. The
  next day's run goes on with the rest.
- A name whose lookup fails doesn't hold up the others: it stays to do for the next run, and the
  Google Scholar search goes on. When two names in a row fail, the lookups stop for this run.
  When arXiv doesn't answer twice, they stop at once, and so does the Google Scholar search when
  it needs arXiv. In the background, Daily arXiv waits up to two minutes before the second try if
  arXiv asks for that. If nothing got through, Gamma tries the run again a quarter of an hour later.
- It sends no Inbox message. Open **Match people…** to see what it found.
- While it runs, the page says **Matching followed authors in the background…**. Gamma runs one
  background action of Daily arXiv at a time, so **Refresh** and **Save and refresh** can't
  be pressed until it ends. Stop it in Gamma's task tray if you need them now. **Follow** stops it
  too, but then Gamma tries it again within a quarter of an hour.
- It uses your AI model only if [**Your AI model settles uncertain matches**](#settle-uncertain-matches) is on.
- To stop it, turn the switch off and press **Save and refresh**. Turning off the reminder stops it too.

## Save your settings to a file, and load them

Everything is under **Preferences → Your data**.

- **Export my data** downloads one small JSON file with your preferences, the
  papers you liked or saved and who the people you follow are. **Copy instead** puts the same text on the
  clipboard, for a phone app that doesn't offer downloads.
- **Load a file…** reads such a file, here or on another Gamma. First you see what
  is in it. **Load everything** replaces your preferences, adds the papers to
  yours and gets today's list. **Only preferences** leaves your papers alone. Both add
  who the people are.

Loading never removes a paper.

![Preferences with what you follow, the switches for your AI model to settle matches and rank papers, the figure and summary settings and the reminder](docs/preferences.webp)

The file holds only what you chose:

```json
{
  "format": "daily-arxiv-export",
  "formatVersion": 2,
  "exported": "2026-12-24T08:00:00.000Z",
  "preferences": {
    "categories": ["quant-ph"], "authors": ["Ada Lovelace"], "topics": ["optical tweezers"], "exclude": [],
    "personalized": true, "aiRanking": false, "aiMatching": false, "matchDaily": false,
    "figures": "first", "summaries": false, "saveOnAdd": false,
    "zone": "UTC", "schedules": { "refresh": "0 8 * * *" }
  },
  "people": { "Ada Lovelace": { "scholar": "AbCdEfGhIjKl", "orcid": "0000-0002-1825-0097", "names": ["Augusta Ada King"], "site": "https://…", "photo": "https://…" } },
  "papers": [
    { "id": "2612.01234", "title": "…", "liked": "2026-12-24T07:30:00+00:00" },
    { "id": "2612.04321", "title": "…", "saved": "2026-12-24T07:31:00+00:00" }
  ]
}
```

`topics` are your keywords, `exclude` your muted phrases. `schedules` holds the time of the
daily check, and with `matchDaily` the `match` a minute later. `people` has the ids in the
addresses of the Google Scholar and ORCID profiles, the other names someone signs with, their website and
photo, for those who are matched. People whom only your AI model matched, or whose website only
the model found, are left out. `liked` and `saved` say when you pressed the button. The title is only there so that you can read the file.

| Not in the file | How you get it back |
|---|---|
| Abstracts and authors | Daily arXiv asks arXiv for the papers when it loads the file |
| Daily lists | Choose the day and press **Find papers** |
| Figures the AI chose | It chooses again when a paper comes on the screen |
| People your AI model matched, and websites it found | **Match** in **Match people…** finds them again |
| AI summaries | Press **Summarize** below a paper. New daily lists get theirs by the setting |
| Library titles | [Import them](#use-papers-already-in-your-library) on the other Gamma |
| Your permission to use the AI | Gamma asks you again |

Files from every version since 0.3 load too. The daily lists in those of 0.3 and 0.4 are left out.

## Privacy

- To find papers, Gamma sends arXiv only your categories and, for an earlier
  day, its date. A paper you open or add to your library is loaded from arXiv too.
  When you load an exported file, Gamma asks arXiv for its papers by their numbers.
- **Find on arXiv** sends arXiv the numbers of the library papers you chose. For a paper
  without one, or with one arXiv doesn't know, it sends its DOI and words and names from
  its title and authors.
- **Match people**, **Look up**, **Look again**, **Find Google Scholar**, a pasted profile and,
  once you turn it on, the [matching after the daily check](#match-new-authors-after-each-check) send
  the names of the authors you follow, with your categories, to arXiv, and the names and numbers of
  papers found there to ORCID and Wikidata, which also gets the names of their most frequent
  coauthors. ORCID and Wikidata also get ORCID numbers and Google Scholar ids. From Google Scholar,
  your server asks for single profiles. Google sees which, but gets no name. Nobody gets your account
  or your likes.
- **Find photo** and **Look for a photo on the web** ask ORCID, Wikidata and Google Scholar by the
  person's numbers. They send your AI provider the names, what is known of these people, the title of
  a paper, and the text of their web pages. Your server opens these websites and those the model
  suggests. A website you paste goes to your AI model the same way, if you allow it.
- Without pressing one of these, turning on that matching or [**Rank with your AI model**](#rank-with-your-ai-model),
  no name leaves your server. Ranking sends the names you follow to your AI provider.
- Your browser loads a photo from Google Scholar, from Wikimedia Commons (for a picture Wikidata
  names) or from the website where it was found, which then sees your network address and whose
  photo it is. Remove the photo or unfollow the person to stop this.
- Your browser loads the figures from arXiv when a paper comes on the screen. arXiv
  then sees your network address and which paper it is, as if you had opened the
  paper there. **Figure: None** stops this. Your browser also reads the paper's page
  there to tell the corresponding author, when a paper comes on the screen, you open its list
  of authors or press **Summarize**.
- **AI summaries**, **Figure: AI's choice** and **Summarize** send your AI provider the
  titles, abstracts and captions, and for a single summary also text of the paper.
- **Rank with your AI model** sends it the titles, up to four authors and the start of the abstracts
  of each day's new papers, with your keywords, followed authors and muted phrases, the titles of
  your latest liked and saved papers and up to 10 library titles.
- **Your AI model settles uncertain matches** sends it the names it has to tell apart, the titles
  and coauthors of their papers, and what ORCID, Wikidata and Google Scholar say of each
  possible person.
- Without these two switches, your AI provider doesn't get your likes or saves, and the people
  you follow only when you look for photos. In the chat, it gets the papers you press **Ask AI**
  on and what you ask Daily arXiv for there, which can include your likes, saves and follows.
- Otherwise ranking runs on your Gamma server using your account alone. Authors,
  keywords, muted phrases, likes, saves and imported titles stay private.
  No recommendation service receives them.
- Everything is stored in your own account on that server.
- To delete it, turn the extension off in **Settings → Extensions** and
  press **Clear data**. Papers in your library stay.

## Questions

**Why do I see few papers, or none?** The feed says which it is:

| It says | Reason | What helps |
|---|---|---|
| arXiv has nothing new for this day | arXiv publishes nothing on weekends and holidays. On a Saturday or Sunday, Daily arXiv shows Friday's list | Wait for the time at the end of the feed, or press **Check again** later |
| None of the new papers matched | **Personalized recommendations** is off, and none has your authors or keywords | Turn it on, or add keywords |

A paper that was on an earlier list isn't shown again. A list from before version 0.7 has
only what it kept at the time. Press **Check again** below its date.

**How are recommendations chosen?** Daily arXiv reads new submissions and
cross-listings from the [arXiv news feed](https://info.arxiv.org/help/rss.html).
It compares each paper with all papers you liked or saved, the papers by authors
you currently follow on your earlier lists, and any library titles you imported.
A like counts a little more than a save. Using both gives one paper a small extra
boost. Earlier work by followed authors and imported titles are weaker signals.

The closest paper matters most. Another close match can add a small bonus.
Distinctive words, phrases in titles and shared authors help. A shared name
or word alone can affect the order. Discoveries need more evidence, such
as a second distinctive word or a [keyword connection](#how-tracked-keywords-find-related-papers).
Tracked keywords work even before your first like.

**Why is there a paper by someone I don't follow?** Look at **Selected for** or the
recommendation below the authors. Also, an initial matches every
first name that starts with it: `A. Einstein` also finds Anna Einstein.
Enter the first and last name to narrow it down.

**What if I miss a day?** Choose it with the date and press **Find papers**. For
today, Daily arXiv reads arXiv's news feed. For an earlier day, it searches arXiv for the papers
sent in before that day's list. A few can be missing: those that arXiv held back
or added to your category later.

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
  and return with 0.3.0. Versions before 0.5.0 have no figures, summaries or
  earlier days, and saving their preferences resets the settings under **Cards**.
  Versions before 0.7.0 stop with a message when a list has more than 50 entries, or
  more than ten categories, and need the library titles imported again. They keep
  the photos and profile links, but don't count the other names someone signs with.
  Versions before 0.8.0 show no photos from websites and don't rank or match with your AI
  model. Saving their preferences turns those switches and the matching after the daily check off.
  Versions before 0.8.1 ask arXiv only once, and stop the Google Scholar search when it doesn't answer.
  They also take a network that is down for Google refusing, and wait an hour.

## Install by hand

To run your own changed copy, or for Gamma 0.5.2 and 0.5.3. You need access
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

This version needs extension API 2.1. For Gamma 0.5.2 to 0.5.5, which have
API 2.0, run `git checkout v0.3.0` in that folder. For API 1, use commit `0c95daa`.

## Develop

There is nothing to build or install. `server.py` fetches papers, stores
lists, likes and saves, and answers the chat. `writing.py` holds what the AI model is asked. `pairing.py` decides which arXiv paper a
library paper is. `people.py` finds out who somebody is, `scholar.py` their Google Scholar profile and `portraits.py` a photo. `ranking.py` combines BM25-style keyword scoring,
local phrase and acronym expansion, and TF-IDF cosine similarity to earlier
papers. Repeated abstract words have diminishing returns. Selection also
considers topic coverage and title overlap. All indexes are rebuilt on
refresh using the Python standard library. `ui.js` is a plain browser module that uses
Gamma's own React. It also reads the figures and corresponding authors from the papers' pages. `ui.css` styles only this view. `gamma.json` is the
manifest. Keep its id, `daily-arxiv`.

Everything is kept in the storage Gamma gives an extension, a private part of its
SQLite database for each account, so there is no second database to back up. Its keys are:

| Key | What it holds |
|---|---|
| `2026-12-24` | The list of a day, with the summaries and the figures the AI chose |
| `library/2612` | The liked and saved papers with a number from that month, and when they were marked |
| `people` | Who each followed author is: profiles, other names, website and photo |
| `scholar` | The Google Scholar profiles that were seen on the way, and which pages were read |
| `titles` | The titles imported from the library |
| `matching` | While the background matching runs: since when (`started`) and for whom (`names`). The next `refresh`, `summaries` or `match` removes one that a stopped match left behind |

A day's list also keeps what the AI model said: `ratings` as `{id: [score 0 to 3, keyword or ""]}`,
`rankProblem`, the sentence for the reader when it couldn't rank, and `"ranking": true` while
the model rates the day. A paper it sorted under a keyword has `sorted: [keyword]`, which counts
while the keyword is followed and both switches are on, and its `recommendation` can be
`{"source": "ai", "terms": []}`, with a `topic` when the model named a keyword. The empty `terms`
let 0.7 show such a list. Somebody the model matched has `"state": "sure"` and `"by": "ai"`,
and keeps the other `options`. A stopped job can leave `matching` or `ranking` behind. The next job
removes `matching`, and the next check of the day writes the list anew without `ranking`. Until then
the page counts `matching` only while a job runs and for an hour after `started`, and `ranking` only
while a job runs.

Preferences are the extension's settings, a small JSON object. `aiRanking`, `aiMatching` and
`matchDaily` are the three switches of 0.8, all `false` until the reader turns them on. The
background action `match` does the matching after the daily check, by the `match` schedule. A
scheduled run returns at once while `matchDaily` is off. It answers `{looked, scholar, left}`. The
manifest asks for extension API 2.1. Ranking, AI matching and the choices by decision check
`ctx.ai.decisions_available` from API 2.4.0, and the figure and photo choices use `ctx.ai.json`
without it. [What arXiv offers](docs/arxiv.md#questions-for-the-ai-model) explains these requests.

Nothing here sets a hard limit on what a reader enters, keeps or does, unless a service or Gamma
requires one. Work too large for one request is split into several where it can be. The limits
that stay, and why:

- Google Scholar: 40 pages an hour, five seconds apart, and an hour's break when Google refuses two
  pages in a row (`PAGES`, `PACE` and `rest` in `scholar.py`). Google shuts out a server that asks more.
- arXiv: three seconds between two requests, as arXiv asks. Its feed holds 2000 entries
  (`PAGE`), so categories that fill one are read in parts. A search that fails in a way that may pass
  is asked once more, after ten seconds (`PAUSE`) or the `Retry-After` arXiv sends, if that is at
  most 20 seconds while the browser waits (`PATIENCE`) or 120 in the background (`LATER`). Gamma's
  proxy may cut an action after about 100 seconds, and a background one holds up the next.
- The decision API: 200,000 characters a request, 400 questions, 255 values a choice and 1,024
  characters a value. Requests are cut or split to fit (`ASKING`, `RATE_ROOM` and `RATE_BATCH` in
  `writing.py`). Before extension API 2.5.0, Gamma also allows 200 AI requests a day.
- Gamma 0.5.7 and older keep 32 KiB of settings, 1 MiB for each key and 32 MiB in all. There a
  list keeps some 400 papers, and the oldest list goes first when the storage is full (`choose` in
  `_pick` and `_save` in `server.py`). The Google Scholar graph keeps its latest 2000 profiles.
- 60 daily lists (`HISTORY`), as arXiv still has the older ones.
- Time: the background match works about eight minutes (`WORK`), as Gamma runs one background
  action at a time and a check would wait. A photo search begins nothing new after 45 seconds
  (`portraits.PATIENCE`), as the browser waits and Gamma's proxy may cut a call at about 100
  seconds. Whatever is left goes on in the next run or press.
- The chat gets 20,000 characters per answer and reads on with `skip`.

```sh
python3 -m unittest   # ranking, days, people, photos, matching, notifications, marks, library papers and AI requests
node --test           # rendering, recommendation reasons, lists, library papers, import and export
```

The pictures and the tests use invented papers and people. The tests need no network. [What arXiv offers](docs/arxiv.md)
explains where lists, figures and corresponding authors come from. See
[how to build a Gamma extension](https://github.com/tim4431/gamma/blob/main/docs/extensions/README.md).

The idea came from [dailyarxiv_bot](https://github.com/AVKGitHub1/dailyarxiv_bot).
The code was written independently. Thank you to arXiv for use of its open
access interoperability. This extension isn't affiliated with or endorsed by
arXiv.

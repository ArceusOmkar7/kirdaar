# Ingest: from an EPUB to who knows what

Status, 25 December: *Crime and Punishment*, Parts I and II, is in the app. The pipeline worked out the cast (75 people),
the scenes (107) and who knows which paragraphs, for about ₹10, using `--map-only`. A reviewer (Claude) then compared the
result with the text and wrote the rest: situations, opening lines, voices and spoiler facts. All of that is in `books/crime.json`,
laid over the machine's `books/crime.auto.json`.

What the review found:

- **Razumihin** (351 paragraphs): read by their first lines; nothing he should not know.
- **Nastasya** (156): two of Raskolnikov's silent thoughts ("All's discovered. Resist or open?") were counted as heard,
  because the book prints thoughts in quotation marks. Removed.
- **Raskolnikov**: given too little. Long speeches made to him, a letter he reads and his dream were missing. The story follows
  him, so he now has every scene he is in, less nine passages where he is absent, asleep, or the narrator looks ahead.
- The step where 105B writes summaries broke off with malformed output, so facts, voices and openings have **not** been
  produced by the pipeline for any book. *Dracula* has not been run through it, so there is no score against the hand-made map.

    python -m kirdaar.ingest crime --split              # chapters found; free
    python -m kirdaar.ingest crime --to 14 --estimate   # full rehearsal with a stand-in for the API; free
    python -m kirdaar.ingest crime --to 14              # the real run; can be stopped and started again
    python -m kirdaar.ingest.score dracula              # compare with the hand-written map; free

## Steps

1. **Chapters and documents** (code). Chapters are counted through the whole book. If most chapters open with a
   letter or diary heading, each document is a unit. For *Dracula* this gives exactly the 110 documents, ids and
   paragraphs that the hand-written settings give, without using them.
2. **Cast.** Code collects every capitalised name with its count, first chapter and sample lines. 105B only sorts
   that list into people, so it cannot add a name that is not printed. Each form of a name keeps the chapter it first appears in;
   names gained later (Mina Harker) are marked and not used before that chapter.
3. **Paragraph questions** (Prism). For every paragraph: is this person there and awake; whose private thought
   is it; who speaks; does a new scene begin; is it something the people there don't notice. Scenes are then cut by code, where
   the place or time changes or someone comes or goes for good.
4. **Papers and things told** (105B, then Prism). Letters printed inside a scene belong to their writer and readers,
   not to whoever is in the room.
5. **Grants** (code). See the rules below.
6. **Later reading** (Prism, books of documents only). For each document, each earlier document and each person there: have they now read it?
7. **Facts, voice, situations, openings.** Facts carry the chapter the reader learns them and the chapter each main
   character does. A voice is drawn only from the person's own lines up to the first chapter in which they can be talked to.
   Sentences of a situation that the known text does not support are dropped.

## When someone knows a paragraph

- They wrote it, were sent it (unless the text says it was not opened), pasted it in their diary, or read it.
- Or they were there (P at least 0.9), and it holds nobody else's private thoughts.
- If it mixes private thoughts and speech, they know only the words in quotation marks. If those words may
  themselves be thoughts ("he thought", "flashed through his mind"), they know nothing of it.
- Everything else is unknown to them. `reader_only.json` lists the paragraphs that nobody is known to know.

Every grant carries a quote. Code copies it from the text, or checks one written by the model against the text, and the run
stops if any quote is missing. A quote slightly miscopied by the model is replaced by the real words; otherwise the claim goes to `rejected.json`.
This proves that the quote exists, not that it proves the claim. That still needs a reader.

## Files

`books/<slug>.ingest/`: `cast`, `units`, `knowledge` (each grant with how, chapter, paragraphs and quote), `told`, `facts`,
`reader_only`, `rejected`, `cost`, and `cache/` (every paid answer; keep it, or the next run pays again).
`overrides.json` holds corrections by hand, and the pipeline never writes it:

    {"merge":  [{"from": "id", "into": "id", "why": "..."}],
     "remove": [{"who": "id", "unit": "13.4", "paragraphs": [[2, 5]], "why": "..."}],
     "add":    [{"who": "id", "unit": "13.4", "chapter": 13, "paragraphs": [[6, 6]], "quote": "...", "at": 6, "why": "..."}]}

`books/<slug>.auto.json` is for the app: `IngestedBook("crime")` from `kirdaar.ingest.book` behaves like `Book`.
It has `knows` ({unit: chapter}) and `witnessed` ({unit: [[first, last, chapter]]}) in the same form as the hand-written map, and adds
`heard`, the same but for speech only. Code that ignores `heard` stays safe: the character just knows less. For a narrated book, unit ids are
scenes and paragraph numbers start at 1 in each scene, so the text must come from `IngestedBook.segments`.

## The trial

Prism, *Crime and Punishment*, 173 paragraphs: chapter 1, the murder (chapter 7), and Raskolnikov with Zametov and then Razumihin (chapter 13).
Raw output: `books/crime.ingest/trial.txt`. Checked by Claude against the text, after seeing the output, so not blind.

| Is this named person there? (761 questions) | Right yes | Wrong yes | Missed |
|---|---|---|---|
| Limit 0.9 (used) | 281 | 2 | 15 |
| Limit 0.8 | 289 | 12 | 7 |

- The two wrong ones: Lizaveta one paragraph before she is seen (she is in the next room), and Nastasya for an unknown woman in a crowd.
  Both are single paragraphs that don't name the person, so such grants are now refused. That rule was made after seeing them and is untested on new text.
- A person given only as "the landlady" was placed at the pawnbroker's in 28 paragraphs where she is not present. People are therefore
  asked about only where their own name is printed nearby. An unnamed character cannot be handled yet.
- 105B did the whole job badly when asked for it in tables: it merged the pawnbroker with the landlady,
  miscopied quotes, and invented spellings ("Raskidnikov"). With reasoning on, it ran past 12,000 tokens on a single chapter. That is why Prism does this work.

## Known weak points

- Prism's "whose thought" answers were only looked over, not scored. For the person through whose eyes a scene is told, the narrator's words are counted as theirs.
- Being told something off the page is recorded in `told.json` but grants no text.
- Later reading is checked only between documents, not for a letter in a novel that someone reads chapters later.
- Someone who saw an event and then forgot it (Jonathan in London, chapter 13) will still be granted it. This needs an override.
- A diary paragraph about a shared event is granted to the others who were there only if Prism finds no private thought in it.
- Main characters who die before the last chapter get `to_chapter`; this too is unmeasured.
- Going further into a book changes the cast list, and so many of the questions. Ingesting to chapter 27 after chapter 14 pays again for
  much of the first part. Ingest as far as you need in one go.

Estimated price (rehearsal, 4 characters a token, so rough): *Crime* to 14 about ₹21, whole about ₹63; *Dracula* to 14 about ₹24, to 27 about ₹63.

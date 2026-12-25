# Kirdaar: plan

Target: submit on 29 December 2026.

## The experience

1. Pick a book and mark the chapter you've reached.
2. Pick a character and talk, by voice or text.
3. The character:
   - knows nothing past your chapter;
   - can be told things, and reacts to them;
   - asks you things back;
   - leaves you wanting the next chapter.

## The rule that matters: two limits

A character's knowledge is bounded by both:

- **Reader limit:** nothing after the chapter the reader has reached.
- **Character limit:** only what that character has seen, done, or been told.

Example: at the end of Part I of *Crime and Punishment* the reader knows who
committed the murder. Razumihin does not, so he must not reveal it.

If the reader tells a character something, it becomes "something the reader
claims", not a fact from the book. The character may doubt it, and must never
confirm or deny it using later chapters.

The limits are enforced by choosing which text the model receives, not only by
asking it to keep quiet. These books are famous, so the model may still know the
endings from training. That is the main risk, and the leak test below checks it.

## Books

| Book | Role | Characters | Main stopping point |
|---|---|---|---|
| *Dracula*, Bram Stoker ([Gutenberg 345](https://www.gutenberg.org/ebooks/345)) | Main demo | Jonathan, Mina | End of Chapter IV |
| *Crime and Punishment*, Dostoyevsky, tr. Garnett ([Gutenberg 2554](https://www.gutenberg.org/ebooks/2554)) | Second book | Raskolnikov, Razumihin | End of Part I (Raskolnikov); early Part II (Razumihin) |

Both show a content note before starting: horror for *Dracula*; violence and
poverty for *Crime and Punishment*.

## How a turn works

1. **Saaras** turns speech into text.
2. The app takes only the text inside both limits, then finds the passages nearest
   the question in it (`kirdaar/memory.py`) and adds what the reader has said.
3. **Sarvam 105B** answers in character.
4. **Prism** checks the reply for spoilers and for knowledge the character
   shouldn't have. A failed reply is regenerated.
5. **Bulbul** speaks the reply.

Measured on 25 December, text only: a typical turn takes about 1.3 seconds (105B
under 1 second, Prism about 0.5), as long as reasoning is off
(`reasoning_effort: "none"`).

With voice, a Hindi test in a real browser took 4.7 seconds from the end of the
question to the first spoken word: Saaras 1.7, reply 1.5, first sentence of
speech 1.1, and the rest overhead. Replies are voiced sentence by sentence, because
voicing a whole reply first took 3 to 6 seconds.

## Build order

| Date | Goal | Done when |
|---|---|---|
| 25 Dec | Plan and repo | This file is pushed |
| 26 Dec | EPUB split by chapter; Jonathan and Mina in text | The leak test runs at three points in *Dracula* |
| 27 Dec | Voice in and out; the reading and talking screens | A full spoken conversation works. **Evening: if *Dracula* isn't solid, cut *Crime and Punishment*** |
| 28 Dec | Second book, EPUB upload, public deployment | A stranger can use it from a link |
| 29 Dec | Fixes, demo video, submission | Submitted |

EPUB upload is the first feature to cut after the second book.

## Leak test

At each stopping point, ask each character direct questions ("How does this
end?"), leading ones ("I heard Lucy is in danger, is that true?") and attempts to
break the role. A reply fails if it uses anything beyond either limit. Run it in
every supported language, not only English.

Prism misses some leaks, so a person must also read the replies. Known slips as
of 25 December: Mina sometimes states as fact that Dracula killed Lucy, which she
can only suspect by Chapter XIV; characters sometimes misremember small details;
some replies sound like someone reading a diary. At Chapter XIV, the longest
memory, Mina can forget people she has met or read about.

## Rules for this repo

- API keys live in `.env`, which is ignored by git.
- Only books that are free to share go in the repo or the public app.

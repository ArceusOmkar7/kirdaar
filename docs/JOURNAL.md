# Build journal

What we ran into while building Kirdaar, and what we did about it. Newest last.
Figures come from our own small tests, so treat them as signs, not proof.

## 25 December: from idea to talking characters

**Which book?** Schoolbook stories were free but nobody wanted to read them. *Dracula*
is public domain, gripping, and made of diaries and letters. That turned out to be
the key: every document has a writer and readers, so "who knows what" can be worked
out from the text.

**Two limits, not one.** We began with "nothing past the reader's chapter". That is not
enough: the reader knows Lucy dies in chapter 12, but Mina only hears in 13. Each
character now has their own list of what they know and since when.

**Empty replies.** Sarvam 105B returned nothing: it had spent every token on hidden
reasoning. Sending `reasoning_effort: null` does not turn it off. The string `"none"` does.

**The model has read the book.** Locked in a castle, Jonathan described marks on the
throat of Lucy, whom he has never heard of. Keeping later text out of the prompt cannot
prevent this, so Prism now checks every reply before anyone sees it.

**The checker missed leaks.** It passed Jonathan hinting at something seven chapters
ahead. It had scored 0.20 where harmless replies score about 0.03; our cutoff was 0.5.
Lesson: read the replies. A pass mark alone told us nothing was wrong.

**A name can be a spoiler.** We called her "Mina Harker" before her wedding.

## Memory

**Forgetting that was not forgetting.** Characters denied things they had written. The cause
was often our own checker rejecting true answers, and a retry note that then told them to
talk about something else.

**The book does not fit.** By the last chapter each character knows about 150,000 words,
more than the model's 128K tokens. We tried three designs:

| Design | What we found |
|---|---|
| Everything in the prompt | Good recall early on; about 60K tokens by chapter 14, refused by chapter 21 |
| AI-written summary cards | About 11% of notes had a wrong fact or date, even after automatic checks |
| Retrieval (chosen) | About 4.5K tokens at any chapter, roughly a quarter of the cost |

**Retrieval details that mattered.** Sarvam's embeddings match a Hindi question to English
text directly. Searching each passage *and* the scene around it raised answers found from
125 to 133 of 140. The filter for what a character may know runs before the search.

**"I" is not always you.** Mina retold Jonathan's diary as if she had been the prisoner.
Each recalled passage now says whether it is her own words or someone else's.

**Invented memories.** Asked where she married, Mina named the wrong city. Basic facts of a
life are now always present, and Prism also flags claims with no support in memory. Set too
strictly, that check refused true answers, so it only stops clear inventions.

**Where it stands.** On 12 new questions in four languages: 40 of 48 right (English 12 of 12,
Marathi 8 of 12), before the last adjustment to that check.

## Voice

**Glued sentences.** We voiced sentence by sentence to save time, and it sounded like it.
Each reply is now one continuous stream. Speech is also transcribed during pauses, so the
wait fell from 3.6-5.1 seconds to about 2.7-3.1 in our browser test.

**No emotion setting.** Bulbul has none. Prism now names the mood of each reply and that sets
speed, pitch and volume, and characters are told to act the feeling in the words themselves:
broken sentences when afraid, few words in grief. The words made the bigger difference.

## A second book

**A narrator changes everything.** *Dracula* is made of papers with writers and readers. *Crime and
Punishment* has a narrator who sees into Raskolnikov's head. We ask Prism, paragraph by paragraph,
who is there and whose private thought it is, and give each person only what they lived through.

**Thoughts look like speech.** Dostoyevsky's translator puts silent thoughts in quotation marks, so the maid
"heard" Raskolnikov think "All's discovered." We found it by reading what she had been given.

**He confessed to everyone.** Asked who killed the pawnbroker, Raskolnikov said "I did it", and the
book's tension was gone. Characters can now have secrets: told to dodge, and stopped if they admit it
outright. Accused, he now says: "And what if I had passed that house? A man may walk."

**Names from training.** Razumihin made up facts about Sonia, whom he has not met. If the reader
mentions a name that is not in a character's memory, the character is now told they have never heard it.

## How it looks

**Plain was not enough.** The first version worked but felt like a form. Each book now has its own colours, drawn scene and
faceless portraits, titles step across the page, and small things move. See [DESIGN.md](DESIGN.md).

**Can Sarvam draw?** Not as an illustrator: 105B left a scene unfinished and made a portrait of grey blocks. As an art
director it did well, choosing setting, clothes and colours for three books it was only told the names of.

**The microphone failed on a real Android phone.** We could not reproduce it on a computer, and our message blamed permissions
whatever had happened. The app now tries again with plainer settings, and says which problem it met.

**Too elegant.** The first chat screen was handsome and stiff. It is now a sticker book: bright, outlined, with faces that wake up and
talk. Reading stays calm, so opening a chat feels like the characters coming alive.

**Which book is this?** For books readers add, we read the title and author from the file and otherwise search. Google Books refuses
keyless searches once a shared daily limit is used up, so we use Open Library. It knows Hindi and Marathi titles, but a messy file name
("the guide rk narayan") did not find the novel, so readers must be able to correct the words. (Not in the app yet.)

## Any book

**Uploads.** A reader can add an English EPUB. It stays in their browser. Each chapter they finish is worked out in 5 to 20 seconds for
about ₹0.70: who is in it, who was there for each paragraph, and what each person feels now. The server keeps nothing.

**What went wrong on the way**, tried on *Pride and Prejudice* and *Wuthering Heights*:

- Asked for the cast as JSON, 105B ran on until the answer broke. Asked for one plain line per name, it did not.
- It invented a narrator for Austen. Counting "I" outside quotation marks settles that, and Prism picks who the "I" is.
- Lizzy and Elizabeth were two people, while Mr. and Mrs. Heathcliff were one. Prism now compares names in pairs, and code never joins a Mr. to a Mrs.
- "Mrs." ended sentences, which cut the notes in half.

**No list of spoilers for an unknown book?** For a famous one, what the model already knows is exactly what it could let slip. So it lists the
book's biggest spoilers once, and Prism guards each of them until a chapter tells it.

**The character who could not speak.** The first real reader's book, a recent thriller, had a hero who answered every question with our
fallback line. Asked for a book's spoilers, the model listed its premise, along with twists it made up. So he was silenced for naming his own job.
Now whatever the story has already told stops being a spoiler, a guessed spoiler needs a clear hit to block a reply, and the check for
invented memories does most of the work. On a stand-in story, blocked true answers fell from 10 of 30 to none, and 18 of 18 leaks were caught.

**Two people called "I".** In the same thriller the first portrait was of the wrong person. The file set its chapter headings as ordinary lines,
so the book was cut into equal slabs, and the first slab held one character's diary and another's first chapter. Written-out headings and
diaries are now found (71 chapters instead of 22 slabs), a diary belongs to the person in its heading, and a nameless narrator is redrawn once
the book names them. Asking Prism whether two passages had the same narrator did not work: it took one man for three.

## Mistakes in how we worked

- **Testing cost far too much.** Sending the whole book with every test reply used up our
  credits. Tests now have a hard shared limit, and the public site has a daily one.
- **Changing rules in a hurry.** A spoiler rule added minutes before a test blocked true
  answers and spoiled the result. New rules now get tried on saved replies first.
- **Questions stop being fair once read.** After looking at the misses, we needed new ones.

## Still open

- Marathi and Gujarati are weaker than English and Hindi: more small slips and odd phrasing.
- At chapter 14 Jonathan can sound frightened when he should be relieved.
- *Crime and Punishment* has people to talk to only up to the end of Part II, and its spoiler
  test has been run only in English and Hindi.
- Books readers add are not checked by anyone, so their people slip up more than ours. They have been tried on the first
  chapters of two novels only, and work only in English.
- The microphone fix has not been confirmed on the phone that failed, nor tried with background noise.

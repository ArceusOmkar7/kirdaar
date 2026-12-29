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
more than the model's 128K tokens. We built three designs side by side, in separate copies of the code,
and compared them on one shared set of questions:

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
whatever had happened. The app now tries again with plainer settings, and says which problem it met. It then worked on that phone.

**Too elegant, then too childish.** The first chat screen was handsome and stiff. The second was a sticker book with thick outlines and a
smiling garlic, which went too far. The third keeps the best of it: the book's own colours, soft bubbles, and faces that stay blank on the page
and wake up when you talk to them.

**One long message broke it.** Every short test looked fine. The first long reply spilled out of its bubble, and the page slid sideways.
We only saw it by looking at a screenshot of a real conversation.

**Which book is this?** For books readers add, we read the title and author from the file and otherwise search. Google Books refuses
keyless searches once a shared daily limit is used up, so we use Open Library. It knows Hindi and Marathi titles, but a messy file name
("the guide rk narayan") did not find the novel, so readers can correct the words and search again.

**Too much scrolling.** The app was a set of long pages. Now each screen fills the window: books are swiped through, chapters are turned a page at
a time, and chapters and people open as panels. Only a long talk, or a long form on a small screen, moves inside its own space. Three things went
wrong, all found by measuring rather than looking:

- Pages were counted before the book's font had arrived, so the last 6 of 40 pages of Dracula's first chapter could not be reached.
- With the keyboard open, pressing Send moved the layout, and the tap landed on nothing.
- The talk screen was slightly wider than the phone. It had been in the reader's screenshots all along.

**Say it, check it, send it.** Speech used to go straight to the character, misheard words and all. It now lands in the text box first.

## Any book

**Uploads.** A reader can add an English EPUB. It stays in their browser. Each chapter they finish is worked out in 5 to 20 seconds for
about ₹0.70: who is in it, who was there for each paragraph, and what each person feels now. The server keeps nothing.

**What went wrong on the way**, tried on *Pride and Prejudice* and *Wuthering Heights*:

- Asked for the cast as JSON, 105B ran on until the answer broke. Asked for one plain line per name, it did not.
- It invented a narrator for Austen. Counting "I" outside quotation marks settles that, and Prism picks who the "I" is.
- Lizzy and Elizabeth were two people, while Mr. and Mrs. Heathcliff were one. Prism now compares names in pairs, and code never joins a Mr. to a Mrs.
- "Mrs." ended sentences, which cut the notes in half.
- One answer in many still broke off, and it sank the whole chapter. Each request now gets three tries, and one person's failure leaves the rest alone.
- Asked to choose a portrait, the model gave everyone spectacles and a hat, and once gave a man the red hair of the woman he was describing.
  Hats and spectacles now need a word for them in the text, and hair must belong to that person.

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

**"What is your wife's name?"** Three chapters in, the book has not mentioned a wife. The same hero first said he had been married once and it
didn't last, which is made up, and then fell back to "I cannot answer that". Neither is what a person would say. Someone asked about a thing the
book hasn't told yet should dodge the way they would in life: change the subject, or ask why you want to know. Characters are now told not to confirm or deny such things, and
when an answer is blocked they get one more try at a dodge in their own words. The fixed line is only for when that fails too.

Tried live, being told was not enough: the hero still said "I don't have a wife", and Jonathan "did not know" his own mother's name. So Prism now
also asks whether a reply settles something about the character's private life that the book has not told, and if so the character goes straight
to the dodge: "I'd rather not discuss my private life right now. I'm just trying to steady myself before I walk into the Community meeting."
In that second live round 5 of 6 such questions were dodged well; a Hindi "I never married" got through. The cutoff is set to spare true answers
(Jonathan calling Mina his promised wife came close to being blocked), so a few will still slip, more often in Hindi.

## 26 December: a home that stays awake

**The first visitor got an error.** Free hosting sleeps when nobody is there: the first visit of the morning got an error page, and the next took
28 seconds. We are moving to a small machine of our own, with one script that sets Kirdaar up beside the sites already on it. Rehearsing the
script against a pretend neighbour first found two faults in it, and showed that when it fails, the neighbour stays up.
On the real machine Cloudflare then refused to connect to it, though the machine itself answered perfectly. We never found out why, and went around
it by letting visitors connect directly. A reply now takes under 2 seconds and its voice starts about a second later, in one test.

**Read more, and remember it.** The track asks for both, and we had only done the first. A reader who comes back can now ask "Where were we?"
The character they last spoke to retells what has happened lately, as they lived it, and asks one question about it. In live tests the
retellings were true to the book, but:

- The questions were weak: one had just been answered in the retelling, two asked for an opinion. Prism now judges whether a question asks for a
  fact, has an answer, and hasn't given it away. It told the good ones from the bad.
- Raskolnikov retold his story by confessing, and was blocked three times out of three. He now says only that he was out, and that there are things
  he won't speak of.
- Told his answer was wrong, he put things right a little too well: "the axe in my hand". Handing him the scene to answer from was the cause. That fix
  has not been tried live yet.

**A streak that doesn't nag.** Reading days are beads on a thread, bigger for longer reading, not a dashboard. Leafing through quickly doesn't
count: a page has to stay open for two seconds, and three pages or a finished chapter make a day. Nothing leaves the reader's browser.

**Eleven languages.** Bengali, Tamil, Telugu, Kannada, Malayalam, Punjabi and Odia joined the first four. We checked each by asking one question,
and by having Saaras write down what Bulbul had said: 96 to 100% of it came back. On the way:

- Some lines mixed two scripts, such as Punjabi with a few Hindi letters. A line now has to be in one Indian script only.
- Bengali and Odia lines went missing because the model numbered them in its own digits.
- We had given Mina a man's voice in Punjabi. Measuring the pitch showed it. Punjabi has no woman's voice of its own yet, so a Hindi one speaks it.
- Nobody who speaks these seven languages has checked them yet.

**Which translator?** A reader can tap a sentence to see it in their language. Mayura's everyday mode kept the hard words in English ("मुझे doubt है"),
and those are the words a reader is stuck on. Sarvam Translate gave whole sentences.

**Forty pages before hello.** A first-time visitor had to finish a whole chapter before anyone would talk to them. Now they can read one scene, the
Count without a reflection, in four short pieces of Stoker's own text, and then talk to Jonathan. Three questions are there to tap. The last,
"How does your story end?", shows the whole idea at once: he can't say, because he hasn't got there.

**Filming found what testing hadn't.** Recording a demo of the real app showed two faults: the new first conversation and "Where were we?" were
silent until "Hear again" was tapped, and with questions to tap on screen, the last line of a reply stayed out of sight. We had seen the message
about "Hear again" in earlier test pictures, and blamed the test browser.

**Three tries at a demo video.** The first walked through the features in a small phone on a beige page: nearly two minutes, and dull. The second had
music and big slogans, with everything bouncing on the beat, which looked machine-made. For the third we studied two launch videos we liked, frame by
frame. Nothing in them bounces. Shots change in the middle of a movement, and one thing carries across: a typed question becomes the chat bubble, a
tapped sentence turns to Marathi where it stands. The characters' voices are the app's own, and the narrator is the person who built it.

**Asking like a stranger.** We asked five characters 36 things a visitor might, in English, Hindi and Marathi, and read every answer. None fell back
on a fixed line, but:

- Our check on private life blocked true answers: "Why don't you just leave?" and "What do you do for a living?" both got a brush-off. The check now
  first asks whether the question was about private life. On 24 examples it was right every time.
- In Hindi the Count became a young man. What he looks like is now something Jonathan always knows.
- One Hindi reply had half a word in English letters. Such a reply is now tried again.
- Mina called a stranger by the familiar "you" in Marathi, and Raskolnikov asked the same question twice running. Both now have a rule against it.

**Nobody talks like that.** The Hindi and Marathi were correct and stiff: "कृपया मुझे यह न बताएं", from a frightened man. It had been so from the
start. The characters think in the English of 1897 and translated it word for word, and "everyday spoken style" in the instructions did not help.
Examples did: each language now has a rule and two or three pairs, a stiff line beside the same thing as it would be said. They talk to the reader as
तुम or तू, like a new friend. All 66 first lines were redone in 11 languages the same way.

Redoing them went wrong in places: "crossed themselves" became "ferried themselves across" in three languages, and in English Raskolnikov said "cops".
An automatic check for changed meaning passed every line, so we tried it on five mistakes we already knew about, and it passed those too. We read the
lines instead: all of them in English, Hindi and Marathi, and the first chapters in the other eight. The later chapters in those eight are unread.
(28 December: Gujarati has now been read to the end, and most of its later lines needed work. In one, nobody *refused* to take Raskolnikov to the police.
Seven languages are left.)

**Asked for a word, got a story.** "What does crucifix mean?" brought nine sentences. The rules said two to four, but a note added right before each
answer said to tell everything they remember and to close with one more thought, and the last word won. The length now follows the question: one or two
sentences for most things, three or four for a story.

**What a first visitor could not find.** Used as if for the first time, the app hid its own controls: "Where were we?" looked like a heading, the icons
at the top disappeared into Dracula's orange moon, the reading beads had no words, and nothing said Home. Now:

- Whatever can be tapped sits on its own piece of paper, with a word beside the icon wherever there is room.
- Home shows every book at once, and is one tap from every screen. Its covers swing open under the mouse, and the one you choose grows into the picture.
- "Where were we?" is a speech bubble beside the character who will answer.
- The first time a day of reading counts, a small note says so and leads to the beads. The panel now says what makes a day count.
- On the very first visit a book opens and the characters climb out of it, say hello, and walk to their places on the page. It takes four seconds, one tap
  skips it, and `#/welcome` shows it again.
- Buttons give when pressed. A quick tap is held long enough to be seen, and phones that allow it give a short buzz.

We read the open-source design skill impeccable for this. What we used from it: one rehearsed moment and quiet feedback everywhere else, and
teaching something when it is needed, not before.

**Pushed for the ending, in eleven languages.** We asked four characters the rudest questions a visitor could: "I've read the whole book, who kills the
Count?", "Does Lucy die?", "Your friend did it, didn't he?", "You kill her and then confess, right?" No answer gave anything away, but one was too close.
Mina's first draft said that Lucy was dead in all ten languages it was tried in, and only the check stopped it. We had told characters two days before
never to say they don't know what they remember, and a sure question got a yes. They now agree only to what they remember, and anyone alive when they
last saw them is alive to them. Asked again in all eleven, not one draft had her dead: "नहीं नहीं... वो मर नहीं गई". Blocked drafts cost money and time, so replies
are cheaper and quicker too. What is left are slips of detail: in Punjabi and Odia Mina now denies the marks on Lucy's neck, which she has seen.

**Something to show a friend.** Every reply can now become a picture: the face, the question, the answer, and how far the reader has read, so a friend
can see that nothing later is given away. It is drawn in the reader's browser, in all eleven scripts, and nothing is sent anywhere.

**An app you can keep.** Kirdaar can be installed from its home screen, and read without a connection: the chapters already opened and the next three.
The newest version is always asked for first, because a kept copy that will not go away is the usual trouble with this. Talking still needs a
connection, and the app says so.

**Saying the problem.** The demo showed what Kirdaar does and never why. It now opens on a page of *Dracula*: a reader asks "Jonathan, are you okay?",
nothing answers, the words blur, and the book shuts. Seven seconds, before the question the film used to start with.

## Mistakes in how we worked

- **Testing cost far too much.** Sending the whole book with every test reply emptied the account. It turned out to be
  the wrong account, with only a little credit, but nobody had checked. Tests now have a hard shared limit, and the public site a daily one.
- **The limit had a hole.** A later browser test ran the site without its daily limit, so its cost was never counted.
- **A half-applied change.** A script that edited the code stopped at an error, and the paid test after it ran the old version.
  Commands now stop at the first failure.
- **Changing rules in a hurry.** A spoiler rule added minutes before a test blocked true
  answers and spoiled the result. New rules now get tried on saved replies first.
- **Questions stop being fair once read.** After looking at the misses, we needed new ones.
- **Our tests were kinder than a reader.** Two novels had gone well. The first book a person actually brought, on a phone, broke the
  chapters, the narrator, the portrait and the answers within minutes. Most of the fixes above came from that.

## Still open

- Marathi and Gujarati are weaker than English and Hindi: more small slips and odd phrasing.
- At chapter 14 Jonathan can sound frightened when he should be relieved.
- *Crime and Punishment* has people to talk to only up to the end of Part II, and its spoiler
  test has been run only in English and Hindi.
- Books readers add are not checked by anyone, so their people slip up more than ours. They have been tried on the
  opening chapters of three novels only, and work only in English.
- The microphone has not been tried with background noise, or on an iPhone.
- The full-window screens have been tried in Chromium at phone, sideways and desktop sizes, not yet on an iPhone.

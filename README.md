# Kirdaar

**Talk to the characters in the book you're reading. They only know what you've read.**

**Try it: https://kirdaar.omkarmahindrakar.tech**

[![Watch the 49-second demo: Jonathan asks whether he is a guest or a prisoner](docs/img/demo.jpg)](https://youtu.be/SSgEuEclm4U)

**[Watch the demo](https://youtu.be/SSgEuEclm4U)** (49 seconds, sound on)

No login needed. If it is ever down, there is a [second copy](https://kirdaar-8ki9.onrender.com), which can take a minute to wake.

Kirdaar (किरदार, "character") lets you stop at any chapter and have a spoken
conversation with someone in the story, in English or any of ten Indian languages:
हिन्दी, मराठी, ગુજરાતી, বাংলা, தமிழ், తెలుగు, ಕನ್ನಡ, മലയാളം, ਪੰਜਾਬੀ and ଓଡ଼ିଆ.
They can't spoil the ending, because they haven't got there yet either.

![The opening screen: Read a chapter. Then talk to the characters in it.](docs/img/intro.jpg)

| Pick a book | Read | See who's there | Talk | In your language |
|---|---|---|---|---|
| ![Every book on one screen](docs/img/book.jpg) | ![A page of chapter 8](docs/img/read.jpg) | ![Three characters from Crime and Punishment](docs/img/people.jpg) | ![Jonathan describing the Count](docs/img/talk.jpg) | ![Mina answering in Marathi](docs/img/marathi.jpg) |

The replies shown were written by Sarvam during our tests, and placed in the app for these pictures.

## Why it's different

- **Try it in a minute.** On your first visit you can read one scene from *Dracula*, then talk to the man in it.
- **Two limits, not one.** A character knows nothing past your chapter, and nothing they weren't there for, told or shown. In *Dracula* you
  know what happened to Lucy a chapter before Mina does.
- **Every reply is checked before you see it.** These books are famous, so the model already knows the endings. A second model looks for spoilers,
  invented memories and slips out of character, and the reply is tried again if it finds one.
- **They help you remember.** Come back to a book and ask "Where were we?" Somebody who was there retells what happened, then asks you one
  thing about it.
- **Stuck on a sentence?** Tap it while reading, and see it in your own language.
- **Your reading days.** Beads for the days you read, bigger when you read more, with your streak and what came of it. Kept only in your browser.
- **They act.** Each reply has a mood that sets the pace, pitch and volume of the voice, and the words break up when they're afraid.
- **Share what they said.** Any reply becomes a picture: the face, your question, the answer, and how far you've read.
- **Keep it on your phone.** Install it like an app, and read without a connection.
- **Bring your own book.** Add an English EPUB and Kirdaar works out who is in it, what each of them knows, and draws their portraits.

![Raskolnikov on a laptop, in dark mode](docs/img/wide.jpg)

## How Sarvam is used

| Model | What it does here |
|---|---|
| `saaras:v4` | Turns what you say into text, which you can correct before sending |
| `embeddinggemma-2` (Token Factory) | Finds the memories that fit a question, even a Hindi question about an English book |
| `sarvam-105b` | Speaks as the character, and works out the characters in books readers add |
| `sarvam-prism` | Checks each reply for spoilers, inventions and broken character, and names its mood |
| `bulbul:v4-flash` | Voices the reply as one continuous stream, with a voice for each person in each of 11 languages |
| `sarvam-translate:v1` | Puts a sentence you tap into your language |

```mermaid
flowchart LR
    You([You speak]) --> Saaras[saaras:v4]
    Saaras --> Limit{{"Only what this character<br/>knows by your chapter"}}
    Limit --> Find[embeddinggemma-2<br/>finds memories]
    Find --> Write[sarvam-105b<br/>answers as them]
    Write --> Check{sarvam-prism<br/>checks it}
    Check -- spoiler or invention --> Write
    Check -- fine --> Speak[bulbul:v4-flash]
    Speak --> Hear([You hear them])
```

Built for the Sarvam year-end hackathon, Read More Books track. You can read *Dracula* and *Crime and Punishment*, and talk to five characters in them.

- [docs/JOURNAL.md](docs/JOURNAL.md): the problems we hit, and what we did about them
- [docs/DESIGN.md](docs/DESIGN.md): how it looks, and why
- [PLAN.md](PLAN.md): the original plan

## Run it yourself

Needs Python 3.10+ and a [Sarvam](https://www.sarvam.ai) API key.

```bash
pip install -r requirements.txt
export SARVAM_API_KEY=...
python -m uvicorn kirdaar.server:app
```

On Windows PowerShell, set the key with `$env:SARVAM_API_KEY="..."` instead.

Open http://127.0.0.1:8000. Read a chapter, or say how far you've read, then pick
someone to talk to and allow the microphone. To talk by typing in the
terminal instead: `python -m kirdaar.chat --character jonathan --chapter 4 --language hi`.

Characters so far: in *Dracula*, Jonathan (chapters 1 to 27) and Mina (5 to 27); in
*Crime and Punishment*, Raskolnikov (Parts I and II), Nastasya (Part II) and Razumihin
(from Part II, chapter 2).

`pip install -r requirements-dev.txt`, then `python -m pytest`, runs offline. `python -m kirdaar.retrievaltest` checks that the
right passages are found, for a few paise. `python -m kirdaar.leaktest` uses the real API
and spends credits.

## Your own books

"Add your own book" on the first page takes an English EPUB. The book is kept in your browser, not on the server. When you finish a
chapter, it is sent to the server and to Sarvam to find its characters, and the server doesn't store it. Nobody checks these books by hand, so
expect more slips than in the two that come with the app.

## Hosting

[![Deploy to Render](https://render.com/images/deploy-to-render-button.svg)](https://render.com/deploy?repo=https://github.com/ArceusOmkar7/kirdaar)

`render.yaml` sets up one free web service. It asks for the Sarvam key and stops
spending at `KIRDAAR_DAILY_RUPEES` a day (an estimate from Sarvam's list prices;
reading still works after that). `KIRDAAR_OWN_CHAPTERS` (30) limits how many chapters of
readers' own books are got ready in a day, at about ₹0.70 each. Free services sleep after 15 quiet minutes and
take about a minute to wake.

Or on your own Debian or Ubuntu machine that already runs nginx, next to your other sites. Point an address at it first; the script asks for the
Sarvam key, gets an https certificate, and then keeps up with `main` by itself:

```bash
curl -fsSL https://raw.githubusercontent.com/ArceusOmkar7/kirdaar/main/deploy/install.sh -o kirdaar.sh
sudo bash kirdaar.sh kirdaar.example.com
```

Both books are in the public domain; the files in `books/` are Project Gutenberg's
editions of [*Dracula*](https://www.gutenberg.org/ebooks/345) and
[*Crime and Punishment*](https://www.gutenberg.org/ebooks/2554), licences included.

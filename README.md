# Kirdaar

**Talk to the characters in the book you're reading. They only know what you've read.**

**Try it: https://kirdaar-8ki9.onrender.com** (the first visit after a quiet spell takes about a minute)

Kirdaar (किरदार, "character") lets you stop at any chapter and have a spoken
conversation with someone in the story, in Hindi, Marathi, Gujarati or English.
They can't spoil the ending, because they haven't got there yet either.

[![Deploy to Render](https://render.com/images/deploy-to-render-button.svg)](https://render.com/deploy?repo=https://github.com/ArceusOmkar7/kirdaar)

Being built for the Sarvam year-end hackathon. Early, but you can read *Dracula* and talk to Jonathan and Mina. See
[PLAN.md](PLAN.md) for the design, and [docs/JOURNAL.md](docs/JOURNAL.md) for the
problems we hit and how we solved them.

## Try it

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

Characters so far: `jonathan` (chapters 1 to 27) and `mina` (chapters 5 to 27).

`pip install -r requirements-dev.txt`, then `python -m pytest`, runs offline. `python -m kirdaar.retrievaltest` checks that the
right passages are found, for a few paise. `python -m kirdaar.leaktest` uses the real API
and spends credits.

## Hosting

`render.yaml` sets up one free web service. It asks for the Sarvam key and stops
spending at `KIRDAAR_DAILY_RUPEES` a day (an estimate from Sarvam's list prices;
reading still works after that). Free services sleep after 15 quiet minutes and
take about a minute to wake.

*Dracula* is in the public domain; the file in `books/` is
[Project Gutenberg's edition](https://www.gutenberg.org/ebooks/345), licence included.

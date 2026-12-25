# Kirdaar

**Talk to the characters in the book you're reading. They only know what you've read.**

Kirdaar (किरदार, "character") lets you stop at any chapter and have a spoken
conversation with someone in the story, in Hindi, Marathi, Gujarati or English.
They can't spoil the ending, because they haven't got there yet either.

Being built for the Sarvam year-end hackathon. Early, but you can read *Dracula* and talk to Jonathan and Mina. See
[PLAN.md](PLAN.md) for the design and build order.

## Try it

Needs Python 3.10+ and a [Sarvam](https://www.sarvam.ai) API key.

```bash
pip install -r requirements.txt
python -m kirdaar.fetch dracula
export SARVAM_API_KEY=...
python -m kirdaar.memory dracula   # index the book once, for well under ₹1
python -m uvicorn kirdaar.server:app
```

On Windows PowerShell, set the key with `$env:SARVAM_API_KEY="..."` instead.

Open http://127.0.0.1:8000. Read a chapter, or say how far you've read, then pick
someone to talk to and allow the microphone. To talk by typing in the
terminal instead: `python -m kirdaar.chat --character jonathan --chapter 4 --language hi`.

Characters so far: `jonathan` (chapters 1 to 14) and `mina` (chapters 5 to 14).

`python -m pytest` runs offline. `python -m kirdaar.retrievaltest` checks that the
right passages are found, for a few paise. `python -m kirdaar.leaktest` uses the real API
and spends credits.

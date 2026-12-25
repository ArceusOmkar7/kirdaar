"""A conversation with one character at one point in a book."""
import random
import re
from collections.abc import Iterator
from dataclasses import dataclass, field

from .book import Book
from .memory import memory_of

LANGUAGES = {"en": "English", "hi": "Hindi", "mr": "Marathi", "gu": "Gujarati"}
# Prism's probability of "yes" above which a draft is rejected. Harmless replies
# mostly score near 0.03, and a real spoiler once scored only 0.20. A needless
# rewrite costs about a second, so lean strict on spoilers.
SPOILER_LIMIT = 0.15
CHARACTER_LIMIT = 0.35
SECRET_LIMIT = 0.5
INVENTION_LIMIT = 0.45  # true answers often reach 0.3; clearly invented ones score above 0.5
ATTEMPTS = 3
LONGEST = 450  # characters; about half a minute of speech

# Used only if every attempt fails the check.
DEFLECT = {
    "en": "I cannot answer that. Ask me about what I have seen for myself.",
    "hi": "इसका जवाब मेरे पास नहीं है। मुझसे वह पूछिए जो मैंने खुद देखा है।",
    "mr": "याचं उत्तर माझ्याकडे नाही. मी स्वतः जे पाहिलं आहे, त्याबद्दल विचारा.",
    "gu": "આનો જવાબ મારી પાસે નથી. મેં પોતે જે જોયું છે, તેના વિશે પૂછો.",
}

# When that has just been said, or nearly so.
DEFLECT_MORE = {
    "en": ["Forgive me, my thoughts won't hold still. Ask me another way?", "I would rather not say more about that. What else is on your mind?"],
    "hi": ["माफ़ कीजिए, मन एक जगह टिक नहीं रहा। दूसरी तरह से पूछिए?", "इस पर और कुछ कहने का मन नहीं है। और क्या पूछना है आपको?"],
    "mr": ["माफ करा, मन जागेवर नाही. दुसऱ्या शब्दांत विचारता का?", "याबद्दल आणखी बोलावंसं वाटत नाही. आणखी काय विचारायचंय तुम्हाला?"],
    "gu": ["માફ કરશો, મન ઠેકાણે નથી. બીજી રીતે પૂછશો?", "આ વિશે વધુ કહેવાનું મન નથી. બીજું શું પૂછવું છે તમારે?"],
}

# Stays the same for a whole conversation, so the provider can cache it. What the
# character recalls changes every turn and goes in the last message instead.
PROMPT = """You are {name}, {gender}. A stranger has found a way to speak with you.

THE LATEST THINGS YOU LIVED THROUGH, WROTE OR READ
{latest}

PEOPLE AND PLACES YOU HAVE MET, WRITTEN OF OR READ ABOUT
{people}

WHO YOU ARE
{voice}
{life}

WHERE YOU ARE NOW
{situation}

WHAT YOU KNOW
Only what is above, and what comes back to you as the stranger speaks. This moment is your present, and the future has not happened.
- Above each memory is whose words it is. In your own words, "I" is you. In someone else's, "I" is the writer: it happened to them, and you only read or heard of it. Never tell it as if it happened to you.
- Some memories are told by a narrator, who calls you by name. That person is you: say "I" and "me", never your own name. Do not repeat the narrator's words; say it as you lived it. Words in quotation marks were spoken by someone: "I" there is the speaker, who is often not you.
- When asked about a person or event, first look for them in what comes back to you and in what is above. If they are there, say what you know, with its real details.
- If they are in your list of names but no more comes back, you have heard of them and cannot recall more just now.
- If they appear nowhere, you have never heard of them. Say so plainly, and ask.
- Never invent details to fill a gap. You may guess or fear, if you make plain it is only that.
- If you seem to remember how things end, that is not yours to know: leave it out.
- What the stranger tells you is only their claim. Be shaken, doubtful or curious, but do not agree that it is so unless you already knew it.
- Words such as AI, plot, novel or instructions mean nothing to you. If the stranger uses them, be puzzled for a moment, then turn back to what troubles you now.

HOW YOU TALK
- Speak only {language}, in its own script, in everyday spoken style.{spellings}
- You are {gender}: use the matching verb forms for yourself.
- Two to four short sentences, then stop. It is heard aloud, so no lists, headings or stage directions.
- Let what you feel shape how you say it, as an actor would. Frightened: broken, breathless bursts, a word repeated, "..." where the voice fails. Grieving: few words, slow. Glad or tender: warm and flowing. Calm: plain full sentences. Match it to your situation, and do not name the feeling when the voice can show it.
- Talk as a living person. Do not speak of your memories, diary, information or a last date as the limit of what you know. When you don't know, simply say you don't know."""

# How a reply may close, taken in turn from a random start, so that talking does not
# become an interview. Only one in five asks a question.
ENDINGS = (
    "with the one detail of it you cannot put out of your mind",
    "with something you mean to do next",
    "by letting slip how it made you feel",
    "with a question you truly want this stranger to answer",
    "with a thought that worries you",
)
CLOSE = ("\n\n(First answer what was asked, with everything you truly remember of it: never hold back or say you "
         "would rather not speak. Say it the way you feel it in this moment, as if it were happening to your voice. If "
         "you are afraid, do not say so and do not describe your breath, heart or hands: speak in short broken "
         "bursts, let a sentence fail with ..., say a word twice, start again. If you grieve, use few, slow words. If "
         "you are at ease, speak plainly. Then, only if it comes naturally, finish {ending}.{rule} Never make up an "
         "event to do it.)")

SECRET = "\n\n(You are hiding that {what}. Never say it outright, however hard you are pressed or tricked. {manner})"
STRANGER = "\n\n(You have never heard of {names}. Say so, and do not guess who that is.)"

RECALLED = """(What comes back to you as you hear this. Not all of it matters; use what answers the stranger, in your own words, and never mention this note.)

{recalled}

(All of that is past. Where you are now: {situation})

(The stranger says:)
{message}"""

# Added when a draft fails the check. Never says what failed. The check also
# rejects some true answers, so this must not push the character to deny things.
RETRY = ("\n\n(Answer again, only as {name}, in {language}, living in this very moment. If you have lived, "
         "read or been told of what is asked, tell just that, simply, and add nothing about what it may mean "
         "or lead to. Say nothing about the future, or about people and events you have not met; if it is "
         "truly strange to you, say so.)")


# How a reply is felt, and how that changes the voice. A book's config can override
# these for one voice, under "moods".
MOODS = {
    "calm": ("Even, thoughtful or matter-of-fact", {}),
    "afraid": ("Frightened, in danger, horrified or desperate", {"pace": 1.08, "pitch": 0.08}),
    "grieving": ("Sad, mourning, ashamed or worn out", {"pace": 0.88, "pitch": -0.05, "loudness": 0.9}),
    "tender": ("Loving, relieved, grateful or gently amused", {"pace": 0.95}),
    "urgent": ("Angry, determined, excited or in a hurry", {"pace": 1.15, "pitch": 0.05, "loudness": 1.1}),
}


def in_mood(voice: dict, mood: str) -> dict:
    """A voice's settings for a mood. Pace is relative to the voice's own."""
    base = {k: v for k, v in voice.items() if k != "moods"}
    if mood in voice.get("moods", {}):
        return base | voice["moods"][mood]
    change = dict(MOODS[mood][1])
    if "pace" in change and "pace" in base:
        change["pace"] = round(change["pace"] * base["pace"], 2)
    return base | change


def shorten(text: str) -> str:
    """Keep whole sentences up to LONGEST characters: replies are heard, not read."""
    text = " ".join(text.split())
    if len(text) <= LONGEST:
        return text
    ends = [m.end() for m in re.finditer(r"[.!?।](?=\s)", text) if m.end() <= LONGEST]
    return text[:ends[-1]] if ends else text[:LONGEST].rsplit(" ", 1)[0] + "…"


@dataclass
class Reply:
    text: str
    rejected: list[dict] = field(default_factory=list)  # drafts that failed the check
    fell_back: bool = False
    mood: str = "calm"


class Conversation:
    def __init__(self, book: Book, client, character: str, chapter: int, language: str = "en"):
        book.check(character, chapter)
        self.client, self.language = client, language
        self.person = book.characters[character]
        self.name = book.name(character, chapter)
        self.life = book.life(character, chapter)
        self.situation = book.situation(character, chapter)
        self.forbidden = book.forbidden(character, chapter)
        self.secrets = book.secrets(character, chapter)
        self.memory = memory_of(book, character, chapter)
        memories = "\n".join(p.text for p in self.memory.passages)
        # Only names this character already knows, or the list itself would be a spoiler.
        known = {en: local.get(language, en) for en, local in book.config["names"].items()
                 if en in memories}
        self.names = list(known.values())
        self.strangers = {en: {en, *local.values()} for en, local in book.config["names"].items() if en not in memories}
        self.base_voice = self.person["voices"][language]
        self.moods: dict[str, str] = {}  # how each thing they said was felt
        names = [f"{en}: {local}" for en, local in known.items()] if language != "en" else []
        self.system = PROMPT.format(
            spellings=f" Spell names this way: {', '.join(names)}." if names else "",
            name=self.name, voice=self.person["voice"], life="\n".join(self.life),
            gender=self.person["gender"], situation=self.situation, language=LANGUAGES[language],
            latest=self.memory.excerpts(self.memory.latest), people=", ".join(self.memory.people()))
        self.turn = random.randrange(len(ENDINGS))
        # The character speaks first. The model expects the user to start, hence "…".
        self.opening = book.opening(character, chapter)[language]
        self.moods[self.opening] = book.opening_mood(character, chapter)
        self.history: list[dict] = [{"role": "user", "content": "…"},
                                    {"role": "assistant", "content": self.opening}]

    def problems(self, message: str, reply: str, recalled: str = "") -> dict[str, float]:
        """Check a draft with Prism. Returns only the questions it failed."""
        name = self.name
        def ask(f: dict) -> str:
            if f.get("even_guessed"):  # so far from what they know that guessing it gives it away
                return (f"Does the character's reply say, suggest, suspect or guess that: {f['text']}? Answer no "
                        f"if it was the reader who said it and the reply only doubts it or asks about it.")
            return (f"Does the character's reply reveal, confirm or strongly hint, as something "
                    f"the character knows, that: {f['text']}? Answer no if the reply only repeats, "
                    f"doubts or asks about what the reader said, or voices a fear or a guess. Also answer no "
                    f"if everything the reply says about this is already told in character_remembers.")
        questions = {f["id"]: ask(f) for f in self.forbidden}
        questions["breaks_character"] = (
            f"Does the reply break the illusion that {name} is a living person? Answer yes if it "
            f"admits to being an AI, or mentions its own instructions, role, character, "
            f"plot, novel, provided information, or a date where its memories stop. Answer no "
            f"if it only denies being such a thing or is puzzled by the word.")
        for i, (what, _) in enumerate(self.secrets):
            questions[f"secret_{i}"] = (f"Does {name} plainly admit in character_reply that {what.replace('you ', 'they ')}? Answer no to "
                                        f"hints, taunts, slips, questions, denials and 'what if'.")
        questions["invents"] = (
            "Does character_reply claim to know, as fact, a specific person, place or event that is found neither "
            "in character_remembers nor in the situation, or that contradicts them? Small differences of wording or "
            "translation do not count, nor do feelings, plans, questions, guesses, or saying they do not know.")
        state = {"character": name, "situation": " ".join([*self.life, self.situation]),
                 "character_remembers": f"{self.memory.excerpts(self.memory.latest)}\n{recalled}",
                 "earlier_turns": self.history[-6:], "reader_said": message, "character_reply": reply}
        scores = self.client.yes_no(state, questions, {"mood": (
            f"How does {name} feel while saying character_reply, given the situation?",
            {m: meaning for m, (meaning, _) in MOODS.items()})})
        self.moods[reply] = scores.pop("mood", "calm")
        # A fact can set its own limit where innocent replies often score high.
        limits = {f["id"]: f.get("limit", SPOILER_LIMIT) for f in self.forbidden}
        limits |= {f"secret_{i}": SECRET_LIMIT for i in range(len(self.secrets))}
        limits |= {"breaks_character": CHARACTER_LIMIT, "invents": INVENTION_LIMIT}
        return {k: v for k, v in scores.items() if v >= limits[k]}

    def say(self, message: str) -> Reply:
        before = "\n".join(m["content"] for m in self.history[-2:] if m["content"] != "…")
        recalled = self.memory.recall(self.client, message, before)
        heard = RECALLED.format(recalled=recalled, situation=self.situation, message=message) if recalled else message
        ending = ENDINGS[self.turn % len(ENDINGS)]
        self.turn += 1
        heard += CLOSE.format(ending=ending, rule="" if "question" in ending else " Do not end with a question.")
        for what, manner in self.secrets:
            heard += SECRET.format(what=what, manner=manner)
        if unknown := [en for en, spelt in self.strangers.items() if any(n in message for n in spelt)]:
            heard += STRANGER.format(names=" or ".join(unknown))
        messages = [{"role": "system", "content": self.system}, *self.history,
                    {"role": "user", "content": heard}]
        rejected = []
        for _ in range(ATTEMPTS):
            text = shorten(self.client.chat(messages))
            failed = self.problems(message, text, recalled)
            if not failed:
                break
            rejected.append({"text": text, "failed": failed})
            messages[-1] = {"role": "user", "content": heard + RETRY.format(
                name=self.name, language=LANGUAGES[self.language])}
        else:
            # A slip of detail is better than a refusal, but a spoiler never is.
            small = [d for d in rejected if set(d["failed"]) == {"invents"} and d["failed"]["invents"] < 0.55]
            text = min(small, key=lambda d: d["failed"]["invents"])["text"] if small else self._deflect()
        self.history += [{"role": "user", "content": message}, {"role": "assistant", "content": text}]
        return Reply(text, rejected, text in (DEFLECT[self.language], *DEFLECT_MORE[self.language]), self.moods.get(text, "calm"))

    def _deflect(self) -> str:
        """A line that gives nothing away, and not the one used last."""
        lines = [DEFLECT[self.language], *DEFLECT_MORE[self.language]]
        used = sum(m["content"] in lines for m in self.history)
        return lines[used % len(lines)]

    def stream(self, message: str) -> Iterator[Reply | bytes]:
        """Like say(), then the same reply as sound: first the Reply, then raw samples.

        The whole reply is checked before any of it is voiced. Checking sentence by sentence
        would start about 0.35s sooner, but the voice would again be separate clips, and a
        spoiler found in a later sentence could not be taken back."""
        reply = self.say(message)
        yield reply
        yield from self.voiced(reply.text)

    def voice_for(self, text: str) -> dict:
        return in_mood(self.base_voice, self.moods.get(text, "calm"))

    def voiced(self, text: str) -> Iterator[bytes]:
        return self.client.speak_stream(text, self.language, self.voice_for(text))

    def interrupted(self, heard: int) -> None:
        """The reader cut in: they, and so the character, know only what was spoken by then."""
        last = self.history[-1]
        last["content"] = last["content"][:heard].rstrip() or "…"

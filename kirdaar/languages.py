"""The languages characters speak, and what each needs: voices, and a few fixed lines.

English, Hindi, Marathi and Gujarati came first: their voices and first lines were picked by hand, book by book, and
stand in the books' own files. The others get their voices from here, and their first lines from books/lines.json, or
translated on the spot.
"""
import re
from functools import lru_cache

LANGUAGES = {"en": "English", "hi": "Hindi", "mr": "Marathi", "gu": "Gujarati", "bn": "Bengali", "ta": "Tamil", "te": "Telugu",
             "kn": "Kannada", "ml": "Malayalam", "pa": "Punjabi", "od": "Odia"}
FIRST = "en", "hi", "mr", "gu"

# Voices for the rest, all bulbul:v4-flash. People of one book take turns.
VOICES = {
    "bn": {"man": ["bimal_bn_suspense", "arnab_bn_conversation"], "woman": ["roopa_bn_conversational"]},
    "ta": {"man": ["aravind_ta_suspense", "vijay_ta_narration", "gokul_ta_narration"], "woman": ["meenakshi_ta_narration", "nila_ta_customer"]},
    "te": {"man": ["chiranjeevi_te_stories", "charan_te_companion", "raviteja_te_narration"], "woman": ["kavitha_te_conversation", "sravani_te_companion"]},
    "kn": {"man": ["prajwal_kn_narration", "chetan_kn_conversation"], "woman": ["chaitra_kn_conversation", "hamsa_kn_narration"]},
    "ml": {"man": ["midhun_ml_companion", "sreejith_ml_customer"], "woman": ["anagha_ml_companion", "nimisha_ml_companion"]},
    # Punjabi has only men so far; any voice can be asked to speak any language.
    "pa": {"man": ["anand_pa_conversation", "harpreet_pa_narration"], "woman": ["kavya_hi_conversational", "simran_hi_conversation"]},
    "od": {"man": ["debasish_or_narration"], "woman": ["barsha_or_stories", "soumya_or_stories"]},
}

# Said when every attempt at a reply has failed the check: the first, and then the others in turn.
DEFLECT = {
    "en": "That is a strange thing to ask. Why do you want to know?",
    "hi": "अजीब सवाल है आपका। इसमें इतनी दिलचस्पी क्यों?",
    "mr": "विचित्र प्रश्न आहे तुमचा. हे का विचारताय?",
    "gu": "અજીબ સવાલ છે તમારો. આ કેમ પૂછો છો?",
    "bn": "অদ্ভুত প্রশ্ন আপনার। এটা জানতে চাইছেন কেন?",
    "ta": "வித்தியாசமான கேள்வி இது. ஏன் கேட்கிறீர்கள்?",
    "te": "వింత ప్రశ్న అడిగారు. ఎందుకు తెలుసుకోవాలనుకుంటున్నారు?",
    "kn": "ವಿಚಿತ್ರ ಪ್ರಶ್ನೆ ನಿಮ್ಮದು. ಇದನ್ನು ಯಾಕೆ ಕೇಳುತ್ತಿದ್ದೀರಿ?",
    "ml": "വിചിത്രമായ ചോദ്യം. എന്തിനാണ് ഇത് ചോദിക്കുന്നത്?",
    "pa": "ਅਜੀਬ ਸਵਾਲ ਹੈ ਤੁਹਾਡਾ। ਇਹ ਕਿਉਂ ਪੁੱਛ ਰਹੇ ਹੋ?",
    "od": "ଅଜବ ପ୍ରଶ୍ନ ଆପଣଙ୍କର। ଏହା କାହିଁକି ପଚାରୁଛନ୍ତି?",
}
DEFLECT_MORE = {
    "en": ["Forgive me, my thoughts won't hold still. Ask me another way?", "I would rather not say more about that. What else is on your mind?"],
    "hi": ["माफ़ कीजिए, मन एक जगह टिक नहीं रहा। दूसरी तरह से पूछिए?", "इस पर और कुछ कहने का मन नहीं है। और क्या पूछना है आपको?"],
    "mr": ["माफ करा, मन जागेवर नाही. दुसऱ्या शब्दांत विचारता का?", "याबद्दल आणखी बोलावंसं वाटत नाही. आणखी काय विचारायचंय तुम्हाला?"],
    "gu": ["માફ કરશો, મન ઠેકાણે નથી. બીજી રીતે પૂછશો?", "આ વિશે વધુ કહેવાનું મન નથી. બીજું શું પૂછવું છે તમારે?"],
    "bn": ["মাপ করবেন, মন এক জায়গায় থাকছে না। অন্যভাবে জিজ্ঞেস করবেন?", "এ নিয়ে আর কিছু বলতে ইচ্ছে করছে না। আর কী জানতে চান?"],
    "ta": ["மன்னியுங்கள், மனம் ஓரிடத்தில் நிற்கவில்லை. வேறு விதமாகக் கேட்கிறீர்களா?", "இதைப் பற்றி மேலும் சொல்ல மனமில்லை. வேறு என்ன கேட்க வேண்டும்?"],
    "te": ["క్షమించండి, మనసు నిలకడగా లేదు. మరోలా అడుగుతారా?", "దీని గురించి ఇంకేమీ చెప్పాలని లేదు. ఇంకేం అడగాలనుకుంటున్నారు?"],
    "kn": ["ಕ್ಷಮಿಸಿ, ಮನಸ್ಸು ಒಂದೆಡೆ ನಿಲ್ಲುತ್ತಿಲ್ಲ. ಬೇರೆ ರೀತಿಯಲ್ಲಿ ಕೇಳುತ್ತೀರಾ?", "ಇದರ ಬಗ್ಗೆ ಇನ್ನೇನೂ ಹೇಳಲು ಮನಸ್ಸಿಲ್ಲ. ಬೇರೆ ಏನು ಕೇಳಬೇಕಿತ್ತು?"],
    "ml": ["ക്ഷമിക്കണം, മനസ്സ് ഒരിടത്ത് നിൽക്കുന്നില്ല. മറ്റൊരു രീതിയിൽ ചോദിക്കാമോ?", "ഇതിനെക്കുറിച്ച് കൂടുതൽ പറയാൻ തോന്നുന്നില്ല. വേറെ എന്താണ് ചോദിക്കാനുള്ളത്?"],
    "pa": ["ਮਾਫ਼ ਕਰਨਾ, ਮਨ ਇੱਕ ਥਾਂ ਨਹੀਂ ਟਿਕਦਾ। ਕਿਸੇ ਹੋਰ ਤਰ੍ਹਾਂ ਪੁੱਛੋਗੇ?", "ਇਸ ਬਾਰੇ ਹੋਰ ਕੁਝ ਕਹਿਣ ਨੂੰ ਜੀਅ ਨਹੀਂ ਕਰਦਾ। ਹੋਰ ਕੀ ਪੁੱਛਣਾ ਹੈ?"],
    "od": ["କ୍ଷମା କରିବେ, ମନ ଗୋଟିଏ ଜାଗାରେ ରହୁନାହିଁ। ଅନ୍ୟ ପ୍ରକାରେ ପଚାରିବେ କି?", "ଏ ବିଷୟରେ ଆଉ କିଛି କହିବାକୁ ମନ ହେଉନାହିଁ। ଆଉ କ'ଣ ପଚାରିବାର ଅଛି?"],
}
# A first line for when there is nothing better.
HELLO = {
    "en": "I didn't hear you come in. Who are you?",
    "hi": "आप कब आए, पता ही नहीं चला। कौन हैं आप?",
    "mr": "तुम्ही कधी आलात, कळलंच नाही. कोण तुम्ही?",
    "gu": "તમે ક્યારે આવ્યા, ખબર જ ન પડી. કોણ છો તમે?",
    "bn": "কখন এলেন, টেরই পাইনি। কে আপনি?",
    "ta": "நீங்கள் வந்ததே தெரியவில்லை. யார் நீங்கள்?",
    "te": "మీరు ఎప్పుడు వచ్చారో తెలియలేదు. ఎవరు మీరు?",
    "kn": "ನೀವು ಬಂದಿದ್ದೇ ಗೊತ್ತಾಗಲಿಲ್ಲ. ಯಾರು ನೀವು?",
    "ml": "നിങ്ങൾ വന്നത് അറിഞ്ഞില്ല. ആരാണ് നിങ്ങൾ?",
    "pa": "ਤੁਸੀਂ ਕਦੋਂ ਆਏ, ਪਤਾ ਹੀ ਨਹੀਂ ਲੱਗਿਆ। ਕੌਣ ਹੋ ਤੁਸੀਂ?",
    "od": "ଆପଣ କେତେବେଳେ ଆସିଲେ, ଜଣାପଡ଼ିଲା ନାହିଁ। ଆପଣ କିଏ?",
}

# Where each script's letters stand in Unicode.
SCRIPT = {"hi": 0x900, "mr": 0x900, "bn": 0x980, "pa": 0xA00, "gu": 0xA80, "od": 0xB00, "ta": 0xB80, "te": 0xC00, "kn": 0xC80, "ml": 0xD00}


def written_in(text: str, language: str) -> bool:
    """Whether nearly all of it is in the language's own script, and none of it in another Indian one."""
    letters = [c for c in text if c.isalpha()]
    start = SCRIPT.get(language)
    own = sum(start <= ord(c) < start + 0x80 if start else c.isascii() for c in letters)
    strange = any(0x900 <= ord(c) < 0xD80 and not (start and start <= ord(c) < start + 0x80) for c in letters)
    return bool(letters) and own >= .85 * len(letters) and not strange


def as_devanagari(text: str) -> str:
    """The same letters in Devanagari. Indian scripts share one layout in Unicode, so this is only a shift."""
    return "".join(chr(0x900 + (ord(c) - 0x980) % 0x80) if 0x980 <= ord(c) < 0xD80 else c for c in text)


def voice(person: dict, language: str) -> dict:
    """The person's voice in a language: their own if the book gives one, or else one of ours for their gender."""
    if language in person["voices"]:
        return person["voices"][language]
    choice = VOICES[language]["woman" if "woman" in person["gender"] else "man"]
    chosen = {"model": "bulbul:v4-flash", "speaker": choice[int(person.get("set", 0)) % len(choice)]}
    pace = person["voices"].get("en", {}).get("pace")
    return chosen | ({"pace": pace} if pace else {})


TRANSLATE = """You translate one line of dialogue from a novel into everyday spoken {language}.
The speaker is {name}, {gender}: use the matching verb forms for them. They speak politely to a stranger.
Keep every detail and the feeling. Use the way people really talk, not bookish words. Write names in {language} script.
Write only the translated line."""


@lru_cache(2000)
def translated(client, line: str, language: str, name: str, gender: str) -> str:
    """The line in another language. Raises ValueError if the answer is no use."""
    said = client.chat([{"role": "system", "content": TRANSLATE.format(language=LANGUAGES[language], name=name, gender=gender)},
                        {"role": "user", "content": line}])
    said = " ".join(re.sub(r"^\W*(?=\w)|[\"“”]", "", said).split())
    if not written_in(said, language) or not len(line) / 3 < len(said) < 3 * len(line):
        raise ValueError(f"Not a usable translation into {language}: {said[:80]}")
    return said

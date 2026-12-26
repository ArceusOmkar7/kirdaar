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
    "en": "That's a strange thing to ask. Why do you want to know?",
    "hi": "अजीब सवाल है! क्यों जानना है तुम्हें?",
    "mr": "काय विचित्र प्रश्न आहे हा! कशाला हवंय तुला?",
    "gu": "કેવો અજબ સવાલ છે! તારે કેમ જાણવું છે?",
    "bn": "কী অদ্ভুত প্রশ্ন! কেন জানতে চাও?",
    "ta": "என்ன ஒரு விசித்திரமான கேள்வி! எதுக்குக் கேக்குற?",
    "te": "ఏం వింత ప్రశ్న! ఎందుకు తెలుసుకోవాలి నీకు?",
    "kn": "ಎಂಥ ವಿಚಿತ್ರ ಪ್ರಶ್ನೆ! ಯಾಕೆ ಬೇಕು ನಿಂಗೆ?",
    "ml": "എന്തൊരു വിചിത്രമായ ചോദ്യം! എന്തിനാ അറിയുന്നത്?",
    "pa": "ਕਿੰਨਾ ਅਜੀਬ ਸਵਾਲ ਏ! ਕਿਉਂ ਜਾਣਨਾ ਏ ਤੈਨੂੰ?",
    "od": "କି ଅଜବ ପ୍ରଶ୍ନ! କାହିଁକି ଜାଣିବାକୁ ଚାହୁଁଛ?",
}
DEFLECT_MORE = {
    "en": ["Sorry, I can't think straight. Ask me another way?", "Let's not talk about that. What else is on your mind?"],
    "hi": ["रुको, दिमाग़ घूम रहा है मेरा। फिर से पूछो ना, किसी और तरह से?", "छोड़ो ये बात। और बताओ, क्या पूछना था?"],
    "mr": ["थांब, डोकं फिरलंय माझं. वेगळ्या शब्दांत विचार ना?", "जाऊ दे तो विषय. अजून काय विचारायचंय तुला?"],
    "gu": ["જરા થોભ, મગજ ફરે છે મારું. બીજી રીતે પૂછ ને?", "છોડ એ વાત. બીજું શું પૂછવું છે તારે?"],
    "bn": ["দাঁড়াও, মাথা ঘুরছে আমার। অন্যভাবে জিজ্ঞেস করবে?", "ছাড়ো ওসব কথা। আর কী জানতে চাও?"],
    "ta": ["இரு, தலை சுத்துது எனக்கு. வேற மாதிரி கேளேன்?", "விடு அதை. வேற என்ன கேக்கணும்?"],
    "te": ["ఆగు, తల తిరుగుతోంది నాకు. ఇంకోలా అడుగుతావా?", "వదిలెయ్ ఆ సంగతి. ఇంకేం అడగాలి?"],
    "kn": ["ತಡಿ, ತಲೆ ತಿರುಗ್ತಿದೆ ನಂಗೆ. ಬೇರೆ ಥರ ಕೇಳ್ತೀಯಾ?", "ಬಿಡು ಆ ವಿಷ್ಯ. ಇನ್ನೇನು ಕೇಳ್ಬೇಕು?"],
    "ml": ["ഒന്നു നിൽക്ക്, തല കറങ്ങുന്നു എനിക്ക്. വേറെ രീതിയിൽ ചോദിക്കാമോ?", "അത് വിട്. വേറെ എന്താ ചോദിക്കാനുള്ളത്?"],
    "pa": ["ਰੁਕ, ਸਿਰ ਘੁੰਮ ਰਿਹਾ ਏ ਮੇਰਾ। ਕਿਸੇ ਹੋਰ ਤਰ੍ਹਾਂ ਪੁੱਛ ਨਾ?", "ਛੱਡ ਇਹ ਗੱਲ। ਹੋਰ ਕੀ ਪੁੱਛਣਾ ਏ?"],
    "od": ["ରୁହ, ମୁଣ୍ଡ ଘୂରୁଛି ମୋର। ଅଲଗା ପ୍ରକାରେ ପଚାର ନା?", "ଛାଡ଼ ସେ କଥା। ଆଉ କ'ଣ ପଚାରିବାର ଅଛି?"],
}
# A first line for when there is nothing better.
HELLO = {
    "en": "I didn't hear you come in. Who are you?",
    "hi": "अरे, कौन हो तुम? आने की आहट ही नहीं हुई।",
    "mr": "अरे, कोण तू? कळलंच नाही मला.",
    "gu": "અરે, કોણ છે તું? ખબર જ ન પડી.",
    "bn": "আরে, কখন এলে? টেরই পাইনি। কে তুমি?",
    "ta": "அட, எப்ப வந்த? தெரியவே இல்ல. யார் நீ?",
    "te": "అరే, ఎప్పుడొచ్చావ్? తెలీనే లేదు. ఎవరు నువ్వు?",
    "kn": "ಅರೆ, ಯಾವಾಗ ಬಂದೆ? ಗೊತ್ತೇ ಆಗ್ಲಿಲ್ಲ. ಯಾರು ನೀನು?",
    "ml": "അയ്യോ, എപ്പോ വന്നു? അറിഞ്ഞതേയില്ല. ആരാ നീ?",
    "pa": "ਓਏ, ਕੌਣ ਏਂ ਤੂੰ? ਪਤਾ ਈ ਨੀ ਲੱਗਾ।",
    "od": "ଆରେ, କେତେବେଳେ ଆସିଲ? ଜଣାପଡ଼ିଲାନି। କିଏ ତୁମେ?",
}

# How people really talk. The books are old and in English, so left alone the model translates them, word for word, into
# something nobody says. Each pair is a stiff line and the same thing as it would be said.
SPOKEN = {
    "en": ("Use contractions and short plain words. No old-fashioned or bookish turns, but no slang either: never gonna, guys, cops, mom, okay or weird.", [
        ("I cannot leave. The doors are locked and bolted.", "I can't get out. Every door's locked."),
        ("I do not know who you are, nor how you speak to me.", "Who are you? How are you even talking to me?"),
        ("That is hardly a matter for discussion at present.", "Not now. Please. I can't think about that.")]),
    "hi": ("Talk to them as तुम, like someone you've just made friends with. Never कृपया, किंतु, परंतु, अत्यंत, प्रयास, or -एं endings.", [
        ("अगर आप सच जानते हैं, तो कृपया मुझे यह न बताएं।", "नहीं नहीं, मत बताओ! मुझे नहीं सुनना।"),
        ("मैं यहाँ से बाहर निकलने का प्रयास कर रहा हूँ।", "बस किसी तरह यहाँ से निकलना है मुझे।"),
        ("उनका व्यवहार अत्यंत विचित्र प्रतीत होता है।", "अजीब ही आदमी है वो, सच में।")]),
    "mr": ("Talk to them as तू, like a friend. Use the spoken endings: झालंय, आलाय, नाहीये, करतोय. Never परंतु, अत्यंत, प्रयत्न करीत, or -णे and -ला आहे endings.", [
        ("मी येथून बाहेर पडण्याचा प्रयत्न करत आहे.", "इथून कसंही करून सुटायचंय मला."),
        ("मला अत्यंत भीती वाटत आहे.", "भीती वाटतेय रे... खूप."),
        ("तो माणूस विचित्र वाटतो.", "काहीतरी विचित्रच आहे तो माणूस.")]),
    "gu": ("Talk to them as તું, like a friend. Never કૃપા કરીને, પરંતુ, અત્યંત, પ્રયાસ.", [
        ("હું અહીંથી બહાર નીકળવાનો પ્રયાસ કરી રહ્યો છું.", "ગમે તેમ કરીને અહીંથી નીકળવું છે મારે."),
        ("કૃપા કરીને મને તે ન જણાવશો.", "ના ના, નથી સાંભળવું મારે!"),
        ("તેમનું વર્તન અત્યંત વિચિત્ર છે.", "અજબ જ માણસ છે એ, સાચું કહું છું.")]),
    "bn": ("Talk to them as তুমি, like a friend, in চলিত ভাষা. Never অনুগ্রহ করে, কিন্তু-heavy or সাধু forms, অত্যন্ত.", [
        ("আমি এখান থেকে বের হওয়ার চেষ্টা করছি।", "যে করেই হোক, এখান থেকে বেরোতে হবে আমায়।"),
        ("অনুগ্রহ করে আমাকে তা বলবেন না।", "না না, বোলো না! শুনতে চাই না আমি।")]),
    "ta": ("Use spoken Tamil (பேச்சுத் தமிழ்) as in films, and நீ or நீங்க. Never written forms such as -கிறேன், -வில்லை, உள்ளது.", [
        ("நான் இங்கிருந்து தப்பிக்க முயற்சிக்கிறேன்.", "எப்படியாவது இங்கேருந்து தப்பிக்கணும்."),
        ("தயவுசெய்து அதை என்னிடம் சொல்லாதீர்கள்.", "வேணாம், சொல்லாதே! கேக்க வேணாம் எனக்கு.")]),
    "te": ("Use spoken Telugu as at home, and నువ్వు. Never దయచేసి, ప్రయత్నిస్తున్నాను, or written forms.", [
        ("నేను ఇక్కడి నుండి తప్పించుకోవడానికి ప్రయత్నిస్తున్నాను.", "ఎలాగైనా ఇక్కడ్నించి బయటపడాలి నేను."),
        ("దయచేసి నాకు చెప్పకండి.", "వద్దు వద్దు, చెప్పకు! వినను నేను.")]),
    "kn": ("Use spoken Kannada as at home, and ನೀನು. Never ದಯವಿಟ್ಟು, ಪ್ರಯತ್ನಿಸುತ್ತಿದ್ದೇನೆ, or written forms.", [
        ("ನಾನು ಇಲ್ಲಿಂದ ತಪ್ಪಿಸಿಕೊಳ್ಳಲು ಪ್ರಯತ್ನಿಸುತ್ತಿದ್ದೇನೆ.", "ಹೇಗಾದ್ರೂ ಮಾಡಿ ಇಲ್ಲಿಂದ ಹೊರಗೆ ಹೋಗ್ಬೇಕು ನಾನು."),
        ("ದಯವಿಟ್ಟು ನನಗೆ ಅದನ್ನು ಹೇಳಬೇಡಿ.", "ಬೇಡ ಬೇಡ, ಹೇಳ್ಬೇಡ! ಕೇಳೋಕೆ ಆಗಲ್ಲ.")]),
    "ml": ("Use spoken Malayalam as at home, and നീ or നിങ്ങൾ. Never ദയവായി, ശ്രമിക്കുകയാണ്, or written forms.", [
        ("ഞാൻ ഇവിടെ നിന്ന് രക്ഷപ്പെടാൻ ശ്രമിക്കുകയാണ്.", "എങ്ങനെയെങ്കിലും ഇവിടുന്ന് പുറത്തു കടക്കണം എനിക്ക്."),
        ("ദയവായി അത് എന്നോട് പറയരുത്.", "വേണ്ട വേണ്ട, പറയണ്ട! എനിക്ക് കേൾക്കണ്ട.")]),
    "pa": ("Talk to them as ਤੂੰ, like a friend. Never ਕਿਰਪਾ ਕਰਕੇ, ਪਰੰਤੂ, ਅਤਿਅੰਤ, ਯਤਨ.", [
        ("ਮੈਂ ਇੱਥੋਂ ਬਾਹਰ ਨਿਕਲਣ ਦਾ ਯਤਨ ਕਰ ਰਿਹਾ ਹਾਂ।", "ਕਿਵੇਂ ਵੀ ਕਰਕੇ ਇੱਥੋਂ ਨਿਕਲਣਾ ਏ ਮੈਂ।"),
        ("ਕਿਰਪਾ ਕਰਕੇ ਮੈਨੂੰ ਇਹ ਨਾ ਦੱਸੋ।", "ਨਾ ਨਾ, ਨਾ ਦੱਸ! ਮੈਂ ਨੀ ਸੁਣਨਾ।")]),
    "od": ("Talk to them as ତୁମେ, like a friend, in spoken Odia. Never ଦୟାକରି, ପ୍ରୟାସ, ଅତ୍ୟନ୍ତ.", [
        ("ମୁଁ ଏଠାରୁ ବାହାରିବାକୁ ଚେଷ୍ଟା କରୁଅଛି।", "ଯେମିତି ହେଉ, ଏଠୁ ବାହାରିବାକୁ ପଡ଼ିବ ମୋତେ।"),
        ("ଦୟାକରି ମୋତେ ତାହା କୁହନ୍ତୁ ନାହିଁ।", "ନା ନା, କୁହନି! ମୁଁ ଶୁଣିବିନି।")]),
}


def how_to_talk(language: str) -> str:
    rule, pairs = SPOKEN[language]
    return f"{rule} " + " ".join(f"Not “{stiff}” but “{said}”" for stiff, said in pairs)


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
The speaker is {name}, {gender}: use the matching verb forms for them. They are talking to a new friend.
{spoken}
Keep what is said and the feeling, not the wording. Write names in {language} script.
Write only the translated line."""


@lru_cache(2000)
def translated(client, line: str, language: str, name: str, gender: str) -> str:
    """The line in another language. Raises ValueError if the answer is no use."""
    said = client.chat([{"role": "system", "content": TRANSLATE.format(language=LANGUAGES[language], name=name, gender=gender, spoken=how_to_talk(language))},
                        {"role": "user", "content": line}])
    said = " ".join(re.sub(r"^\W*(?=\w)|[\"“”]", "", said).split())
    if not written_in(said, language) or not len(line) / 3 < len(said) < 3 * len(line):
        raise ValueError(f"Not a usable translation into {language}: {said[:80]}")
    return said

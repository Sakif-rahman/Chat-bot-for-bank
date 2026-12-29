"""Language detection (English / Bangla / Banglish) and yes/no detection.

Rule-based on purpose: it is instant, free, testable, and general-purpose
language detectors do not know Banglish.
"""

import re

LANGUAGE_NAMES = {
    "en": "English",
    "bn": "Bangla (Bengali script)",
    "banglish": "Banglish (Bangla sentences in English letters, like 'Apnar account er jonno NID lagbe.'; not English, no Bengali script)",
}

BANGLA_CHAR = re.compile(r"[\u0980-\u09FF]")
LATIN_CHAR = re.compile(r"[A-Za-z]")
CITATION = re.compile(r"\[F\d{2}\]")
BANGLA_DIGITS = str.maketrans("০১২৩৪৫৬৭৮৯", "0123456789")

# Common Banglish words that are not also everyday English words.
BANGLISH_WORDS = set(
    """
    ami amar amr amake amader apni apnar apnake apnara apnader tumi tomar
    ki kii keno kivabe kibhabe kemne kemon koto kobe kothay kokhon kon kar kara kichu
    korbo korbe korben korte korun koren kore korle korchi korsi korechi korlam korar kora korte
    chai chacchi chaile lagbe lage hobe hoy hoye hoyeche hoyese hoise hocche hoile holo
    geche gese gelo gelam hariye haraise harano hariyechi churi
    taka tk nai nei ache achhe ase asche acche jonno theke thake diye dite dibo diben den din dine
    parbo parben pari parchi parsi parchen bolo bolun bolen janan jante jante bhai vai apu
    ekta akta ekhon akhon ekhane sathe shathe tahole kintu ebong ar othoba jodi
    khulte khulbo khola bondho notun purano pathabo pathate pathano pete pabo paben nite nibo
    sob shob onek bhalo valo dhonnobad obhijog abhijog manush manus shathe kotha bolte
    bochor mash somoy shomoy eta ota eita oita jabe jay nijer dorkar proyojon
    """.split()
)

YES = set(
    """yes yeah yep yup confirm confirmed ok okay sure proceed agreed ahead
    ha haa han haan hae hya hyan hyaa ji jee jii thik nishchit korun koren
    হ্যাঁ হ্যা হাঁ হা জি জ্বি জ্বী জী ঠিক করুন করেন নিশ্চিত কনফার্ম ওকে""".split()
)
NO = set(
    """no nope not dont don't never cancel stop wait
    na nah nai noy batil thak thamun না নয় নাহ বাতিল থাক থামুন""".split()
)


# Words that say nothing about the language: "account 1234567890, otp 482916"
NEUTRAL = {"otp", "account", "acc", "number", "card", "and", "please"}


def words(text: str) -> list[str]:
    """Lower-case words, keeping Bangla vowel signs attached to their letters."""
    return re.findall(r"[a-z']+|[\u0980-\u09E5\u09F0-\u09FF\u200c\u200d]+", text.lower())


def detect_language(text: str, previous: str | None = None) -> str:
    """Return "en", "bn" or "banglish".

    Messages that carry no signal ("482916", "ok", "yes") keep the language of
    the conversation so far.
    """
    bangla, latin = len(BANGLA_CHAR.findall(text)), len(LATIN_CHAR.findall(text))
    if bangla and bangla >= 0.2 * (bangla + latin):
        only_digits = not re.search(r"[\u0980-\u09E5]", text)
        return previous or "bn" if only_digits else "bn"

    tokens = words(text)
    hits = sum(token in BANGLISH_WORDS for token in tokens)
    if hits >= 2 or (hits and hits / len(tokens) >= 0.15):
        return "banglish"
    if previous and all(token in YES | NO | NEUTRAL for token in tokens):
        return previous
    return "en"


def reply_matches_language(reply: str, language: str) -> bool:
    """Is a bot reply written in the expected language?"""
    text = CITATION.sub("", reply)
    bangla, latin = len(BANGLA_CHAR.findall(text)), len(LATIN_CHAR.findall(text))
    share = bangla / max(bangla + latin, 1)
    if language == "bn":
        return share >= 0.5
    if share > 0.05:
        return False
    return detect_language(text) == language


def is_affirmative(text: str) -> bool:
    """Clear "yes" with no "no" in it. Unclear answers count as not confirmed."""
    tokens = set(words(text.replace("’", "'")))
    return bool(tokens & YES) and not tokens & NO

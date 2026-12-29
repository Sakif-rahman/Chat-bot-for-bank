import pytest

from backend.language import detect_language, is_affirmative, reply_matches_language


@pytest.mark.parametrize(
    "text, expected",
    [
        ("What documents do I need to open a savings account?", "en"),
        ("I want to talk to a real person.", "en"),
        ("My OTP is 482916", "en"),
        ("আমার ক্রেডিট কার্ডের বিল কবে দিতে হবে?", "bn"),
        ("আমার card হারিয়ে গেছে", "bn"),
        ("amar card hariye geche, ki korbo?", "banglish"),
        ("app e login korte parchi na", "banglish"),
        ("branch kokhon khola?", "banglish"),
        ("ami ekjon manusher sathe kotha bolte chai", "banglish"),
    ],
)
def test_detect_language(text, expected):
    assert detect_language(text) == expected


@pytest.mark.parametrize("text", ["482916", "৪৮২৯১৬", "ok", "yes", "1234567890 482916", "account 1234567890, otp 482916"])
def test_messages_without_signal_keep_the_conversation_language(text):
    assert detect_language(text, previous="banglish") == "banglish"


def test_defaults_without_history():
    assert detect_language("482916") == "en"
    assert detect_language("৪৮২৯১৬") == "bn"


@pytest.mark.parametrize("text", ["yes", "Yes, please block it", "ha, block korun", "ji", "হ্যাঁ, ব্লক করুন", "ok confirm"])
def test_affirmative(text):
    assert is_affirmative(text)


@pytest.mark.parametrize("text", ["no", "don't do it", "না", "na thak", "ok but wait", "what happens then?", "yes or no?", ""])
def test_not_affirmative(text):
    assert not is_affirmative(text)


def test_reply_language():
    assert reply_matches_language("The fee is BDT 500 plus VAT [F03].", "en")
    assert reply_matches_language("ফি ৫০০ টাকা এবং VAT [F03]।", "bn")
    assert reply_matches_language("Apnar card ekhoni block korun [F04].", "banglish")
    assert not reply_matches_language("The fee is BDT 500.", "bn")
    assert not reply_matches_language("The fee is BDT 500.", "banglish")
    assert not reply_matches_language("ফি ৫০০ টাকা", "banglish")

import pytest

from backend.agent.review import claims_transfer, find_problems, normalise_citations

FAQ = {
    "F03": "The debit card annual fee is BDT 500 plus VAT. The fee is waived for the first year.",
    "F09": "স্টেটমেন্ট তৈরির তারিখ থেকে ২০ দিনের মধ্যে বিল পরিশোধ করতে হবে। দেরিতে ৫০০ টাকা বিলম্ব ফি।",
    "F11": "Inward foreign remittance is credited within one working day of receipt.",
}


@pytest.mark.parametrize(
    "text, expected",
    [
        ("Fee 500 【F03】.", "Fee 500 [F03]."),
        ("250 and 200 [F12, F14]", "250 and 200 [F12] [F14]"),
        ("Not available. [cannot_answer]", "Not available."),
        ("(F03) and F04", "[F03] and [F04]"),
        ("Fee 500 [F03].", "Fee 500 [F03]."),
    ],
)
def test_citation_styles_are_normalised(text, expected):
    assert normalise_citations(text) == expected


@pytest.mark.parametrize(
    "reply, language",
    [
        ("The annual fee is BDT 500 plus VAT [F03].", "en"),
        ("বিল ২০ দিনের মধ্যে দিতে হবে [F09]।", "bn"),
        ("Bill 20 diner moddhe dite hobe, deri hole 500 taka fee lagbe [F09].", "banglish"),
        ("It takes 1 working day [F11].", "en"),
        ("Your balance is BDT 45,250.75 for the account ending 7890.", "en"),
        ("Please send your 10-digit account number and the 6-digit OTP.", "en"),
        ("I only show the last 4 digits. Send the 6\u2011digit OTP.", "en"),
        ("আপনার ১০ ডিজিটের অ্যাকাউন্ট নম্বর দিন।", "bn"),
    ],
)
def test_good_replies_pass(reply, language):
    assert find_problems(reply, language, FAQ, 'I am 1234567890 {"available_balance": 45250.75}') == []


@pytest.mark.parametrize(
    "text, expected",
    [
        ("I'm transferring you to a human agent.", True),
        ("আমি এখন কথোপকথনটি হস্তান্তর করছি।", True),
        ("Ami apnake agent er sathe connect kore dicchi.", True),
        ("I can connect you to a human agent.", False),
        ("Would you like me to connect you with a human agent?", False),
        ("আপনি কি একজন প্রতিনিধির সাথে কথা বলতে চান?", False),
        ("Apnake ki human agent er sathe connect kore dibo?", False),
    ],
)
def test_transfer_claims(text, expected):
    assert claims_transfer(text) is expected


def test_fact_repeated_from_an_earlier_reply_still_needs_a_citation():
    earlier = "The fee is BDT 500 [F03]."
    assert find_problems("As I said, BDT 500.", "en", FAQ, "", earlier)
    assert find_problems("As I said, BDT 500 [F03].", "en", FAQ, "", earlier) == []


@pytest.mark.parametrize(
    "reply, problem",
    [
        ("The annual fee is BDT 750 [F03].", "ungrounded"),
        ("The rate is 3% per year [F03].", "ungrounded"),
        ("The annual fee is BDT 500 [F08].", "citation"),
        ("Remittance costs BDT 500 [F11].", "ungrounded"),  # 500 is in F03, which is not cited
        ("Remittance takes one working day, plus VAT [F11].", "ungrounded"),
        ("The annual fee is BDT 500 plus VAT.", "citation"),
        ("Fee 500 taka, prothom bochor lagbe na [F03].", "language"),
    ],
)
def test_bad_replies_are_caught(reply, problem):
    problems = find_problems(reply, "en", FAQ, "What is the fee?")
    assert any(p.startswith(problem) for p in problems), problems

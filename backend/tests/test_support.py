from app.services.support import FALLBACK_ANSWER, answer_support_question


def test_predefined_support_answer_and_fallback():
    matched = answer_support_question("How can I reset my password?")
    assert matched["matched"] is True
    assert "Account security" in matched["answer"]

    unknown = answer_support_question("The office coffee tastes strange")
    assert unknown == {"answer": FALLBACK_ANSWER, "matched": False, "suggested_question": None}

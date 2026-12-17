"""llm-grundbegriffe-quiz.html: a wrong answer comes back once, then the quiz ends."""

import pytest
from playwright.sync_api import expect

TOOL = "llm-grundbegriffe-quiz.html"
QUESTIONS = 13


@pytest.mark.parametrize("viewport", ["phone", "desktop"])
def test_wrong_answers_repeat_at_the_end_and_the_quiz_restarts(open_tool, viewport):
    page = open_tool(TOOL, viewport).page
    correct_index = page.evaluate(
        "() => Object.fromEntries(ITEMS.map(item => [item.q, item.a]))"
    )

    def answer(right: bool) -> None:
        question = page.locator("#card .q").inner_html()
        index = correct_index[question]
        options = page.locator(".opts button")
        choice = index if right else (index + 1) % options.count()
        options.nth(choice).click()
        expect(page.locator(".opts button.right")).to_have_count(1)
        page.click("#next")

    # First pass: miss the first question, answer the rest correctly.
    answer(right=False)
    for _ in range(QUESTIONS - 1):
        answer(right=True)

    expect(page.locator("#progress")).to_have_text("Wiederholung 1 / 1")
    answer(right=True)

    expect(page.locator("#progress")).to_have_text("Fertig")
    expect(page.locator("#card")).to_contain_text("12 beim ersten Versuch von 13")

    page.click("#again")
    expect(page.locator("#progress")).to_have_text(f"Frage 1 / {QUESTIONS}")

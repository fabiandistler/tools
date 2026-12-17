"""naechstes-token.html: both exercises walk to their end state.

The generation test runs in greedy mode, where the toy bigram model is
deterministic once the start word is drawn, so every path ends at "." well
before the ten-token cap.
"""

import pytest
from playwright.sync_api import expect

TOOL = "naechstes-token.html"


@pytest.mark.parametrize("viewport", ["phone", "desktop"])
def test_pairs_need_a_guess_and_list_one_label_per_following_word(open_tool, viewport):
    page = open_tool(TOOL, viewport).page
    page.fill("#sentence", "die katze jagt die maus")

    page.click("#reveal")
    expect(page.locator("#guess-error")).to_contain_text("Schätzung")
    expect(page.locator("#pairs-out li")).to_have_count(0)

    page.fill("#guess", "5")
    page.click("#reveal")
    expect(page.locator("#pairs-out .status")).to_contain_text("4 Paare")
    expect(page.locator("#pairs-out li")).to_have_count(4)
    expect(page.locator("#pairs-out li").last).to_have_text("die katze jagt die → maus")

    page.fill("#guess", "4")
    page.click("#reveal")
    expect(page.locator("#pairs-out .status")).to_contain_text("Richtig")


@pytest.mark.parametrize("viewport", ["phone", "desktop"])
def test_greedy_generation_appends_each_token_until_the_sentence_ends(open_tool, viewport):
    page = open_tool(TOOL, viewport).page
    next_button = page.locator("#next")

    # The model refuses to choose before the learner has guessed.
    next_button.click()
    expect(page.locator("#gen-status")).to_contain_text("Erst tippen")

    for step in range(1, 11):
        page.locator("#cand button").first.click()
        next_button.click()
        expect(page.locator("#context .chip")).to_have_count(step + 1)
        expect(page.locator("#passes")).to_have_text(f"Durchläufe: {step}")
        if next_button.is_disabled():
            break
        next_button.click()

    expect(next_button).to_be_disabled()
    expect(page.locator("#context .chip").last).to_have_text(".")
    expect(page.locator("#gen-status")).to_contain_text("Satzende")

    page.click("#restart")
    expect(page.locator("#context .chip")).to_have_count(1)
    expect(page.locator("#passes")).to_have_text("Durchläufe: 0")

"""wissensspeicher-simulator.html: flow test through every event and a read.

Each step asserts the v0 rule the event stands for, read off the page as a
user sees it: stand number, open changes, confidence and segment state.
"""

from playwright.sync_api import Page, expect

TOOL = "wissensspeicher-simulator.html"


def unit(page: Page, unit_id: str):
    return page.locator(f'.unit[data-unit="{unit_id}"]').first


def meta(page: Page, unit_id: str, field: str) -> str:
    return unit(page, unit_id).locator(f"[data-{field}]").first.inner_text()


def segment(page: Page, unit_id: str, seg_id: str):
    return unit(page, unit_id).locator(f'.seg[data-seg="{seg_id}"]')


def press(page: Page, scenario: str) -> None:
    page.locator(f'button[data-sc="{scenario}"]').click()


def test_every_event_then_read(open_tool):
    page = open_tool(TOOL, "phone").page
    start_hash = meta(page, "auto", "hash")

    # Rephrase: nothing moves, the stand number stays.
    press(page, "rephrase")
    assert meta(page, "auto", "hash") == start_hash
    assert meta(page, "auto", "open") == "0"
    expect(page.locator("#classic")).to_contain_text("Stimmt noch")

    # New source: the segment waits for the next read.
    press(page, "ingest")
    expect(segment(page, "auto", "reich")).to_contain_text("wird beim Lesen neu gefasst")
    assert meta(page, "auto", "open") == "1"

    # Child change marks only the parent segment that cites the child.
    press(page, "revise")
    expect(segment(page, "auto", "kosten")).to_contain_text("wird beim Lesen neu gefasst")
    expect(segment(page, "auto", "foerd")).to_contain_text("aktuell")
    assert meta(page, "auto", "open") == "2"

    # Dead source keeps its copy and counts as the third open change.
    press(page, "rot")
    expect(segment(page, "auto", "foerd")).to_contain_text("offline, Kopie da")

    assert meta(page, "auto", "open") == "3"

    # Reading distills the marked segments; three open changes bake.
    page.locator("#read").click()
    expect(segment(page, "strom", "preis")).to_contain_text("40 ct/kWh")
    expect(segment(page, "auto", "kosten")).to_contain_text("Vorsprung schrumpft")
    expect(page.locator(".seg.wait")).to_have_count(0)
    assert meta(page, "auto", "hash") != start_hash
    assert meta(page, "auto", "open") == "0"

    # Contradiction bakes at once and lowers confidence.
    before = meta(page, "auto", "hash")
    press(page, "contradict")
    expect(segment(page, "auto", "reich")).to_contain_text("umstritten")
    assert meta(page, "auto", "conf") == "60 %"
    assert meta(page, "auto", "open") == "0"
    assert meta(page, "auto", "hash") != before

    # Retraction removes the statement at once.
    press(page, "retract")
    expect(segment(page, "auto", "foerd")).to_contain_text("zurückgezogen")
    assert meta(page, "auto", "open") == "0"

    expect(page.locator("#classic li")).to_have_count(5)
    expect(page.locator("#actions button:disabled")).to_have_count(6)
    expect(page.locator("#error")).to_be_hidden()

    page.locator("#reset").click()
    assert meta(page, "auto", "hash") == start_hash
    expect(page.locator("#actions button:disabled")).to_have_count(0)


def test_read_without_changes_is_instant(open_tool):
    page = open_tool(TOOL, "desktop").page
    page.locator("#read").click()
    expect(page.locator("#explain")).to_contain_text("Nichts war markiert")

"""murmelbild.html: strokes from a photo or a finger carry marbles and sound.

The photos are drawn on a canvas in the page, so the repo needs no picture. A
canvas shows no text to read, so the tests look at its pixels, count the tones
that start, and read the tool's own ``marbles`` and ``sheet``.
"""

import base64
from typing import Any

import pytest
from playwright.sync_api import Page, expect

TOOL = "murmelbild.html"
PAPER = (246, 241, 228)
TABLE = (107, 69, 38)
RED = (216, 52, 58)
COLORS = {
    "Rot": RED,
    "Gelb": (240, 185, 15),
    "Grün": (47, 154, 74),
    "Blau": (42, 92, 196),
    "Schwarz": (58, 58, 64),
}
START_HINT = "Male mit dem Finger eine Bahn"
SEARCH_MS = 20_000

# Remembers every tone, and listens to what goes to the speaker. A hit starts
# two oscillators, the note and its overtone.
RECORD_TONES = """
() => {
  window.tones = [];
  const start = OscillatorNode.prototype.start, connect = AudioNode.prototype.connect;
  OscillatorNode.prototype.start = function (...args) {
    tones.push(this.frequency.value);
    return start.apply(this, args);
  };
  AudioNode.prototype.connect = function (target, ...rest) {
    if (target === this.context.destination) connect.call(this, window.ear ??= new AnalyserNode(this.context));
    return connect.call(this, target, ...rest);
  };
}
"""
LOUDNESS = """
() => {
  const wave = new Float32Array(ear.fftSize);
  ear.getFloatTimeDomainData(wave);
  return Math.max(...wave);
}
"""

# A photo of a sheet on a wooden table, as base64. A stroke is
# [color, width, points], and a fourth value blurs it like a shadow.
DRAW_PHOTO = """
({strokes, width, height, table, sheet, squares}) => {
  const canvas = Object.assign(document.createElement("canvas"), {width, height});
  const pen = canvas.getContext("2d");
  if (table) {
    pen.fillStyle = "#6b4526";
    pen.fillRect(0, 0, width, height);
  }
  if (sheet) {
    pen.fillStyle = "#ece8dc";
    pen.fillRect(50, 50, width - 100, height - 100);
  }
  if (squares) {
    pen.fillStyle = "#a9b7cc";
    for (let x = 80; x < width - 50; x += 30) pen.fillRect(x, 50, 2, height - 100);
    for (let y = 80; y < height - 50; y += 30) pen.fillRect(50, y, width - 100, 2);
  }
  pen.lineCap = pen.lineJoin = "round";
  for (const [color, lineWidth, points, blur = 0] of strokes) {
    Object.assign(pen, {strokeStyle: color, lineWidth, filter: `blur(${blur}px)`});
    pen.beginPath();
    for (const [x, y] of points) pen.lineTo(x, y);
    pen.stroke();
  }
  return canvas.toDataURL(table ? "image/jpeg" : "image/png", 0.9).split(",")[1];
}
"""
RED_RAMP = ["#c8252c", 9, [[120, 260], [560, 390]]]
BLUE_RAMP = ["#2450b8", 9, [[820, 540], [200, 710]]]
FAINT_RAMP = ["#c9c5ba", 5, [[130, 850], [600, 1000]]]


@pytest.fixture
def phone(open_tool):
    """The tool for someone who wants less motion: no marbles before the first tap.

    The clock runs as usual, but a test can skip ahead with ``page.clock``.
    """
    tool = open_tool(TOOL, "phone")
    tool.page.emulate_media(reduced_motion="reduce")
    tool.page.clock.install()
    tool.page.reload()
    return tool


def button(page: Page, name: str):
    return page.get_by_role("button", name=name, exact=True)


def spot(page: Page, x: float, y: float) -> tuple[float, float]:
    """Where a point of the sheet, given in shares of its size, is on the screen."""
    box = page.locator("canvas").bounding_box()
    assert box
    return box["x"] + x * box["width"], box["y"] + y * box["height"]


def tap(page: Page, x: float, y: float) -> None:
    """Touch the sheet for a moment. The finger shakes a little."""
    left, top = spot(page, x, y)
    page.mouse.move(left, top)
    page.mouse.down()
    page.mouse.move(left + 4, top + 2)
    page.mouse.up()


def swipe(page: Page, *points: tuple[float, float]) -> None:
    page.mouse.move(*spot(page, *points[0]))
    page.mouse.down()
    for point in points[1:]:
        page.mouse.move(*spot(page, *point), steps=8)
    page.mouse.up()


def expect_color(page: Page, x: float, y: float, color: tuple[int, int, int]) -> None:
    """Wait until the sheet shows ``color`` at a point, give or take a little."""
    page.wait_for_function(
        """([x, y, color]) => {
          const canvas = document.querySelector("canvas");
          const at = canvas.getContext("2d").getImageData(x * canvas.width, y * canvas.height, 1, 1).data;
          return color.every((value, i) => Math.abs(value - at[i]) < 12);
        }""",
        arg=[x, y, color],
        timeout=5_000,
    )


def take_photo(
    page: Page,
    *strokes: list[Any],
    size: tuple[int, int] = (900, 1200),
    table: bool = True,
    sheet: bool = True,
    squares: bool = False,
) -> None:
    width, height = size
    options = {"table": table, "sheet": sheet, "squares": squares}
    photo = page.evaluate(
        DRAW_PHOTO, {"strokes": strokes, "width": width, "height": height, **options}
    )
    upload(page, base64.b64decode(photo))


def upload(page: Page, content: bytes) -> None:
    with page.expect_file_chooser() as chooser:
        button(page, "Foto").click()
    # The browser goes by the content, not by the name or the type.
    chooser.value.set_files(
        {"name": "bild.jpg", "mimeType": "image/jpeg", "buffer": content}
    )


def expect_hint(page: Page, text: str) -> None:
    expect(page.get_by_role("status")).to_contain_text(text, timeout=SEARCH_MS)


@pytest.mark.parametrize("viewport", ["desktop", "phone"])
def test_example_rolls_and_sounds_after_a_tap(open_tool, viewport):
    tool = open_tool(TOOL, viewport)
    page = tool.page
    page.evaluate(RECORD_TONES)
    page.wait_for_function("marbles.length > 2")
    assert page.evaluate("tones.length") == 0, "sound before the first touch"

    tap(page, 0.3, 0.02)

    page.wait_for_function("tones.length >= 6")
    page.wait_for_function(f"({LOUDNESS})() > 0.05")
    assert not tool.problems, "\n".join(tool.problems)


def test_sound_waits_for_a_touch_and_does_not_buzz(phone):
    page = phone.page
    page.evaluate(RECORD_TONES)
    button(page, "Leeren").click()
    swipe(page, (0.05, 0.3), (0.95, 0.5))
    page.wait_for_function("audio.state === 'running'")
    page.evaluate("audio.suspend()")  # as a phone does when a call comes in
    page.evaluate("drop(100, 200)")
    page.clock.run_for(3_000)
    assert page.evaluate("tones.length") == 0, "these tones would all come at once"
    tap(page, 0.1, 0.2)
    page.wait_for_function("audio.state === 'running'")
    page.clock.run_for(3_000)
    assert 2 <= page.evaluate("tones.length") <= 10
    assert not phone.problems, "\n".join(phone.problems)


def test_button_drops_marbles_that_leave_an_empty_sheet(phone):
    page = phone.page
    button(page, "Leeren").click()
    assert page.evaluate("marbles.length") == 0, "marbles despite reduced motion"
    button(page, "Murmeln").click()
    page.wait_for_function("marbles.length >= 3")
    page.clock.run_for(10_000)
    assert page.evaluate("marbles.length") == 0
    assert not phone.problems, "\n".join(phone.problems)


def test_marbles_lie_side_by_side_in_a_bowl(phone):
    page = phone.page
    button(page, "Leeren").click()
    swipe(page, (0.3, 0.4), (0.5, 0.6), (0.7, 0.4))
    for _ in range(2):
        tap(page, 0.5, 0.3)
    page.clock.run_for(4_000)
    gap = page.evaluate(
        "Math.hypot(marbles[0].x - marbles[1].x, marbles[0].y - marbles[1].y)"
    )
    assert 18 < gap < 60  # a marble is 20 wide
    red, green, blue, _ = page.evaluate(
        "Array.from(brush.getImageData(marbles[0].x, marbles[0].y, 1, 1).data)"
    )
    assert max(red, green, blue) - min(red, green, blue) > 40, "no colored glass"
    assert not phone.problems, "\n".join(phone.problems)


def test_stuck_marble_slips_through_but_not_after_a_pause(phone):
    page = phone.page
    button(page, "Leeren").click()
    swipe(page, (0.3, 0.4), (0.5, 0.6), (0.7, 0.4))
    tap(page, 0.5, 0.3)
    in_the_bowl = "marbles.length === 1 && marbles[0].y < 0.6 * H"
    page.clock.run_for(3_000)
    assert page.evaluate(in_the_bowl), "the bowl does not hold the marble"
    # Another app was in front: a minute has passed without a single frame.
    page.clock.fast_forward(60_000)
    page.clock.run_for(1_000)
    assert page.evaluate(in_the_bowl), "the marble fell through after the pause"
    page.clock.run_for(12_000)
    assert page.evaluate("marbles.length") == 0, "the marble is stuck forever"
    assert not phone.problems, "\n".join(phone.problems)


def test_swipe_paints_in_every_color_and_undo_takes_it_back(phone):
    page = phone.page
    expect_color(page, 0.34, 0.156, RED)  # the first ramp of the example
    button(page, "Leeren").click()
    expect_color(page, 0.34, 0.156, PAPER)
    for row, (name, color) in enumerate(COLORS.items(), start=1):
        button(page, name).click()
        swipe(page, (0.2, 0.1 * row), (0.8, 0.1 * row))
        expect_color(page, 0.5, 0.1 * row, color)
    # The color of a stroke sets its sound: red counts 1, green 2, blue 4, gray all of them.
    assert page.evaluate("sheet.strokes") == [0, 1, 1 + 2, 2, 4, 7]
    button(page, "Zurück").click()
    expect_color(page, 0.5, 0.5, PAPER)
    expect_color(page, 0.5, 0.4, COLORS["Blau"])
    assert not phone.problems, "\n".join(phone.problems)


def test_undo_goes_back_ten_steps(phone):
    page = phone.page
    for _ in range(12):
        button(page, "Leeren").click()
    for _ in range(10):
        button(page, "Zurück").click()
    expect(button(page, "Zurück")).to_be_disabled()
    assert not phone.problems, "\n".join(phone.problems)


def test_eraser_cuts_a_stroke_and_marbles_fall_through_the_gap(phone):
    page = phone.page
    button(page, "Leeren").click()
    button(page, "Rot").click()
    swipe(page, (0.02, 0.5), (0.98, 0.5))
    expect_color(page, 0.5, 0.5, RED)
    button(page, "Radierer").click()
    expect(button(page, "Radierer")).to_have_attribute("aria-pressed", "true")
    swipe(page, (0.5, 0.42), (0.5, 0.58))
    expect_color(page, 0.5, 0.5, PAPER)
    expect_color(page, 0.3, 0.5, RED)

    button(page, "Rot").click()
    tap(page, 0.5, 0.3)
    tap(page, 0.2, 0.3)
    page.clock.run_for(3_000)
    assert page.evaluate("marbles.length") == 1
    assert page.evaluate("marbles[0].x < W / 3 && marbles[0].y < H / 2")
    assert not phone.problems, "\n".join(phone.problems)


def test_eraser_tap_wipes_a_dot(phone):
    page = phone.page
    button(page, "Leeren").click()
    swipe(page, (0.2, 0.5), (0.8, 0.5))
    button(page, "Radierer").click()
    tap(page, 0.5, 0.5)
    expect_color(page, 0.5, 0.5, PAPER)
    assert not phone.problems, "\n".join(phone.problems)


def test_eraser_on_a_photo_brings_back_the_bare_sheet(phone):
    page = phone.page
    take_photo(page, RED_RAMP)
    expect_hint(page, "1 Strich klingt")
    expect_color(page, 340 / 900, 325 / 1200, (200, 37, 44))
    button(page, "Radierer").click()
    swipe(page, (0.02, 325 / 1200), (0.6, 325 / 1200))
    expect_color(page, 340 / 900, 325 / 1200, (236, 232, 220))
    expect_color(page, 0.03, 325 / 1200, TABLE)
    assert not phone.problems, "\n".join(phone.problems)


def test_two_fingers_paint_two_strokes(phone):
    page = phone.page
    button(page, "Leeren").click()
    touch = page.context.new_cdp_session(page)
    for kind, share in [("touchStart", 0.2), ("touchMove", 0.5), ("touchMove", 0.8)]:
        points = [spot(page, share, y) for y in (0.3, 0.7)]
        touch.send(
            "Input.dispatchTouchEvent",
            {
                "type": kind,
                "touchPoints": [
                    {"x": x, "y": y, "id": i} for i, (x, y) in enumerate(points)
                ],
            },
        )
    touch.send("Input.dispatchTouchEvent", {"type": "touchEnd", "touchPoints": []})
    for y in (0.3, 0.7):
        expect_color(page, 0.6, y, RED)
    assert page.evaluate("sheet.strokes.length") == 3  # stroke 0 is the bare sheet
    assert not phone.problems, "\n".join(phone.problems)


@pytest.mark.parametrize("viewport", ["desktop", "phone"])
@pytest.mark.parametrize("squares", [False, True], ids=["plain", "squared"])
def test_photo_strokes_carry_marbles(open_tool, viewport, squares):
    tool = open_tool(TOOL, viewport)
    page = tool.page
    page.evaluate(RECORD_TONES)
    take_photo(page, RED_RAMP, BLUE_RAMP, squares=squares)
    expect_hint(page, "2 Striche klingen")
    expect(page.get_by_role("slider")).to_be_visible()
    page.evaluate("tones.length = 0")  # the example rang during the search
    tap(page, 0.2, 0.1)
    page.wait_for_function("new Set(tones).size >= 4")
    # The longer stroke has the lower note. The color sets the overtone: 3 times for blue, 2.76 for red.
    heard = {round(tone) for tone in page.evaluate("tones")}
    assert heard == {196, 196 * 3, 220, round(220 * 2.76)}
    assert not tool.problems, "\n".join(tool.problems)


def test_landscape_photo_changes_the_shape_of_the_sheet(phone):
    page = phone.page
    take_photo(page, RED_RAMP, size=(1200, 900))
    expect_hint(page, "1 Strich klingt")
    assert page.evaluate("[view.width, view.height]") == [720, 552]
    expect_color(page, 340 / 1200, 325 / 900, (200, 37, 44))
    page.wait_for_function("marbles.length >= 3")  # they come without a tap
    assert not page.evaluate("file.value"), "the same photo cannot be chosen again"
    assert not phone.problems, "\n".join(phone.problems)


def test_a_new_color_is_a_new_stroke_and_a_small_gap_is_not(phone):
    page = phone.page
    red = ["#c8252c", 9, [[120, 260], [450, 390]]]
    blue = ["#2450b8", 9, [[450, 390], [600, 330]]]
    rest_of_blue = ["#2450b8", 9, [[616, 324], [780, 260]]]
    take_photo(page, red, blue, rest_of_blue)
    expect_hint(page, "2 Striche klingen")
    assert not phone.problems, "\n".join(phone.problems)


def test_drawing_on_a_transparent_background_lies_on_paper(phone):
    page = phone.page
    take_photo(page, RED_RAMP, BLUE_RAMP, table=False, sheet=False)
    expect_hint(page, "2 Striche klingen")
    expect_color(page, 0.5, 0.9, PAPER)
    assert not phone.problems, "\n".join(phone.problems)


def test_only_what_is_drawn_in_a_photo_is_a_stroke(phone):
    page = phone.page
    paper = ["#ece8dc", 2400, [[0, 600], [900, 600]]]  # up to the edge, no table
    ground = ["#26262a", 9, [[100, 1160], [800, 1160]]]  # drawn close to the edge
    shadow = ["#00000060", 60, [[300, 760], [340, 1050]], 12]
    finger = ["#3a3633", 110, [[900, 800], [740, 760]]]
    rim = ["#3a3633", 40, [[0, 300], [0, 900]]]
    crumb = ["#3a3633", 8, [[600, 600], [601, 600]]]
    take_photo(page, paper, RED_RAMP, ground, shadow, finger, rim, crumb)
    expect_hint(page, "2 Striche klingen")
    assert not phone.problems, "\n".join(phone.problems)


def test_faint_pencil_is_found_without_the_slider(phone):
    page = phone.page
    take_photo(page, FAINT_RAMP)
    expect_hint(page, "1 Strich klingt")
    expect(page.get_by_role("slider")).to_have_value("2")
    page.get_by_role("slider").fill("0")
    expect_hint(page, "keine Striche")
    assert not phone.problems, "\n".join(phone.problems)


def test_level_finds_a_faint_stroke(phone):
    page = phone.page
    take_photo(page, RED_RAMP, BLUE_RAMP, FAINT_RAMP)
    expect_hint(page, "2 Striche klingen")
    page.get_by_role("slider").fill("2")
    expect_hint(page, "3 Striche klingen")
    assert not phone.problems, "\n".join(phone.problems)


def test_painting_on_a_photo_hides_the_level_until_undo(phone):
    page = phone.page
    level = page.get_by_role("slider")
    expect(level).to_be_hidden()
    take_photo(page, RED_RAMP)
    expect_hint(page, "1 Strich klingt")
    expect(level).to_be_visible()

    page.mouse.move(*spot(page, 0.2, 0.8))
    page.mouse.down()
    page.mouse.move(*spot(page, 0.5, 0.8), steps=8)
    level.fill("2")  # another finger, too late: the photo is already painted over
    page.mouse.move(*spot(page, 0.8, 0.8), steps=8)
    page.mouse.up()
    expect(level).to_be_hidden()
    expect_hint(page, START_HINT)
    # Hiding the level moves the sheet. In the middle of a swipe that would bend the stroke.
    rows = page.evaluate(
        "Array.from(sheet.owner.keys()).filter(i => sheet.owner[i] === 2).map(i => Math.floor(i / W))"
    )
    assert max(rows) - min(rows) < 16

    button(page, "Zurück").click()
    expect(level).to_be_visible()
    expect_hint(page, "1 Strich klingt")
    assert not phone.problems, "\n".join(phone.problems)


def test_unusable_photos_are_explained_and_keep_the_old_sheet(phone):
    page = phone.page
    button(page, "Leeren").click()
    swipe(page, (0.2, 0.5), (0.8, 0.6))
    take_photo(page, squares=True)
    expect_hint(page, "keine Striche")
    take_photo(page, sheet=False)
    expect_hint(page, "kein Blatt Papier")
    upload(page, b"no picture")
    expect_hint(page, "nicht öffnen")
    expect_color(page, 0.5, 0.55, RED)
    expect(page.get_by_role("slider")).to_be_hidden()
    assert not phone.problems, "\n".join(phone.problems)

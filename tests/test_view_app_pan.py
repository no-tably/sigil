"""XY pan in the app (view.py): keys and SGR mouse (drag, wheel), the `f` fit
toggle, clamping, home / centre, input split mid-sequence, exact frame sizes;
the default layout (campaign B1–B6): the chrome budget and its one hint row,
auto's pick by what the wrapped drawing costs, a drawing centred across and
top-aligned, a resize that re-homes unless the reader panned, z across, pan
opening on the entry.
"""

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from sigil.present import app as view, kit  # noqa: E402

TALL = "".join(f"[N{i}] -> [N{i + 1}]\n" for i in range(30))
WIDE = """\
[Source] -> [Left] : transform(alpha, beta, gamma) => {Intermediate}
[Source] -> [Right] : enrich(delta, epsilon, zeta) => {Enriched}
[Source] -> [Middle] : summarise(eta, theta, iota) => {Summary}
"""                                            # payload chips make it wide
SMALL = "[Alpha] -> [Beta]\n"
# A narrow first section centred within a wide second one: column 0 is blank.
ENTRY = ("--- A ---\n[Entry] -> [Next]\n--- B ---\n"
         + "".join(f"[Hub] -> [Wide{i}]\n" for i in range(12)))


def plain(rows):
    return ["".join(t for t, _ in r) for r in rows]


class _Doc(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "doc.sigil"

    def tearDown(self):
        self.tmp.cleanup()

    def state(self, text, **kw):
        self.path.write_text(text)
        kw.setdefault("view", "graph")                 # panning is checked on the graph view
        st = view.ViewState(self.path, do_lint=False, **kw)
        st.reload(force=True)
        return st


class TestPlacement(unittest.TestCase):
    def test_a_narrow_drawing_is_centred_across(self):
        self.assertEqual(view.lead_in(40, 100), 30)
        self.assertEqual(view.lead_in(41, 100), 29)
        self.assertEqual(view.lead_in(100, 100), 0)
        self.assertEqual(view.lead_in(140, 100), 0)              # wider: at its edge

    def test_home_x_opens_on_the_entry(self):
        body = ([kit.RuleRow([("── A " + "─" * 195, None)]), []]
                + [[(" " * 120, None), ("[Entry]", None)]] * 3 + [[]]
                + [[("[Far] " + "x" * 194, None)]])
        self.assertEqual(view.home_x(body, 40, 20), 120 + 7 // 2 - 20)   # the entry centred
        self.assertEqual(view.home_x([[("x" * 30, None)]], 40, 20), 0)  # fits: lead_in's
        wide = [[(" " * 10, None), ("y" * 100, None)], [], [("z" * 200, None)]]
        self.assertEqual(view.home_x(wide, 40, 20), 10)          # a wider entry: its start
        self.assertEqual(view.home_x([[(" " * 300, None), ("e", None)], [], [("z" * 310, None)]],
                                     40, 20), 270)               # never past the end

    def test_centre(self):
        self.assertEqual(view.centre_origin(40, 10), 15)
        self.assertEqual(view.centre_origin(4, 10), -3)

    def test_fit_bounds(self):
        self.assertEqual(view.pan_bounds(4, 10, True), (0, 0))       # pinned at its start
        self.assertEqual(view.pan_bounds(40, 10, True), (0, 30))

    def test_free_bounds_keep_part_on_screen(self):
        self.assertEqual(view.pan_bounds(40, 10, False), (-5, 35))   # half the view
        self.assertEqual(view.pan_bounds(3, 10, False), (-7, 0))     # all of it
        self.assertEqual(view.place(40, 10, 999, False, None), 35)
        self.assertEqual(view.place(40, 10, -999, False, None), -5)
        self.assertEqual(view.place(40, 10, 7, False, "home"), 0)

    def test_wheel_steps(self):
        self.assertEqual(view.wheel_step(64), (0, -view.WHEEL_Y))
        self.assertEqual(view.wheel_step(65), (0, view.WHEEL_Y))
        self.assertEqual(view.wheel_step(66), (-view.SCROLL_X, 0))
        self.assertEqual(view.wheel_step(67), (view.SCROLL_X, 0))
        self.assertEqual(view.wheel_step(64 + 4), (-view.SCROLL_X, 0))  # shift+wheel
        self.assertEqual(view.wheel_step(65 + 4), (view.SCROLL_X, 0))


class TestParseInput(unittest.TestCase):
    def test_sgr_mouse_reports(self):
        self.assertEqual(list(view.parse_keys("\x1b[<0;10;5Mj\x1b[<32;12;7M\x1b[<0;12;7m")),
                         [view.Mouse(0, 10, 5, False), "j", view.Mouse(32, 12, 7, False),
                          view.Mouse(0, 12, 7, True)])
        self.assertEqual(list(view.parse_keys("\x1b[<65;1;1M")), [view.Mouse(65, 1, 1, False)])

    def test_unknown_sequences_are_dropped_whole(self):
        self.assertEqual(list(view.parse_keys("\x1b[200~p\x1b[1;5Am")), ["p", "m"])

    def test_keys_unchanged(self):
        self.assertEqual(list(view.parse_keys("\x1b[Ajq\x1b[6~f")), ["up", "j", "quit", "pgdn", "f"])

    def test_split_mid_sequence_waits_for_the_rest(self):
        data, rest = view.split_input("j\x1b[<0;1")
        self.assertEqual((data, rest), ("j", "\x1b[<0;1"))
        data, rest = view.split_input(rest + "0;5m")
        self.assertEqual(rest, "")
        self.assertEqual(list(view.parse_keys(data)), [view.Mouse(0, 10, 5, True)])
        self.assertEqual(view.split_input("ab"), ("ab", ""))
        self.assertEqual(view.split_input("a\x1b"), ("a", "\x1b"))


class TestFitToggle(_Doc):
    def test_f_toggles_and_the_bar_says_which(self):
        st = self.state(SMALL)
        self.assertTrue(st.fit)
        self.assertIn("· auto→wrap ·", plain(st.frame(100, 30))[0])
        self.assertTrue(st.key("f"))
        self.assertFalse(st.fit)
        self.assertEqual(st.layout, "pan")
        self.assertIn("· pan ·", plain(st.frame(100, 30))[0])
        st.key("f")
        self.assertIn("· wrap ·", plain(st.frame(100, 30))[0])
        self.assertIn("o layout:wrap", "".join(t for t, _ in view.keys_legend(st)))

    def test_o_cycles_the_layout(self):
        st = self.state(SMALL)
        seen = [st.layout]
        for _ in view.LAYOUTS:
            self.assertTrue(st.key("o"))
            seen.append(st.layout)
        self.assertEqual(seen, ["auto", "wrap", "pan", "auto"])
        legend = view.keys_legend(st)
        at = next(i for i, (t, _) in enumerate(legend) if t == "o")
        self.assertEqual(legend[at + 1][0].strip(), "layout:auto")
        self.assertFalse(legend[at + 1][1][2])        # the default: not bright
        st.key("o")
        self.assertTrue(view.keys_legend(st)[at + 1][1][2])

    def test_auto_picks_by_what_wrapping_costs(self):
        pick = view.pick_layout
        self.assertEqual(pick((80, 500), (80, 500), 100, 40), "wrap")      # it fits across
        self.assertEqual(pick((164, 222), (144, 223), 144, 37), "wrap")   # wrap fits, as tall
        self.assertEqual(pick((220, 447), (140, 466), 144, 37), "wrap")
        self.assertEqual(pick((120, 400), (100, 600), 100, 40), "wrap")   # 1.5× exactly
        self.assertEqual(pick((120, 400), (100, 601), 100, 40), "pan")    # grows too tall
        self.assertEqual(pick((200, 10), (100, 30), 100, 40), "wrap")     # taller, still fits
        self.assertEqual(pick((200, 50), (130, 60), 100, 40), "pan")      # wrap can't fit
        st = self.state(WIDE, payloads=True)
        st.frame(40, 60)                                  # wide and short: wrapped
        self.assertEqual(st.placing, "wrap")
        st.frame(40, 3)                                   # a sliver of a window: tall overflow
        self.assertEqual(st.placing, "pan")
        self.assertIn("auto→pan", plain(st.frame(40, 3))[0])

    def test_natural_layout_is_not_rearranged(self):
        st = self.state(WIDE, payloads=True)
        fitted = plain(st.frame(40, 60))
        st.key("f")
        natural = plain(st.frame(40, 60))
        self.assertNotEqual(fitted, natural)
        self.assertGreater(st._width, 40)              # the natural drawing overflows
        self.assertEqual(st.sx, 0)                     # kept at home

    def test_frames_exactly_terminal_sized_in_both_modes(self):
        for text in (SMALL, TALL, WIDE):
            for tree in (False, True):
                st = self.state(text, tree=tree)
                for fit in (True, False):
                    st.fit = fit
                    for k in ("down", "right", "up", "left", "c", "g"):
                        st.key(k)
                        for cols, rows in ((40, 10), (80, 24), (30, 5), (200, 60)):
                            frame = st.frame(cols, rows)
                            self.assertEqual(len(frame), rows)
                            self.assertTrue(all(kit.row_len(r) <= cols for r in frame),
                                            (text[:8], tree, fit, k, cols, rows))


class TestPan(_Doc):
    def test_free_pan_moves_both_axes_even_when_it_fits(self):
        st = self.state(SMALL)
        st.key("f")
        st.frame(100, 30)
        x0, y0 = st.sx, st.sy
        st.key("left")
        st.key("up")
        st.frame(100, 30)
        self.assertEqual((st.sx, st.sy), (x0 - view.SCROLL_X, y0 - 1))

    def test_fitted_small_drawing_stays_put(self):
        st = self.state(SMALL)
        st.frame(100, 30)
        x0, y0 = st.sx, st.sy
        st.key("right")
        st.key("down")
        st.frame(100, 30)
        self.assertEqual((st.sx, st.sy), (x0, y0))

    def test_pan_is_clamped_in_both_modes(self):
        for tree in (False, True):
            st = self.state(TALL, tree=tree)
            st.key("f")
            for _ in range(500):
                st.key("down")
                st.key("right")
            frame = plain(st.frame(60, 20))
            self.assertTrue(any(ln.strip() for ln in frame[1:1 + st._vh]))  # still visible
            for _ in range(1000):
                st.key("up")
                st.key("left")
            frame = plain(st.frame(60, 20))
            self.assertTrue(any(ln.strip() for ln in frame[1:1 + st._vh]))

    def test_home_and_centre(self):
        st = self.state(TALL)
        st.key("f")
        st.frame(60, 20)
        self.assertEqual(st.sy, 0)
        self.assertIn("[N0]", "\n".join(plain(st.frame(60, 20))))
        st = self.state(WIDE, payloads=True)          # wider than 40: z has room across
        st.key("f")
        st.frame(40, 12)
        for _ in range(3):
            st.key("down")
        st.frame(40, 12)
        self.assertEqual(st.sy, 3)
        st.key("z")                                   # centred across, its row kept
        st.frame(40, 12)
        self.assertEqual((st.sx, st.sy), (view.centre_origin(st._width, 40), 3))
        st.key("g")                                   # home: the entry, the top row
        st.frame(40, 12)
        self.assertEqual((st.sx, st.sy), (view.home_x(st._rows, 40, st._vh), 0))

    def test_view_toggle_goes_home(self):
        st = self.state(TALL)
        for _ in range(10):
            st.key("down")
        st.frame(60, 20)
        st.key("2")
        st.frame(60, 20)
        self.assertEqual(st.sy, 0)


class TestMouse(_Doc):
    def test_drag_pans_with_the_pointer(self):
        st = self.state(TALL)
        st.key("f")
        st.frame(60, 20)
        x0, y0 = st.sx, st.sy
        self.assertFalse(st.mouse(view.Mouse(0, 30, 10, False)))     # press
        self.assertTrue(st.mouse(view.Mouse(32, 34, 4, False)))      # drag up-right
        st.frame(60, 20)
        self.assertEqual((st.sx, st.sy), (x0 - 4, y0 + 6))           # drawing follows
        st.mouse(view.Mouse(0, 34, 4, True))                         # release
        self.assertFalse(st.mouse(view.Mouse(32, 1, 1, False)))      # motion: no drag
        self.assertEqual((st.sx, st.sy), (x0 - 4, y0 + 6))

    def test_other_buttons_do_not_drag(self):
        st = self.state(TALL)
        st.frame(60, 20)
        st.mouse(view.Mouse(2, 30, 10, False))
        self.assertFalse(st.mouse(view.Mouse(34, 20, 1, False)))

    def test_wheel_scrolls(self):
        st = self.state(TALL)
        st.frame(60, 20)
        self.assertTrue(st.mouse(view.Mouse(65, 5, 5, False)))
        st.frame(60, 20)
        self.assertEqual(st.sy, view.WHEEL_Y)
        st.key("f")
        x0 = st.sx
        st.mouse(view.Mouse(66, 5, 5, False))
        st.frame(60, 20)
        self.assertEqual(st.sx, x0 - view.SCROLL_X)


class TestDefaultLayout(_Doc):
    """The view a reader gets with no keys (campaign B1–B4)."""

    SIZES = ((60, 20), (80, 24), (100, 30), (144, 40), (200, 60))

    def test_the_drawing_keeps_all_but_three_rows(self):
        for text, errors in ((TALL, 0), (WIDE, 0), ("[A] -> [B] : go(\n", 1)):
            for v in view.VIEWS:
                self.path.write_text(text)
                st = view.ViewState(self.path, view=v)
                st.reload(force=True)
                for cols, rows in self.SIZES:
                    frame = plain(st.frame(cols, rows))
                    self.assertGreaterEqual(st._vh, rows - 3 - errors, (v, cols, rows))
                    self.assertTrue(frame[-1 - errors].startswith("? keys · l lint: "),
                                    frame[-3:])

    def test_the_first_lint_error_is_said_under_the_hint(self):
        st = self.state("[A] -> [B] : go(\n")
        st.do_lint = True
        frame = plain(st.frame(80, 24))
        self.assertRegex(frame[-2], r"^\? keys · l lint: \dE \dW$")
        self.assertTrue(frame[-1].startswith("error:1 "))

    def test_question_mark_shows_keys_and_legend_within_a_third(self):
        st = self.state(WIDE)
        self.assertNotIn("keys   ", "\n".join(plain(st.frame(100, 30))))
        self.assertTrue(st.key("?"))
        frame = plain(st.frame(100, 30))
        self.assertTrue(any(ln.startswith("keys   ") for ln in frame))
        self.assertTrue(any(ln.startswith("arrows ") for ln in frame))   # the graph's legend
        self.assertLessEqual(30 - st._vh, max(3, 30 // 3))
        st.key("l")
        st.key("c")
        for cols, rows in self.SIZES:
            st.frame(cols, rows)
            self.assertLessEqual(rows - st._vh, max(3, rows // 3), (cols, rows))
        st.key("?")
        st.key("l")
        st.key("c")
        self.assertEqual(st.frame(100, 30)[-1][0][0], "?")

    def test_l_opens_the_lint_panel(self):
        st = self.state("#!sketch\n" + SMALL)
        self.assertNotIn("lint: OK", plain(st.frame(80, 24)))
        st.key("l")
        self.assertIn("lint: OK", plain(st.frame(80, 24)))

    def test_a_narrow_drawing_is_centred_and_top_aligned(self):
        for layout in ("wrap", "pan"):
            st = self.state(SMALL, layout=layout)
            body, w = st.natural()
            frame = plain(st.frame(100, 24))
            drawn = [ln for ln in frame[1:1 + st._vh]]
            lead = min(len(ln) - len(ln.lstrip()) for ln in drawn if ln.strip())
            self.assertEqual(lead, (100 - w) // 2, layout)
            self.assertEqual(drawn[0].strip(), plain(body)[0].strip(), layout)

    def test_a_resize_re_homes_unless_panned(self):
        # An hc view's first attach: drawn headless at 200x120 (it wraps, at
        # column 0), then at the reader's size (it pans, opening on the entry).
        for layout in ("auto", "pan"):
            st = self.state(ENTRY, layout=layout)
            st.frame(200, 120)
            self.assertEqual(st.sx, 0, layout)
            st.frame(40, 20)
            fresh = self.state(ENTRY, layout=layout)
            fresh.frame(40, 20)
            self.assertGreater(fresh.sx, 0, layout)              # a home that moved
            self.assertEqual((st.sx, st.sy), (fresh.sx, fresh.sy), layout)
        st = self.state(TALL, view="tree", layout="pan")
        st.frame(60, 20)
        for _ in range(20):
            st.key("down")
        st.frame(60, 20)
        at = st.sy / len(st._rows)
        st.frame(60, 12)                                # the reader's place kept
        self.assertAlmostEqual(st.sy / len(st._rows), at, delta=0.05)
        st.key("g")
        st.frame(60, 20)
        st.frame(60, 12)                                # home again: re-homed
        self.assertEqual(st.sy, 0)

    def test_o_and_f_re_home_unless_panned(self):
        st = self.state(TALL, layout="pan")
        st.frame(60, 20)
        st.key("f")
        st.frame(60, 20)
        self.assertEqual(st.sy, 0)
        for _ in range(5):
            st.key("down")
        st.frame(60, 20)
        st.key("f")
        st.frame(60, 20)
        self.assertGreater(st.sy, 0)                   # panned: kept

    def test_pan_opens_on_the_entry(self):
        st = self.state(ENTRY, layout="pan")
        frame = plain(st.frame(40, 20))
        self.assertTrue(any("[Entry]" in ln for ln in frame[1:1 + st._vh]))
        self.assertGreater(st.sx, 0)
        self.assertTrue(frame[1].startswith("── A ──"), frame[1])   # its section's title

    def test_a_panned_rule_keeps_its_title_at_the_left_edge(self):
        rule = kit.RuleRow([("── ", None), ("Title", None), (" " + "─" * 91, None)])   # 100 wide
        body = [rule, [("x" * 100, None)]]
        self.assertEqual(plain(view.viewport(body, 0, 0, 20, 1)), ["── Title ───────────"])
        self.assertEqual(plain(view.viewport(body, 50, 0, 20, 2)),
                         ["── Title ───────────", "x" * 20])
        self.assertEqual(plain(view.viewport(body, 90, 0, 20, 1)), ["── Title ─"])  # its end
        self.assertEqual(plain(view.viewport(body, -3, 0, 20, 1)), ["   ── Title ────────"])

    def test_question_mark_says_what_it_leaves_out(self):
        st = self.state(WIDE)
        st.key("?")
        frame = plain(st.frame(60, 20))
        self.assertLessEqual(20 - st._vh, max(3, 20 // 3))
        self.assertTrue(any(ln.startswith("keys   ") for ln in frame))
        self.assertTrue(any(ln.startswith("arrows ") or ln.startswith("… ")
                            and " more (" in ln for ln in frame), frame[-6:])
        st.frame(200, 120)                              # room for all of it: no marker
        frame = plain(st.frame(200, 120))
        self.assertTrue(any(ln.startswith("arrows ") for ln in frame))
        self.assertFalse(any(ln.startswith("… ") for ln in frame))


class TestHostLayout(_Doc):
    def test_frames_draw_says_home_x_and_picks_as_the_live_view(self):
        from sigil.present import frames
        self.path.write_text(ENTRY)
        for v in ("graph", "flow", "tree"):
            for cols, rows in ((40, 20), (80, 24), (200, 60)):
                st = view.ViewState(self.path, view=v, do_lint=False)
                st.reload(force=True)
                st.frame(cols, rows)
                out = frames.draw(self.path, v, width=cols, height=st._vh)
                self.assertEqual(out["layout"], st.placing, (v, cols))
                self.assertIn("home_x", out)
                if st.placing == "pan":
                    self.assertEqual(out["home_x"], st.sx, (v, cols))


if __name__ == "__main__":
    unittest.main()

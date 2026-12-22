"""The live view's hotkeys (sigil.present.hotkeys) — one registry, so what a key
does and what it says can't drift: every key dispatches to a handler, no key is
bound twice, a key works exactly in the views the keys row lists it in, and
--help, docs/tools.md and the skill name the keys the registry has (and no
other: a retired key such as `f` can't linger in them). A slice costs the
keys row no key, however long its name and whatever the pane; the open slice
picker shows its own keys alone, since only they work.
"""

import re
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from sigil.present import app, hotkeys  # noqa: E402

FIXTURE = ROOT / "tests" / "fixtures" / "slices.sigil"
WRITTEN = {" ": "space", "quit": "q"}          # how the docs write a key name


def state(view="graph", **kw):
    st = app.ViewState(FIXTURE, do_lint=False, view=view, **kw)
    st.reload(force=True)
    return st


def row_labels(st) -> list:
    """The key labels the keys row shows for a ViewState."""
    row = app.keys_legend(st)
    return [t for t, style in row[1:] if style == app.kit.KEY_STYLE]


def row_text(st, brief: bool = False) -> str:
    """The keys row of a ViewState, as text."""
    return "".join(t for t, _ in app.keys_legend(st, brief=brief))


def doc_keys(text: str) -> set:
    """The single-character keys a doc writes in backticks."""
    return set(re.findall(r"`(\S)`", text))


def registry_chars(*modes) -> set:
    return {WRITTEN.get(k, k) for hk in hotkeys.HOTKEYS if hk.mode in modes
            for k in hk.keys if len(WRITTEN.get(k, k)) == 1}


class TestRegistry(unittest.TestCase):
    def test_every_view_key_has_its_handler(self):
        for hk in hotkeys.of_mode("view"):
            self.assertTrue(callable(getattr(app.ViewState, f"_key_{hk.action}", None)), hk)

    def test_no_key_is_bound_twice_in_a_mode_and_view(self):
        for mode in ("view", "sim", "picker"):
            for view in hotkeys.ALL_VIEWS:
                seen: dict = {}
                for hk in hotkeys.of_mode(mode):
                    if not hk.works_in(view):
                        continue
                    for k in hk.keys:
                        self.assertNotIn(k, seen, (mode, view, k, hk.action, seen.get(k)))
                        seen[k] = hk.action

    def test_the_movement_table_is_the_registry_s(self):
        moved = {k for a in ("pan", "page") for k in hotkeys.find(a).keys}
        self.assertEqual(moved, set(app.PAN_KEYS))

    def test_the_layout_has_one_key(self):
        self.assertEqual(hotkeys.find("layout").keys, ("o",))
        st = state()
        before = st.layout
        st.key("f")                                   # once a layout key; now the slice's
        self.assertEqual(st.layout, before)

    def test_f_is_the_slice_s_only_key(self):
        self.assertIs(hotkeys.lookup("f", "view", "graph"), hotkeys.find("whole"))
        self.assertIsNone(hotkeys.lookup("F", "view", "run"))


class TestTheRowSaysWhatWorks(unittest.TestCase):
    def test_the_row_lists_the_keys_that_work_in_the_view(self):
        for view in hotkeys.ALL_VIEWS:
            st = state(view)
            want = [app.view_keys() if hk.action == "view" else hk.label
                    for hk in hotkeys.of_mode("view")
                    if hk.row and hk.works_in(view) and hk.action != "whole"]
            self.assertEqual(row_labels(st), want, view)

    def test_a_key_outside_its_views_does_nothing(self):
        st = state("graph")
        self.assertFalse(st.key("s"))                 # spacing: the tree view's
        self.assertTrue(st.spaced)
        st = state("run")
        for k in ("p", "m", "a", "e", "v", "s", "b"):
            before = st.settings()
            self.assertFalse(st.key(k), k)
            self.assertEqual(st.settings(), before, k)

    def test_depth_works_and_is_listed_in_the_run_view(self):
        st = state("run")
        self.assertIn("d", row_labels(st))
        self.assertTrue(st.key("d"))

    def test_f_is_listed_once_it_has_something_to_do(self):
        st = state()
        self.assertNotIn("f", row_labels(st))         # no slice yet, none to go back to
        st.key("}")
        self.assertIn("f all", row_text(st))
        self.assertTrue(st.key("f"))
        self.assertIn("f last", row_text(st))         # it says what it does now
        self.assertIn("f last", row_text(st, brief=True))
        self.assertTrue(st.key("f"))
        self.assertIn("f all", row_text(st))

    def test_the_picker_hint_is_the_registry_s(self):
        st = state()
        st.key("/")
        text = "".join(t for row in st.picker_rows(100) for t, _ in row)
        self.assertIn(hotkeys.picker_hint(), text)
        self.assertEqual(hotkeys.picker_hint(), "enter picks · 1–9 · 0 all · esc closes")


LONG = "Provisioning: one versioned YAML manifest per actor and its reopen identity"
PANES = [(c, r) for c in (200, 120, 100, 80, 60, 40) for r in (60, 40, 30, 24, 18, 15, 12)]


def footer_keys(st, cols, rows) -> list:
    """The key labels a pane's footer shows, in order."""
    return [t for row in st._footer_rows(cols, rows) for t, style in row
            if style == app.kit.KEY_STYLE]


class TestASliceCostsNoKey(unittest.TestCase):
    """With `?` on, the footer of a pane showing a slice lists every key the
    same pane lists for the whole design (and f)."""

    @classmethod
    def setUpClass(cls):
        cls.dir = tempfile.TemporaryDirectory()
        cls.path = Path(cls.dir.name) / "long.sigil"
        cls.path.write_text(FIXTURE.read_text(encoding="utf-8").replace("L2: Campaign", LONG),
                            encoding="utf-8")

    @classmethod
    def tearDownClass(cls):
        cls.dir.cleanup()

    def shown(self, view, focus=None, sim=False):
        st = app.ViewState(self.path, do_lint=False, view=view, focus=focus)
        st.reload(force=True)
        st.show_keys = True
        if sim:
            st.key("x")
        return st

    def test_the_fixture_has_the_long_slice(self):
        self.assertEqual(self.shown("graph", LONG).slice.name, LONG)

    def test_a_slice_costs_a_pane_at_most_the_key_F_displaces(self):
        """F's own entry is the slice's whole cost: where the keys just filled
        the pane's rows it takes the place of the last one, and the row ends
        `…` to say so."""
        for view in hotkeys.ALL_VIEWS:
            whole, sliced = self.shown(view), self.shown(view, LONG)
            for cols in range(30, 221, 5):
                for rows in (60, 40, 30, 24, 18, 15, 12, 9):
                    want = footer_keys(whole, cols, rows)
                    have = footer_keys(sliced, cols, rows)
                    lost = [k for k in want if k not in have]
                    self.assertLessEqual(len(lost), 1, (view, cols, rows, lost, have))
                    if lost:
                        text = "".join(t for t, _ in sliced._footer_rows(cols, rows)[-1])
                        self.assertTrue(text.endswith("…"), (view, cols, rows, text))

    def test_keys_come_before_the_note_of_a_cut_legend(self):
        st = self.shown("graph", LONG)                # 12 rows: one row under the hint
        rows = ["".join(t for t, _ in row) for row in st._footer_rows(210, 12)]
        self.assertIn("f all", rows[-1])
        self.assertTrue(rows[-1].rstrip().endswith("q quit"), rows[-1])
        rows = ["".join(t for t, _ in row) for row in st._footer_rows(100, 12)]
        self.assertTrue(rows[-1].startswith("keys   1 2 3 4 view  t next"), rows[-1])
        self.assertTrue(rows[-1].endswith("…") and len(rows[-1]) <= 100, rows[-1])

    def test_sim_mode_s_keys_stay_with_a_slice(self):
        for view in hotkeys.ALL_VIEWS:
            whole, sliced = self.shown(view, sim=True), self.shown(view, LONG, sim=True)
            for cols, rows in ((200, 90), (120, 90), (100, 90), (80, 90)):
                want = footer_keys(whole, cols, rows)
                self.assertIn("w", want, (view, cols, rows))
                lost = [k for k in want if k not in footer_keys(sliced, cols, rows)]
                self.assertEqual(lost, [], (view, cols, rows))

    def test_a_pane_with_room_lists_every_key_and_f(self):
        for view in hotkeys.ALL_VIEWS:
            st = self.shown(view, LONG)
            for cols, rows in ((200, 60), (120, 40), (100, 30), (80, 24), (60, 24)):
                have = footer_keys(st, cols, rows)
                for label in row_labels(st):
                    self.assertIn(label, have, (view, cols, rows))
                self.assertIn("f", have, (view, cols, rows))

    def test_the_slice_s_name_is_cut_in_the_row_and_whole_in_the_bar(self):
        st = self.shown("graph", LONG)
        row = "".join(t for t, _ in app.keys_legend(st))
        word = row[row.index("slice:") + len("slice:"):row.index("  { }")]
        self.assertEqual(app.kit.cell_width(word), app.SLICE_WORD)
        self.assertTrue(word.endswith("…") and LONG.startswith(word[:-1]), word)
        self.assertIn(f"slice {LONG}", "".join(t for t, _ in st._bar(400)))
        self.assertEqual(app._short("L2: Campaign"), "L2: Campaign")

    def test_brief_is_the_same_keys_without_their_settings(self):
        for view in hotkeys.ALL_VIEWS:
            st = self.shown(view, LONG)
            full, brief = app.keys_legend(st), app.keys_legend(st, brief=True)
            keys = lambda row: [t for t, style in row if style == app.kit.KEY_STYLE]
            self.assertEqual(keys(full), keys(brief), view)
            self.assertEqual([s for _t, s in full], [s for _t, s in brief], view)
            self.assertNotIn(":", "".join(t for t, _ in brief), view)

    def test_a_roomy_pane_keeps_the_settings(self):
        text = "\n".join("".join(t for t, _ in row)
                         for row in self.shown("graph", LONG)._footer_rows(100, 40))
        self.assertIn("n notes:off", text)
        self.assertIn("/ slice:Provisioning: one versi…  { } step  f all", text)

    def test_a_tight_pane_drops_the_settings_before_a_key(self):
        st = self.shown("graph", LONG)
        text = "\n".join("".join(t for t, _ in row) for row in st._footer_rows(60, 24))
        self.assertNotIn("notes:off", text)
        self.assertIn("/ slice  { } step", text)
        self.assertIn("f all", text)
        self.assertIn("q quit", text)


class TestThePickerShowsItsOwnKeys(unittest.TestCase):
    """While the picker is open every character is typed into it, so the
    view's keys don't work and the footer lists the picker's alone."""

    def test_open_it_lists_the_picker_s_keys_and_closed_the_view_s_again(self):
        for focus in (None, "L2"):
            st = state(focus=focus)
            st.show_keys = True
            before = footer_keys(st, 100, 30)
            st.key("/")
            text = "".join(t for row in st._footer_rows(100, 30) for t, _ in row)
            self.assertIn(hotkeys.picker_hint(), text)
            self.assertNotIn("q quit", text)
            for k in ("F", "t", "x"):                     # typed, not applied
                st.key(k)
            self.assertEqual(st.picking, "Ftx")
            self.assertEqual(st.view, "graph")
            st.key("esc")
            self.assertEqual(footer_keys(st, 100, 30), before, focus)


class TestTheDocsSayWhatIs(unittest.TestCase):
    def test_help_names_every_key(self):
        text = "\n".join(hotkeys.help_lines())
        for hk in hotkeys.HOTKEYS:
            self.assertIn(hk.label, text, hk)

    def test_tools_md_live_keys_are_the_registry_s(self):
        doc = (ROOT / "docs" / "tools.md").read_text(encoding="utf-8")
        table = doc[doc.index("Live keys:"):doc.index("| ctrl+z |")]
        written, have = doc_keys(table), registry_chars("view", "sim", "picker")
        self.assertEqual(written - have, set(), "keys the docs name that don't exist")
        self.assertEqual(registry_chars("view", "sim") - written - {"="}, set(),
                         "keys the docs leave out")

    def test_the_skill_names_the_keys(self):
        doc = (ROOT / "skills" / "sigil" / "SKILL.md").read_text(encoding="utf-8")
        line = next(ln for ln in doc.splitlines() if ln.startswith("| Live view for a human"))
        written, have = doc_keys(line), registry_chars("view", "sim", "picker")
        self.assertEqual(written - have, set())
        self.assertEqual(registry_chars("view", "sim") - written - {"="}, set())


if __name__ == "__main__":
    unittest.main()

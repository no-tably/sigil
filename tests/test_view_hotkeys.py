"""The live view's hotkeys (sigil.present.hotkeys) — one registry, so what a key
does and what it says can't drift: every key dispatches to a handler, no key is
bound twice, a key works exactly in the views the keys row lists it in, and
--help, docs/tools.md and the skill name the keys the registry has (and no
other: a retired key such as `f` can't linger in them).
"""

import re
import sys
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
        self.assertIsNone(hotkeys.lookup("f", "view", "graph"))
        self.assertFalse(state().key("f"))


class TestTheRowSaysWhatWorks(unittest.TestCase):
    def test_the_row_lists_the_keys_that_work_in_the_view(self):
        for view in hotkeys.ALL_VIEWS:
            st = state(view)
            want = [app.view_keys() if hk.action == "view" else hk.label
                    for hk in hotkeys.of_mode("view")
                    if hk.row and hk.works_in(view) and hk.action != "clear"]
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

    def test_F_is_listed_while_there_is_a_slice_to_clear(self):
        st = state()
        self.assertNotIn("F", row_labels(st))
        st.key("}")
        self.assertIn("F", row_labels(st))
        self.assertTrue(st.key("F"))
        self.assertNotIn("F", row_labels(st))

    def test_the_picker_hint_is_the_registry_s(self):
        st = state()
        st.key("/")
        text = "".join(t for row in st.picker_rows(100) for t, _ in row)
        self.assertIn(hotkeys.picker_hint(), text)
        self.assertEqual(hotkeys.picker_hint(), "enter picks · 1–9 · 0 all · esc")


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

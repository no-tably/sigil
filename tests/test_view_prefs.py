"""Viewer preferences (sigil.present.prefs, app.VIEW_SETTINGS): the live view
opens as it was last left — the call's flags over the saved settings over the
defaults — and saves each setting a key changes into the viewer settings file,
keeping the hosts' keys. A bad file or value reads as the default; --once
never reads it. A host's request (the viewer plugins' logic.ts) that names a
view reaches the live view as a flag, through `frames follow`'s control file,
so it wins over the saved one; a request that names none leaves it out.
"""

import contextlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from sigil import cli  # noqa: E402
from sigil.present import app, prefs  # noqa: E402

FIXTURE = ROOT / "tests" / "fixtures" / "slices.sigil"
LOGIC = ROOT / "plugin" / "claude" / "hooks" / "logic.ts"   # both hosts' requests and argv
NODE = shutil.which("node")


def _strips_types() -> bool:
    """node runs .ts files itself (type stripping, on by default from 23.6)."""
    if NODE is None:
        return False
    r = subprocess.run([NODE, "-e", "process.exit(process.features.typescript ? 0 : 1)"],
                       capture_output=True, timeout=30)
    return r.returncode == 0
S = app.VIEW_SETTINGS


class _Dir(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        self.file = self.dir / "sigil" / "viewer.json"

    def save(self, data):
        self.file.parent.mkdir(parents=True, exist_ok=True)
        self.file.write_text(json.dumps(data) if not isinstance(data, str) else data)

    def live(self, *flags):
        """The ViewState `sigil view FIXTURE *flags` opens (the loop not run)."""
        got = []
        with mock.patch.dict(os.environ, {"XDG_CONFIG_HOME": str(self.dir)}), \
                mock.patch.object(app, "tui", got.append), \
                mock.patch.object(sys.stdout, "isatty", lambda: True), \
                mock.patch.object(sys.stdin, "isatty", lambda: True):
            cli.main(["view", str(FIXTURE), *flags])
        return got[0]


class TestFile(_Dir):
    def test_where_it_is(self):
        self.assertEqual(prefs.settings_path({"XDG_CONFIG_HOME": "/x"}),
                         Path("/x/sigil/viewer.json"))
        self.assertEqual(prefs.settings_path({"XDG_CONFIG_HOME": "rel", "HOME": "/h"}),
                         Path("/h/.config/sigil/viewer.json"))

    def test_a_missing_or_bad_file_reads_as_unset(self):
        self.assertEqual(prefs.read(self.file, S), {})
        self.save("{not json")
        self.assertEqual(prefs.read(self.file, S), {})
        self.save([1, 2])
        self.assertEqual(prefs.read(self.file, S), {})

    def test_values_a_setting_refuses_are_dropped(self):
        self.save({"layout": "auto", "payloads": 1, "view": "tree", "depth": 1,
                   "speed": 4, "events": {"graph": "land"}, "display": "mod"})
        self.assertEqual(prefs.read(self.file, S),
                         {"view": "tree", "depth": 1, "speed": 4, "events": {"graph": "land"}})

    def test_flags_over_saved_over_defaults(self):
        got = prefs.resolve(S, {"view": "graph"}, {"view": "tree", "payloads": True})
        self.assertEqual((got["view"], got["payloads"], got["layout"]), ("graph", True, "wrap"))

    def test_a_save_keeps_the_hosts_keys(self):
        self.save({"display": "mod", "placement": "tab", "payloads": False})
        prefs.write(self.file, {"payloads": True})
        self.assertEqual(json.loads(self.file.read_text()),
                         {"display": "mod", "placement": "tab", "payloads": True})
        self.assertEqual([p.name for p in self.file.parent.iterdir()], ["viewer.json"])


class TestRemember(unittest.TestCase):
    def state(self, **kw):
        kept = []
        st = app.ViewState(FIXTURE, do_lint=False, view="graph", remember=kept.append, **kw)
        st.reload(force=True)
        return st, kept

    def test_a_key_hands_on_what_it_changed(self):
        st, kept = self.state()
        st.key("p")
        st.key("o")
        st.key("2")
        self.assertEqual(kept, [{"payloads": True}, {"layout": "pan"}, {"view": "tree"}])

    def test_keys_that_change_no_setting_keep_nothing(self):
        st, kept = self.state()
        for k in ("g", "z", "down", "}", "f", "r"):
            st.key(k)
        self.assertEqual(kept, [])

    def test_sim_keys_keep_follow_and_speed(self):
        st, kept = self.state(sim="happy")
        st.frame(100, 40)
        st.key("w")
        st.key("+")
        self.assertEqual(kept, [{"follow": False}, {"speed": 4}])

    def test_settings_round_trip(self):
        st, _ = self.state()
        for k in ("p", "o", "n", "2", "s", "b", "c", "l", "d"):
            st.key(k)
        fresh, _ = self.state()
        fresh.apply_settings(prefs.resolve(S, {}, st.settings()))
        self.assertEqual(fresh.settings(), st.settings())

    def test_a_saved_speed_starts_the_player(self):
        st = app.ViewState(FIXTURE, do_lint=False, view="graph", sim="happy")
        st.apply_settings(prefs.resolve(S, {"sim": True}, {"speed": 8}))
        st.reload(force=True)
        self.assertEqual(st.player.fps, 8)


class TestTheLiveView(_Dir):
    def test_it_opens_as_it_was_left_and_flags_win(self):
        self.save({"view": "tree", "payloads": True, "layout": "pan", "display": "mod"})
        st = self.live()
        self.assertEqual((st.view, st.payloads, st.layout), ("tree", True, "pan"))
        st = self.live("--graph", "--layout", "wrap")
        self.assertEqual((st.view, st.payloads, st.layout), ("graph", True, "wrap"))
        st.key("m")
        self.assertEqual(json.loads(self.file.read_text()),
                         {"view": "tree", "payloads": True, "layout": "pan",
                          "display": "mod", "mods": True})

    def test_an_old_auto_layout_opens_fitted(self):
        self.save({"layout": "auto"})
        self.assertEqual(self.live().layout, "wrap")

    def test_once_never_reads_it(self):
        self.save({"payloads": True, "view": "tree"})
        out = io.StringIO()
        with mock.patch.dict(os.environ, {"XDG_CONFIG_HOME": str(self.dir)}), \
                contextlib.redirect_stdout(out):
            cli.main(["view", str(FIXTURE), "--once", "--no-lint", "--width", "100"])
        plain = io.StringIO()
        with mock.patch.dict(os.environ, {"XDG_CONFIG_HOME": str(self.dir / "none")}), \
                contextlib.redirect_stdout(plain):
            cli.main(["view", str(FIXTURE), "--once", "--no-lint", "--width", "100"])
        self.assertEqual(out.getvalue(), plain.getvalue())


@unittest.skipUnless(_strips_types(), "node with TypeScript type stripping not on PATH")
class TestAHostsRequest(_Dir):
    """A viewer plugin's requests, one after another (each over the one before,
    as its parseRequest keeps them), to the live view `frames follow` runs for
    the last: logic.ts's viewArgv, the control file, cli.read_control, `sigil
    view`."""

    def control_argv(self, *inputs) -> list:
        script = (f"import * as m from {json.dumps(LOGIC.as_uri())}\n"
                  f"let asked = null\n"
                  f"for (const input of {json.dumps(inputs)}) asked = m.parseRequest(input, asked?.request ?? null)\n"
                  "console.log(JSON.stringify({argv: m.viewArgv(asked.request, 'wrap', m.splitStart(asked))}))")
        r = subprocess.run([NODE, "--input-type=module", "-e", script],
                           capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        argv = cli.read_control(r.stdout.encode("utf-8"))
        self.assertEqual(argv[0], str(FIXTURE))
        return argv[1:]

    def shown(self, *inputs) -> str:
        return self.live(*self.control_argv({"file": str(FIXTURE), **inputs[0]}, *inputs[1:])).view

    def test_a_named_view_wins_over_the_saved_one_the_default_view_too(self):
        for saved in app.VIEWS:
            self.save({"view": saved})
            for asked in app.VIEWS:
                with self.subTest(saved=saved, asked=asked):
                    self.assertEqual(self.shown({"view": asked}), asked)

    def test_a_second_request_retargets_an_open_view(self):
        self.save({"view": "tree"})
        self.assertEqual(self.shown({"view": "graph"}, {"view": app.DEFAULT_VIEW}), app.DEFAULT_VIEW)
        self.assertEqual(self.shown({}, {"view": app.DEFAULT_VIEW}), app.DEFAULT_VIEW)

    def test_a_view_left_out_keeps_the_one_named_before(self):
        self.save({"view": "tree"})
        self.assertEqual(self.shown({"view": app.DEFAULT_VIEW}, {"depth": 2}), app.DEFAULT_VIEW)
        self.assertEqual(self.shown({"view": "graph"}, {"focus": ""}), "graph")

    def test_a_view_nobody_named_opens_as_the_live_view_was_left(self):
        self.save({"view": "tree"})
        self.assertEqual(self.shown({}), "tree")
        self.assertEqual(self.shown({}, {"depth": 2}), "tree")
        self.file.unlink()
        self.assertEqual(self.shown({}), app.DEFAULT_VIEW)


if __name__ == "__main__":
    unittest.main()

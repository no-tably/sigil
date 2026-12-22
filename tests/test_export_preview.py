"""`sigil export` on a sketch or craft document previews promotion: the mode
line first, then everything that would block it as a spec, nothing written
(campaign C6); `--renamed-from OLD.sigil` is the one way a spec takes another
spec file's export folder, and only once OLD is gone (campaign E11)."""

from __future__ import annotations

import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from sigil import cli  # noqa: E402
from sigil.analyse import check, lint  # noqa: E402
from sigil.publish import exporter  # noqa: E402

# A sketch with a hole, an unrouted failure and a retried write.
SKETCH = """\
#!sketch
(User) -> [Shop] : buy({Order}) => {Receipt}
[Shop] -> [Billing] : charge({Order}) ×3 @after(1s)
[Billing] -> |Ledger| : put({Order})
[Shop] -> [?] : notify({Receipt})
"""

READY = """\
#!spec 0.8
(User) -> [Shop] : buy({Order}) => {Receipt}
[Shop] -> [Billing] : charge({Order}) => {Receipt}

[Shop] := {
  [Cart] -> |Db| : save({Order}) => {Ack}
}
"""


def run(*argv) -> tuple:
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = cli.main(["export", *argv])
    return code, out.getvalue(), err.getvalue()


def codes(lines) -> list:
    """(line, rule) of each blocking line after the mode line."""
    return [(int(ln.split(":")[1]), ln.split(":")[2]) for ln in lines]


class Tmp(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def spec(self, text: str, name: str) -> Path:
        p = self.tmp / name
        p.write_text(text, encoding="utf-8")
        return p


class PromotionPreview(Tmp):
    def test_a_sketchs_dry_run_lists_every_blocker_and_writes_nothing(self):
        out = self.tmp / "out"
        code, printed, err = run(str(self.spec(SKETCH, "shop.sigil")), "--out", str(out),
                                 "--dry-run")
        self.assertEqual(code, 2)
        lines = printed.splitlines()
        self.assertEqual(lines[0], "mode: the document is `#!sketch`; only a `#!spec` "
                                   "document exports")
        self.assertEqual(codes(lines[1:]), [(5, "SGL010"), (3, "SGC111"), (3, "SGC201")])
        self.assertIn("4 blocking line(s); nothing written", err)
        self.assertFalse(out.exists())

    def test_the_preview_is_the_gate_of_the_promoted_document(self):
        for mode in ("sketch", "craft"):
            with self.subTest(mode=mode):
                text = SKETCH.replace("#!sketch", f"#!{mode}")
                promoted = SKETCH.replace("#!sketch", exporter.language.as_spec_line([]))
                got = exporter.gate(text, None, lint, check)
                self.assertIn(f"`#!{mode}`", got[0])
                self.assertEqual(exporter.preview(text, None, lint, check), (True, got[1:]))
                # what the spec's own gate says, holes first (its lint stops the check)
                self.assertEqual(got[1], exporter.gate(promoted, None, lint, check)[0])

    def test_a_ready_sketch_has_only_its_mode_line(self):
        sketch = READY.replace("#!spec", "#!sketch")
        self.assertEqual(len(exporter.gate(sketch, None, lint, check)), 1)
        self.assertEqual(exporter.gate(READY, None, lint, check), ())

    def test_lint_errors_as_written_stop_the_preview(self):
        broken = SKETCH + "[Shop] := {\n  [Loose] -> [Cart] : {Order}\n"
        got = exporter.gate(broken, None, lint, check)[1:]
        self.assertTrue(got)
        self.assertTrue(all(":SGL" in ln and ln.startswith("error:") for ln in got), got)
        self.assertFalse(any(":SGL010:" in ln for ln in got), got)

    def test_without_a_mode_line_the_lines_count_the_one_added(self):
        bare = SKETCH.replace("#!sketch\n", "")
        got = exporter.gate(bare, None, lint, check)
        self.assertIn("it has no mode line: the lines below count `#!spec` as line 1", got[0])
        self.assertIn((5, "SGL010"), codes(got[1:]))

    def test_without_a_mode_line_lint_errors_as_written_keep_their_own_lines(self):
        bare = "(User) -> [Shop] : buy({Order})\n[Shop] := {\n  [Loose] -> [Cart] : {Order}\n"
        got = exporter.gate(bare, None, lint, check)
        self.assertEqual(got[0], "mode: the document is `#!sketch`; only a `#!spec` "
                                 "document exports")
        self.assertEqual(codes(got[1:]), [(2, "SGL160")])     # the file's own line 2
        self.assertEqual(exporter.preview(bare, None, lint, check), (False, got[1:]))

    def test_as_spec_keeps_every_other_line(self):
        text = "# header\n\n#!craft\n[A] -> [B]\r\n[B] -> [C]"
        spec = exporter.language.as_spec_line([])      # `#!spec` and the installed language
        self.assertEqual(exporter.as_spec(text), f"# header\n\n{spec}\n[A] -> [B]\n[B] -> [C]\n")
        self.assertEqual(exporter.as_spec("[A] -> [B]\n"), f"{spec}\n[A] -> [B]\n")


class RenamedFrom(Tmp):
    def setUp(self):
        super().setUp()
        self.out = self.tmp / "out"
        code, _printed, err = run(str(self.spec(READY, "a.sigil")), "--out", str(self.out))
        self.assertEqual(code, 0, err)
        self.manifest = (self.out / "manifest.json").read_text(encoding="utf-8")
        self.b = self.spec(READY, "b.sigil")

    def export_b(self, *flags) -> tuple:
        return run(str(self.b), "--out", str(self.out), *flags)

    def assert_untouched(self):
        self.assertEqual((self.out / "manifest.json").read_text(encoding="utf-8"),
                         self.manifest)

    def test_another_specs_folder_is_refused_without_the_flag(self):
        code, _printed, err = self.export_b()
        self.assertEqual(code, 2)
        self.assertIn("holds the export of a.sigil, not b.sigil", err)
        self.assertIn("pass --renamed-from a.sigil if b.sigil is a.sigil renamed", err)
        self.assert_untouched()

    def test_the_flag_must_name_the_manifests_spec(self):
        (self.tmp / "a.sigil").unlink()
        code, _printed, err = self.export_b("--renamed-from", "c.sigil")
        self.assertEqual(code, 2)
        self.assertIn("--renamed-from c.sigil: ", err)
        self.assertIn("holds the export of a.sigil, not c.sigil", err)
        self.assert_untouched()

    def test_a_live_old_spec_is_no_rename(self):
        for old in ("a.sigil", str(self.tmp / "a.sigil")):
            with self.subTest(old=old):
                code, _printed, err = self.export_b("--renamed-from", old)
                self.assertEqual(code, 2)
                self.assertIn("a.sigil still exists, so b.sigil is another spec, not "
                              "a.sigil renamed", err)
                self.assert_untouched()

    def test_accepted_once_the_old_spec_is_gone(self):
        (self.tmp / "a.sigil").unlink()
        code, printed, err = self.export_b("--renamed-from", "a.sigil", "--json")
        self.assertEqual(code, 0, err)
        delta = json.loads(printed)
        self.assertEqual(delta["renamed"], {"from": "a", "to": "b"})
        manifest = json.loads((self.out / "manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(manifest["spec"], "b.sigil")
        code, _printed, err = self.export_b("--renamed-from", "a.sigil")   # done already
        self.assertEqual(code, 2)
        self.assertIn("already holds b.sigil's export; export without it", err)
        self.assertEqual(self.export_b()[0], 0)

    def test_no_export_there_to_take_over(self):
        code, _printed, err = run(str(self.b), "--out", str(self.tmp / "fresh"),
                                  "--renamed-from", "a.sigil")
        self.assertEqual(code, 2)
        self.assertIn("holds no export to take over", err)
        self.assertFalse((self.tmp / "fresh").exists())

    def test_replace_is_gone(self):
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            cli.main(["export", str(self.b), "--out", str(self.out), "--replace"])
        self.assert_untouched()


if __name__ == "__main__":
    unittest.main()

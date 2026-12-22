"""The language version on the mode line (RFC 0009): `#!spec 0.8`.

  - the language version is the first two numbers of sigil's version, read off
    `sigil.__version__` each time (no second constant);
  - core reads the mode line once (language.read): the mode word, the version,
    a malformed version, trailing text; lex.mode_word, check.read_mode and the
    viewer's kit.doc_mode still give the mode alone;
  - lint: SGL001 trailing text (a version is none), SGL004 a spec with no
    version (warn), SGL005 a version that is not N.N (error), SGL006 a document
    newer than the tool (warn; error in spec), SGL007 an older one when a release
    between changed how documents read (language.REREAD; warn);
  - `sigil lint` and `sigil check` add one line, no diagnostic, for a sketch or
    craft document with no version; exit codes and `check --json` are as before;
  - `sigil export` refuses a spec with no version or a newer one, its promotion
    preview keeps the version a document names, and the manifest records it as
    `"language"` beside `"sigil"`, where no hash and no delta reads it.

Run:  python3 -m unittest discover tests
"""
from __future__ import annotations

import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import sigil  # noqa: E402
from sigil import cli  # noqa: E402
from sigil.analyse import check, lint  # noqa: E402
from sigil.core import language, lex  # noqa: E402
from sigil.present import kit  # noqa: E402
from sigil.publish import delta as export_delta  # noqa: E402
from sigil.publish import exporter, systems  # noqa: E402

NOW = language.installed()
BODY = """\
# a shop and its billing

(User) -> [Shop] : buy({Order}) => {Receipt}
[Shop] -> [Billing] : charge({Order}) => {Receipt}

[Shop] := {
  # keeps the basket
  [Cart] -> |Db| : save({Order}) => {Ack}
}
"""


def doc(head: str) -> str:
    return f"{head}\n{BODY}"


def later(minor: int = 1) -> str:
    """A language version `minor` releases past the installed one."""
    major, now = NOW.split(".")
    return f"{major}.{int(now) + minor}"


def found(text: str) -> list:
    """[(severity, line, rule)] of the mode-line diagnostics (SGL001 to SGL007)."""
    return [(d.severity, d.line, d.rule) for d in lint.lint(text).diagnostics
            if d.rule < "SGL010"]


def run(argv) -> tuple:
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = cli.main(argv)
    return code, out.getvalue(), err.getvalue()


class TheVersion(unittest.TestCase):
    def test_is_the_first_two_numbers_of_the_tool_version(self):
        self.assertEqual(language.language_of("0.8.1"), "0.8")
        self.assertEqual(language.language_of("12.30.4-rc1"), "12.30")
        self.assertEqual(NOW, language.language_of(sigil.__version__))

    def test_follows_the_tool_version_with_no_constant_of_its_own(self):
        with mock.patch.object(sigil, "__version__", "3.14.0"):
            self.assertEqual(language.installed(), "3.14")
        self.assertEqual(language.installed(), NOW)

    def test_versions_compare_as_numbers(self):
        with mock.patch.object(sigil, "__version__", "0.10.0"):
            self.assertFalse(language.newer("0.9"))
            self.assertFalse(language.newer("0.10"))
            self.assertTrue(language.newer("0.11"))
            self.assertTrue(language.newer("1.0"))


class TheModeLine(unittest.TestCase):
    def test_reads_the_word_and_the_version(self):
        for line, want in (
                ("#!spec", ("#!spec", "", "", ())),
                ("#!spec 0.8", ("#!spec", "0.8", "", ())),
                ("  #!craft  12.3", ("#!craft", "12.3", "", ())),
                ("#!sketch 0.8 title", ("#!sketch", "0.8", "", ("title",))),
                ("#!spec 0.8.1", ("#!spec", "", "0.8.1", ())),
                ("#!spec v1 x", ("#!spec", "", "v1", ("x",))),
                ("#!spec 1", ("#!spec", "", "1", ())),
                ("#!spec shop 0.8", ("#!spec", "", "", ("shop", "0.8"))),
                ("#!spec # 0.8", ("#!spec", "", "", ("#", "0.8")))):
            with self.subTest(line=line):
                self.assertEqual(language.read(["# title", "", line, "[A]"])[1:], want)

    def test_only_the_first_content_line_is_the_mode_line(self):
        self.assertIsNone(language.read(["[A] -> [B]", "#!spec 0.8"]))
        self.assertIsNone(language.read(["# only a comment"]))
        self.assertEqual(language.written(["[A]", "#!spec 0.8"]), "")
        self.assertEqual(language.read(["# t", "#!spec 0.8"]).index, 1)

    def test_every_reader_of_the_mode_still_reads_the_mode_alone(self):
        for word in ("spec", "craft", "sketch"):
            lines = [f"#!{word} {NOW}", "[A] -> [B]"]
            with self.subTest(word=word):
                self.assertEqual(lex.mode_word(lines), f"#!{word}")
                self.assertEqual(check.read_mode(lines), word)
                self.assertEqual(kit.doc_mode("\n".join(lines)), f"#!{word}")
                self.assertEqual(check.check("\n".join(lines) + "\n").mode, word)

    def test_promotion_writes_the_version_named_else_the_installed_one(self):
        self.assertEqual(language.as_spec_line(["#!craft 0.3", "[A]"]), "#!spec 0.3")
        self.assertEqual(language.as_spec_line(["#!craft", "[A]"]), f"#!spec {NOW}")
        self.assertEqual(language.as_spec_line(["[A]"]), f"#!spec {NOW}")


class Lint(unittest.TestCase):
    def test_a_version_is_no_trailing_text(self):
        for word in ("#!spec", "#!craft", "#!sketch"):
            with self.subTest(word=word):
                self.assertEqual(found(doc(f"{word} {NOW}")), [])

    def test_text_after_the_word_or_the_version_is_sgl001(self):
        for head in (f"#!sketch {NOW} shop", "#!sketch shop", f"#!craft {NOW} # note",
                     f"#!sketch shop {NOW}"):
            with self.subTest(head=head):
                self.assertEqual(found(doc(head)), [("error", 1, "SGL001")])

    def test_the_sgl001_message_shows_the_form_with_a_version(self):
        said = [d.message for d in lint.lint(doc("#!craft shop")).diagnostics
                if d.rule == "SGL001"]
        self.assertIn(f"'#!craft {NOW}'", said[0])

    def test_a_spec_with_no_version_is_one_warning_naming_the_line_to_write(self):
        result = lint.lint(doc("#!spec"))
        self.assertEqual(found(doc("#!spec")), [("warn", 1, "SGL004")])
        self.assertIn(f"`#!spec {NOW}`", result.diagnostics[0].message)
        self.assertEqual(lint.exit_code(d.severity for d in result.diagnostics), 1)

    def test_a_sketch_or_craft_with_no_version_has_no_diagnostic(self):
        for head in ("#!sketch", "#!craft"):
            with self.subTest(head=head):
                self.assertEqual(found(doc(head)), [])

    def test_a_malformed_version_is_an_error_in_every_mode(self):
        for word in ("#!spec", "#!craft", "#!sketch"):
            for bad in ("0.8.1", "1", "v0.8", "0.x", "0."):
                with self.subTest(word=word, bad=bad):
                    self.assertEqual(found(doc(f"{word} {bad}")), [("error", 1, "SGL005")])

    def test_a_document_newer_than_the_tool(self):
        self.assertEqual(found(doc(f"#!craft {later()}")), [("warn", 1, "SGL006")])
        self.assertEqual(found(doc(f"#!sketch {later()}")), [("warn", 1, "SGL006")])
        self.assertEqual(found(doc(f"#!spec {later()}")), [("error", 1, "SGL006")])
        said = lint.lint(doc(f"#!spec {later()}")).diagnostics[0].message
        for part in (later(), NOW, sigil.__version__, "update sigil"):
            self.assertIn(part, said)

    def test_an_older_document_reads_as_before(self):
        with mock.patch.object(sigil, "__version__", "0.12.0"):
            for head in ("#!spec 0.8", "#!craft 0.11", "#!sketch 0.12"):
                with self.subTest(head=head):
                    self.assertEqual(found(doc(head)), [])

    def test_an_older_document_past_a_release_that_changed_readings(self):
        with mock.patch.object(sigil, "__version__", "0.12.3"), \
                mock.patch.dict(language.REREAD, {"0.10": "retries read per call",
                                                  "0.12": "joins are strict"}):
            self.assertEqual(found(doc("#!spec 0.8")), [("warn", 1, "SGL007")])
            self.assertEqual(found(doc("#!craft 0.11")), [("warn", 1, "SGL007")])
            self.assertEqual(found(doc("#!spec 0.12")), [])
            said = lint.lint(doc("#!spec 0.8")).diagnostics[0].message
            for part in ("0.10: retries read per call", "0.12: joins are strict",
                         "Re-check", "re-export", "`#!spec 0.12`"):
                self.assertIn(part, said)
            self.assertNotIn("0.10", lint.lint(doc("#!craft 0.11")).diagnostics[0].message)

    def test_a_release_past_the_tool_asks_nothing(self):
        with mock.patch.dict(language.REREAD, {later(): "not released here"}):
            self.assertEqual(found(doc(f"#!spec {NOW}")), [])

    def test_no_release_changes_readings_today(self):
        self.assertEqual(language.REREAD, {})


class TheNote(unittest.TestCase):
    """One line on stderr, no diagnostic, for an unversioned sketch or craft."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def file(self, head: str) -> str:
        path = self.root / "d.sigil"
        path.write_text(doc(head), encoding="utf-8")
        return str(path)

    def notes(self, err: str) -> list:
        return [ln for ln in err.splitlines() if "names no language version" in ln]

    def test_lint_and_check_say_it_once_and_exit_as_before(self):
        for head in ("#!sketch", "#!craft"):
            for cmd in (["lint"], ["check"], ["lint", "--deep"]):
                with self.subTest(head=head, cmd=cmd):
                    code, out, err = run([*cmd, self.file(head)])
                    named = run([*cmd, self.file(f"{head} {NOW}")])
                    self.assertEqual(len(self.notes(err)), 1, err)
                    self.assertEqual((code, out), named[:2])
                    self.assertEqual(self.notes(named[2]), [])
                    self.assertEqual(err.replace(self.notes(err)[0] + "\n", ""), named[2])

    def test_it_names_the_installed_language_and_the_line_to_write(self):
        _code, _out, err = run(["lint", self.file("#!craft")])
        note = self.notes(err)[0]
        self.assertIn(f"language {NOW}", note)
        self.assertIn(f"`#!craft {NOW}`", note)
        self.assertIn("follow its updates", note)
        self.assertNotRegex(note, r"SG[LC]\d")

    def test_a_document_with_no_mode_line_is_read_as_a_sketch(self):
        path = self.root / "bare.sigil"
        path.write_text(BODY, encoding="utf-8")
        _code, _out, err = run(["check", str(path)])
        self.assertIn(f"`#!sketch {NOW}`", self.notes(err)[0])

    def test_a_spec_gets_the_warning_and_no_note(self):
        code, out, err = run(["lint", self.file("#!spec")])
        self.assertEqual(code, 1)
        self.assertIn("SGL004", out)
        self.assertEqual(self.notes(err), [])
        self.assertEqual(self.notes(run(["check", self.file("#!spec")])[2]), [])

    def test_a_malformed_or_newer_version_gets_no_note(self):
        for head in ("#!craft 0.8.1", f"#!craft {later()}"):
            with self.subTest(head=head):
                self.assertEqual(self.notes(run(["lint", self.file(head)])[2]), [])

    def test_check_json_is_as_before(self):
        code, out, err = run(["check", self.file("#!craft"), "--json"])
        named = run(["check", self.file(f"#!craft {NOW}"), "--json"])
        self.assertEqual((code, json.loads(out), err), (named[0], json.loads(named[1]), ""))


class Fixtures(unittest.TestCase):
    """tests/fixtures/language: each file's first line says what the command adds
    for its mode line (`severity:line:rule`, `note` or `none`)."""

    def test_each_file_gets_what_its_first_line_expects(self):
        paths = sorted((ROOT / "tests" / "fixtures" / "language").glob("*.sigil"))
        self.assertEqual(len(paths), 6)
        for path in paths:
            want = path.read_text(encoding="utf-8").splitlines()[0].split(": ", 1)[1]
            with self.subTest(file=path.name):
                _code, out, err = run(["lint", str(path)])
                got = [":".join(ln.split(":")[:3]) for ln in out.splitlines()
                       if ln.split(":")[2:3] and ln.split(":")[2] < "SGL010"]
                noted = "names no language version" in err
                self.assertEqual(got, [] if want in ("note", "none") else [want])
                self.assertEqual(noted, want == "note")
                checked = run(["check", str(path)])[2]
                self.assertEqual("names no language version" in checked, want == "note")


class Export(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.out = self.root / "out"

    def gate(self, head: str) -> tuple:
        return exporter.gate(doc(head), None, lint, check)

    def export(self, head: str, *flags) -> tuple:
        spec = self.root / "shop.sigil"
        spec.write_text(doc(head), encoding="utf-8")
        return run(["export", str(spec), "--out", str(self.out), *flags])

    def manifest(self) -> dict:
        return json.loads((self.out / "manifest.json").read_text(encoding="utf-8"))

    def test_a_spec_with_no_version_is_refused_with_the_line_to_write(self):
        lines = self.gate("#!spec")
        self.assertEqual(len(lines), 1)
        self.assertTrue(lines[0].startswith("language: "), lines)
        self.assertIn(f"`#!spec {NOW}`", lines[0])
        code, out, err = self.export("#!spec")
        self.assertEqual(code, 2)
        self.assertIn(lines[0], out)
        self.assertIn("nothing written", err)
        self.assertFalse(self.out.exists())

    def test_the_version_line_comes_before_what_else_blocks(self):
        lines = exporter.gate(doc("#!spec") + "[Shop] -> [?] : f({X})\n", None, lint, check)
        self.assertTrue(lines[0].startswith("language: "))
        self.assertTrue(any(":SGL010:" in ln for ln in lines[1:]), lines)

    def test_a_spec_newer_than_the_tool_is_refused(self):
        lines = self.gate(f"#!spec {later()}")
        self.assertEqual(len(lines), 1)
        self.assertIn(":SGL006:", lines[0])

    def test_a_malformed_version_is_lints_error_alone(self):
        lines = self.gate("#!spec 0.8.1")
        self.assertEqual([ln.split(":")[2] for ln in lines], ["SGL005"])

    def test_a_versioned_spec_passes(self):
        self.assertEqual(self.gate(f"#!spec {NOW}"), ())

    def test_the_preview_reads_a_sketch_as_the_spec_promotion_writes(self):
        for head in ("#!sketch", f"#!craft {NOW}"):
            with self.subTest(head=head):
                lines = self.gate(head)
                self.assertEqual(len(lines), 1, lines)
                self.assertTrue(lines[0].startswith("mode: "))
        self.assertEqual(exporter.as_spec(doc("#!craft 0.3")).splitlines()[0], "#!spec 0.3")
        self.assertEqual(exporter.as_spec(doc("#!craft")).splitlines()[0], f"#!spec {NOW}")
        self.assertEqual(exporter.as_spec(BODY).splitlines()[:2],
                         [f"#!spec {NOW}", BODY.splitlines()[0]])

    def test_the_preview_of_a_newer_sketch_lists_the_error_it_becomes(self):
        lines = self.gate(f"#!sketch {later()}")
        self.assertTrue(lines[0].startswith("mode: "))
        self.assertEqual([ln.split(":")[:3] for ln in lines[1:]], [["error", "1", "SGL006"]])

    def test_the_manifest_records_the_documents_version_beside_the_tools(self):
        with mock.patch.object(sigil, "__version__", "0.12.4"):
            code, _out, err = self.export("#!spec 0.9")
        self.assertEqual(code, 0, err)
        m = self.manifest()
        self.assertEqual((m["sigil"], m["language"]), ("0.12.4", "0.9"))
        self.assertEqual(list(m)[:3], ["sigil_export", "sigil", "language"])

    def test_the_plan_reads_it_off_the_spec_text(self):
        model = systems.build_model(doc("#!spec 0.3"), "shop")
        plan = exporter.plan_export(model, "s.sigil", doc("#!spec 0.3"))
        self.assertEqual(plan.manifest["language"], "0.3")
        self.assertIsNone(exporter.plan_export(model, "s.sigil", "").manifest["language"])

    def test_no_hash_and_no_delta_reads_it(self):
        with mock.patch.object(sigil, "__version__", "0.12.4"):
            self.export("#!spec 0.9")
            old = self.manifest()
            code, out, _err = self.export("#!spec 0.12", "--json")
        self.assertEqual(code, 0)
        new, change = self.manifest(), json.loads(out)
        self.assertEqual(new["language"], "0.12")
        self.assertEqual({k: (e["interface"], e["body"]) for k, e in new["systems"].items()},
                         {k: (e["interface"], e["body"]) for k, e in old["systems"].items()})
        self.assertEqual((change["added"], change["removed"], change["rebuild"],
                          change["recheck"]), ([], [], [], []))
        self.assertNotIn("language", json.dumps(export_delta.delta(old, new)))

    def test_a_manifest_from_before_the_field_is_read(self):
        with mock.patch.object(sigil, "__version__", "0.12.4"):
            self.export("#!spec 0.9")
            old = self.manifest()
            del old["language"]
            (self.out / "manifest.json").write_text(json.dumps(old), encoding="utf-8")
            code, out, err = self.export("#!spec 0.9", "--json")
        self.assertEqual(code, 0, err)
        self.assertEqual(json.loads(out)["rebuild"], [])
        self.assertEqual(self.manifest()["language"], "0.9")


if __name__ == "__main__":
    unittest.main()

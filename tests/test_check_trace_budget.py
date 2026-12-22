"""SGC090's budget cause says plainly that it never blocks (campaign C4) and
names a budget that covers what it counted, or says none is known (C8); the
budget is a limit like the others, so `#% budget=N` sets it and `sigil export`
reads it (C8)."""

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
from sigil.analyse import check as ck  # noqa: E402
from sigil.analyse import lint  # noqa: E402
from sigil.analyse.rules import trace as ct  # noqa: E402
from sigil.model import sim  # noqa: E402
from sigil.publish import exporter  # noqa: E402

FIXTURES = ROOT / "tests" / "fixtures" / "checks"
REGISTRY = ck.build_registry(ct.extend_rules(ck, ck.core_rules() + ck.module_rules(ck)))


def fixture(name: str) -> str:
    return (FIXTURES / name).read_text(encoding="utf-8")


def with_kind(text: str, kind: str) -> str:
    """`text` with the `#%` line `kind` right after its mode line."""
    head, mode, rest = text.partition("#!spec 0.8\n")
    return f"{head}{mode}{kind}\n{rest}"


def budget_hits(report) -> list:
    return [f for f in report.findings
            if f.rule.id == "SGC090" and "exploration budget" in f.hit.statement]


def plural(n: int) -> str:
    return f"{n} overlap run{'s' if n != 1 else ''}"


def run_cli(argv: list) -> tuple:
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = cli.main(argv)
    return code, out.getvalue(), err.getvalue()


OVERLAP = fixture("trace-204-overlap.sigil")     # no deviations: only overlap runs


class TheHintIsNoGate(unittest.TestCase):
    def test_the_ask_says_it_does_not_block(self):
        (f,) = budget_hits(ck.check(OVERLAP, mode="craft", overlaps="all", budget=2,
                                    registry=REGISTRY))
        self.assertTrue(f.message.endswith(
            "unrun. This does not block the export gate. Raise --budget only to look "
            "for a specific race."), f.message)
        self.assertEqual(f.severity, "info")

    def test_the_rules_ask_and_fix(self):
        rule = REGISTRY["SGC090"]
        self.assertEqual(rule.ask, "The simulator did not explore all of this. A cut run "
                                   "blocks a spec; an unrun budget does not.")
        self.assertIn("an unrun budget needs nothing", rule.fix)
        self.assertNotIn("--budget", rule.fix)

    def test_no_cause_asks_for_more_evidence(self):
        cut = "#!spec 0.8\n(U) -> [A] : go({X}) => {Y}\n[A] -> [B] : step({X}) => {Y}\n"
        loop = "#!craft\n(U) -> [B] : run()\nloop @times 5 {\n  [B] -> |Q| : push({I})\n}\n"
        reports = [ck.check(OVERLAP, mode="craft", overlaps="all", budget=2,
                                    registry=REGISTRY),
                   ck.check(cut, mode="craft", limits=sim.Limits(frames=2), registry=REGISTRY),
                   ck.check(loop, registry=REGISTRY),
                   ck.check(fixture("trace-090-bound.sigil"), mode="craft", registry=REGISTRY),
                   ck.check(fixture("trace-090-spawn.sigil"), mode="craft", registry=REGISTRY)]
        asks = [f.hit.ask for rep in reports for f in rep.findings if f.rule.id == "SGC090"]
        self.assertEqual(len(asks), 5, asks)
        for ask in asks:
            self.assertNotIn("evidence", ask)
            self.assertRegex(ask, r"does not block the export gate|A cut run blocks a spec")

    def test_the_export_gate_passes_over_it(self):
        rep = ck.check(OVERLAP, budget=2, registry=REGISTRY)
        self.assertEqual(len(budget_hits(rep)), 1)
        blocking = exporter.gate(with_kind(OVERLAP, "#% budget=2"), None, lint, ck)
        self.assertTrue(blocking)                         # the race blocks …
        self.assertFalse(any("SGC090" in b for b in blocking), blocking)   # … not the budget


class TheCoveringBudget(unittest.TestCase):
    def test_a_counted_sweep_names_the_budget_that_runs_it(self):
        (f,) = budget_hits(ck.check(OVERLAP, budget=2, registry=REGISTRY))
        d = ck.Doc(OVERLAP, "spec", 1, frozenset())
        n = len(ct.overlap_scenarios(sim, d.sc, (), d.limits))
        self.assertEqual(f.hit.fix, f"nothing needed to export; to run it all, run with "
                                    f"--budget {n} or set `#% budget={n}`")
        self.assertEqual(budget_hits(ck.check(OVERLAP, budget=n, registry=REGISTRY)), [])
        self.assertEqual(budget_hits(ck.check(with_kind(OVERLAP, f"#% budget={n}"),
                                              registry=REGISTRY)), [])
        self.assertTrue(budget_hits(ck.check(OVERLAP, budget=n - 1, registry=REGISTRY)))
        self.assertNotIn("at least", f.hit.statement)     # every count is a total

    def test_unfinished_combinations_name_no_budget(self):
        (f,) = budget_hits(ck.check(fixture("trace-206-k2.sigil"), k=2, budget=1,
                                    registry=REGISTRY))
        self.assertEqual(f.hit.fix, "nothing needed to export; no budget is known to run it "
                                    "all (each combination run can add deeper ones and "
                                    "overlap runs with its choices, so the count grows with "
                                    "the budget): run fewer overlap runs (--overlaps listed) "
                                    "or a smaller --k")
        self.assertIn("left at least 1 combination of up to 2 deviations unrun",
                      f.hit.statement)
        self.assertIn("left at least 1 combinations unrun.", f.hit.ask)
        self.assertIsNone(ct.covering_budget(ct.Explored((), 3, 2, 1, sim.Limits())))
        self.assertEqual(ct.covering_budget(ct.Explored((), 0, 1, 10, sim.Limits(), 5,
                                                        states_left_out=2)), 17)
        self.assertIsNone(ct.covering_budget(ct.Explored((), 0, 1, 10, sim.Limits(), 5,
                                                         work_cut=True)))

    def test_overlaps_n_counts_only_what_the_budget_left_of_the_n(self):
        top = 3
        for budget in (1, 2, sim.Limits().budget, 100_000):
            with self.subTest(budget=budget):
                hits = budget_hits(ck.check(OVERLAP, overlaps=top, budget=budget,
                                            registry=REGISTRY))
                if budget >= top:
                    self.assertEqual(hits, [])
                    continue
                (f,) = hits
                self.assertIn(f"left {plural(top - budget)} (", f.hit.statement)
                self.assertTrue(f.hit.fix.endswith(f"--budget {top} or set `#% budget={top}`"),
                                f.hit.fix)
        # the named budget clears it, on the command line too
        self.assertEqual(budget_hits(ck.check(OVERLAP, overlaps=top, budget=top,
                                              registry=REGISTRY)), [])
        code, out, _err = run_cli(["check", str(FIXTURES / "trace-204-overlap.sigil"),
                                   "--overlaps", str(top), "--budget", "100000"])
        self.assertNotIn("exploration budget", out)

    def test_above_the_documents_ceiling_only_the_flag_is_named(self):
        top = sim.DOC_MAX["budget"]
        over = ct.Explored((), 0, 1, top, sim.Limits(), 13)
        self.assertEqual(ct.covering_budget(over), top + 13)
        self.assertEqual(ct.budget_fix(over), "nothing needed to export; to run it all, "
                                              f"run with --budget {top + 13}")
        within = ct.Explored((), 0, 1, top - 13, sim.Limits(), 13)
        self.assertEqual(ct.budget_fix(within), "nothing needed to export; to run it all, "
                                                f"run with --budget {top} or set "
                                                f"`#% budget={top}`")

    def test_the_rule_module_loads_no_simulator(self):
        import subprocess
        code = ("import sys; import sigil.analyse.rules.trace; "
                "print('sigil.model.sim' in sys.modules)")
        got = subprocess.run([sys.executable, "-c", code], cwd=ROOT, capture_output=True,
                             text=True, check=True)
        self.assertEqual(got.stdout.strip(), "False")

    def test_the_spec_line_leads_with_nothing_needed(self):
        (f,) = budget_hits(ck.check(OVERLAP, budget=2, registry=REGISTRY))
        self.assertIn(" — nothing needed to export; ", f.message)


class TheBudgetIsALimit(unittest.TestCase):
    def test_the_kind_line_takes_it_and_lints_clean(self):
        text = with_kind(OVERLAP, "#% budget=2000")
        self.assertEqual([d.format() for d in lint.lint(text).diagnostics
                          if d.rule == "SGL096"], [])
        rep = ck.check(text, registry=REGISTRY)
        self.assertEqual((rep.limits["budget"], rep.limit_sources["budget"]),
                         (2000, "document"))

    def test_above_its_ceiling_lint_warns_and_a_run_clamps_it(self):
        top = sim.DOC_MAX["budget"]
        text = with_kind(OVERLAP, f"#% budget={top + 1}")
        (d,) = [d for d in lint.lint(text).diagnostics if d.rule == "SGL096"]
        self.assertEqual(d.severity, "warn")
        self.assertIn(f"Pass --limit budget={top + 1}", d.message)
        self.assertEqual(ck.check(text, registry=REGISTRY).limits["budget"], top)

    def test_the_flag_wins_and_says_so(self):
        text = with_kind(OVERLAP, "#% budget=2000")
        for rep in (ck.check(text, budget=3, registry=REGISTRY),
                    ck.check(text, limits=("budget=3",), registry=REGISTRY)):
            self.assertEqual((rep.limits["budget"], rep.limit_sources["budget"]), (3, "flag"))
        given = ck.check(text, budget=3, limits=sim.Limits(depth=5), registry=REGISTRY)
        self.assertEqual((given.limits["budget"], given.limits["depth"]), (3, 5))
        self.assertEqual(ck.check(OVERLAP, registry=REGISTRY).limits["budget"], sim.Limits().budget)

    def test_check_json_on_the_command_line(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "d.sigil"
            path.write_text(with_kind(OVERLAP, "#% budget=2000"), encoding="utf-8")
            _code, out, _err = run_cli(["check", str(path), "--json"])
            data = json.loads(out)
            self.assertEqual((data["limits"]["budget"], data["limit_sources"]["budget"]),
                             (2000, "document"))
            _code, out, _err = run_cli(["check", str(path), "--json", "--budget", "7"])
            data = json.loads(out)
            self.assertEqual((data["limits"]["budget"], data["limit_sources"]["budget"]),
                             (7, "flag"))

    def test_the_export_gate_reads_it(self):
        seen = []

        class Spy:
            """check, recording the budget each gate run had."""
            def __getattr__(self, name):
                return getattr(ck, name)

            def check(self, *args, **kw):
                rep = ck.check(*args, **kw)
                seen.append((rep.limits["budget"], rep.limit_sources["budget"]))
                return rep
        exporter.gate(with_kind(OVERLAP, "#% budget=5"), None, lint, Spy())
        exporter.gate(with_kind(OVERLAP, "#% budget=5"), None, lint, Spy(), ("budget=9",))
        self.assertEqual(seen, [(5, "document"), (9, "flag")])


if __name__ == "__main__":
    unittest.main()

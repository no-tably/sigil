"""Staleness bounds (RFC 0008): `@inv consistent(…, lag<t)` on a store states how
far behind what it copies the store may be. SGC308 lag-bound-unmet compares the
bound with the times stated on what fills the store; SGC303 inv-contradicted
takes a bound that is no duration.

Run:  python3 -m unittest discover tests
"""
from __future__ import annotations

import sys
import textwrap
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from sigil.analyse import check as ck  # noqa: E402
from sigil.analyse.lint import lint  # noqa: E402
from sigil.analyse.rules import inv as ci  # noqa: E402

RULES = ("lag-bound-unmet", "inv-contradicted", "inv-dangling", "inv-unchecked",
         "stale-read", "stale-derived-read")

# A read model: the projector follows the log's events and keeps the summary.
READ_MODEL = """
    #!spec 0.8
    (Client) -> [Orders] : place({Order})
    [Orders] -> |Log| : append({Order})
    |Log| ~> <Placed>
    <Placed> -> [Projector]
    [Projector] -> |Summary| : upsert({Row}) %(write)s
    %(extra)s
    |Summary| @inv %(claim)s
    """


def doc(text: str) -> str:
    return textwrap.dedent(text).lstrip("\n")


def model(claim: str, write: str = "@timeout(500ms) ×2", extra: str = "") -> str:
    return READ_MODEL % {"claim": claim, "write": write, "extra": extra}


def found(text: str, mode: str = "spec") -> list:
    """(rule name, line, severity) of this RFC's findings that count, in order."""
    rep = ck.check(doc(text), mode=mode)
    return [(f.rule.name, f.line, f.severity) for f in rep.findings
            if f.rule.name in RULES and f.severity is not None and not f.hidden
            and f.ack is None and f.folded_into is None]


def statements(text: str, rule: str = "lag-bound-unmet") -> list:
    return [f.hit.statement for f in ck.check(doc(text), mode="spec").findings
            if f.rule.name == rule]


class Reading(unittest.TestCase):
    def test_the_bound_is_an_argument_of_consistent(self):
        self.assertEqual(ci.lag_text("consistent(eventual, lag<5s)"), "5s")
        self.assertEqual(ci.lag_text("consistent(lag <= 500ms)"), "500ms")
        self.assertEqual(ci.lag_text("consistent(lag≤1min, eventual)"), "1min")

    def test_no_bound_is_no_bound(self):
        for arg in ("consistent(eventual)", "consistent(read-your-writes)", "consistent",
                    "consistent(lag)", "consistent(lagging<5s)", "retention(5s)"):
            self.assertIsNone(ci.lag_text(arg), arg)

    def test_it_lints_clean(self):
        self.assertEqual(lint(doc(model("consistent(eventual, lag<5s)"))).diagnostics, [])


class Registry(unittest.TestCase):
    def test_the_rule_is_registered_global_and_advisory(self):
        rule = ck.default_registry()["SGC308"]
        self.assertEqual((rule.name, rule.tier), ("lag-bound-unmet", "advisory"))
        self.assertEqual(ck.group_of("SGC308"), "global")

    def test_no_head_is_added(self):
        self.assertIn("consistent", ck.INV_HEADS)
        self.assertNotIn("lag", ck.INV_HEADS)


class LagBound(unittest.TestCase):
    def test_a_bound_the_write_keeps_is_taken_as_stated(self):
        # three attempts of 500ms: 1.5s
        self.assertEqual(found(model("consistent(eventual, lag<5s)")), [])
        self.assertEqual(found(model("consistent(lag<=1.5s)")), [])

    def test_a_write_that_may_take_longer_is_reported_on_the_write(self):
        text = model("consistent(eventual, lag<1s)")
        self.assertEqual(found(text), [("lag-bound-unmet", 6, "warn")])
        (said,) = statements(text)
        self.assertIn("`[Projector]` may take 1.5s to write `|Summary|`", said)
        self.assertIn("`lag<1s`", said)

    def test_the_waits_between_attempts_count_and_a_deadline_cuts_them(self):
        slow = "@timeout(500ms) ×2 @after(2s)"
        self.assertIn("may take 5.5s", statements(model("consistent(lag<5s)", slow))[0])
        self.assertEqual(found(model("consistent(lag<5s)", slow + " @deadline(4s)")), [])

    def test_a_write_that_states_no_time_is_not_judged(self):
        for write in ("", "×5", "×2 @after(1h)"):
            self.assertEqual(found(model("consistent(lag<1s)", write)), [], write)

    def test_a_symbolic_retry_count_is_not_judged(self):
        self.assertEqual(found(model("consistent(lag<1s)", "@timeout(500ms) ×N")), [])

    def test_a_writers_sla_percentile_above_the_bound_is_reported_on_the_claim(self):
        text = model("consistent(eventual, lag<2s)", extra="[Projector] @sla(p99<5s)")
        self.assertEqual(found(text), [("lag-bound-unmet", 8, "warn")])
        self.assertIn("`[Projector]`, which writes `|Summary|`, declares p99 5s",
                      statements(text)[0])

    def test_a_writers_sla_within_the_bound_is_fine(self):
        self.assertEqual(found(model("consistent(lag<5s)",
                                     extra="[Projector] @sla(p99<5s, avail>99.9%)")), [])

    def test_a_read_and_a_reader_are_not_judged(self):
        extra = ("(Support) -> [Search] : search({Query}) => {Row}\n"
                 "    [Search] -> |Summary| : find({Query}) => {Row} @timeout(30s)\n"
                 "    [Search] @sla(p99<10s)\n"
                 "    |Summary| @write(Projector) @read(Search)")
        self.assertEqual(found(model("consistent(lag<5s)", extra=extra)), [])

    def test_a_failure_route_into_the_store_is_not_a_write_that_fills_it(self):
        text = """
            #!spec 0.8
            (Client) -> [Worker] : run({Job}) @timeout(30s)
                     !> |Dead|
            |Dead| @inv consistent(lag<1s)
            """
        self.assertEqual(found(text), [])

    def test_each_write_and_each_writer_is_one_finding(self):
        text = model("consistent(lag<1s)", extra=(
            "(Operator) -> [Rebuilder] : rebuild()\n"
            "    [Rebuilder] -> |Summary| : put({Row}) @timeout(30min)\n"
            "    [Rebuilder] @sla(p99<1h)\n"
            "    [Projector] @sla(p99<3s)"))
        self.assertEqual([(n, line) for n, line, _s in found(text)],
                         [("lag-bound-unmet", 6), ("lag-bound-unmet", 8),
                          ("lag-bound-unmet", 11), ("lag-bound-unmet", 11)])

    def test_an_acknowledgement_on_the_write_answers_it(self):
        text = model("consistent(lag<1s)").replace(
            "@timeout(500ms) ×2",
            "@timeout(500ms) ×2   # accepts: lag-bound-unmet — the retries are rare")
        self.assertEqual(found(text), [])

    def test_a_bound_on_a_component_or_a_call_is_taken_as_stated(self):
        extra = ("(Support) -> [Search] : search({Query}) => {Row}\n"
                 "    [Search] -> |Summary| : find({Query}) => {Row}\n"
                 "    [Search] @inv consistent(lag<1s)")
        self.assertEqual(found(model("consistent(eventual)", extra=extra)), [])

    def test_severity_follows_the_mode(self):
        text = model("consistent(lag<1s)")
        self.assertEqual(found(text.replace("#!spec", "#!sketch"), "sketch"), [])
        self.assertEqual(found(text.replace("#!spec", "#!craft"), "craft"),
                         [("lag-bound-unmet", 6, "warn")])


class Malformed(unittest.TestCase):
    def test_a_bound_that_is_no_duration_contradicts_the_claim(self):
        for bad in ("soon", "0s", "5 seconds", ""):
            text = model(f"consistent(eventual, lag<{bad})")
            self.assertEqual(found(text), [("inv-contradicted", 8, "error")], bad)
        self.assertIn("states no duration", statements(
            model("consistent(lag<soon)"), "inv-contradicted")[0])

    def test_consistent_without_a_bound_reads_as_before(self):
        for claim in ("consistent(eventual)", "consistent(read-your-writes)",
                      "consistent(lag)"):
            self.assertEqual(found(model(claim, extra="[Projector] @sla(p99<5s)")), [], claim)


class Answers(unittest.TestCase):
    """A bounded claim is still a `consistent` claim: it answers what one answers."""

    def test_it_answers_stale_read(self):
        text = """
            #!spec 0.8
            (User) -> [Api] : save({Doc})
            [Api] -> |Primary| : put({Doc})
            |Primary| ~> |Replica|
            [Api] -> |Replica| : get({Doc}) => {Doc}
            %s
            """
        self.assertIn(("stale-read", 5, "warn"), found(text % ""))
        self.assertEqual(found(text % "|Replica| @inv consistent(eventual, lag<5s)"), [])

    def test_it_answers_stale_derived_read(self):
        text = """
            #!spec 0.8
            (Client) -> [Orders] : place({Order})
            [Orders] -> |Log| : append({Order})
            [Orders] -> |Summary| : find({Query}) => {Row}
            |Log| ~> <Placed>
            <Placed> -> [Projector]
            [Projector] -> |Summary| : upsert({Row})
            |Summary| @inv derived(|Log|)
            |Summary| @write(Projector) @read(Orders)
            %s
            """
        self.assertIn("stale-derived-read", [n for n, _l, _s in found(text % "")])
        self.assertEqual(found(text % "|Summary| @inv consistent(lag<5s)"), [])


if __name__ == "__main__":
    unittest.main()

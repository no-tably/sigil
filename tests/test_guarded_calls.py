"""A guard on a call (RFC 0005, open question 2): in
`[Orders] ?> {Order}.state = Placed -> (Gateway) : charge(…)` the parser draws
`[Orders] ?> {Order}` and `{Order} -> (Gateway)`. The data glyph is the
condition, not a step of the path: the flow on from it is the guard's caller's.

  1. one reading: core.graph.guard_chains / guard_callers, which the export
     model and the canonical scene both take;
  2. the canonical scene: the call's wire starts at the caller and names its
     guards; a scene a view draws is as written; an unguarded document reads
     the same either way;
  3. the run: the call is the caller's step, taken only where the scenario
     takes the guard; the subject runs nothing of the line;
  4. the checks: a guarded call is judged as the same call unguarded.
"""

from __future__ import annotations

import sys
import textwrap
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from sigil.analyse import check as ck  # noqa: E402
from sigil.core import graph as core_graph  # noqa: E402
from sigil.core import parse  # noqa: E402
from sigil.model import scene, sim, systems  # noqa: E402


def doc(text: str):
    return parse.parse_document(textwrap.dedent(text).lstrip("\n"))


def flows(sc) -> list:
    return [w for w in sc.wires if w.role == "flow"]


def shape(sc) -> list:
    return [(w.line, w.src, w.kind, w.dst, w.ident, tuple(g.ident for g in w.guards))
            for w in flows(sc)]


def run(g, name: str = "happy"):
    sc = scene.build_scene(g)
    return sim.simulate(sc, sim.scenario(sc, name))


def names(g) -> list:
    sc = scene.build_scene(g)
    return [s.name for s in sim.scenarios(sc)]


def said(trace, needle: str) -> list:
    return [line[5:] for line in trace.end["log"] if needle in line]


GUARD = "[Orders] ?> {Order}.state = Placed -> (Gateway) : charge({PayOrder}) @timeout(2s) ×2"
PLAIN = "[Orders] -> (Gateway) : charge({PayOrder}) @timeout(2s) ×2"

# The shape trial 3A wanted: a charge only while the order is Placed, and an
# event narrowed to the order's machine (`<expire> -> {Order}`).
ORDERS = """
    [Api] -> [Orders] : pay({PayOrder}) => {Order}
    [Orders] -> |EventLog| : append(<OrderPlaced>) ×2
    %s
    [Orders] -> |EventLog| : append(<OrderPaid>) ×2

    (Scheduler) ~> <expire> -> {Order}

    state {Order} {
      +       -<OrderPlaced>-> Placed
      Placed  -<OrderPaid>->   Paid
      Placed  -<expire>->      Cancelled
    }
"""


class OneReading(unittest.TestCase):
    def test_the_export_model_reads_the_same_function(self):
        self.assertIs(systems.guard_callers, core_graph.guard_callers)

    def test_a_guard_leads_back_to_its_caller(self):
        g = doc("[Orch] ?> {Job}.ready -> [Builders] : build({Job})\n")
        self.assertEqual(core_graph.guard_callers(g, g.nodes),
                         {(1, "Job_data"): "Orch_service"})
        (chain,) = core_graph.guard_chains(g, g.nodes).values()
        self.assertEqual([e.key for e in chain], [("Orch_service", "Job_data", "?>")])

    def test_a_chain_names_every_guard_the_callers_first(self):
        g = doc("[A] ?> {X}.f ?> {Y}.g -> [B]\n")
        chains = core_graph.guard_chains(g, g.nodes)
        self.assertEqual([e.key for e in chains[(1, "Y_data")]],
                         [("A_service", "X_data", "?>"), ("X_data", "Y_data", "?>")])
        self.assertEqual(core_graph.guard_callers(g, g.nodes),
                         {(1, "X_data"): "A_service", (1, "Y_data"): "A_service"})

    def test_only_a_data_subject_is_a_condition(self):
        g = doc("[A] ?> [B] -> [C]\n")
        self.assertEqual(core_graph.guard_chains(g, g.nodes), {})

    def test_a_subject_the_reader_does_not_count_is_no_guard(self):
        g = doc("[A] ?> {X}.f -> [B]\n")
        self.assertEqual(core_graph.guard_callers(g, {"A_service": None, "B_service": None}), {})


class CanonicalScene(unittest.TestCase):
    def test_the_call_starts_at_the_caller_and_names_its_guard(self):
        sc = sim.canonical(doc("[Orders] ?> {Order}.state = Placed -> (Gateway) : charge()\n"))
        guard = ("Orders_service", "Order_data", "?>", 0)
        self.assertEqual(shape(sc), [
            (1, "Orders_service", "?>", "Order_data", guard, ()),
            (1, "Orders_service", "->", "Gateway_actor",
             ("Order_data", "Gateway_actor", "->", 0), (guard,))])

    def test_a_wire_keeps_the_ident_of_the_edge_as_written(self):
        g = doc("[Orders] ?> {Order}.state = Placed -> (Gateway) : charge()\n")
        self.assertEqual([w.ident for w in flows(sim.canonical(g))],
                         [w.ident for w in flows(scene.build_scene(g))])

    def test_a_scene_a_view_draws_is_as_written(self):
        sc = scene.build_scene(doc("[Orders] ?> {Order}.state = Placed -> (Gateway) : charge()\n"))
        self.assertEqual([(w.src, w.kind, w.dst, w.guards) for w in flows(sc)],
                         [("Orders_service", "?>", "Order_data", ()),
                          ("Order_data", "->", "Gateway_actor", ())])

    def test_a_later_guard_of_a_chain_is_gated_by_the_ones_before_it(self):
        sc = sim.canonical(doc("[A] ?> {X}.f ?> {Y}.g -> [B]\n"))
        first, second = ("A_service", "X_data", "?>", 0), ("X_data", "Y_data", "?>", 0)
        self.assertEqual([(w.src, w.kind, w.dst, tuple(g.ident for g in w.guards))
                          for w in flows(sc)],
                         [("A_service", "?>", "X_data", ()),
                          ("A_service", "?>", "Y_data", (first,)),
                          ("A_service", "->", "B_service", (first, second))])

    def test_every_flow_on_from_the_subject_on_that_line_is_the_callers(self):
        sc = sim.canonical(doc("[O] ?> {X}.ready -> [C] & [D]\n"
                               "[O] ?> {X}.ready ~> <Done>\n"
                               "{X} -> [Audit]\n"))
        self.assertEqual([(w.line, w.src, w.kind, w.dst) for w in flows(sc) if w.kind != "?>"],
                         [(1, "O_service", "->", "C_service"), (1, "O_service", "->", "D_service"),
                          (2, "O_service", "~>", "Done_event"),
                          (3, "X_data", "->", "Audit_service")])

    def test_a_guarded_op_of_the_callers_own_is_the_callers_self_call(self):
        sc = sim.canonical(doc("[S] ?> {X}.ok -> plan() => {Plan}\n"))
        call, ret = [w for w in flows(sc) if w.kind != "?>"]
        self.assertEqual((call.src, call.dst, call.call.self_call), ("S_service", "S_service", True))
        self.assertEqual((ret.src, ret.dst), ("S_service", "Plan_data"))
        self.assertIs(ret.returns_of, call)

    def test_a_component_after_a_guard_arrow_is_a_hop(self):
        sc = sim.canonical(doc("[Q] ?> [R] -> [T]\n"))
        self.assertEqual([(w.src, w.dst, w.guards) for w in flows(sc)],
                         [("Q_service", "R_service", ()), ("R_service", "T_service", ())])

    def test_an_unguarded_document_reads_the_same_either_way(self):
        g = doc(ORDERS % PLAIN)
        self.assertEqual(shape(sim.canonical(g)),
                         shape(scene.build_scene(g, depth=core_graph.ALL_DEPTH)))


class TheRun(unittest.TestCase):
    def setUp(self):
        self.g = doc(ORDERS % GUARD)

    def test_the_subject_has_no_work_of_the_line(self):
        prog = sim._program_of(self.g)
        self.assertNotIn((0, "Order_data"), prog.bodies)
        self.assertEqual([(w.kind, w.dst) for w in sim._flat(prog.bodies[(0, "Orders_service")])],
                         [("->", "EventLog_store"), ("?>", "Order_data"),
                          ("->", "Gateway_actor"), ("->", "EventLog_store")])

    def test_the_call_does_not_run_while_the_guard_is_not_taken(self):
        tr = run(self.g)
        self.assertEqual(tr.outcome, "ok")
        self.assertEqual(said(tr, "charge"), [])
        self.assertNotIn("Gateway_actor", tr.end["visited"])

    def test_the_call_runs_as_the_callers_when_the_guard_is_taken(self):
        tr = run(self.g, "Orders?>Order")
        self.assertEqual(said(tr, "charge"),
                         ["[Orders] -> (Gateway) : charge({PayOrder}) attempt 1/3"])
        self.assertEqual(said(tr, "[Orders] ?>"), ["[Orders] ?> {Order}"])

    def test_an_event_narrowed_to_the_subject_does_not_run_the_call(self):
        """`<expire> -> {Order}` reaches the order's machine. It never charges."""
        for name in ("happy", "Orders?>Order", "Order=Placed"):
            with self.subTest(scenario=name):
                tr = run(self.g, name)
                self.assertEqual(len(said(tr, "charge")), 1 if name == "Orders?>Order" else 0)

    def test_the_calls_failure_is_the_callers(self):
        self.assertIn("Orders.charge:fails", names(self.g))
        self.assertNotIn("Order.charge:fails", names(self.g))
        tr = run(self.g, "Orders?>Order+Orders.charge:fails")
        self.assertEqual(tr.outcome, "failed")
        self.assertEqual(said(tr, "failed: charge"),
                         ["[Orders] failed: charge({PayOrder}) failed after 3 attempts"])
        self.assertEqual(said(tr, "<expire> -> {Order}"), ["<expire> -> {Order}"])

    def test_a_failure_chosen_under_an_untaken_guard_changes_nothing(self):
        self.assertEqual(run(self.g, "Orders.charge:fails").end["log"], run(self.g).end["log"])

    def test_a_chain_runs_only_where_every_guard_is_taken(self):
        g = doc("(U) -> [A] : go()\n[A] ?> {X}.f ?> {Y}.g -> [B] : run()\n")
        self.assertEqual(names(g), ["happy", "A?>X", "A?>Y"])
        for name, ran in (("happy", 0), ("A?>X", 0), ("A?>Y", 0), ("A?>X+A?>Y", 1)):
            with self.subTest(scenario=name):
                self.assertEqual(len(said(run(g, name), "run()")), ran)

    def test_a_guarded_fan_out_runs_under_its_guard(self):
        g = doc("(U) -> [O] : go()\n[O] ?> {X}.ready -> [C] & [D]\n")
        self.assertEqual(sorted(n for n in run(g).end["visited"]),
                         ["O_service", "U_actor"])
        self.assertEqual(sorted(run(g, "O?>X").end["visited"]),
                         ["C_service", "D_service", "O_service", "U_actor", "X_data"])

    def test_the_subjects_other_work_is_not_the_guards(self):
        """Taking one guard on {X} runs no other line written from {X}."""
        g = doc("(U) -> [A] : a()\n(U) -> [O] : o()\n"
                "[A] ?> {X}.f -> [B] : b()\n[O] ?> {X}.ready -> [C] : c()\n")
        tr = run(g, "A?>X")
        self.assertEqual((len(said(tr, "b()")), len(said(tr, "c()"))), (1, 0))

    def test_a_route_under_a_guarded_call_guards_the_call(self):
        g = doc("(U) -> [Api] : pay()\n[Api] -> [Orders] : pay()\n"
                "[Orders] ?> {Order}.state = Placed -> (Gateway) : charge() @timeout(2s)\n"
                "         !> |DLQ|\n")
        prog = sim._program_of(g)
        ((route, guard),) = prog.routes[(0, "Orders_service")]
        self.assertEqual(guard, ("calls", frozenset({("call", ("Order_data", "Gateway_actor",
                                                              "->", 0))})))
        self.assertEqual(names(g), ["happy", "Orders?>Order", "Orders.charge:fails"])
        tr = run(g, "Orders?>Order+Orders.charge:fails")
        self.assertEqual(tr.end["routes"], [route.ident])


def findings(text: str, mode: str = "spec") -> list:
    rep = ck.check(textwrap.dedent(text).lstrip("\n"), mode=mode)
    return sorted((f.line, f.rule.id, f.hit.statement) for f in rep.findings)


class TheChecks(unittest.TestCase):
    def test_a_guarded_call_is_judged_as_the_call_unguarded(self):
        self.assertEqual(findings(ORDERS % GUARD), findings(ORDERS % PLAIN))

    def test_no_finding_names_the_subject_as_what_fails(self):
        found = findings(ORDERS % GUARD)
        self.assertEqual([s for _l, rid, s in found if rid == "SGC114"], [])
        saga = [s for line, rid, s in found if rid == "SGC121" and line == 3]
        self.assertEqual(len(saga), 1)
        self.assertTrue(saga[0].startswith("`charge` can fail after `append`"), saga[0])
        self.assertEqual([s for _l, _r, s in found if "`{Order}` can fail" in s], [])

    def test_a_route_under_a_guarded_call_answers_its_failure(self):
        text = ("(U) -> [Api] : pay()\n           !> (U) : <Failed>\n[Api] -> [Orders] : pay()\n"
                "%s\n         !> [Api] : <Failed>\n")
        guarded = findings(text % "[Orders] ?> {Order}.state = Placed -> (Gateway) : charge() "
                                  "@timeout(2s)")
        plain = findings(text % "[Orders] -> (Gateway) : charge() @timeout(2s)")
        self.assertEqual([f for f in guarded if f[1] == "SGC201"], [])
        self.assertEqual(guarded, plain)

    def test_the_state_guard_rules_still_read_the_guard(self):
        text = ORDERS % GUARD.replace("Placed", "Plaecd")
        self.assertEqual([rid for _l, rid, _s in findings(text) if rid == "SGC149"], ["SGC149"])


if __name__ == "__main__":
    unittest.main()

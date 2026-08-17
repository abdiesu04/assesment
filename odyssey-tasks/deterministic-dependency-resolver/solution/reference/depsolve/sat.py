"""A DPLL solver over the boolean encoding that also emits resolution proofs.

Propagation is counter based: every clause tracks how many of its literals are
true and how many are still unassigned. Backtracking is chronological, which is
what makes the surrounding lexicographic search sound (see canonical.py), and
conflict clauses are resolved back to the current decision literals so that
every derived clause comes with a resolution derivation.
"""

from __future__ import annotations

__all__ = ["Solver"]

MAX_LEARNED_CLAUSES = 60000
MAX_LEARNED_WIDTH = 64
MAX_PROOF_STEPS = 400000


def _lit_index(lit):
    return (abs(lit) << 1) | (1 if lit < 0 else 0)


class Solver:
    def __init__(self, num_vars, log_proof=True):
        self.num_vars = num_vars
        self.clauses = []
        self.proof_of = []
        self.occ = [[] for _ in range(2 * (num_vars + 2))]
        self.num_true = []
        self.num_unassigned = []
        self.value = [0] * (num_vars + 1)
        self.reason = [None] * (num_vars + 1)
        self.trail_pos = [-1] * (num_vars + 1)
        self.trail = []
        self.qhead = 0
        self.log_proof = log_proof
        self.steps = []
        self.refutation = None
        self.root_clauses = []
        self.dep_clauses = {}
        self.learned = 0
        self.base_len = 0
        self.conflicts = 0

    # ------------------------------------------------------------------ proof

    def axiom(self, kind, params, lits):
        if not self.log_proof or len(self.steps) >= MAX_PROOF_STEPS:
            return None
        self.steps.append(
            {
                "kind": kind,
                "params": params,
                "clause": frozenset(lits),
                "parents": (),
                "pivot": None,
            }
        )
        return len(self.steps) - 1

    def _resolution(self, left, right, pivot, clause):
        if (
            not self.log_proof
            or left is None
            or right is None
            or len(self.steps) >= MAX_PROOF_STEPS
        ):
            return None
        self.steps.append(
            {
                "kind": "resolve",
                "params": None,
                "clause": frozenset(clause),
                "parents": (left, right),
                "pivot": pivot,
            }
        )
        return len(self.steps) - 1

    # ---------------------------------------------------------------- clauses

    def add_clause(self, lits, step, category=None, owner=None):
        lits = tuple(sorted(set(lits), key=lambda l: (abs(l), l)))
        index = len(self.clauses)
        self.clauses.append(lits)
        self.proof_of.append(step)
        true_count = 0
        unassigned = 0
        for lit in lits:
            value = self.value[abs(lit)]
            if value == 0:
                unassigned += 1
            elif (value > 0) == (lit > 0):
                true_count += 1
            self.occ[_lit_index(lit)].append(index)
        self.num_true.append(true_count)
        self.num_unassigned.append(unassigned)
        if category == "root":
            self.root_clauses.append(index)
        elif category == "dependency":
            self.dep_clauses.setdefault(owner, []).append(index)
        return index

    # ------------------------------------------------------------- assignment

    def _assign(self, lit, reason):
        var = abs(lit)
        self.value[var] = 1 if lit > 0 else -1
        self.reason[var] = reason
        self.trail_pos[var] = len(self.trail)
        self.trail.append(lit)
        for index in self.occ[_lit_index(lit)]:
            self.num_true[index] += 1
            self.num_unassigned[index] -= 1
        for index in self.occ[_lit_index(-lit)]:
            self.num_unassigned[index] -= 1

    def backtrack(self, length):
        trail = self.trail
        while len(trail) > length:
            lit = trail.pop()
            var = abs(lit)
            self.value[var] = 0
            self.reason[var] = None
            self.trail_pos[var] = -1
            for index in self.occ[_lit_index(lit)]:
                self.num_true[index] -= 1
                self.num_unassigned[index] += 1
            for index in self.occ[_lit_index(-lit)]:
                self.num_unassigned[index] += 1
        if self.qhead > length:
            self.qhead = length

    def initialize(self):
        """Seed level 0 from unit clauses. Returns a falsified clause or None."""
        for index, lits in enumerate(self.clauses):
            if self.num_true[index]:
                continue
            unassigned = self.num_unassigned[index]
            if unassigned == 0:
                return index
            if unassigned == 1:
                for lit in lits:
                    if self.value[abs(lit)] == 0:
                        self._assign(lit, index)
                        break
        return None

    def propagate(self):
        clauses = self.clauses
        value = self.value
        while self.qhead < len(self.trail):
            lit = self.trail[self.qhead]
            self.qhead += 1
            for index in self.occ[_lit_index(-lit)]:
                if self.num_true[index]:
                    continue
                unassigned = self.num_unassigned[index]
                if unassigned == 0:
                    return index
                if unassigned == 1:
                    for candidate in clauses[index]:
                        if value[abs(candidate)] == 0:
                            self._assign(candidate, index)
                            break
        return None

    # -------------------------------------------------------------- conflicts

    def analyze(self, conflict):
        """Resolve a falsified clause back to the current decision literals."""
        clause = set(self.clauses[conflict])
        step = self.proof_of[conflict]
        reason = self.reason
        trail_pos = self.trail_pos
        while True:
            best_lit = None
            best_pos = -1
            for lit in clause:
                var = abs(lit)
                if reason[var] is None:
                    continue
                position = trail_pos[var]
                if position > best_pos:
                    best_pos = position
                    best_lit = lit
            if best_lit is None:
                break
            var = abs(best_lit)
            antecedent = reason[var]
            antecedent_lits = self.clauses[antecedent]
            resolvent = set(clause)
            resolvent.discard(best_lit)
            for lit in antecedent_lits:
                if lit != -best_lit:
                    resolvent.add(lit)
            if best_lit > 0:
                left, right = step, self.proof_of[antecedent]
            else:
                left, right = self.proof_of[antecedent], step
            step = self._resolution(left, right, var, resolvent)
            clause = resolvent
        return frozenset(clause), step

    def learn(self, clause, step):
        if not clause:
            self.refutation = step
            return
        if self.learned >= MAX_LEARNED_CLAUSES or len(clause) > MAX_LEARNED_WIDTH:
            return
        self.learned += 1
        self.add_clause(clause, step)

    # ----------------------------------------------------------------- search

    def pick(self):
        """Return an unassigned literal from an unsatisfied requirement clause."""
        num_true = self.num_true
        for index in self.root_clauses:
            if num_true[index] == 0:
                return self._pick_from(index)
        dep_clauses = self.dep_clauses
        for lit in self.trail:
            if lit < 0:
                continue
            for index in dep_clauses.get(lit, ()):
                if num_true[index] == 0:
                    return self._pick_from(index)
        return None

    def _pick_from(self, index):
        value = self.value
        chosen = None
        for lit in self.clauses[index]:
            if lit > 0 and value[lit] == 0:
                chosen = lit
        if chosen is not None:
            return chosen
        for lit in self.clauses[index]:
            if value[abs(lit)] == 0:
                return lit
        raise AssertionError("clause %d has no unassigned literal" % (index,))

    def search(self):
        conflict = self.propagate()
        if conflict is not None:
            self.conflicts += 1
            clause, step = self.analyze(conflict)
            self.learn(clause, step)
            return clause, step
        lit = self.pick()
        if lit is None:
            return None
        base = len(self.trail)
        outcomes = []
        for trial in (lit, -lit):
            self._assign(trial, None)
            result = self.search()
            if result is None:
                return None
            clause, step = result
            self.backtrack(base)
            if -trial not in clause:
                return clause, step
            outcomes.append((clause, step, trial))
        (clause_a, step_a, lit_a), (clause_b, step_b, lit_b) = outcomes
        pivot = abs(lit)
        merged = set(clause_a)
        merged.discard(-lit_a)
        for item in clause_b:
            if item != -lit_b:
                merged.add(item)
        merged = frozenset(merged)
        if pivot in clause_a:
            left, right = step_a, step_b
        else:
            left, right = step_b, step_a
        step = self._resolution(left, right, pivot, merged)
        self.learn(merged, step)
        return merged, step

    # ------------------------------------------------------------- public API

    def solve_initial(self):
        """Solve with no assumptions. On UNSAT ``self.refutation`` is a step id."""
        conflict = self.initialize()
        if conflict is None:
            conflict = self.propagate()
        if conflict is not None:
            _, step = self.analyze(conflict)
            self.refutation = step
            return False
        self.base_len = len(self.trail)
        result = self.search()
        if result is None:
            return True
        _, step = result
        self.refutation = step
        return False

    def try_delta(self, delta):
        """Is the committed prefix plus ``delta`` satisfiable? State is restored."""
        base = len(self.trail)
        pending = []
        for lit in delta:
            var = abs(lit)
            value = self.value[var]
            if value != 0:
                if (value > 0) != (lit > 0):
                    self.backtrack(base)
                    return False
                continue
            pending.append(lit)
        for lit in pending:
            if self.value[abs(lit)] != 0:
                if (self.value[abs(lit)] > 0) != (lit > 0):
                    self.backtrack(base)
                    return False
                continue
            self._assign(lit, None)
            conflict = self.propagate()
            if conflict is not None:
                self.conflicts += 1
                clause, step = self.analyze(conflict)
                self.learn(clause, step)
                self.backtrack(base)
                return False
        result = self.search()
        self.backtrack(base)
        return result is None

    def commit(self, delta):
        for lit in delta:
            var = abs(lit)
            value = self.value[var]
            if value != 0:
                if (value > 0) != (lit > 0):
                    raise AssertionError("committing a contradicted literal")
                continue
            self._assign(lit, None)
        conflict = self.propagate()
        if conflict is not None:
            raise AssertionError("committing a delta that conflicts")
        self.base_len = len(self.trail)

    def selected_literals(self):
        return [lit for lit in self.trail if lit > 0]

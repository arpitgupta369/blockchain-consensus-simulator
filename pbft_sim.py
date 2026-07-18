"""
Practical Byzantine Fault Tolerance (PBFT) simulation.

Classic Castro-Liskov PBFT tolerates f Byzantine replicas out of n = 3f + 1.
A single agreement instance runs three phases:

    pre-prepare : the primary assigns a sequence number and proposes value v.
    prepare     : every backup that accepts the pre-prepare multicasts prepare(v);
                  a replica is "prepared(v)" once it holds the pre-prepare plus a
                  quorum of 2f matching prepares (2f+1 including its own view).
    commit      : a prepared replica multicasts commit(v); it commits (executes)
                  v once it collects a quorum of 2f+1 matching commits.

Safety rests on QUORUM INTERSECTION: any two quorums of size 2f+1 out of 3f+1
replicas share at least (2f+1) + (2f+1) - (3f+1) = f + 1 replicas, so at least
one HONEST replica sits in both. That honest replica will not endorse two
different values, so two conflicting values can never both gather a commit
quorum -- as long as the number of Byzantine replicas is <= f. With f+1 or more
Byzantine replicas the adversary can fabricate the extra votes needed to complete
two disjoint quorums, and safety can be violated.

This module models the vote tallies exactly and reports, for given n and number
of Byzantine replicas, whether honest replicas still agree.
"""

from __future__ import annotations


def max_faults(n: int) -> int:
    """f = floor((n-1)/3): the largest number of Byzantine faults n tolerates."""
    return (n - 1) // 3


def quorum_size(f: int) -> int:
    return 2 * f + 1


def quorum_intersection_min(n: int, f: int) -> int:
    """Minimum overlap between two quorums of size 2f+1 in an n-replica system."""
    q = quorum_size(f)
    return max(0, 2 * q - n)


def pbft_round(n: int, byz: int, primary_byzantine: bool) -> dict:
    """Simulate one PBFT agreement instance.

    n     : total replicas.
    byz   : number of Byzantine replicas (0 <= byz <= n).
    primary_byzantine : if True, the primary equivocates -- it sends pre-prepare
                        for value A to some honest replicas and value B to the
                        rest, and every Byzantine backup votes for BOTH values to
                        try to complete two conflicting quorums.

    Returns a report including whether all honest replicas commit the same value
    (safety) and whether a value commits at all (liveness).
    """
    f = max_faults(n)
    quorum = quorum_size(f)
    honest = n - byz

    if not primary_byzantine:
        # Honest primary proposes a single value v to everyone. All `honest`
        # replicas endorse v. Since honest = n - byz >= n - f = 2f + 1 = quorum
        # whenever byz <= f, the honest replicas alone form a commit quorum.
        can_commit = honest >= quorum
        return {
            "n": n, "f": f, "byz": byz, "quorum": quorum, "honest": honest,
            "primary_byzantine": False,
            "committed_values": {"v"} if can_commit else set(),
            "honest_agree": True,          # all honest saw the same value
            "safety_preserved": True,
            "liveness": can_commit,
            "tolerated": byz <= f,
        }

    # Byzantine (equivocating) primary: try to split honest replicas so that two
    # different values each reach a commit quorum. A value's endorsers are the
    # honest replicas that received its pre-prepare PLUS every Byzantine replica
    # (which double-votes). To make two HONEST replicas commit different values we
    # need at least one honest replica on each side and each side to reach quorum:
    #
    #   need = max(1, quorum - byz)      honest endorsers required per side
    #   split possible  <=>  2 * need <= honest
    #
    # Working the algebra through with n = 3f+1 gives: split possible iff byz > f.
    need = max(1, quorum - byz)
    split_possible = (2 * need <= honest)

    if split_possible:
        committed = {"A", "B"}
        honest_agree = False
        safety = False
    else:
        # The adversary cannot complete two quorums. At most one value commits;
        # every honest replica that commits commits the same value.
        # A single value can still commit if honest + byz >= quorum.
        can_commit = (honest + byz) >= quorum
        committed = {"A"} if can_commit else set()
        honest_agree = True
        safety = True

    return {
        "n": n, "f": f, "byz": byz, "quorum": quorum, "honest": honest,
        "primary_byzantine": True,
        "committed_values": committed,
        "honest_agree": honest_agree,
        "safety_preserved": safety,
        "liveness": len(committed) >= 1,
        "tolerated": byz <= f,
    }


def sweep_byzantine(n: int) -> list[dict]:
    """Run an equivocating-primary round for byz = 0..n-1 to show the cliff at f."""
    return [pbft_round(n, b, primary_byzantine=True) for b in range(n)]

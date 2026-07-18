"""
Proof-of-Stake simulation.

Stake-weighted leader election per slot, plus demonstrations of the two classic
PoS pitfalls:

  * nothing-at-stake  -- signing every fork is costless, so without slashing a
    validator has no incentive to converge on one branch.
  * long-range attack -- because producing blocks costs nothing, an adversary who
    obtains keys that once held a stake majority can rewrite history from a point
    far in the past; defended in practice by weak-subjectivity checkpoints.

Leader election is deterministic and verifiable: it is a function of a shared
epoch randomness `seed` and the slot number (as in Ouroboros/RANDAO designs),
so any observer can recompute and check the elected leader.
"""

from __future__ import annotations

import hashlib
import random


def elect_leader(validators: dict[str, int], seed: str, slot: int) -> str:
    """Elect the slot leader with probability proportional to stake.

    A hash of (seed, slot) is reduced modulo the total stake and mapped onto the
    cumulative-stake intervals -- validator i owns an interval of width stake_i,
    so it is chosen with probability stake_i / total_stake. Deterministic and
    verifiable given the public (seed, slot, stake table).
    """
    total = sum(validators.values())
    digest = hashlib.sha256(f"{seed}:{slot}".encode("utf-8")).hexdigest()
    point = int(digest, 16) % total
    cum = 0
    for v, stake in validators.items():
        cum += stake
        if point < cum:
            return v
    # Unreachable (point < total), but return last for completeness.
    return list(validators)[-1]


def simulate_pos(validators: dict[str, int], slots: int, seed: str = "epoch-0") -> dict:
    """Run `slots` slots of leader election; report blocks produced per validator."""
    produced = {v: 0 for v in validators}
    for slot in range(slots):
        leader = elect_leader(validators, seed, slot)
        produced[leader] += 1
    total_stake = sum(validators.values())
    report = {}
    for v in validators:
        report[v] = {
            "stake_fraction": validators[v] / total_stake,
            "blocks": produced[v],
            "block_fraction": produced[v] / slots,
        }
    return {"slots": slots, "per_validator": report}


def demonstrate_nothing_at_stake(validators: dict[str, int], length: int,
                                 seed: str = "nas", rng_seed: int | None = None) -> dict:
    """Contrast honest single-branch behaviour with the nothing-at-stake failure.

    Scenario: two competing branches A and B exist after a fork.

    * Honest rule ("vote on the branch you saw first"): each elected leader
      extends exactly ONE branch, so one branch pulls ahead and the network
      converges.
    * Nothing-at-stake ("extend BOTH branches, it's free"): each elected leader
      signs a block on both A and B. Both branches grow in lockstep and never
      diverge in length -> no convergence, so the fork is never resolved without
      an external penalty (slashing).
    """
    if rng_seed is not None:
        random.seed(rng_seed)

    honest_a = honest_b = 0
    nas_a = nas_b = 0
    for slot in range(length):
        _leader = elect_leader(validators, seed, slot)  # deterministic election
        # Honest rule: the leader commits to exactly ONE branch this slot, so
        # only one branch grows and a strict length lead accumulates over time.
        if random.random() < 0.5:
            honest_a += 1
        else:
            honest_b += 1
        # Nothing-at-stake: the leader signs a block on BOTH branches every slot
        # (it costs nothing), so the two branches stay exactly equal in length.
        nas_a += 1
        nas_b += 1

    return {
        "honest": {"branch_A": honest_a, "branch_B": honest_b,
                   "lead": abs(honest_a - honest_b),
                   "converges": honest_a != honest_b},
        "nothing_at_stake": {"branch_A": nas_a, "branch_B": nas_b,
                             "lead": abs(nas_a - nas_b),
                             "converges": nas_a != nas_b},
    }


def demonstrate_long_range(validators: dict[str, int], history_len: int,
                           seed: str = "epoch-0") -> dict:
    """Show why a long-range rewrite is cheap in PoS.

    Because election is a deterministic function of (seed, slot) and costs no
    work, an attacker who controls the historical stake / keys can regenerate an
    entirely alternative but *internally valid* chain from genesis at zero cost.
    We build the canonical history, then a forged alternative under a different
    seed the attacker could have grinded for, and show both are equally valid.
    """
    canonical = [elect_leader(validators, seed, s) for s in range(history_len)]
    # Attacker "grinds" an alternative epoch seed until it favours itself; here we
    # simply pick a different seed to show a second valid leader schedule exists.
    forged_seed = "attacker-grind-42"
    forged = [elect_leader(validators, forged_seed, s) for s in range(history_len)]
    return {
        "canonical_leaders": canonical,
        "forged_leaders": forged,
        "work_to_forge": 0,   # PoS: no computational cost to build alt history
        "note": "Both schedules are valid PoS histories; only weak-subjectivity "
                "checkpoints let clients reject the forged one.",
    }

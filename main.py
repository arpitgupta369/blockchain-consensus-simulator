"""
blockchain-consensus-simulator -- command line entry point.

Usage:
    python main.py --demo        run all three consensus demos + comparison table
    python main.py pow           Nakamoto PoW: forks, reorgs, 51% double-spend
    python main.py pos           Proof of Stake: election, nothing-at-stake
    python main.py pbft          PBFT: n=3f+1 safety with f Byzantine replicas
    python main.py table         print the comparison table only
"""

from __future__ import annotations

import sys

import pow_sim
import pos_sim
import pbft_sim


def _rule(title: str) -> None:
    print("\n" + "=" * 70)
    print(title)
    print("=" * 70)


# ---------------------------------------------------------------------------

def demo_pow() -> None:
    _rule("1. NAKAMOTO PROOF-OF-WORK  (real SHA-256 mining, longest chain)")

    hashpower = {"pool-A": 0.45, "pool-B": 0.30, "pool-C": 0.25}
    print("\nMining a network with hash-power split:", hashpower)
    stats = pow_sim.simulate_network(hashpower, rounds=40, difficulty_bits=16,
                                     fork_prob=0.20, seed=7)
    print(f"  difficulty          : {stats['difficulty_bits']} leading zero bits "
          f"(~{2 ** stats['difficulty_bits']} hashes/block)")
    print(f"  main-chain height   : {stats['chain_height']}")
    print(f"  natural forks       : {stats['forks']}")
    print(f"  reorgs observed     : {stats['reorgs']}")
    print(f"  orphaned/stale blks : {stats['orphans']}")
    print("  blocks credited per miner (tracks hash-power share):")
    total = sum(stats["per_miner"].values()) or 1
    for m, c in stats["per_miner"].items():
        print(f"    {m:8s} share={hashpower[m]:.2f}  blocks={c:3d}  "
              f"({c / total:.2f})")

    print("\n51% double-spend race (merchant waits z=6 confirmations):")
    print("  q = attacker hash fraction, success = private chain overtakes honest")
    print(f"  {'q':>5} {'majority':>9} {'empirical':>10} {'theory (q/p)^z':>15}")
    for q in (0.10, 0.25, 0.35, 0.45, 0.55, 0.70):
        r = pow_sim.double_spend_experiment(q, z=6, trials=3000, seed=100)
        print(f"  {q:>5.2f} {str(r['majority']):>9} "
              f"{r['empirical_success']:>10.3f} {r['theoretical_success']:>15.3f}")
    print("  -> attacker with q > 0.50 succeeds ~always; below 0.50 the success")
    print("     probability decays as (q/p)^z and matches theory.")


def demo_pos() -> None:
    _rule("2. PROOF OF STAKE  (stake-weighted leader election)")

    validators = {"val-1": 50, "val-2": 30, "val-3": 15, "val-4": 5}
    print("\nStake table:", validators)
    rep = pos_sim.simulate_pos(validators, slots=10000, seed="epoch-0")
    print(f"  over {rep['slots']} slots -- block share should track stake share:")
    print(f"  {'validator':>10} {'stake':>7} {'blocks':>8} {'block share':>12}")
    for v, d in rep["per_validator"].items():
        print(f"  {v:>10} {d['stake_fraction']:>7.2f} {d['blocks']:>8d} "
              f"{d['block_fraction']:>12.3f}")

    print("\nNothing-at-stake (why forks don't self-resolve without slashing):")
    nas = pos_sim.demonstrate_nothing_at_stake(validators, length=200,
                                               rng_seed=3)
    h, n = nas["honest"], nas["nothing_at_stake"]
    print(f"  honest single-vote : A={h['branch_A']} B={h['branch_B']} "
          f"lead={h['lead']}  converges={h['converges']}")
    print(f"  nothing-at-stake   : A={n['branch_A']} B={n['branch_B']} "
          f"lead={n['lead']}  converges={n['converges']}")
    print("  -> when validators sign every branch (free), both stay equal length")
    print("     and longest-chain can never pick a winner.")

    print("\nLong-range attack (history rewrite is costless in PoS):")
    lr = pos_sim.demonstrate_long_range(validators, history_len=6)
    print(f"  canonical leaders : {lr['canonical_leaders']}")
    print(f"  forged   leaders  : {lr['forged_leaders']}")
    print(f"  work to forge alt history : {lr['work_to_forge']} hashes")
    print(f"  -> {lr['note']}")


def demo_pbft() -> None:
    _rule("3. PBFT  (n = 3f+1 replicas, tolerate f Byzantine)")

    n = 7
    f = pbft_sim.max_faults(n)
    print(f"\nn={n} replicas -> tolerates f={f} Byzantine; commit quorum=2f+1="
          f"{pbft_sim.quorum_size(f)}")
    print(f"two 2f+1 quorums overlap in >= {pbft_sim.quorum_intersection_min(n, f)} "
          f"replicas (>= f+1 honest) -> safety when byz <= f")

    print("\nHonest primary, f Byzantine backups:")
    r = pbft_sim.pbft_round(n, byz=f, primary_byzantine=False)
    print(f"  byz={r['byz']}  committed={sorted(r['committed_values'])}  "
          f"honest_agree={r['honest_agree']}  safety={r['safety_preserved']}")

    print("\nEquivocating (Byzantine) primary -- sweep number of Byzantine replicas:")
    print(f"  {'byz':>4} {'tolerated':>10} {'committed':>12} {'honest_agree':>13} "
          f"{'safety':>7}")
    for r in pbft_sim.sweep_byzantine(n):
        print(f"  {r['byz']:>4} {str(r['tolerated']):>10} "
              f"{str(sorted(r['committed_values'])):>12} "
              f"{str(r['honest_agree']):>13} {str(r['safety_preserved']):>7}")
    print(f"  -> safety holds for byz <= f={f}; at byz={f + 1} the adversary")
    print("     completes two conflicting quorums and honest replicas split.")


COMPARISON_TABLE = """
        CONSENSUS MECHANISM COMPARISON
+---------------+------------------------+---------------------+---------------------------+
| property      | Nakamoto PoW           | Proof of Stake      | PBFT                      |
+---------------+------------------------+---------------------+---------------------------+
| finality      | probabilistic          | probabilistic*      | deterministic             |
|               | (deeper = safer)       | (*BFT-PoS: final)   | (final on commit)         |
| fault model   | < 50% hash power       | < 50% stake         | <= f of n=3f+1 Byzantine  |
| sybil defense | hash power (work)      | economic stake      | known, fixed validator set|
| participation | open / permissionless  | open / permissioned | permissioned (fixed n)    |
| throughput    | low (~7 tx/s Bitcoin)  | medium-high         | high (LAN); limited by n  |
| latency       | minutes (confirmations)| seconds-slots       | ms (3 message rounds)     |
| scalability   | thousands of nodes     | thousands of nodes  | tens of nodes (O(n^2) msg)|
| key weakness  | 51% / selfish mining   | nothing-at-stake,   | scales poorly; needs known|
|               | double-spend           | long-range attacks  | membership + view-change  |
+---------------+------------------------+---------------------+---------------------------+
"""


def print_table() -> None:
    _rule("CONSENSUS COMPARISON TABLE")
    print(COMPARISON_TABLE)


def demo_all() -> None:
    demo_pow()
    demo_pos()
    demo_pbft()
    print_table()


def main(argv: list[str]) -> int:
    cmd = argv[0] if argv else "--demo"
    if cmd in ("--demo", "demo", "all"):
        demo_all()
    elif cmd == "pow":
        demo_pow()
    elif cmd == "pos":
        demo_pos()
    elif cmd == "pbft":
        demo_pbft()
    elif cmd == "table":
        print_table()
    else:
        print(__doc__)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))

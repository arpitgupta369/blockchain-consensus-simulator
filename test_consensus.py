"""
Correctness tests for the three consensus simulators.

Run:  python test_consensus.py     (plain asserts, no pytest needed)
"""

from __future__ import annotations

import pow_sim
import pos_sim
import pbft_sim


def test_pow_blocks_are_valid_proofs():
    """Every mined block must actually satisfy the difficulty target."""
    bits = 12
    tree = pow_sim.ChainTree(bits)
    target = 1 << (256 - bits)
    b = tree.mine_on(tree.genesis, "m")
    # Re-derive the hash and check the PoW is real.
    h = pow_sim._hash(b.prev_hash, b.height, b.miner, b.nonce)
    assert h == b.hash
    assert int(b.hash, 16) < target
    assert int(tree.genesis.hash, 16) < target


def test_pow_hashpower_tracks_block_share():
    """A miner with ~2x the hash power should win ~2x the blocks (loose bound)."""
    stats = pow_sim.simulate_network({"big": 0.66, "small": 0.34},
                                     rounds=200, difficulty_bits=8,
                                     fork_prob=0.0, seed=1)
    big, small = stats["per_miner"]["big"], stats["per_miner"]["small"]
    assert big > small  # majority hash power => majority of blocks


def test_pow_forks_and_reorgs_occur():
    stats = pow_sim.simulate_network({"a": 0.5, "b": 0.5}, rounds=60,
                                     difficulty_bits=8, fork_prob=0.5, seed=2)
    assert stats["forks"] > 0
    assert stats["orphans"] > 0  # stale blocks got orphaned by longest chain


def test_double_spend_majority_succeeds():
    r = pow_sim.double_spend_experiment(0.65, z=6, trials=1000, seed=5)
    assert r["empirical_success"] > 0.95   # > 50% hash power -> attack wins
    assert r["theoretical_success"] == 1.0


def test_double_spend_minority_mostly_fails():
    r = pow_sim.double_spend_experiment(0.25, z=6, trials=4000, seed=5)
    assert r["empirical_success"] < 0.05   # rare success for weak attacker
    # empirical should be close to theory (q/p)^z
    assert abs(r["empirical_success"] - r["theoretical_success"]) < 0.03


def test_pos_block_share_tracks_stake():
    validators = {"a": 70, "b": 20, "c": 10}
    rep = pos_sim.simulate_pos(validators, slots=20000, seed="e")
    for v in validators:
        d = rep["per_validator"][v]
        assert abs(d["stake_fraction"] - d["block_fraction"]) < 0.03


def test_pos_election_is_deterministic_and_verifiable():
    validators = {"a": 1, "b": 1, "c": 1}
    for slot in range(50):
        first = pos_sim.elect_leader(validators, "seed", slot)
        again = pos_sim.elect_leader(validators, "seed", slot)
        assert first == again  # recomputable by any verifier


def test_pos_nothing_at_stake_does_not_converge():
    nas = pos_sim.demonstrate_nothing_at_stake({"a": 1, "b": 1}, length=100,
                                               rng_seed=1)
    assert nas["nothing_at_stake"]["converges"] is False
    assert nas["nothing_at_stake"]["lead"] == 0


def test_pbft_safe_up_to_f():
    n = 7
    f = pbft_sim.max_faults(n)
    assert f == 2
    for byz in range(0, f + 1):
        r = pbft_sim.pbft_round(n, byz, primary_byzantine=True)
        assert r["safety_preserved"] is True
        assert r["honest_agree"] is True
        assert len(r["committed_values"]) <= 1


def test_pbft_unsafe_past_f():
    n = 7
    f = pbft_sim.max_faults(n)
    r = pbft_sim.pbft_round(n, f + 1, primary_byzantine=True)
    assert r["safety_preserved"] is False
    assert r["honest_agree"] is False
    assert r["committed_values"] == {"A", "B"}


def test_pbft_liveness_honest_primary():
    n = 10  # f = 3
    f = pbft_sim.max_faults(n)
    r = pbft_sim.pbft_round(n, byz=f, primary_byzantine=False)
    assert r["liveness"] is True
    assert r["safety_preserved"] is True


def _run_all():
    tests = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    passed = 0
    for t in tests:
        t()
        print(f"PASS  {t.__name__}")
        passed += 1
    print(f"\n{passed}/{len(tests)} tests passed.")


if __name__ == "__main__":
    _run_all()

"""
Nakamoto Proof-of-Work simulation.

This module builds *real* proof-of-work blocks with hashlib (SHA-256) at a low,
configurable difficulty. It demonstrates three things:

  1. Block share tracks hash-power share (Poisson block arrivals).
  2. Natural forks and longest-chain reorgs.
  3. A 51%-style double-spend: the attack succeeds (w.h.p.) when the attacker
     controls > 50% of hash power, and only succeeds with the small probability
     (q/p)**z when the attacker controls q < 50%.

Simulation coin flips use the `random` module (NOT security sensitive). Real
proof-of-work uses hashlib. No key material is generated here.
"""

from __future__ import annotations

import hashlib
import random
from dataclasses import dataclass

GENESIS_PREV = "0" * 64


def _hash(prev_hash: str, height: int, miner: str, nonce: int) -> str:
    payload = f"{prev_hash}|{height}|{miner}|{nonce}".encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def proof_of_work(prev_hash: str, height: int, miner: str, difficulty_bits: int) -> tuple[int, str]:
    """Find a nonce such that SHA-256(block) has `difficulty_bits` leading zero bits.

    Returns (nonce, block_hash). Expected work is ~2**difficulty_bits hashes.
    This is genuine PoW: we really hash until the target is met.
    """
    target = 1 << (256 - difficulty_bits)
    # Random nonce start so distinct miners don't collide on identical work.
    nonce = random.getrandbits(32)
    while True:
        h = _hash(prev_hash, height, miner, nonce)
        if int(h, 16) < target:
            return nonce, h
        nonce = (nonce + 1) & 0xFFFFFFFFFFFF


@dataclass
class Block:
    height: int
    prev_hash: str
    miner: str
    nonce: int
    hash: str


class ChainTree:
    """A tree of PoW blocks; consensus = longest chain (ties broken by lowest hash)."""

    def __init__(self, difficulty_bits: int):
        self.difficulty_bits = difficulty_bits
        g_nonce, g_hash = proof_of_work(GENESIS_PREV, 0, "genesis", difficulty_bits)
        genesis = Block(0, GENESIS_PREV, "genesis", g_nonce, g_hash)
        self.blocks: dict[str, Block] = {genesis.hash: genesis}
        self.genesis = genesis

    def mine_on(self, parent: Block, miner: str) -> Block:
        nonce, h = proof_of_work(parent.hash, parent.height + 1, miner, self.difficulty_bits)
        b = Block(parent.height + 1, parent.hash, miner, nonce, h)
        self.blocks[h] = b
        return b

    def best_tip(self) -> Block:
        # Longest chain rule: max height, deterministic tie-break by lowest hash.
        best = self.genesis
        for b in self.blocks.values():
            if b.height > best.height or (b.height == best.height and b.hash < best.hash):
                best = b
        return best

    def chain_set(self, tip: Block) -> set[str]:
        s, cur = set(), tip
        while cur is not None:
            s.add(cur.hash)
            cur = self.blocks.get(cur.prev_hash)
        return s


def simulate_network(hashpower: dict[str, float], rounds: int, difficulty_bits: int = 14,
                     fork_prob: float = 0.15, seed: int | None = None) -> dict:
    """Simulate a PoW network of miners with the given hash-power weights.

    Each round the next block is mined by a miner chosen with probability
    proportional to hash power (this is exactly the statistics of PoW block
    arrivals). With probability `fork_prob` the miner -- because of propagation
    delay -- had not yet heard about the current tip and instead mines on the
    tip's PARENT, creating a competing block at the same height (a natural fork).

    The consensus rule is the longest chain, with a deterministic lowest-hash
    tie-break at equal height. When a newly arrived competing block wins the
    tie-break (or a competing branch later grows longer), the node REORGS to it,
    orphaning the block(s) that were previously on the main chain.

    Returns stats: blocks per miner (on the final main chain), forks created,
    reorg events, and orphaned/stale block count.
    """
    if seed is not None:
        random.seed(seed)
    miners = list(hashpower)
    weights = [hashpower[m] for m in miners]

    tree = ChainTree(difficulty_bits)
    best = tree.genesis
    best_chain = tree.chain_set(best)

    forks = reorgs = orphans = 0

    for _ in range(rounds):
        m = random.choices(miners, weights=weights, k=1)[0]
        if random.random() < fork_prob and best.height >= 1:
            # Propagation delay: miner builds on the parent of the current tip,
            # producing a sibling/competing block at the current height.
            parent = tree.blocks[best.prev_hash]
            forks += 1
        else:
            parent = best
        tree.mine_on(parent, m)

        # Re-evaluate consensus tip; detect reorg / orphaned blocks.
        new_best = tree.best_tip()
        new_chain = tree.chain_set(new_best)
        dropped = best_chain - new_chain  # blocks that left the main chain
        if dropped:
            reorgs += 1
            orphans += len(dropped)
        best, best_chain = new_best, new_chain

    # Count blocks per miner on the FINAL canonical chain.
    per_miner = {mm: 0 for mm in miners}
    cur = best
    while cur is not None and cur.miner != "genesis":
        if cur.miner in per_miner:
            per_miner[cur.miner] += 1
        cur = tree.blocks.get(cur.prev_hash)

    return {
        "chain_height": best.height,
        "per_miner": per_miner,
        "forks": forks,
        "reorgs": reorgs,
        "orphans": orphans,
        "total_blocks_mined": len(tree.blocks) - 1,
        "difficulty_bits": difficulty_bits,
    }


# ---------------------------------------------------------------------------
# 51% double-spend
# ---------------------------------------------------------------------------

def double_spend_theory(q: float, z: int) -> float:
    """Gambler's-ruin catch-up probability for an attacker with hash fraction q,
    when the merchant waits for z confirmations. p = 1 - q.

    P(catch up) = 1                if q >= p
                = (q/p)**z         if q <  p
    """
    p = 1.0 - q
    if q >= p:
        return 1.0
    return (q / p) ** z


def double_spend_trial(q: float, z: int, give_up_lead: int = 60,
                       max_steps: int = 100000) -> bool:
    """One Monte-Carlo double-spend race.

    The merchant releases goods after the honest chain has z confirmations.
    The attacker mines a private chain; every block is won by the attacker with
    probability q and by the honest network with probability p = 1-q (this is the
    PoW block-arrival statistic). The attacker starts z blocks behind and wins if
    the private chain ever catches up (deficit reaches 0). If the honest lead
    grows to `give_up_lead`, the attacker aborts (failure).
    """
    deficit = z  # how many blocks the attacker is behind
    steps = 0
    while 0 < deficit < give_up_lead and steps < max_steps:
        if random.random() < q:
            deficit -= 1     # attacker found a block, closes the gap
        else:
            deficit += 1     # honest network extended its lead
        steps += 1
    return deficit <= 0


def double_spend_experiment(q: float, z: int, trials: int = 2000,
                            seed: int | None = None) -> dict:
    """Run `trials` double-spend races and compare to theory."""
    if seed is not None:
        random.seed(seed)
    wins = sum(double_spend_trial(q, z) for _ in range(trials))
    empirical = wins / trials
    return {
        "q": q,
        "z": z,
        "trials": trials,
        "empirical_success": empirical,
        "theoretical_success": double_spend_theory(q, z),
        "majority": q > 0.5,
    }

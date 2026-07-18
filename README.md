# blockchain-consensus-simulator

**Simulate and compare Nakamoto Proof-of-Work, Proof-of-Stake, and PBFT -- forks, reorgs, a 51% double-spend, stake-weighted leader election, and Byzantine agreement -- all in Python standard library.**

## Background / why this project

Distributed-ledger security asks a deceptively simple question: how do mutually
distrusting parties agree on a single ordered history with no trusted coordinator?
This project sits in the **distributed-ledger & smart-contract security** research
area -- the same space as threshold signatures, Merkle proofs, and consensus that
Prof. Rei Safavi-Naeini's Information Security Lab at the University of Calgary
works in (this code is only *inspired by* that research area; it is not affiliated
with or endorsed by her lab). It implements three of the canonical consensus
families side by side so their very different **fault models** and **finality
guarantees** can be observed empirically rather than taken on faith.

## How it works

### 1. Nakamoto Proof-of-Work
Miners repeatedly hash a block header until `SHA-256(header) < target`, where the
target encodes a difficulty of *d* leading zero bits (expected work `2^d` hashes).
The canonical chain is the **longest chain**; at equal height a deterministic
lowest-hash tie-break resolves the fork. Because block discovery is a memoryless
Poisson process, a miner's share of blocks tracks its share of hash power.

* **Forks & reorgs** arise from propagation delay: a miner that has not yet heard
  the current tip mines on its parent, creating a competing block at the same
  height. When a competing block wins the fork-choice, the node *reorgs*, orphaning
  the block(s) that were previously canonical.
* **51% double-spend** is a gambler's-ruin race. A merchant releases goods after
  `z` confirmations; the attacker mines a private chain and wins if it ever catches
  up. Starting `z` blocks behind with attacker hash fraction `q` (and `p = 1 - q`):

  ```
  P(attacker catches up) = 1              if q >= p   (>= 50% hash power)
                         = (q / p) ** z   if q <  p
  ```

  The Monte-Carlo simulation reproduces this: success is near-certain above 50% and
  decays geometrically below it.

### 2. Proof of Stake
Each slot elects a leader with probability proportional to stake. The leader is a
deterministic, publicly verifiable function of shared epoch randomness and the slot
number: `point = SHA-256(seed || slot) mod totalStake`, mapped onto cumulative
stake intervals (as in RANDAO / Ouroboros-style designs). Two well-known weaknesses
are demonstrated:

* **Nothing-at-stake** -- signing every fork costs nothing, so without slashing a
  validator extends *all* branches and competing branches stay equal length; the
  longest-chain rule can never pick a winner.
* **Long-range attack** -- because block production requires no work, an adversary
  holding keys that once controlled a stake majority can regenerate an entirely
  valid alternative history from far in the past at zero cost; only
  **weak-subjectivity checkpoints** let clients reject it.

### 3. PBFT (Practical Byzantine Fault Tolerance)
With `n = 3f + 1` replicas, one instance runs **pre-prepare -> prepare -> commit**.
A replica commits a value only after collecting a quorum of `2f + 1` matching
messages. Safety follows from **quorum intersection**: any two `2f + 1` quorums out
of `3f + 1` overlap in at least `f + 1` replicas, so at least one *honest* replica
is in both and will not endorse two conflicting values. Thus:

* with **`byz <= f`** Byzantine replicas, all honest replicas commit the same value
  (safety) and progress is made (liveness);
* with **`byz > f`**, an equivocating primary plus colluding backups can complete
  two disjoint quorums and split honest replicas onto different values -- safety
  breaks. The simulator sweeps `byz = 0..n-1` and shows the cliff exactly at `f`.

## Features

* Real SHA-256 proof-of-work at configurable difficulty (not a mock).
* Longest-chain fork resolution with measured forks, reorgs, and orphan counts.
* Monte-Carlo 51% double-spend that matches the `(q/p)^z` theory.
* Stake-weighted, verifiable PoS leader election with nothing-at-stake and
  long-range demonstrations.
* Exact PBFT vote-tally model showing the `byz <= f` safety threshold.
* A qualitative comparison table (finality / fault model / throughput / latency).
* Zero third-party dependencies; a self-checking test suite.

## Tech stack

Python 3.9+ standard library only (`hashlib`, `random`, `dataclasses`). No external
packages. `random` is used *only* for non-security simulation sampling; no key or
nonce material is generated in this project.

## Installation

```bash
git clone https://github.com/arpitgupta369/blockchain-consensus-simulator.git
cd blockchain-consensus-simulator
# no dependencies to install
```

## Usage

```bash
python main.py --demo     # run all three demos + comparison table
python main.py pow        # PoW: forks, reorgs, 51% double-spend
python main.py pos        # PoS: leader election, nothing-at-stake, long-range
python main.py pbft       # PBFT: n=3f+1 safety sweep
python main.py table      # comparison table only
python test_consensus.py  # run the correctness tests
```

Expected output (excerpt):

```
51% double-spend race (merchant waits z=6 confirmations):
      q  majority  empirical  theory (q/p)^z
   0.25     False      0.001           0.001
   0.45     False      0.296           0.300
   0.55      True      1.000           1.000
   0.70      True      1.000           1.000

Equivocating (Byzantine) primary -- sweep number of Byzantine replicas:
   byz  tolerated    committed  honest_agree  safety
     2       True        ['A']          True    True
     3      False   ['A', 'B']         False   False
  -> safety holds for byz <= f=2; at byz=3 the adversary
     completes two conflicting quorums and honest replicas split.
```

## Project structure

```
blockchain-consensus-simulator/
├── main.py              # CLI: --demo and per-mechanism subcommands + table
├── pow_sim.py           # Nakamoto PoW: mining, forks/reorgs, double-spend
├── pos_sim.py           # Proof of Stake: election, nothing-at-stake, long-range
├── pbft_sim.py          # PBFT: n=3f+1 quorum/safety model
├── test_consensus.py    # correctness tests (plain asserts, no pytest needed)
├── README.md
├── LICENSE
└── .gitignore
```

## Security disclaimer

This is an **educational / research implementation** built to illustrate how the
three consensus families behave. It is **not** constant-time or side-channel
hardened, has **not** been audited, and uses deliberately small parameters (very
low PoW difficulty, single-instance PBFT with no view-change or checkpointing). It
**must not** be used to secure real assets, real value, or any production ledger.
For real systems use vetted, peer-reviewed protocol implementations and audited
libraries. Nothing here constitutes a secure blockchain node.

---

Built by **Arpit Gupta** — [GitHub](https://github.com/arpitgupta369) · [LinkedIn](https://linkedin.com/in/arpit-gupta-060b302a7/)

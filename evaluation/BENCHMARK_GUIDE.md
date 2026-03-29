# AI-vs-AI Benchmark Guide

This guide explains how to run benchmarks, how to read the terminal output, and what each CSV column means.

## Run A Benchmark

1. Configure values in `evaluation/.env` (optional).
2. Run:

```bash
python evaluation/run_benchmarks.py
```

The runner reads optional values from `evaluation/.env` (if present).
Supported game-rule variables include:

- `BOARD_ROWS`, `BOARD_COLS`, `CONNECT_N`
- `BOMBS_ENABLED`, `MAX_BOMBS_PER_PLAYER`, `BOMB_RADIUS`
- `EXTRACT_ENABLED`, `EXTRACT_ACTIONS_PER_PLAYER`
- `ANVIL_ENABLED`, `ANVIL_ACTIONS_PER_PLAYER`
- `ROTATE_ENABLED`, `ROTATE_ACTIONS_PER_PLAYER`
- `NEUTRAL_CELLS_ENABLED`, `NEUTRAL_DENSITY_PERCENT`

Supported benchmark variables include:

- `AI_DEPTHS`
- `GAMES_PER_MATCHUP`, `AI_ALGORITHM`
- `BENCHMARK_SEED`, `OUTPUT_FILENAME`

View results later:

```bash
python evaluation/show_latest_results.py
python evaluation/show_latest_results.py evaluation/results/my_run.csv
```

## What You See In Terminal Output

### Header fields

- `Run UTC`: UTC timestamp of benchmark generation.
- `Benchmark seed`: RNG seed used for reproducibility (or not set).
- `AI algorithm`: Algorithm used in this run (`minimax` or `alphabeta`).
- `Game Configuration`: Readable rule summary (size/connect/special rules).
- `Games per Matchup`: Number of games played for each AI-vs-AI pairing.

### Per-matchup table fields

- `p1`, `p2`: AI setting labels (`d{depth}`).
  - Example: `d3` means depth 3.
- `p1_win`, `p2_win`, `draw`: Percent outcomes over all games in that matchup.
- `avg_plies`: Average total half-moves per game (both players combined).
  - Approximate moves per player are `avg_plies / 2`.
- `p1_ms`, `p2_ms`: Average decision time per move in milliseconds.
- `p1_nodes/g`, `p2_nodes/g`: Average visited search nodes per game.
  - `/g` means "per game".
- `p1_cut/g`, `p2_cut/g`: Average alpha-beta cutoffs per game.
  - For plain minimax, cutoffs are expected to be near 0.

## CSV Schema

Each row is one unique `(scenario, p1_setting, p2_setting)` matchup.

- `run_utc`
  - UTC timestamp for this benchmark run.
- `benchmark_seed`
  - Seed used to initialize benchmark RNG; empty if not set.
- `ai_algorithm`
  - Global algorithm used by both players in this row.
- `scenario`
  - Scenario name string.
- `scenario_rules`
  - Human-readable rules string created from scenario config.
- `p1_setting`, `p2_setting`
  - Compact labels for depth (`dX`).
- `p1_depth`, `p2_depth`
  - Numeric AI parameters used for each side.
- `games`
  - Number of games played for this matchup row.
- `p1_win_rate`, `p2_win_rate`, `draw_rate`
  - Fractions in range `[0, 1]`.
- `avg_plies`
  - Average total half-moves per game.
- `avg_p1_ms_per_move`, `avg_p2_ms_per_move`
  - Mean move computation time in milliseconds.
- `avg_p1_nodes_per_game`, `avg_p2_nodes_per_game`
  - Mean visited search nodes per full game.
- `avg_p1_cutoffs_per_game`, `avg_p2_cutoffs_per_game`
  - Mean alpha-beta cutoff count per full game.
#!/usr/bin/env python3
"""
Display benchmark results from CSV files in evaluation/results.
Can be called with a specific file or interactively.
"""

from __future__ import annotations

import csv
import sys
from collections import defaultdict
from pathlib import Path
from typing import Dict, List


def to_int(value: str, default: int = 0) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def to_float(value: str, default: float = 0.0) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def print_ai_vs_ai_report(rows: List[dict]) -> None:
    sorted_rows = sorted(
        rows,
        key=lambda r: (
            to_int(r.get("p1_depth")),
            to_int(r.get("p2_depth")),
        ),
    )

    first = sorted_rows[0]
    run_utc = first.get("run_utc", "n/a")
    benchmark_seed = first.get("benchmark_seed", "")
    ai_algorithm = first.get("ai_algorithm", "n/a")
    scenario = first.get("scenario", "n/a")
    rules = first.get("scenario_rules", "n/a")
    games = to_int(first.get("games", "0"))
    tested_depths = sorted(
        {
            to_int(r.get("p1_depth"))
            for r in sorted_rows
            if str(r.get("p1_depth", "")).strip() != ""
        }
        |
        {
            to_int(r.get("p2_depth"))
            for r in sorted_rows
            if str(r.get("p2_depth", "")).strip() != ""
        }
    )
    tested_depths_text = ", ".join(str(d) for d in tested_depths) if tested_depths else "n/a"

    print("\n" + "=" * 100)
    print("=== Connectrix AI-vs-AI Benchmark Report ===")
    print("=" * 100)
    print(f"Run UTC: {run_utc}")
    print(f"Benchmark seed: {benchmark_seed if str(benchmark_seed).strip() else 'not set'}")
    print(f"AI algorithm: {ai_algorithm}")
    print(f"Game Configuration: {rules}")
    print(f"Games per Matchup: {games}")
    print(f"Tested depths: {tested_depths_text}")
    print("=" * 100)

    print("\nPer-matchup results")
    print(
        f"{'p1':12} {'p2':12} {'p1_win':>10} {'p2_win':>10} {'draw':>8} {'avg_plies':>10} {'p1_ms':>9} {'p2_ms':>9} {'p1_nodes/g':>11} {'p2_nodes/g':>11} {'p1_cut/g':>10} {'p2_cut/g':>10}"
    )
    print("-" * 138)

    for r in sorted_rows:
        p1_win = 100.0 * to_float(r.get("p1_win_rate"))
        p2_win = 100.0 * to_float(r.get("p2_win_rate"))
        draw_rate = 100.0 * to_float(r.get("draw_rate"))
        avg_plies = to_float(r.get("avg_plies"))
        p1_ms = to_float(r.get("avg_p1_ms_per_move"))
        p2_ms = to_float(r.get("avg_p2_ms_per_move"))
        p1_nodes_game = to_float(r.get("avg_p1_nodes_per_game"))
        p2_nodes_game = to_float(r.get("avg_p2_nodes_per_game"))
        p1_cutoffs_game = to_float(r.get("avg_p1_cutoffs_per_game"))
        p2_cutoffs_game = to_float(r.get("avg_p2_cutoffs_per_game"))

        print(
            f"{r.get('p1_setting', 'n/a')[:12]:12} {r.get('p2_setting', 'n/a')[:12]:12} "
            f"{p1_win:>9.1f}% {p2_win:>9.1f}% {draw_rate:>7.1f}% {avg_plies:>10.1f} {p1_ms:>9.2f} {p2_ms:>9.2f} "
            f"{p1_nodes_game:>11.1f} {p2_nodes_game:>11.1f} {p1_cutoffs_game:>10.1f} {p2_cutoffs_game:>10.1f}"
        )


def print_modern_report(rows: List[dict]) -> None:
    sorted_rows = sorted(rows, key=lambda r: to_int(r.get("ai_depth")))

    first = sorted_rows[0]
    run_utc = first.get("run_utc", "n/a")
    benchmark_seed = first.get("benchmark_seed", "")
    ai_algorithm = first.get("ai_algorithm", "n/a")
    scenario = first.get("scenario", "n/a")
    rules = first.get("scenario_rules", "n/a")
    human_proxy = first.get("human_proxy", "n/a")
    games = to_int(first.get("games", "0"))
    tested_depths = sorted(
        {
            to_int(r.get("ai_depth"))
            for r in sorted_rows
            if str(r.get("ai_depth", "")).strip() != ""
        }
    )
    tested_depths_text = ", ".join(str(d) for d in tested_depths) if tested_depths else "n/a"

    print("\n=== Connectrix Benchmark Report ===")
    print(f"Run UTC: {run_utc}")
    print(f"Benchmark seed: {benchmark_seed if str(benchmark_seed).strip() else 'not set'}")
    print(f"AI algorithm: {ai_algorithm}")
    print(f"Scenario: {scenario} | Rules: {rules}")
    print(f"Human proxy setting: {human_proxy}")
    print(f"Games per combination: {games}")
    print(f"Tested depths: {tested_depths_text}")

    print("\nPer-combination results")
    print(
        f"{'ai_level':24} {'human_win':>13} {'ai_win':>13} {'draw':>9} {'avg_plies':>10} {'ai_ms/move':>12} {'start_bias(H-A)':>15}"
    )
    print("-" * 112)

    for r in sorted_rows:
        human_win = 100.0 * to_float(r.get("human_win_rate"))
        ai_win = 100.0 * to_float(r.get("ai_win_rate"))
        draw_rate = 100.0 * to_float(r.get("draw_rate"))
        human_ci = 100.0 * to_float(r.get("human_win_ci95"))
        ai_ci = 100.0 * to_float(r.get("ai_win_ci95"))
        avg_plies = to_float(r.get("avg_plies"))
        ai_ms = to_float(r.get("avg_ai_ms_per_move"))

        games_human_starts = to_int(r.get("games_human_starts"))
        games_ai_starts = to_int(r.get("games_ai_starts"))
        hwin_hstart = to_int(r.get("human_wins_human_starts"))
        hwin_astart = to_int(r.get("human_wins_ai_starts"))
        h_rate_hstart = (100.0 * hwin_hstart / games_human_starts) if games_human_starts else 0.0
        h_rate_astart = (100.0 * hwin_astart / games_ai_starts) if games_ai_starts else 0.0
        start_bias = h_rate_hstart - h_rate_astart

        print(
            f"{r.get('ai_level', 'n/a')[:24]:24} "
            f"{human_win:>5.1f}%+/-{human_ci:<5.1f} "
            f"{ai_win:>5.1f}%+/-{ai_ci:<5.1f} "
            f"{draw_rate:>8.1f}% "
            f"{avg_plies:>10.1f} "
            f"{ai_ms:>12.2f} "
            f"{start_bias:>14.1f}%"
        )

    print("\nRanking by AI win rate")
    ranked = sorted(sorted_rows, key=lambda r: to_float(r.get("ai_win_rate")), reverse=True)
    print(f"{'rank':>4} {'ai_level':24} {'ai_win':>10} {'human_win':>11} {'draw':>8}")
    print("-" * 66)
    for idx, r in enumerate(ranked, start=1):
        print(
            f"{idx:>4} {r.get('ai_level', 'n/a')[:24]:24} "
            f"{100.0*to_float(r.get('ai_win_rate')):>9.1f}% "
            f"{100.0*to_float(r.get('human_win_rate')):>10.1f}% "
            f"{100.0*to_float(r.get('draw_rate')):>7.1f}%"
        )

    by_depth: Dict[int, List[dict]] = defaultdict(list)
    for r in sorted_rows:
        by_depth[to_int(r.get("ai_depth"))].append(r)

    print("\nAggregated by AI depth")
    print(f"{'depth':>5} {'avg_ai_win':>11} {'avg_human_win':>14} {'avg_draw':>10} {'avg_ms/move':>13}")
    print("-" * 60)
    for depth in sorted(by_depth):
        group = by_depth[depth]
        n = float(len(group))
        ai_win = sum(to_float(x.get("ai_win_rate")) for x in group) / n
        human_win = sum(to_float(x.get("human_win_rate")) for x in group) / n
        draw_rate = sum(to_float(x.get("draw_rate")) for x in group) / n
        ai_ms = sum(to_float(x.get("avg_ai_ms_per_move")) for x in group) / n
        print(
            f"{depth:>5} {100.0*ai_win:>10.1f}% {100.0*human_win:>13.1f}% {100.0*draw_rate:>9.1f}% {ai_ms:>13.2f}"
        )



def display_results(filepath: str | None = None) -> None:
    """Display results from a CSV file. If filepath is None, ask user for filename."""
    root = Path(__file__).resolve().parents[1]
    results_dir = root / "evaluation" / "results"

    if not results_dir.exists():
        print("No results directory found. Run run_benchmarks.py first.")
        return

    csv_files = sorted(results_dir.glob("*.csv"), key=lambda p: p.stat().st_mtime, reverse=True)
    if not csv_files:
        print("No CSV files found. Run run_benchmarks.py first.")
        return

    # Determine which file to use
    if filepath:
        target_path = Path(filepath).resolve()
        if not target_path.exists():
            # Try with just the filename in results_dir
            target_path = (results_dir / Path(filepath).name).resolve()
        if not target_path.exists():
            # Try adding .csv extension
            target_path = (results_dir / f"{Path(filepath).stem}.csv").resolve()
        if not target_path.exists():
            print(f"File not found: {filepath}")
            return
        latest = target_path
    else:
        # Ask user for filename only if running interactively
        print(f"\nAvailable results files in {results_dir}:")
        for idx, f in enumerate(csv_files, 1):
            print(f"  {idx}. {f.name}")
        
        try:
            user_input = input("\nEnter file number, filename, or press Enter for latest: ").strip()
        except EOFError:
            # No input available (non-interactive), use latest
            latest = csv_files[0]
            print("No input available, using latest result.")
        else:
            if not user_input:
                latest = csv_files[0]
            else:
                try:
                    idx = int(user_input) - 1
                    if 0 <= idx < len(csv_files):
                        latest = csv_files[idx]
                    else:
                        # Try matching by filename
                        matching = [f for f in csv_files if user_input in f.name]
                        if matching:
                            latest = matching[0]
                        else:
                            print("Invalid selection. Please try again.")
                            return
                except ValueError:
                    # Try matching by filename
                    matching = [f for f in csv_files if user_input in f.name]
                    if matching:
                        latest = matching[0]
                    else:
                        print("Invalid selection. Please try again.")
                        return
    
    print(f"\nResults: {latest}")

    with latest.open("r", encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))

    if not rows:
        print("CSV is empty.")
        return

    first = rows[0]
    if "p1_win_rate" in first and "p2_win_rate" in first and "p1_setting" in first and "p2_setting" in first:
        print_ai_vs_ai_report(rows)
    elif "human_win_rate" in first and "ai_depth" in first:
        print_modern_report(rows)
    elif "human_win_rate" in first:
        print("\nscenario                rules                               ai_level                 human_win   ai_win   draw  avg_plies  ai_ms/move")
        print("-" * 152)
        for r in rows:
            human_win = 100.0 * to_float(r.get("human_win_rate"))
            ai_win = 100.0 * to_float(r.get("ai_win_rate"))
            draw = 100.0 * to_float(r.get("draw_rate"))
            print(
                f"{r['scenario'][:22]:22} {r['scenario_rules'][:34]:34} {r['ai_level'][:22]:22} "
                f"{human_win:>8.1f}% {ai_win:>8.1f}% {draw:>6.1f}% "
                f"{to_float(r.get('avg_plies')):>10.1f} {to_float(r.get('avg_ai_ms_per_move')):>10.2f}"
            )
    else:
        # Backward compatibility with the old benchmark schema.
        print("\nscenario                      depth matchup                       p1_win  p2_win   draw  avg_plies  p2_ms/move")
        print("-" * 112)
        for r in rows:
            p1 = 100.0 * to_float(r.get("p1_win_rate"))
            p2 = 100.0 * to_float(r.get("p2_win_rate"))
            dr = 100.0 * to_float(r.get("draw_rate"))
            print(
                f"{r['scenario'][:28]:28} {int(r['depth']):>5} {r['matchup'][:28]:28} "
                f"{p1:>6.1f}% {p2:>6.1f}% {dr:>6.1f}% {to_float(r.get('avg_plies')):>10.1f} {to_float(r.get('avg_p2_ai_ms_per_move')):>11.2f}"
            )


def main() -> None:
    # If a file argument is provided, use it; otherwise ask user
    filepath = sys.argv[1] if len(sys.argv) > 1 else None
    display_results(filepath)


if __name__ == "__main__":
    main()

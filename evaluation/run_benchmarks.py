#!/usr/bin/env python3
"""
Benchmark runner for Connectrix AI-vs-AI round-robin.

This script compiles the game engine as a DLL and runs repeated simulations
for configurable rules loaded from CLI args and optional evaluation/.env.

Each AI setting is defined by depth. The benchmark runs
every unique unordered pairing exactly once (A vs B, not B vs A).

No existing C source files are modified.
"""

from __future__ import annotations

import argparse
import csv
import ctypes
import itertools
import os
import subprocess
import sys
import time
from datetime import datetime, timezone
from dataclasses import dataclass
from pathlib import Path
from typing import List, Optional, Sequence, Tuple

try:
    from dotenv import load_dotenv
except ImportError:
    load_dotenv = None


EMPTY = 0
PLAYER_ONE = 1
PLAYER_TWO = 2

MOVE_DROP = 0
MOVE_BOMB = 1
MOVE_EXTRACT = 2
MOVE_ANVIL = 3
MOVE_ROTATE_LEFT = 4
MOVE_ROTATE_RIGHT = 5

MINIMAX = 1
MINIMAX_ALPHA_BETA = 2


@dataclass
class Scenario:
    name: str
    rows: int
    cols: int
    connect_n: int
    bombs_enabled: int = 0
    max_bombs_per_player: int = 0
    bomb_radius: int = 1
    neutral_cells_enabled: int = 0
    neutral_density_percent: int = 0
    extract_enabled: int = 0
    extract_actions_per_player: int = 0
    anvil_enabled: int = 0
    anvil_actions_per_player: int = 0
    rotate_enabled: int = 0
    rotate_actions_per_player: int = 0


@dataclass(frozen=True)
class AiSetting:
    depth: int

    @property
    def label(self) -> str:
        return f"d{self.depth}"


class GameConfig(ctypes.Structure):
    # Keep this field order exactly in sync with include/game.h:GameConfig.
    _fields_ = [
        ("rows", ctypes.c_int),
        ("cols", ctypes.c_int),
        ("connect_n", ctypes.c_int),
        ("ai_type", ctypes.c_int),
        ("ai_search_depth", ctypes.c_int),
        ("bombs_enabled", ctypes.c_int),
        ("max_bombs_per_player", ctypes.c_int),
        ("bomb_radius", ctypes.c_int),
        ("neutral_cells_enabled", ctypes.c_int),
        ("neutral_density_percent", ctypes.c_int),
        ("extract_enabled", ctypes.c_int),
        ("extract_actions_per_player", ctypes.c_int),
        ("anvil_enabled", ctypes.c_int),
        ("anvil_actions_per_player", ctypes.c_int),
        ("rotate_enabled", ctypes.c_int),
        ("rotate_actions_per_player", ctypes.c_int),
    ]


class AiConfig(ctypes.Structure):
    _fields_ = [
        ("type", ctypes.c_int),
        ("search_depth", ctypes.c_int),
    ]


class AiSearchStats(ctypes.Structure):
    _fields_ = [
        ("nodes_visited", ctypes.c_longlong),
        ("cutoffs", ctypes.c_longlong),
    ]


class Game(ctypes.Structure):
    # Keep this field order exactly in sync with include/game.h:Game.
    _fields_ = [
        ("board", ctypes.POINTER(ctypes.c_int)),
        ("neutral_cells", ctypes.POINTER(ctypes.c_int)),
        ("current_player", ctypes.c_int),
        ("winner", ctypes.c_int),
        ("bombs_remaining", ctypes.c_int * 3),
        ("extracts_remaining", ctypes.c_int * 3),
        ("anvils_remaining", ctypes.c_int * 3),
        ("rotates_remaining", ctypes.c_int * 3),
        ("config", GameConfig),
    ]


class Engine:
    def __init__(self, root: Path) -> None:
        self.root = root
        self.eval_dir = root / "evaluation"
        self.dll_path = self.eval_dir / "connectrix_engine.dll"
        self.lib = None
        self._engine_seed_api_available = False
        self._search_stats_api_available = False

    def _dll_needs_rebuild(self) -> bool:
        if not self.dll_path.exists():
            return True

        dll_mtime = self.dll_path.stat().st_mtime
        tracked_inputs = [
            self.root / "include" / "game.h",
            self.root / "src" / "game_internal.h",
            self.root / "src" / "game_core.c",
            self.root / "src" / "game_actions.c",
            self.root / "src" / "game_rules.c",
            self.root / "src" / "game_ai.c",
        ]

        for path in tracked_inputs:
            if path.exists() and path.stat().st_mtime > dll_mtime:
                return True
        return False

    def build_dll(self) -> None:
        # Prefer explicit MinGW path on Windows, otherwise rely on PATH.
        gcc_path = "gcc"
        if os.name == "nt":
            mingw_gcc = Path(r"C:\msys64\mingw64\bin\gcc.exe")
            if mingw_gcc.exists():
                gcc_path = str(mingw_gcc)

        sources = [
            "src/game_core.c",
            "src/game_actions.c",
            "src/game_rules.c",
            "src/game_ai.c",
        ]
        cmd = [
            gcc_path,
            "-shared",
            "-O2",
            "-Iinclude",
            "-Isrc",
            *sources,
            "-o",
            str(self.dll_path),
        ]
        subprocess.run(cmd, cwd=self.root, check=True)

    def load(self) -> None:
        if self._dll_needs_rebuild():
            self.build_dll()

        self.lib = ctypes.CDLL(str(self.dll_path))
        self._bind_functions()

    def _bind_functions(self) -> None:
        assert self.lib is not None

        try:
            self.lib.game_set_random_seed.argtypes = [ctypes.c_uint]
            self.lib.game_set_random_seed.restype = None
            self._engine_seed_api_available = True
        except AttributeError:
            # Backward compatibility with previously built DLLs.
            self._engine_seed_api_available = False

        self.lib.init_game.argtypes = [ctypes.POINTER(Game), ctypes.POINTER(GameConfig)]
        self.lib.init_game.restype = ctypes.c_int

        self.lib.free_game.argtypes = [ctypes.POINTER(Game)]
        self.lib.free_game.restype = None

        self.lib.check_winner.argtypes = [ctypes.POINTER(Game)]
        self.lib.check_winner.restype = ctypes.c_int

        self.lib.is_full.argtypes = [ctypes.POINTER(Game)]
        self.lib.is_full.restype = ctypes.c_int

        self.lib.get_ai_move.argtypes = [ctypes.POINTER(Game), ctypes.POINTER(AiConfig)]
        self.lib.get_ai_move.restype = ctypes.c_int

        self.lib.decode_move_action.argtypes = [ctypes.POINTER(Game), ctypes.c_int]
        self.lib.decode_move_action.restype = ctypes.c_int

        self.lib.decode_move_column.argtypes = [ctypes.POINTER(Game), ctypes.c_int]
        self.lib.decode_move_column.restype = ctypes.c_int

        self.lib.drop_piece.argtypes = [ctypes.POINTER(Game), ctypes.c_int]
        self.lib.drop_piece.restype = ctypes.c_int

        self.lib.drop_bomb.argtypes = [ctypes.POINTER(Game), ctypes.c_int]
        self.lib.drop_bomb.restype = ctypes.c_int

        self.lib.extract_token_from_column.argtypes = [ctypes.POINTER(Game), ctypes.c_int]
        self.lib.extract_token_from_column.restype = ctypes.c_int

        self.lib.drop_anvil.argtypes = [ctypes.POINTER(Game), ctypes.c_int]
        self.lib.drop_anvil.restype = ctypes.c_int

        self.lib.rotate_board_left.argtypes = [ctypes.POINTER(Game)]
        self.lib.rotate_board_left.restype = ctypes.c_int

        self.lib.rotate_board_right.argtypes = [ctypes.POINTER(Game)]
        self.lib.rotate_board_right.restype = ctypes.c_int

        try:
            self.lib.game_get_last_ai_search_stats.argtypes = [ctypes.POINTER(AiSearchStats)]
            self.lib.game_get_last_ai_search_stats.restype = ctypes.c_int
            self._search_stats_api_available = True
        except AttributeError:
            self._search_stats_api_available = False

    def set_random_seed(self, seed: int) -> None:
        assert self.lib is not None
        if self._engine_seed_api_available:
            self.lib.game_set_random_seed(ctypes.c_uint(seed))
            return

        # Fallback for older DLLs: seed the process C runtime used by rand().
        if os.name == "nt":
            c_runtime = ctypes.CDLL("msvcrt")
        else:
            c_runtime = ctypes.CDLL(None)
        c_runtime.srand(ctypes.c_uint(seed))

    def get_last_ai_search_stats(self) -> Tuple[int, int]:
        assert self.lib is not None
        if not self._search_stats_api_available:
            return (0, 0)
        stats = AiSearchStats()
        rc = self.lib.game_get_last_ai_search_stats(ctypes.byref(stats))
        if rc != 0:
            return (0, 0)
        return (int(stats.nodes_visited), int(stats.cutoffs))


def build_game_config(s: Scenario, ai_depth: int, ai_type: int) -> GameConfig:
    return GameConfig(
        rows=s.rows,
        cols=s.cols,
        connect_n=s.connect_n,
        ai_type=ai_type,
        ai_search_depth=ai_depth,
        bombs_enabled=s.bombs_enabled,
        max_bombs_per_player=s.max_bombs_per_player,
        bomb_radius=s.bomb_radius,
        neutral_cells_enabled=s.neutral_cells_enabled,
        neutral_density_percent=s.neutral_density_percent,
        extract_enabled=s.extract_enabled,
        extract_actions_per_player=s.extract_actions_per_player,
        anvil_enabled=s.anvil_enabled,
        anvil_actions_per_player=s.anvil_actions_per_player,
        rotate_enabled=s.rotate_enabled,
        rotate_actions_per_player=s.rotate_actions_per_player,
    )


def board_get(game: Game, row: int, col: int) -> int:
    idx = row * game.config.cols + col
    return int(game.board[idx])


def column_has_token(game: Game, col: int) -> bool:
    for row in range(game.config.rows):
        if board_get(game, row, col) != EMPTY:
            return True
    return False


def top_is_empty(game: Game, col: int) -> bool:
    return board_get(game, 0, col) == EMPTY


def bottom_token_owner(game: Game, col: int) -> int:
    for row in range(game.config.rows - 1, -1, -1):
        token = board_get(game, row, col)
        if token != EMPTY:
            return token
    return EMPTY


def legal_moves(game: Game, player: int) -> List[Tuple[int, int]]:
    out: List[Tuple[int, int]] = []

    for col in range(game.config.cols):
        has_drop = top_is_empty(game, col)

        if has_drop:
            out.append((MOVE_DROP, col))

        if game.config.bombs_enabled and game.bombs_remaining[player] > 0 and has_drop:
            out.append((MOVE_BOMB, col))

        if (
            game.config.extract_enabled
            and game.extracts_remaining[player] > 0
            and bottom_token_owner(game, col) == player
        ):
            out.append((MOVE_EXTRACT, col))

        if game.config.anvil_enabled and game.anvils_remaining[player] > 0 and column_has_token(game, col):
            out.append((MOVE_ANVIL, col))

    if game.config.rotate_enabled and game.rotates_remaining[player] > 0:
        # Rotate actions are board-global and do not depend on a target column.
        out.append((MOVE_ROTATE_LEFT, 0))
        out.append((MOVE_ROTATE_RIGHT, 0))

    return out


def apply_move(engine: Engine, game: Game, player: int, action: int, col: int) -> bool:
    game.current_player = player

    if action == MOVE_DROP:
        return engine.lib.drop_piece(ctypes.byref(game), col) >= 0
    if action == MOVE_BOMB:
        return engine.lib.drop_bomb(ctypes.byref(game), col) >= 0
    if action == MOVE_EXTRACT:
        return engine.lib.extract_token_from_column(ctypes.byref(game), col) >= 0
    if action == MOVE_ANVIL:
        return engine.lib.drop_anvil(ctypes.byref(game), col) >= 0
    if action == MOVE_ROTATE_LEFT:
        return engine.lib.rotate_board_left(ctypes.byref(game)) >= 0
    if action == MOVE_ROTATE_RIGHT:
        return engine.lib.rotate_board_right(ctypes.byref(game)) >= 0
    return False


def choose_ai_move(engine: Engine, game: Game, ai_cfg: AiConfig) -> Optional[Tuple[int, int]]:
    code = engine.lib.get_ai_move(ctypes.byref(game), ctypes.byref(ai_cfg))
    if code < 0:
        return None

    action = engine.lib.decode_move_action(ctypes.byref(game), code)
    col = engine.lib.decode_move_column(ctypes.byref(game), code)
    if action < 0 or col < 0:
        return None
    return (int(action), int(col))


def scenario_rules_text(s: Scenario) -> str:
    parts: List[str] = [f"{s.rows}x{s.cols}", f"connect={s.connect_n}"]
    if s.bombs_enabled:
        parts.append(f"bombs={s.max_bombs_per_player},r={s.bomb_radius}")
    if s.extract_enabled:
        parts.append(f"extract={s.extract_actions_per_player}")
    if s.anvil_enabled:
        parts.append(f"anvil={s.anvil_actions_per_player}")
    if s.rotate_enabled:
        parts.append(f"rotate={s.rotate_actions_per_player}")
    if s.neutral_cells_enabled:
        parts.append(f"neutral={s.neutral_density_percent}%")
    return "; ".join(parts)


def run_match(
    engine: Engine,
    scenario: Scenario,
    p1_setting: AiSetting,
    p2_setting: AiSetting,
    ai_type: int,
    starting_player: int,
) -> Tuple[int, int, float, float, float, float, int, int, int, int]:
    """Returns winner/plies/timing and search stats totals for both players."""
    game = Game()

    cfg = build_game_config(scenario, ai_depth=max(p1_setting.depth, p2_setting.depth), ai_type=ai_type)
    if engine.lib.init_game(ctypes.byref(game), ctypes.byref(cfg)) != 0:
        raise RuntimeError(f"init_game failed for scenario {scenario.name}")

    game.current_player = starting_player

    p1_cfg = AiConfig(type=ai_type, search_depth=p1_setting.depth)
    p2_cfg = AiConfig(type=ai_type, search_depth=p2_setting.depth)

    max_plies = scenario.rows * scenario.cols * 8
    plies = 0
    p1_ms_total = 0.0
    p1_moves_count = 0.0
    p2_ms_total = 0.0
    p2_moves_count = 0.0
    p1_nodes_total = 0
    p1_cutoffs_total = 0
    p2_nodes_total = 0
    p2_cutoffs_total = 0

    try:
        while plies < max_plies:
            player = int(game.current_player)

            if not legal_moves(game, player):
                return (
                    0,
                    plies,
                    p1_ms_total,
                    p1_moves_count,
                    p2_ms_total,
                    p2_moves_count,
                    p1_nodes_total,
                    p1_cutoffs_total,
                    p2_nodes_total,
                    p2_cutoffs_total,
                )

            if player == PLAYER_ONE:
                t0 = time.perf_counter()
                move = choose_ai_move(engine, game, p1_cfg)
                p1_ms_total += (time.perf_counter() - t0) * 1000.0
                p1_moves_count += 1.0
                nodes, cutoffs = engine.get_last_ai_search_stats()
                p1_nodes_total += nodes
                p1_cutoffs_total += cutoffs
            else:
                t0 = time.perf_counter()
                move = choose_ai_move(engine, game, p2_cfg)
                p2_ms_total += (time.perf_counter() - t0) * 1000.0
                p2_moves_count += 1.0
                nodes, cutoffs = engine.get_last_ai_search_stats()
                p2_nodes_total += nodes
                p2_cutoffs_total += cutoffs

            if move is None:
                fallback = legal_moves(game, player)
                if not fallback:
                    return (
                        0,
                        plies,
                        p1_ms_total,
                        p1_moves_count,
                        p2_ms_total,
                        p2_moves_count,
                        p1_nodes_total,
                        p1_cutoffs_total,
                        p2_nodes_total,
                        p2_cutoffs_total,
                    )
                move = fallback[0]

            action, col = move
            ok = apply_move(engine, game, player, action, col)
            if not ok:
                fallback = legal_moves(game, player)
                if not fallback:
                    return (
                        0,
                        plies,
                        p1_ms_total,
                        p1_moves_count,
                        p2_ms_total,
                        p2_moves_count,
                        p1_nodes_total,
                        p1_cutoffs_total,
                        p2_nodes_total,
                        p2_cutoffs_total,
                    )
                action, col = fallback[0]
                if not apply_move(engine, game, player, action, col):
                    return (
                        0,
                        plies,
                        p1_ms_total,
                        p1_moves_count,
                        p2_ms_total,
                        p2_moves_count,
                        p1_nodes_total,
                        p1_cutoffs_total,
                        p2_nodes_total,
                        p2_cutoffs_total,
                    )

            plies += 1

            winner = engine.lib.check_winner(ctypes.byref(game))
            if winner == player:
                return (
                    winner,
                    plies,
                    p1_ms_total,
                    p1_moves_count,
                    p2_ms_total,
                    p2_moves_count,
                    p1_nodes_total,
                    p1_cutoffs_total,
                    p2_nodes_total,
                    p2_cutoffs_total,
                )

            if engine.lib.is_full(ctypes.byref(game)):
                return (
                    0,
                    plies,
                    p1_ms_total,
                    p1_moves_count,
                    p2_ms_total,
                    p2_moves_count,
                    p1_nodes_total,
                    p1_cutoffs_total,
                    p2_nodes_total,
                    p2_cutoffs_total,
                )

            game.current_player = PLAYER_TWO if player == PLAYER_ONE else PLAYER_ONE

        return (
            0,
            plies,
            p1_ms_total,
            p1_moves_count,
            p2_ms_total,
            p2_moves_count,
            p1_nodes_total,
            p1_cutoffs_total,
            p2_nodes_total,
            p2_cutoffs_total,
        )
    finally:
        engine.lib.free_game(ctypes.byref(game))


def build_ai_settings(ai_depth_values: Sequence[int]) -> List[AiSetting]:
    out: List[AiSetting] = []
    for depth in ai_depth_values:
        out.append(AiSetting(depth=depth))
    return out


def benchmark(
    engine: Engine,
    scenarios: Sequence[Scenario],
    ai_settings: Sequence[AiSetting],
    games_per_setting: int,
    ai_type: int,
    ai_algorithm: str,
    benchmark_seed: Optional[int],
) -> List[dict]:
    rows: List[dict] = []
    run_utc = datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    total_benchmarks = len(scenarios) * (len(ai_settings) * (len(ai_settings) + 1) // 2)
    completed_benchmarks = 0

    for scenario in scenarios:
        for p1_setting, p2_setting in itertools.combinations_with_replacement(ai_settings, 2):
                p1_wins = 0
                p2_wins = 0
                draws = 0
                total_plies = 0
                total_p1_ms = 0.0
                total_p1_moves = 0.0
                total_p2_ms = 0.0
                total_p2_moves = 0.0
                total_p1_nodes = 0
                total_p1_cutoffs = 0
                total_p2_nodes = 0
                total_p2_cutoffs = 0

                for i in range(games_per_setting):
                    # Deterministic fairness: alternate who starts.
                    start_player = PLAYER_ONE if i % 2 == 0 else PLAYER_TWO

                    (
                        winner,
                        plies,
                        p1_ms,
                        p1_moves,
                        p2_ms,
                        p2_moves,
                        p1_nodes,
                        p1_cutoffs,
                        p2_nodes,
                        p2_cutoffs,
                    ) = run_match(
                        engine=engine,
                        scenario=scenario,
                        p1_setting=p1_setting,
                        p2_setting=p2_setting,
                        ai_type=ai_type,
                        starting_player=start_player,
                    )
                    total_plies += plies
                    total_p1_ms += p1_ms
                    total_p1_moves += p1_moves
                    total_p2_ms += p2_ms
                    total_p2_moves += p2_moves
                    total_p1_nodes += p1_nodes
                    total_p1_cutoffs += p1_cutoffs
                    total_p2_nodes += p2_nodes
                    total_p2_cutoffs += p2_cutoffs

                    if winner == PLAYER_ONE:
                        p1_wins += 1
                    elif winner == PLAYER_TWO:
                        p2_wins += 1
                    else:
                        draws += 1
                games = float(games_per_setting)
                p1_win_rate = p1_wins / games
                p2_win_rate = p2_wins / games
                draw_rate = draws / games

                row = {
                    "run_utc": run_utc,
                    "benchmark_seed": benchmark_seed if benchmark_seed is not None else "",
                    "ai_algorithm": ai_algorithm,
                    "scenario": scenario.name,
                    "scenario_rules": scenario_rules_text(scenario),
                    "p1_setting": p1_setting.label,
                    "p2_setting": p2_setting.label,
                    "p1_depth": p1_setting.depth,
                    "p2_depth": p2_setting.depth,
                    "games": games_per_setting,
                    "p1_win_rate": p1_win_rate,
                    "p2_win_rate": p2_win_rate,
                    "draw_rate": draw_rate,
                    "avg_plies": (total_plies / games) if games_per_setting else 0.0,
                    "avg_p1_ms_per_move": (total_p1_ms / total_p1_moves) if total_p1_moves > 0 else 0.0,
                    "avg_p2_ms_per_move": (total_p2_ms / total_p2_moves) if total_p2_moves > 0 else 0.0,
                    "avg_p1_nodes_per_game": (total_p1_nodes / games) if games_per_setting else 0.0,
                    "avg_p2_nodes_per_game": (total_p2_nodes / games) if games_per_setting else 0.0,
                    "avg_p1_cutoffs_per_game": (total_p1_cutoffs / games) if games_per_setting else 0.0,
                    "avg_p2_cutoffs_per_game": (total_p2_cutoffs / games) if games_per_setting else 0.0,
                }
                rows.append(row)
                completed_benchmarks += 1
                print(f"Benchmarks done: {completed_benchmarks}/{total_benchmarks}")

    return rows


def write_csv(path: Path, rows: Sequence[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if not rows:
        return
    fieldnames = list(rows[0].keys())
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def load_env_config() -> dict:
    """Load configuration from .env file if available."""
    config = {}

    def env_int(name: str, default: int, allow_empty: bool = False) -> Optional[int]:
        raw = os.getenv(name)
        if raw is None:
            return None if allow_empty else default

        # Allow inline comments in .env values, e.g. "12345  # seed".
        cleaned = raw.split("#", 1)[0].strip()
        if not cleaned:
            return None if allow_empty else default

        try:
            return int(cleaned)
        except ValueError as exc:
            raise ValueError(f"Invalid integer for {name}: {raw!r}") from exc

    if load_dotenv:
        env_path = Path(__file__).resolve().parent / ".env"
        if env_path.exists():
            load_dotenv(env_path)

    # Game configuration
    config["board_rows"] = env_int("BOARD_ROWS", 7)
    config["board_cols"] = env_int("BOARD_COLS", 7)
    config["connect_n"] = env_int("CONNECT_N", 4)
    config["bombs_enabled"] = env_int("BOMBS_ENABLED", 0)
    config["max_bombs_per_player"] = env_int("MAX_BOMBS_PER_PLAYER", 2)
    config["bomb_radius"] = env_int("BOMB_RADIUS", 1)
    config["extract_enabled"] = env_int("EXTRACT_ENABLED", 0)
    config["extract_actions_per_player"] = env_int("EXTRACT_ACTIONS_PER_PLAYER", 2)
    config["anvil_enabled"] = env_int("ANVIL_ENABLED", 0)
    config["anvil_actions_per_player"] = env_int("ANVIL_ACTIONS_PER_PLAYER", 2)
    config["rotate_enabled"] = env_int("ROTATE_ENABLED", 0)
    config["rotate_actions_per_player"] = env_int("ROTATE_ACTIONS_PER_PLAYER", 2)
    config["neutral_cells_enabled"] = env_int("NEUTRAL_CELLS_ENABLED", 0)
    config["neutral_density_percent"] = env_int("NEUTRAL_DENSITY_PERCENT", 0)

    # AI benchmark configuration
    config["ai_depths"] = os.getenv("AI_DEPTHS", "2,3,4")
    config["games"] = env_int("GAMES_PER_MATCHUP", 100)
    config["ai"] = os.getenv("AI_ALGORITHM", "alphabeta")
    config["output_filename"] = os.getenv("OUTPUT_FILENAME", "ai_vs_ai_round_robin")

    config["benchmark_seed"] = env_int("BENCHMARK_SEED", 0, allow_empty=True)

    return config


def parse_args() -> argparse.Namespace:
    env_config = load_env_config()
    parser = argparse.ArgumentParser(description="Run configurable Connectrix AI-vs-AI round-robin benchmarks.")
    parser.add_argument("--games", type=int, default=env_config.get("games", 100), help="Games per unique AI-vs-AI matchup.")
    parser.add_argument("--profile", choices=["quick", "full"], default="quick", help="Legacy compatibility flag; currently ignored.")
    parser.add_argument("--ai-depths", type=str, default=env_config.get("ai_depths", "2,3,4"), help="Comma-separated AI depths.")
    parser.add_argument("--ai", choices=["minimax", "alphabeta"], default=env_config.get("ai", "alphabeta"), help="Algorithm used by all compared AI settings.")
    parser.add_argument("--seed", type=int, default=env_config.get("benchmark_seed"), help="RNG seed for reproducible benchmarking.")
    output_filename = env_config.get("output_filename", "ai_vs_ai_round_robin")
    parser.add_argument("--out", type=str, default=f"evaluation/results/{output_filename}.csv", help="Output CSV path.")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    root = Path(__file__).resolve().parents[1]
    engine = Engine(root)
    engine.load()

    # Load environment configuration
    env_config = load_env_config()

    ai_depth_values = [int(x.strip()) for x in args.ai_depths.split(",") if x.strip()]
    ai_type = MINIMAX_ALPHA_BETA if args.ai == "alphabeta" else MINIMAX
    benchmark_seed = args.seed

    if benchmark_seed is not None:
        if benchmark_seed < 0:
            raise ValueError("--seed must be >= 0")
        engine.set_random_seed(benchmark_seed)

    if not ai_depth_values:
        raise ValueError("--ai-depths must provide at least one depth")
    for depth in ai_depth_values:
        if not (1 <= depth <= 10):
            raise ValueError("All --ai-depths values must be in [1, 10]")

    # Create scenario from env config
    scenario = Scenario(
        name=f"custom_{env_config['board_rows']}x{env_config['board_cols']}_connect{env_config['connect_n']}",
        rows=env_config["board_rows"],
        cols=env_config["board_cols"],
        connect_n=env_config["connect_n"],
        bombs_enabled=env_config["bombs_enabled"],
        max_bombs_per_player=env_config["max_bombs_per_player"],
        bomb_radius=env_config["bomb_radius"],
        extract_enabled=env_config["extract_enabled"],
        extract_actions_per_player=env_config["extract_actions_per_player"],
        anvil_enabled=env_config["anvil_enabled"],
        anvil_actions_per_player=env_config["anvil_actions_per_player"],
        rotate_enabled=env_config["rotate_enabled"],
        rotate_actions_per_player=env_config["rotate_actions_per_player"],
        neutral_cells_enabled=env_config["neutral_cells_enabled"],
        neutral_density_percent=env_config["neutral_density_percent"],
    )
    scenarios = [scenario]
    
    ai_settings = build_ai_settings(ai_depth_values)
    matchup_count = (len(ai_settings) * (len(ai_settings) + 1)) // 2

    # Print configuration
    print("=== AI-vs-AI Round-Robin Benchmark Configuration ===")
    print(
        f"Game Rules: {scenario_rules_text(scenario)}"
    )
    print(
        f"AI Settings: depths={ai_depth_values}"
    )
    print(
        f"Games per matchup: {args.games} | Algorithm: {args.ai}"
    )
    print(f"Benchmark seed: {benchmark_seed if benchmark_seed is not None else 'not set'}")
    print(f"Unique matchups to run: {matchup_count}")
    print()

    rows = benchmark(
        engine=engine,
        scenarios=scenarios,
        ai_settings=ai_settings,
        games_per_setting=args.games,
        ai_type=ai_type,
        ai_algorithm=args.ai,
        benchmark_seed=benchmark_seed,
    )

    out_path = (root / args.out).resolve()
    write_csv(out_path, rows)
    print(f"\nBenchmark complete! Results saved to: {out_path}")
    
    # Auto-display results
    print("\n=== Displaying Results ===")
    sys.path.insert(0, str(root / "evaluation"))
    from show_latest_results import display_results
    display_results(str(out_path))


if __name__ == "__main__":
    main()
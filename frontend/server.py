#!/usr/bin/env python3
from __future__ import annotations

import atexit
import ctypes
import os
import random
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Dict, Optional, Tuple

from flask import Flask, jsonify, request, send_from_directory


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

ACTION_MAP = {
    "drop": MOVE_DROP,
    "bomb": MOVE_BOMB,
    "extract": MOVE_EXTRACT,
    "anvil": MOVE_ANVIL,
    "rotate_left": MOVE_ROTATE_LEFT,
    "rotate_right": MOVE_ROTATE_RIGHT,
}


def action_requires_column(action: int) -> bool:
    return action in (MOVE_DROP, MOVE_BOMB, MOVE_EXTRACT, MOVE_ANVIL)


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
        self.lib_path = self._resolve_lib_path()
        self.lib = None
        self._engine_seed_api_available = False

    def _resolve_lib_path(self) -> Path:
        if sys.platform.startswith("win"):
            return self.root / "evaluation" / "connectrix_engine.dll"
        if sys.platform == "darwin":
            return self.root / "evaluation" / "connectrix_engine.dylib"
        return self.root / "evaluation" / "connectrix_engine.so"

    def _needs_rebuild(self) -> bool:
        if not self.lib_path.exists():
            return True

        dll_mtime = self.lib_path.stat().st_mtime
        tracked = [
            self.root / "include" / "game.h",
            self.root / "src" / "game_internal.h",
            self.root / "src" / "game_core.c",
            self.root / "src" / "game_actions.c",
            self.root / "src" / "game_rules.c",
            self.root / "src" / "game_ai.c",
        ]
        return any(p.exists() and p.stat().st_mtime > dll_mtime for p in tracked)

    def _build_lib(self) -> None:
        gcc = "gcc"
        if sys.platform.startswith("win"):
            mingw = Path(r"C:\msys64\mingw64\bin\gcc.exe")
            if mingw.exists():
                gcc = str(mingw)

        sources = [
            "src/game_core.c",
            "src/game_actions.c",
            "src/game_rules.c",
            "src/game_ai.c",
        ]

        cmd = [gcc, "-shared", "-O2", "-Iinclude", "-Isrc", *sources, "-o", str(self.lib_path)]
        subprocess.run(cmd, cwd=self.root, check=True)

    def load(self) -> None:
        if self._needs_rebuild():
            self._build_lib()

        self.lib = ctypes.CDLL(str(self.lib_path))
        self._bind()

    def _bind(self) -> None:
        assert self.lib is not None

        try:
            self.lib.game_set_random_seed.argtypes = [ctypes.c_uint]
            self.lib.game_set_random_seed.restype = None
            self._engine_seed_api_available = True
        except AttributeError:
            # Backward compatibility with older engine builds.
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

    def set_random_seed(self, seed: int) -> None:
        assert self.lib is not None
        if self._engine_seed_api_available:
            self.lib.game_set_random_seed(ctypes.c_uint(seed))
            return

        # Fallback for older DLLs: seed process C runtime rand().
        if os.name == "nt":
            c_runtime = ctypes.CDLL("msvcrt")
        else:
            c_runtime = ctypes.CDLL(None)
        c_runtime.srand(ctypes.c_uint(seed))


class GameService:
    def __init__(self, engine: Engine) -> None:
        self.engine = engine
        self.game: Optional[Game] = None
        self.ai_cfg: Optional[AiConfig] = None
        self.last_ai_move: Optional[Dict] = None
        self.lock = threading.Lock()

    def close(self) -> None:
        with self.lock:
            if self.game is not None:
                self.engine.lib.free_game(ctypes.byref(self.game))
                self.game = None

    def _board_get(self, game: Game, row: int, col: int) -> int:
        idx = row * game.config.cols + col
        return int(game.board[idx])

    def _neutral_get(self, game: Game, row: int, col: int) -> int:
        idx = row * game.config.cols + col
        return int(game.neutral_cells[idx])

    def _apply_action(self, game: Game, player: int, action: int, col: int) -> bool:
        game.current_player = player
        if action == MOVE_DROP:
            return self.engine.lib.drop_piece(ctypes.byref(game), col) >= 0
        if action == MOVE_BOMB:
            return self.engine.lib.drop_bomb(ctypes.byref(game), col) >= 0
        if action == MOVE_EXTRACT:
            return self.engine.lib.extract_token_from_column(ctypes.byref(game), col) >= 0
        if action == MOVE_ANVIL:
            return self.engine.lib.drop_anvil(ctypes.byref(game), col) >= 0
        if action == MOVE_ROTATE_LEFT:
            return self.engine.lib.rotate_board_left(ctypes.byref(game)) >= 0
        if action == MOVE_ROTATE_RIGHT:
            return self.engine.lib.rotate_board_right(ctypes.byref(game)) >= 0
        return False

    def _serialize(self, game: Game) -> Dict:
        rows = int(game.config.rows)
        cols = int(game.config.cols)

        board = []
        neutral = []
        for r in range(rows):
            b_row = []
            n_row = []
            for c in range(cols):
                b_row.append(self._board_get(game, r, c))
                n_row.append(self._neutral_get(game, r, c))
            board.append(b_row)
            neutral.append(n_row)

        winner = int(self.engine.lib.check_winner(ctypes.byref(game)))
        is_draw = winner == 0 and int(self.engine.lib.is_full(ctypes.byref(game))) == 1

        return {
            "rows": rows,
            "cols": cols,
            "current_player": int(game.current_player),
            "winner": winner,
            "is_draw": is_draw,
            "board": board,
            "neutral": neutral,
            "last_ai_move": self.last_ai_move,
            "resources": {
                "p1": {
                    "bombs": int(game.bombs_remaining[PLAYER_ONE]),
                    "extracts": int(game.extracts_remaining[PLAYER_ONE]),
                    "anvils": int(game.anvils_remaining[PLAYER_ONE]),
                    "rotates": int(game.rotates_remaining[PLAYER_ONE]),
                },
                "p2": {
                    "bombs": int(game.bombs_remaining[PLAYER_TWO]),
                    "extracts": int(game.extracts_remaining[PLAYER_TWO]),
                    "anvils": int(game.anvils_remaining[PLAYER_TWO]),
                    "rotates": int(game.rotates_remaining[PLAYER_TWO]),
                },
            },
        }

    def _apply_ai_turn_if_needed(self, game: Game) -> None:
        if self.ai_cfg is None:
            return

        winner = int(self.engine.lib.check_winner(ctypes.byref(game)))
        if winner != 0 or int(self.engine.lib.is_full(ctypes.byref(game))) == 1:
            return

        if int(game.current_player) != PLAYER_TWO:
            return

        code = self.engine.lib.get_ai_move(ctypes.byref(game), ctypes.byref(self.ai_cfg))
        if code < 0:
            return

        action = int(self.engine.lib.decode_move_action(ctypes.byref(game), code))
        col = int(self.engine.lib.decode_move_column(ctypes.byref(game), code))
        if action < 0 or col < 0:
            return

        action_label = {
            MOVE_DROP: "drop",
            MOVE_BOMB: "bomb",
            MOVE_EXTRACT: "extract",
            MOVE_ANVIL: "anvil",
            MOVE_ROTATE_LEFT: "rotate_left",
            MOVE_ROTATE_RIGHT: "rotate_right",
        }.get(action, "unknown")

        ok = self._apply_action(game, PLAYER_TWO, action, col)
        if not ok:
            return

        self.last_ai_move = {
            "action": action_label,
            "column": col,
        }

        winner = int(self.engine.lib.check_winner(ctypes.byref(game)))
        if winner == 0 and int(self.engine.lib.is_full(ctypes.byref(game))) == 0:
            game.current_player = PLAYER_ONE

    def new_game(self, cfg_json: Dict) -> Dict:
        with self.lock:
            if self.game is not None:
                self.engine.lib.free_game(ctypes.byref(self.game))
                self.game = None

            self.last_ai_move = None

            cfg = GameConfig(
                rows=int(cfg_json.get("rows", 7)),
                cols=int(cfg_json.get("cols", 7)),
                connect_n=int(cfg_json.get("connect_n", 4)),
                ai_type=int(cfg_json.get("ai_type", MINIMAX_ALPHA_BETA)),
                ai_search_depth=int(cfg_json.get("ai_search_depth", 4)),
                bombs_enabled=int(cfg_json.get("bombs_enabled", 0)),
                max_bombs_per_player=int(cfg_json.get("max_bombs_per_player", 2)),
                bomb_radius=int(cfg_json.get("bomb_radius", 1)),
                neutral_cells_enabled=int(cfg_json.get("neutral_cells_enabled", 0)),
                neutral_density_percent=int(cfg_json.get("neutral_density_percent", 10)),
                extract_enabled=int(cfg_json.get("extract_enabled", 0)),
                extract_actions_per_player=int(cfg_json.get("extract_actions_per_player", 2)),
                anvil_enabled=int(cfg_json.get("anvil_enabled", 0)),
                anvil_actions_per_player=int(cfg_json.get("anvil_actions_per_player", 1)),
                rotate_enabled=int(cfg_json.get("rotate_enabled", 0)),
                rotate_actions_per_player=int(cfg_json.get("rotate_actions_per_player", 1)),
            )

            game = Game()
            rc = self.engine.lib.init_game(ctypes.byref(game), ctypes.byref(cfg))
            if rc != 0:
                raise ValueError("init_game failed. Please check config ranges.")

            self.ai_cfg = AiConfig(
                type=cfg.ai_type,
                search_depth=cfg.ai_search_depth,
            )

            game.current_player = random.choice([PLAYER_ONE, PLAYER_TWO])
            self.game = game

            self._apply_ai_turn_if_needed(game)
            return self._serialize(game)

    def state(self) -> Optional[Dict]:
        with self.lock:
            if self.game is None:
                return None
            return self._serialize(self.game)

    def player_action(self, action_name: str, col: int) -> Dict:
        action = ACTION_MAP.get(action_name)
        if action is None:
            raise ValueError("Unknown action.")

        with self.lock:
            if self.game is None:
                raise ValueError("No active game. Start a game first.")

            game = self.game
            if int(game.current_player) != PLAYER_ONE:
                raise ValueError("Not your turn.")

            if action_requires_column(action) and (col < 0 or col >= int(game.config.cols)):
                raise ValueError("Column out of range.")

            ok = self._apply_action(game, PLAYER_ONE, action, col)
            if not ok:
                raise ValueError("Illegal move for selected action/column.")

            winner = int(self.engine.lib.check_winner(ctypes.byref(game)))
            if winner == 0 and int(self.engine.lib.is_full(ctypes.byref(game))) == 0:
                game.current_player = PLAYER_TWO
                self._apply_ai_turn_if_needed(game)

            return self._serialize(game)

    def player_action_only(self, action_name: str, col: int) -> Dict:
        action = ACTION_MAP.get(action_name)
        if action is None:
            raise ValueError("Unknown action.")

        with self.lock:
            if self.game is None:
                raise ValueError("No active game. Start a game first.")

            game = self.game
            if int(game.current_player) != PLAYER_ONE:
                raise ValueError("Not your turn.")

            if action_requires_column(action) and (col < 0 or col >= int(game.config.cols)):
                raise ValueError("Column out of range.")

            ok = self._apply_action(game, PLAYER_ONE, action, col)
            if not ok:
                raise ValueError("Illegal move for selected action/column.")

            winner = int(self.engine.lib.check_winner(ctypes.byref(game)))
            if winner == 0 and int(self.engine.lib.is_full(ctypes.byref(game))) == 0:
                game.current_player = PLAYER_TWO

            return self._serialize(game)

    def ai_turn(self) -> Dict:
        with self.lock:
            if self.game is None:
                raise ValueError("No active game. Start a game first.")

            game = self.game
            winner = int(self.engine.lib.check_winner(ctypes.byref(game)))
            if winner != 0 or int(self.engine.lib.is_full(ctypes.byref(game))) == 1:
                return self._serialize(game)

            if int(game.current_player) != PLAYER_TWO:
                return self._serialize(game)

            self._apply_ai_turn_if_needed(game)
            return self._serialize(game)


ROOT = Path(__file__).resolve().parents[1]
FRONTEND_DIR = ROOT / "frontend"
ENGINE = Engine(ROOT)
ENGINE.load()
ENGINE.set_random_seed(time.time_ns() & 0xFFFFFFFF)
SERVICE = GameService(ENGINE)
atexit.register(SERVICE.close)

app = Flask(__name__)


def _payload() -> Dict:
    data = request.get_json(silent=True)
    return data if isinstance(data, dict) else {}


@app.get("/")
def index() -> object:
    return send_from_directory(FRONTEND_DIR, "index.html")


@app.get("/styles.css")
def styles() -> object:
    return send_from_directory(FRONTEND_DIR, "styles.css")


@app.get("/app.js")
def app_js() -> object:
    return send_from_directory(FRONTEND_DIR, "app.js")


@app.get("/api/state")
def api_state() -> object:
    return jsonify({"state": SERVICE.state()})


@app.get("/api/game-rules")
def api_game_rules() -> object:
    rules_path = ROOT / "docs" / "GAME_RULES.md"
    if not rules_path.exists():
        return jsonify({"error": "GAME_RULES.md not found"}), 404
    text = rules_path.read_text(encoding="utf-8")
    return jsonify({"content": text})


@app.post("/api/new-game")
def api_new_game() -> object:
    try:
        payload = _payload()
        cfg = payload.get("config", {})
        state = SERVICE.new_game(cfg)
        return jsonify({"state": state})
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    except Exception as exc:
        return jsonify({"error": f"Internal error: {exc}"}), 500


@app.post("/api/action-human")
def api_action_human() -> object:
    try:
        payload = _payload()
        action = str(payload.get("action", "")).strip().lower()
        col = int(payload.get("col", -1))
        state = SERVICE.player_action_only(action, col)
        return jsonify({"state": state})
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    except Exception as exc:
        return jsonify({"error": f"Internal error: {exc}"}), 500


@app.post("/api/ai-turn")
def api_ai_turn() -> object:
    try:
        state = SERVICE.ai_turn()
        return jsonify({"state": state})
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    except Exception as exc:
        return jsonify({"error": f"Internal error: {exc}"}), 500


@app.post("/api/action")
def api_action() -> object:
    try:
        payload = _payload()
        action = str(payload.get("action", "")).strip().lower()
        col = int(payload.get("col", -1))
        state = SERVICE.player_action(action, col)
        return jsonify({"state": state})
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    except Exception as exc:
        return jsonify({"error": f"Internal error: {exc}"}), 500


def main() -> None:
    host = "127.0.0.1"
    port = 8080
    print(f"Frontend server running on http://{host}:{port}")
    app.run(host=host, port=port, debug=False, threaded=True)


if __name__ == "__main__":
    main()
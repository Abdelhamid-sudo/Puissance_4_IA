# Connectrix

Connectrix is a C-based console game in the Connect Four family with configurable board settings, AI play, and optional special rules.
This README gives a quick orientation and startup path.

## Documentation

- Game rules: [docs/GAME_RULES.md](docs/GAME_RULES.md)
- Architecture: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)
- Benchmarking guide: [evaluation/BENCHMARK_GUIDE.md](evaluation/BENCHMARK_GUIDE.md)

## Start Options

You can run Connectrix in two ways:

### Option 1: Quickstart (CLI)

#### Windows (GCC / MinGW)

Build:

```powershell
gcc -Wall -Wextra -O2 -Iinclude -Isrc src/game_core.c src/game_actions.c src/game_rules.c src/game_ai.c src/main.c -o connectrix.exe
```

Run:

```powershell
.\connectrix.exe
```

If `gcc` is not in `PATH`, use the full compiler path:

```powershell
C:\msys64\mingw64\bin\gcc.exe -Wall -Wextra -O2 -Iinclude -Isrc src/game_core.c src/game_actions.c src/game_rules.c src/game_ai.c src/main.c -o connectrix.exe
```

#### Linux / macOS (Makefile)

Build:

```bash
make
```

Run:

```bash
./connectrix
```

### Option 2: Frontend (Browser)

Install frontend Python requirements from project root:

```powershell
pip install -r frontend/requirements.txt
```

Start the Flask frontend server from project root:

```powershell
python frontend/server.py
```

Open the frontend in your browser:

```text
http://127.0.0.1:8080
```
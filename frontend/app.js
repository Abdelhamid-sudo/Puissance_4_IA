const boardEl = document.getElementById("board");
const statusEl = document.getElementById("status");
const turnChipEl = document.getElementById("turnChip");
const bombsCountEl = document.getElementById("bombsCount");
const extractsCountEl = document.getElementById("extractsCount");
const anvilsCountEl = document.getElementById("anvilsCount");
const rotatesCountEl = document.getElementById("rotatesCount");
const aiBombsCountEl = document.getElementById("aiBombsCount");
const aiExtractsCountEl = document.getElementById("aiExtractsCount");
const aiAnvilsCountEl = document.getElementById("aiAnvilsCount");
const aiRotatesCountEl = document.getElementById("aiRotatesCount");
const aiLastMoveEl = document.getElementById("aiLastMove");
const rulesContentEl = document.getElementById("rulesContent");
const actionButtons = Array.from(document.querySelectorAll(".action-btn"));

let gameState = null;
let aiThinking = false;
let moveInFlight = false;
let selectedAction = "drop";

function intVal(id) {
  return Number(document.getElementById(id).value);
}

function boolVal(id) {
  return document.getElementById(id).checked;
}

function configFromForm() {
  return {
    rows: intVal("rows"),
    cols: intVal("cols"),
    connect_n: intVal("connect"),
    ai_type: intVal("aiType"),
    ai_search_depth: intVal("aiDepth"),
    bombs_enabled: boolVal("bombsEnabled") ? 1 : 0,
    max_bombs_per_player: intVal("bombsPerPlayer"),
    bomb_radius: intVal("bombRadius"),
    neutral_cells_enabled: boolVal("neutralEnabled") ? 1 : 0,
    neutral_density_percent: intVal("neutralDensity"),
    extract_enabled: boolVal("extractEnabled") ? 1 : 0,
    extract_actions_per_player: intVal("extractPerPlayer"),
    anvil_enabled: boolVal("anvilEnabled") ? 1 : 0,
    anvil_actions_per_player: intVal("anvilPerPlayer"),
    rotate_enabled: boolVal("rotateEnabled") ? 1 : 0,
    rotate_actions_per_player: intVal("rotatePerPlayer"),
  };
}

function actionRequiresColumn(action) {
  return action === "drop" || action === "bomb" || action === "extract" || action === "anvil";
}

async function api(path, method = "GET", payload = null) {
  const res = await fetch(path, {
    method,
    headers: { "Content-Type": "application/json" },
    body: payload ? JSON.stringify(payload) : null,
  });
  const data = await res.json();
  if (!res.ok) {
    throw new Error(data.error || `HTTP ${res.status}`);
  }
  return data;
}

function renderStatus(state) {
  statusEl.classList.remove("thinking");
  turnChipEl.classList.remove("you", "ai");

  if (!state) {
    statusEl.textContent = "No active game.";
    turnChipEl.textContent = "No game";
    return;
  }

  const turnTxt = state.current_player === 1 ? "Your turn" : "AI turn";
  const winnerTxt = state.winner === 1 ? "You win" : (state.winner === 2 ? "AI wins" : "");
  const drawTxt = state.is_draw ? "Draw" : "";
  const endTxt = winnerTxt || drawTxt;

  if (!endTxt && aiThinking) {
    statusEl.textContent = "AI is thinking...";
    statusEl.classList.add("thinking");
    turnChipEl.textContent = "AI turn";
    turnChipEl.classList.add("ai");
    return;
  }

  if (!endTxt && moveInFlight) {
    statusEl.textContent = "Applying your move...";
    return;
  }

  statusEl.textContent = endTxt
    ? `Game over: ${endTxt}`
    : `${turnTxt}`;

  if (endTxt) {
    turnChipEl.textContent = "Finished";
    return;
  }

  if (state.current_player === 1) {
    turnChipEl.textContent = "Your turn";
    turnChipEl.classList.add("you");
  } else {
    turnChipEl.textContent = "AI turn";
    turnChipEl.classList.add("ai");
  }
}

function renderResources(state) {
  const p1 = state?.resources?.p1;
  const p2 = state?.resources?.p2;

  bombsCountEl.textContent = p1 ? p1.bombs : "0";
  extractsCountEl.textContent = p1 ? p1.extracts : "0";
  anvilsCountEl.textContent = p1 ? p1.anvils : "0";
  rotatesCountEl.textContent = p1 ? p1.rotates : "0";

  aiBombsCountEl.textContent = p2 ? p2.bombs : "0";
  aiExtractsCountEl.textContent = p2 ? p2.extracts : "0";
  aiAnvilsCountEl.textContent = p2 ? p2.anvils : "0";
  aiRotatesCountEl.textContent = p2 ? p2.rotates : "0";
}

function formatAiMove(move) {
  if (!move || !move.action) {
    return "AI move: -";
  }

  const action = move.action;
  if (action === "rotate_left") {
    return "AI move: rotate left";
  }
  if (action === "rotate_right") {
    return "AI move: rotate right";
  }

  const col = Number(move.column) + 1;
  if (action === "drop") {
    return `AI move: drop in column ${col}`;
  }
  if (action === "bomb") {
    return `AI move: bomb in column ${col}`;
  }
  if (action === "extract") {
    return `AI move: extract in column ${col}`;
  }
  if (action === "anvil") {
    return `AI move: anvil in column ${col}`;
  }

  return "AI move: unknown";
}

function updateActionButtons(state) {
  const canInteract = Boolean(state) && !state.winner && !state.is_draw && !moveInFlight && !aiThinking && state.current_player === 1;

  const allowed = {
    drop: canInteract,
    bomb: canInteract && state.resources.p1.bombs > 0,
    extract: canInteract && state.resources.p1.extracts > 0,
    anvil: canInteract && state.resources.p1.anvils > 0,
    rotate_left: canInteract && state.resources.p1.rotates > 0,
    rotate_right: canInteract && state.resources.p1.rotates > 0,
  };

  if (!allowed[selectedAction]) {
    selectedAction = "drop";
  }

  for (const btn of actionButtons) {
    const action = btn.dataset.action;
    btn.classList.toggle("active", action === selectedAction);
    btn.disabled = !allowed[action];
  }
}

function renderBoard(state) {
  boardEl.innerHTML = "";
  if (!state) return;

  const boardBusy = moveInFlight || aiThinking;
  const canPlay = !boardBusy && !state.winner && !state.is_draw && state.current_player === 1;
  boardEl.classList.toggle("busy", boardBusy);

  boardEl.style.gridTemplateColumns = `repeat(${state.cols}, 34px)`;
  for (let r = 0; r < state.rows; r++) {
    for (let c = 0; c < state.cols; c++) {
      const v = state.board[r][c];
      const neutral = state.neutral[r][c] === 1;
      const cell = document.createElement("button");
      cell.className = "cell";
      if (v === 1) cell.classList.add("p1");
      if (v === 2) cell.classList.add("p2");
      if (neutral) cell.classList.add("neutral");

      if (neutral) {
        cell.textContent = "$";
      } else {
        cell.textContent = "";
      }

      cell.title = `Column ${c + 1}`;
      cell.disabled = !canPlay;
      cell.addEventListener("click", () => playColumn(c));
      boardEl.appendChild(cell);
    }
  }
}

function render(state) {
  gameState = state;
  renderStatus(state);
  renderResources(state);
  aiLastMoveEl.textContent = formatAiMove(state?.last_ai_move);
  updateActionButtons(state);
  renderBoard(state);
}

function escapeHtml(text) {
  return text
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/\"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

function renderRulesMarkdown(markdown) {
  if (window.marked && typeof window.marked.parse === "function") {
    rulesContentEl.innerHTML = window.marked.parse(markdown);
    return;
  }

  /* Fallback: keep text readable if CDN is unavailable. */
  rulesContentEl.innerHTML = `<pre class="rules-table">${escapeHtml(markdown)}</pre>`;
}

async function loadGameRules() {
  try {
    const data = await api("/api/game-rules");
    renderRulesMarkdown(data.content || "No rules available.");
  } catch (err) {
    rulesContentEl.textContent = `Could not load rules: ${err.message}`;
  }
}

async function refreshState() {
  try {
    const data = await api("/api/state");
    render(data.state);
  } catch (err) {
    statusEl.textContent = `State error: ${err.message}`;
  }
}

async function playColumn(col) {
  if (!gameState || gameState.winner || gameState.is_draw || moveInFlight || aiThinking) return;
  if (gameState.current_player !== 1) return;

  const action = selectedAction;
  if (!actionRequiresColumn(action)) {
    await playActionNoColumn(action);
    return;
  }

  moveInFlight = true;
  aiThinking = false;
  render(gameState);

  try {
    const playerData = await api("/api/action-human", "POST", { action, col });
    render(playerData.state);

    const stateAfterPlayer = playerData.state;
    const gameEnded = stateAfterPlayer.winner !== 0 || stateAfterPlayer.is_draw;
    const aiTurn = stateAfterPlayer.current_player === 2;

    if (!gameEnded && aiTurn) {
      moveInFlight = false;
      aiThinking = true;
      render(stateAfterPlayer);

      const aiData = await api("/api/ai-turn", "POST", {});
      render(aiData.state);
    }
  } catch (err) {
    statusEl.textContent = `Move error: ${err.message}`;
  } finally {
    moveInFlight = false;
    aiThinking = false;
    render(gameState);
  }
}

async function playActionNoColumn(action) {
  if (!gameState || gameState.winner || gameState.is_draw || moveInFlight || aiThinking) return;
  if (gameState.current_player !== 1) return;

  moveInFlight = true;
  aiThinking = false;
  render(gameState);

  try {
    const playerData = await api("/api/action-human", "POST", { action });
    render(playerData.state);

    const stateAfterPlayer = playerData.state;
    const gameEnded = stateAfterPlayer.winner !== 0 || stateAfterPlayer.is_draw;
    const aiTurn = stateAfterPlayer.current_player === 2;

    if (!gameEnded && aiTurn) {
      moveInFlight = false;
      aiThinking = true;
      render(stateAfterPlayer);

      const aiData = await api("/api/ai-turn", "POST", {});
      render(aiData.state);
    }
  } catch (err) {
    statusEl.textContent = `Move error: ${err.message}`;
  } finally {
    moveInFlight = false;
    aiThinking = false;
    render(gameState);
  }
}

document.getElementById("newGameBtn").addEventListener("click", async () => {
  moveInFlight = false;
  aiThinking = false;
  try {
    const data = await api("/api/new-game", "POST", { config: configFromForm() });
    render(data.state);
  } catch (err) {
    statusEl.textContent = `Start error: ${err.message}`;
  }
});

for (const btn of actionButtons) {
  btn.addEventListener("click", async () => {
    if (btn.disabled) return;
    selectedAction = btn.dataset.action;
    updateActionButtons(gameState);
    if (!actionRequiresColumn(selectedAction)) {
      await playActionNoColumn(selectedAction);
    }
  });
}

refreshState();
loadGameRules();
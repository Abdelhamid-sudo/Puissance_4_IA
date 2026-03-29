#ifndef GAME_H
#define GAME_H

/*
 * Public engine interface.
 * Include this header from application code.
 */

#define EMPTY 0
#define PLAYER_ONE 1
#define PLAYER_TWO 2

#define INF_SCORE 1000000
#define NEUTRAL_CELL 3

typedef struct {
    int rows;
    int cols;
    int connect_n;

    int ai_type;
    int ai_search_depth;

    int bombs_enabled;
    int max_bombs_per_player;
    int bomb_radius;

    int neutral_cells_enabled;
    int neutral_density_percent;

    int extract_enabled;
    int extract_actions_per_player;

    int anvil_enabled;
    int anvil_actions_per_player;

    int rotate_enabled;
    int rotate_actions_per_player;
} GameConfig;

typedef enum {
    MINIMAX = 1,
    MINIMAX_ALPHA_BETA = 2
} AiType;

typedef struct {
    AiType type;
    int search_depth;
} AiConfig;

typedef struct {
    long long nodes_visited;
    long long cutoffs;
} AiSearchStats;

typedef enum {
    MOVE_DROP = 0,
    MOVE_BOMB = 1,
    MOVE_EXTRACT = 2,
    MOVE_ANVIL = 3,
    MOVE_ROTATE_LEFT = 4,
    MOVE_ROTATE_RIGHT = 5
} MoveType;

typedef struct {
    int *board;
    int *neutral_cells;
    int current_player;
    int winner;

    int bombs_remaining[3];
    int extracts_remaining[3];
    int anvils_remaining[3];
    int rotates_remaining[3];

    GameConfig config;
} Game;

// Lifecycle
int init_game(Game *game, const GameConfig *config);
void free_game(Game *game);
void game_set_random_seed(unsigned int seed);

// Actions
int drop_piece(Game *game, int col);
int drop_bomb(Game *game, int col);
int drop_anvil(Game *game, int col);
int rotate_board_left(Game *game);
int rotate_board_right(Game *game);
void explode_bomb(Game *game, int row, int col, int radius);
int extract_token_from_column(Game *game, int col);

// Board state
int check_winner(Game *game);
void print_board(Game *game);
int is_full(Game *game);

// AI
int get_ai_move(Game *game, const AiConfig *config);
int decode_move_action(const Game *game, int move_code);
int decode_move_column(const Game *game, int move_code);
int game_get_last_ai_search_stats(AiSearchStats *out_stats);

#endif
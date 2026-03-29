CC     = gcc
CFLAGS = -Wall -Wextra -O2 -Iinclude -Isrc
TARGET = connectrix
SRCS   = src/game_core.c src/game_actions.c src/game_rules.c src/game_ai.c src/main.c

$(TARGET): $(SRCS) include/game.h src/game_internal.h
	$(CC) $(CFLAGS) -o $(TARGET) $(SRCS)

.PHONY: run clean
run: $(TARGET)
	./$(TARGET)

clean:
	rm -f $(TARGET) $(TARGET).exe
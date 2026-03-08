AGENTS   ?= 20
TABLES   ?= 8
HANDS    ?= 25
TICK_MS  ?= 0
MIX      ?= random=5,basic=5,rl=10
PORT     ?= 8050
LOG      ?= pretty

.DEFAULT_GOAL := help
.PHONY: help install schema seed run dashboard setup

help:
	@printf "\033[1mBlackjack Arena\033[0m\n\n"
	@printf "  \033[36m%-18s\033[0m %s\n" "make install"   "pip install -e ."
	@printf "  \033[36m%-18s\033[0m %s\n" "make schema"    "apply DB schema (idempotent)"
	@printf "  \033[36m%-18s\033[0m %s\n" "make seed"      "seed agents into DB"
	@printf "  \033[36m%-18s\033[0m %s\n" "make run"       "start the arena loop"
	@printf "  \033[36m%-18s\033[0m %s\n" "make dashboard" "start the web dashboard"
	@printf "  \033[36m%-18s\033[0m %s\n" "make setup"     "install + schema + seed"
	@printf "\n\033[1mOverrides\033[0m (e.g. make run AGENTS=25 TABLES=10 LOG=json)\n\n"
	@printf "  AGENTS=$(AGENTS)   TABLES=$(TABLES)   HANDS=$(HANDS)   TICK_MS=$(TICK_MS)\n"
	@printf "  MIX=\"$(MIX)\"\n"
	@printf "  PORT=$(PORT)   LOG=$(LOG)   (pretty|json)\n"

install:
	pip install -e .

schema:
	python -m blackjack_arena.cli apply-schema

seed:
	python -m blackjack_arena.cli seed --agents $(AGENTS) --mix "$(MIX)"

run:
	python -m blackjack_arena.cli run \
		--agents $(AGENTS) \
		--tables $(TABLES) \
		--hands-per-match $(HANDS) \
		--tick-ms $(TICK_MS) \
		--log-format $(LOG)

dashboard:
	python -m blackjack_arena.cli dashboard --port $(PORT) --log-format $(LOG)

setup: install schema seed

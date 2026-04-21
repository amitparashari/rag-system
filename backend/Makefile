COMPOSE         = docker compose -f docker-compose.yml
COMPOSE_OPT     = docker compose -f docker-compose.optimized.yml

# ── Build ──────────────────────────────────────────────────────────────────────

build:
	$(COMPOSE) build

build-optimized:
	$(COMPOSE_OPT) build

# ── Start / Stop ───────────────────────────────────────────────────────────────

up:
	$(COMPOSE) up -d

up-optimized:
	$(COMPOSE_OPT) up -d

down:
	$(COMPOSE) down

down-optimized:
	$(COMPOSE_OPT) down

# ── API only (postgres/redis/elasticsearch already running) ────────────────────

api:
	$(COMPOSE) up -d --build api

api-optimized:
	$(COMPOSE_OPT) up -d --build api

# ── Logs ──────────────────────────────────────────────────────────────────────

logs:
	$(COMPOSE) logs -f api

logs-worker:
	$(COMPOSE) logs -f worker

logs-all:
	$(COMPOSE) logs -f

# ── Status ────────────────────────────────────────────────────────────────────

ps:
	$(COMPOSE) ps

# ── Shell ─────────────────────────────────────────────────────────────────────

shell:
	$(COMPOSE) exec api bash

shell-optimized:
	$(COMPOSE_OPT) exec api bash

# ── Cleanup ───────────────────────────────────────────────────────────────────

clean:
	$(COMPOSE) down --volumes --remove-orphans

clean-optimized:
	$(COMPOSE_OPT) down --volumes --remove-orphans

prune:
	docker image prune -f
	docker container prune -f

# ── Rebuild from scratch ──────────────────────────────────────────────────────

rebuild:
	$(COMPOSE) down
	$(COMPOSE) build --no-cache
	$(COMPOSE) up -d

rebuild-optimized:
	$(COMPOSE_OPT) down
	$(COMPOSE_OPT) build --no-cache
	$(COMPOSE_OPT) up -d

.PHONY: build build-optimized up up-optimized down down-optimized \
        api api-optimized logs logs-worker logs-all ps \
        shell shell-optimized clean clean-optimized prune \
        rebuild rebuild-optimized

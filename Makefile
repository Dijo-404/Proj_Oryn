.PHONY: build configure-b2-notifications down live-b2-check live-b2-notifications-check live-genblaze-b2 logs ps test up

build:
	docker compose build

up:
	docker compose up -d --build --wait

down:
	docker compose down

logs:
	docker compose logs --tail=200

ps:
	docker compose ps

test:
	uv run --project packages/contracts pytest packages/contracts/tests
	uv run --project packages/platform_py pytest packages/platform_py/tests -m "not integration"
	uv run --project services/edge pytest services/edge/tests
	uv run --project services/workflow pytest services/workflow/tests
	uv run --project services/generation --extra test pytest services/generation/tests/unit
	uv run --project services/assembly --extra test pytest services/assembly/tests
	cd services/provenance && uv run --extra dev pytest
	cd services/delivery && uv run --extra dev pytest
	cd apps/dashboard && npm run lint && npm run typecheck && npm run test

live-genblaze-b2:
	uv run --project services/generation python scripts/live_genblaze_b2_smoke.py

live-b2-check:
	uv run --project services/delivery python scripts/live_b2_object_lock_check.py

live-b2-notifications-check:
	uv run --project services/delivery python scripts/configure_b2_notifications.py

configure-b2-notifications:
	uv run --project services/delivery python scripts/configure_b2_notifications.py --apply

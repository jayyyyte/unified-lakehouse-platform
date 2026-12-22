#!/usr/bin/env bash
set -euo pipefail

# The GitHub-hosted job starts with fresh databases and Kafka offsets.
compose=(docker compose -f docker/compose.yaml)
"${compose[@]}" up -d --wait --wait-timeout 240 mysql postgres kafka-connect
"${compose[@]}" exec -T mysql mysql -ucdc -pcdcpw ecommerce_tx -e \
  "INSERT INTO orders (user_id, total_amount, region) VALUES (42, 1.00, 'ci-snapshot')"
"${compose[@]}" exec -T postgres psql -v ON_ERROR_STOP=1 -U cdc -d ecommerce_md -c \
  "INSERT INTO categories (name) VALUES ('ci-snapshot')"
python mosaic.py connectors

snapshot() {
  "${compose[@]}" exec -T kafka /opt/kafka/bin/kafka-console-consumer.sh \
    --bootstrap-server localhost:9092 --topic "$1" --from-beginning \
    --max-messages 1 --timeout-ms 90000 |
    jq -e --arg field "$2" '.op == "r" and .after[$field] == "ci-snapshot"'
}

snapshot mosaic.mysql.ecommerce_tx.orders region
snapshot mosaic.postgres.public.categories name

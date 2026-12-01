#!/bin/bash
# Runs as root on the EC2 instance (Amazon Linux 2023): at first boot from user data, and again on every
# redeploy through SSM Run Command. Idempotent.
#   server_setup.sh <bundle-bucket> <bundle-key> <ssm-parameter-prefix> <region>
set -euo pipefail
BUCKET="$1"; KEY="$2"; PREFIX="$3"; REGION="$4"
APP=/opt/planner
NEO4J_IMAGE="neo4j:5@sha256:d9cfe82983d27f5a75b3aaae8f316d04f9a698a3b7f6103a508f7caf8362f255"
mkdir -p "$APP"
echo "== $(date -Is) deploying s3://$BUCKET/$KEY"

# --- Docker + swap (a t3.medium needs headroom while pip builds the image) ---------------------------
if ! command -v docker >/dev/null 2>&1; then
  dnf install -y docker
  systemctl enable --now docker
fi
if [ ! -f /swapfile ]; then
  dd if=/dev/zero of=/swapfile bs=1M count=2048 status=none
  chmod 600 /swapfile && mkswap /swapfile >/dev/null && swapon /swapfile
  echo '/swapfile swap swap defaults 0 0' >> /etc/fstab
fi

# --- configuration from SSM Parameter Store (secrets never live in user data or the image) -----------
param() { aws ssm get-parameter --region "$REGION" --with-decryption --name "$PREFIX/$1" --query Parameter.Value --output text; }
umask 077
cat > "$APP/app.env" <<EOF
P1_LLM_PROVIDER=bedrock
P1_AWS_USE_ROLE=1
AWS_REGION=$REGION
AWS_DEFAULT_REGION=$REGION
P1_BEDROCK_MODEL=$(param bedrock-model)
P1_BLOCKED_MODELS=$(param blocked-models)
P1_ACCESS_CODE=$(param access-code)
P1_ORIGIN_SECRET=$(param origin-secret)
P1_NEO4J_URL=bolt://neo4j:7687
P1_NEO4J_PASSWORD=$(param neo4j-password)
P1_USE_NEO4J=1
EOF
umask 022

# --- code bundle ---------------------------------------------------------------------------------------
aws s3 cp --region "$REGION" "s3://$BUCKET/$KEY" /tmp/bundle.tgz --only-show-errors
rm -rf "$APP/src" && mkdir -p "$APP/src" && tar -xzf /tmp/bundle.tgz -C "$APP/src"

# --- containers ----------------------------------------------------------------------------------------
docker network inspect planner-net >/dev/null 2>&1 || docker network create planner-net >/dev/null
if ! docker ps -a --format '{{.Names}}' | grep -qx neo4j; then
  docker run -d --name neo4j --network planner-net --restart always \
    -e NEO4J_AUTH="neo4j/$(grep '^P1_NEO4J_PASSWORD=' "$APP/app.env" | cut -d= -f2-)" \
    -e NEO4J_PLUGINS='["apoc", "graph-data-science"]' \
    -e NEO4J_server_memory_heap_max__size=1G -e NEO4J_server_memory_pagecache_size=512M \
    -v neo4j_data:/data "$NEO4J_IMAGE"
fi
DOCKER_BUILDKIT=0 docker build -q -t migration-planner:latest "$APP/src"
docker rm -f planner >/dev/null 2>&1 || true
docker run -d --name planner --network planner-net --restart always -p 80:8000 \
  --env-file "$APP/app.env" -v planner_runs:/app/runs migration-planner:latest
docker image prune -f >/dev/null || true

for i in $(seq 1 60); do
  if curl -fs http://127.0.0.1/api/health >/dev/null 2>&1; then echo "== app healthy"; exit 0; fi
  sleep 3
done
echo "== app did not become healthy"; docker logs --tail 80 planner; exit 1

#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")"

echo
echo "========================================"
echo "       AGENT FARM - Installation"
echo "========================================"
echo

for cmd in docker python3 curl jq; do
    command -v "$cmd" >/dev/null || {
        echo "Missing dependency: $cmd"
        exit 1
    }
done

docker compose version
docker info >/dev/null

if [[ -e .env || -e compose.override.yaml ]]; then
    echo "Existing configuration detected."
    echo "Installation stopped to protect your settings."
    exit 1
fi

echo "Select inference backend:"
echo "  1. CPU"
echo "  2. AMD ROCm"
echo "  3. NVIDIA CUDA"
echo

read -rp "Backend [1]: " backend

case "${backend:-1}" in
    1) gpu_file="" ;;
    2) gpu_file="compose.amd.yaml" ;;
    3) gpu_file="compose.nvidia.yaml" ;;
    *) echo "Invalid backend"; exit 1 ;;
esac

echo
echo "Select default model:"
echo "  1. Qwen3 8B"
echo "  2. Gemma4 12B"
echo "  3. GPT-OSS 20B"
echo "  4. Custom model"
echo

read -rp "Model [1]: " choice

case "${choice:-1}" in
    1) model="qwen3:8b" ;;
    2) model="gemma4:12b" ;;
    3) model="gpt-oss:20b" ;;
    4) read -rp "Ollama model name: " model ;;
    *) echo "Invalid model"; exit 1 ;;
esac

[[ "$model" =~ ^[a-zA-Z0-9][a-zA-Z0-9._:/-]*$ ]] || {
    echo "Invalid model name"
    exit 1
}

umask 077

password=$(python3 -c 'import secrets; print(secrets.token_hex(32))')

cat > .env <<ENV
FARM_PASSWORD=$password
FARM_MODEL=$model
FARM_BIND=127.0.0.1
FARM_PORT=8081
ENV

if [[ -n "$gpu_file" ]]; then
    cp "$gpu_file" compose.override.yaml
fi

echo "Validating configuration..."
docker compose config --quiet

echo "Starting Ollama..."
docker compose up -d ollama

for i in $(seq 1 60); do
    if docker compose exec -T ollama ollama list >/dev/null 2>&1; then
        break
    fi
    sleep 2
done

docker compose exec -T ollama ollama list >/dev/null

echo "Downloading $model..."
docker compose exec -T ollama ollama pull "$model"

echo "Building Agent Farm..."
docker compose up -d --build --wait

echo "Running tests..."
docker compose exec -T api python -m unittest -v

echo
echo "========================================"
echo "       Installation complete!"
echo "========================================"
echo
echo "Dashboard: http://127.0.0.1:8081"
echo "API docs:  http://127.0.0.1:8081/docs"
echo "Model:     $model"
echo
echo "Run bash demo.sh to test inference."

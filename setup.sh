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

if [[ -e .env || -e compose.override.yaml || -e compose.override.yml ]]; then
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

# Separate host ports allow a disposable installation beside an existing farm.
port=${FARM_PORT:-8081}
ollama_port=${FARM_OLLAMA_PORT:-11434}
for value in "$port" "$ollama_port"; do
    if [[ ! "$value" =~ ^[1-9][0-9]{0,4}$ ]] || (( value > 65535 )); then
        echo "Invalid host port: $value"
        exit 1
    fi
done
if [[ "$port" == "$ollama_port" ]]; then
    echo "Dashboard and Ollama need different host ports."
    exit 1
fi
memory_dir=${AGENT_FARM_MEMORY_DIR:-}
if [[ -n "$memory_dir" && ( "$memory_dir" != /* || "$memory_dir" == *"'"* || "$memory_dir" == *$'\n'* || "$memory_dir" == *$'\r'* ) ]]; then
    echo "AGENT_FARM_MEMORY_DIR must be an absolute path without quotes or newlines."
    exit 1
fi

umask 077

password=$(python3 -c 'import secrets; print(secrets.token_hex(32))')

cat > .env <<ENV
FARM_PASSWORD=$password
FARM_MODEL=$model
FARM_BIND=127.0.0.1
FARM_PORT=$port
FARM_OLLAMA_PORT=$ollama_port
ENV
if [[ -n "$memory_dir" ]]; then
    printf "AGENT_FARM_MEMORY_DIR='%s'\n" "$memory_dir" >> .env
fi

# Keep generated settings and volumes on failure so a download/build can be retried.
trap 'echo "Installation did not complete. Configuration and data were preserved. Inspect docker compose ps/logs; retry the failed step, then bash verify-install.sh." >&2' ERR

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

echo "Verifying the running installation..."
bash verify-install.sh

echo
echo "========================================"
echo "       Installation complete!"
echo "========================================"
echo
echo "Dashboard: http://127.0.0.1:$port"
echo "API docs:  http://127.0.0.1:$port/docs"
echo "Model:     $model"
echo
echo "Run FARM_URL=http://127.0.0.1:$port bash demo.sh to test inference."

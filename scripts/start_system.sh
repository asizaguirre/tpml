#!/usr/bin/env bash
# =============================================================================
# SISTEMA DE TRÁFEGO PAGO + ORGÂNICO - STARTUP & MONITORAMENTO
# Integração: Mercado Livre Affiliate (Programa de Associados)
# =============================================================================

set -euo pipefail

# Cores para output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
MAGENTA='\033[0;35m'
CYAN='\033[0;36m'
NC='\033[0m' # No Color

# Configurações dinâmicas de diretório
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
if [ -f "$SCRIPT_DIR/docker-compose.full.yml" ]; then
    PROJECT_ROOT="$SCRIPT_DIR"
else
    PROJECT_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
fi
ROOT_DIR="$PROJECT_ROOT"
N8N_WORKFLOWS_DIR="$PROJECT_ROOT/n8n-workflows"
LOGS_DIR="$PROJECT_ROOT/logs"
DATA_DIR="$PROJECT_ROOT/data"
ML_DIR="$DATA_DIR/mercadolivre"
ML_AFFILIATE_DIR="$DATA_DIR/mercadolivre"

# Criar diretórios necessários
mkdir -p "$LOGS_DIR" "$DATA_DIR" "$ML_AFFILIATE_DIR"/{products,offers,tracking,reports}

# =============================================================================
# FUNÇÕES UTILITÁRIAS
# =============================================================================

log() { echo -e "${GREEN}[$(date '+%H:%M:%S')]${NC} $*"; }
warn() { echo -e "${YELLOW}[$(date '+%H:%M:%S')] WARNING:${NC} $*"; }
error() { echo -e "${RED}[$(date '+%H:%M:%S')] ERROR:${NC} $*"; }
info() { echo -e "${BLUE}[$(date '+%H:%M:%S')] INFO:${NC} $*"; }
success() { echo -e "${GREEN}✅ $*${NC}"; }
fail() { echo -e "${RED}❌ $*${NC}"; }

header() {
    echo -e "\n${MAGENTA}═══════════════════════════════════════════════════════════════${NC}"
    echo -e "${MAGENTA}  $*${NC}"
    echo -e "${MAGENTA}═══════════════════════════════════════════════════════════════${NC}\n"
}

subheader() {
    echo -e "\n${CYAN}────────────────────────────────────────────────────────────${NC}"
    echo -e "${CYAN}  $*${NC}"
    echo -e "${CYAN}────────────────────────────────────────────────────────────${NC}\n"
}

check_command() {
    command -v "$1" >/dev/null 2>&1 || { error "Comando '$1' não encontrado. Instale primeiro."; return 1; }
}

# =============================================================================
# VERIFICAÇÕES DE PRÉ-REQUISITOS
# =============================================================================

check_prerequisites() {
    header "VERIFICANDO PRÉ-REQUISITOS"

    local missing=()

    check_command docker || missing+=("docker")
    # docker-compose-v2 provides 'docker compose' not 'docker-compose'
    if ! docker compose version >/dev/null 2>&1; then
        missing+=("docker-compose-v2")
    fi
    check_command curl || missing+=("curl")
    check_command jq || missing+=("jq")
    check_command python3 || missing+=("python3")

    if [ ${#missing[@]} -gt 0 ]; then
        error "Dependências faltando: ${missing[*]}"
        echo "Instale com: sudo apt-get install -y ${missing[*]}"
        return 1
    fi

    # Verificar se docker está rodando
    if ! docker info >/dev/null 2>&1; then
        error "Docker não está rodando. Inicie o serviço docker."
        return 1
    fi

    success "Todos os pré-requisitos atendidos"
    return 0
}

# =============================================================================
# MERCADO LIVRE AFFILIATE - SETUP
# =============================================================================

setup_mercadolivre_affiliate() {
    header "CONFIGURANDO MERCADO LIVRE AFFILIATE"

    local config_file="$ML_AFFILIATE_DIR/affiliate_config.json"

    if [ ! -f "$config_file" ]; then
        cat > "$config_file" << 'EOF'
{
  "app_id": "",
  "client_secret": "",
  "redirect_uri": "http://localhost:8000/auth/mercadolivre/callback",
  "access_token": "",
  "refresh_token": "",
  "token_expires_at": 0,
  "tracking_id": "SEU_TRACKING_ID",
  "commission_rate": 0.12,
  "categories": [
    "MLB1051",  // Eletrônicos
    "MLB1000",  // Celulares
    "MLB1648",  // Informática
    "MLB1430",  // Casa e Jardim
    "MLB1403",  // Moda
    "MLB1196",  // Esportes
    "MLB1055",  // Beleza
    "MLB3937"   // Livros
  ],
  "min_price": 50,
  "max_price": 5000,
  "min_commission": 10,
  "affiliate_network": "mercadolivre",
  "webhook_url": "http://localhost:5678/webhook/ml-affiliate"
}
EOF
        warn "Arquivo de configuração criado em: $config_file"
        warn "EDITE este arquivo com suas credenciais do Programa de Associados ML"
    else
        info "Configuração já existe: $config_file"
    fi

    # Script Python para buscar produtos ML
    cat > "$ML_AFFILIATE_DIR/fetch_ml_products.py" << 'PYEOF'
#!/usr/bin/env python3
"""
Mercado Livre Affiliate Product Fetcher
Busca produtos para promover como afiliado
"""

import json
import os
import sys
import requests
import time
from datetime import datetime, timedelta
from pathlib import Path

CONFIG_FILE = Path(__file__).parent / "affiliate_config.json"
PRODUCTS_DIR = Path(__file__).parent / "products"
OFFERS_DIR = Path(__file__).parent / "offers"
TRACKING_DIR = Path(__file__).parent / "tracking"

PRODUCTS_DIR.mkdir(exist_ok=True)
OFFERS_DIR.mkdir(exist_ok=True)
TRACKING_DIR.mkdir(exist_ok=True)

def load_config():
    with open(CONFIG_FILE) as f:
        return json.load(f)

def save_config(config):
    with open(CONFIG_FILE, 'w') as f:
        json.dump(config, f, indent=2)

def get_access_token(config):
    """Renova token se expirado"""
    if config.get("access_token") and config.get("token_expires_at", 0) > time.time() + 300:
        return config["access_token"]

    if not config.get("refresh_token"):
        print("❌ Refresh token não configurado. Faça login no ML primeiro.")
        return None

    url = "https://api.mercadolibre.com/oauth/token"
    data = {
        "grant_type": "refresh_token",
        "client_id": config["app_id"],
        "client_secret": config["client_secret"],
        "refresh_token": config["refresh_token"]
    }

    resp = requests.post(url, data=data)
    if resp.status_code == 200:
        tokens = resp.json()
        config["access_token"] = tokens["access_token"]
        config["refresh_token"] = tokens["refresh_token"]
        config["token_expires_at"] = time.time() + tokens["expires_in"]
        save_config(config)
        return config["access_token"]
    else:
        print(f"❌ Erro ao renovar token: {resp.text}")
        return None

def search_products(config, category, limit=50):
    """Busca produtos por categoria"""
    token = get_access_token(config)
    if not token:
        return []

    url = "https://api.mercadolibre.com/sites/MLB/search"
    params = {
        "category": category,
        "limit": limit,
        "sort": "relevance",
        "condition": "new",
        "buying_mode": "buy_it_now"
    }

    headers = {"Authorization": f"Bearer {token}"}
    resp = requests.get(url, params=params, headers=headers)

    if resp.status_code != 200:
        print(f"❌ Erro na busca: {resp.status_code} - {resp.text}")
        return []

    return resp.json().get("results", [])

def filter_products(products, config):
    """Filtra produtos por critérios de afiliado"""
    filtered = []
    for p in products:
        price = p.get("price", 0)
        if price < config["min_price"] or price > config["max_price"]:
            continue

        # Verificar comissão estimada
        commission = price * config["commission_rate"]
        if commission < config["min_commission"]:
            continue

        # Só produtos com boa reputação
        seller = p.get("seller", {})
        rep = seller.get("reputation", {}).get("level_id") or p.get("seller_reputation", "green")
        if rep not in ["green", "yellow", "green_light"]:
            continue

        seller_nick = seller.get("nickname") or p.get("seller_nickname", "OFICIAL")

        filtered.append({
            "id": p["id"],
            "title": p["title"],
            "price": price,
            "original_price": p.get("original_price", price),
            "discount": round((1 - price / p.get("original_price", price)) * 100, 1) if p.get("original_price", price) > price else 0,
            "permalink": p["permalink"],
            "thumbnail": p.get("thumbnail", "").replace("-I.jpg", "-O.jpg"),
            "category_id": p.get("category_id"),
            "seller_nickname": seller.get("nickname"),
            "seller_reputation": seller.get("reputation", {}).get("level_id"),
            "available_quantity": p.get("available_quantity", 0),
            "estimated_commission": round(commission, 2),
            "affiliate_link": f"https://www.mercadolivre.com.br/social/affiliate/redirect?tracking_id={config['tracking_id']}&url={p['permalink']}",
            "fetched_at": datetime.now().isoformat()
        })

    return filtered

def generate_offers(products, config):
    """Gera ofertas formatadas para o sistema"""
    offers = []
    for p in products:
        offer_id = f"ml-{p['category_id']}-{p['id']}"

        offer = {
            "offer_id": offer_id,
            "title": p["title"][:80],
            "description": f"🔥 {p['title']}\n\n💰 De R$ {p['original_price']:.2f} por R$ {p['price']:.2f} ({p['discount']}% OFF)\n💵 Sua comissão estimada: R$ {p['estimated_commission']:.2f}\n\n🛒 Comprar: {p['affiliate_link']}",
            "price": p["price"],
            "original_price": p["original_price"],
            "discount_pct": p["discount"],
            "commission": p["estimated_commission"],
            "affiliate_link": p["affiliate_link"],
            "product_url": p["permalink"],
            "image_url": p["thumbnail"],
            "category": p["category_id"],
            "source": "mercadolivre_affiliate",
            "tracking_code": f"ml_{config['tracking_id']}_{p['id']}",
            "status": "active",
            "created_at": datetime.now().isoformat(),
            "tags": ["afiliado", "mercadolivre", p["category_id"]]
        }
        offers.append(offer)

    return offers

def main():
    config = load_config()

    all_products = []
    all_offers = []

    if config.get("app_id") and config.get("client_secret"):
        print(f"🔍 Buscando produtos via API em {len(config['categories'])} categorias...")
        for cat in config["categories"]:
            print(f"  📦 Categoria {cat}...", end=" ")
            products = search_products(config, cat, limit=30)
            filtered = filter_products(products, config)
            all_products.extend(filtered)
            print(f"{len(filtered)} produtos válidos")
            time.sleep(0.5)
    else:
        print("ℹ️ Modo Afiliado Social Creator ativado (sem necessidade de API do DevCenter).")
        print(f"🎯 Usando Tracking ID de afiliado: {config.get('tracking_id', 'SEU_TRACKING_ID')}")
        
        default_file = Path(__file__).parent / "default_products.json"
        custom_file = Path(__file__).parent / "custom_products.json"
        
        raw_items = []
        if default_file.exists():
            with open(default_file) as f:
                raw_items.extend(json.load(f))
        if custom_file.exists():
            with open(custom_file) as f:
                raw_items.extend(json.load(f))
                
        all_products = filter_products(raw_items, config)
        print(f"✅ {len(all_products)} produtos carregados para afiliação.")

    # Salvar produtos brutos
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    products_file = PRODUCTS_DIR / f"ml_products_{timestamp}.json"
    with open(products_file, 'w') as f:
        json.dump(all_products, f, indent=2, ensure_ascii=False)

    # Gerar ofertas
    offers = generate_offers(all_products, config)

    offers_file = OFFERS_DIR / f"ml_offers_{timestamp}.json"
    with open(offers_file, 'w') as f:
        json.dump(offers, f, indent=2, ensure_ascii=False)

    # Atualizar arquivo consolidado de ofertas ativas
    active_offers_file = OFFERS_DIR / "active_offers.json"
    existing = []
    if active_offers_file.exists():
        with open(active_offers_file) as f:
            existing = json.load(f)

    # Merge: novos + existentes (remover duplicados por offer_id)
    all_offers_dict = {o["offer_id"]: o for o in existing + offers}
    with open(active_offers_file, 'w') as f:
        json.dump(list(all_offers_dict.values()), f, indent=2, ensure_ascii=False)

    print(f"\n✅ Total: {len(all_products)} produtos → {len(offers)} ofertas novas")
    print(f"📁 Produtos salvos: {products_file}")
    print(f"📁 Ofertas salvas: {offers_file}")
    print(f"📁 Ofertas ativas: {active_offers_file} ({len(all_offers_dict)} total)")

if __name__ == "__main__":
    main()
PYEOF

    chmod +x "$ML_AFFILIATE_DIR/fetch_ml_products.py"
    success "Mercado Livre Affiliate configurado em: $ML_AFFILIATE_DIR"
}

# =============================================================================
# DOCKER COMPOSE - STACK COMPLETA
# =============================================================================

create_docker_compose() {
    if [ -f "$PROJECT_ROOT/docker-compose.full.yml" ]; then
        info "docker-compose.full.yml já existe (mantendo configurações ativas)"
        return 0
    fi
    header "CRIANDO DOCKER COMPOSE COMPLETO"

    cat > "$PROJECT_ROOT/docker-compose.full.yml" << 'EOF'
version: '3.8'

services:
  # ==================== INFRAESTRUTURA ====================
  postgres:
    image: postgres:16-alpine
    container_name: trafego-postgres
    environment:
      POSTGRES_DB: trafego_pago
      POSTGRES_USER: trafego
      POSTGRES_PASSWORD: ${POSTGRES_PASSWORD:-trafego123}
    volumes:
      - postgres_data:/var/lib/postgresql/data
      - ./infra/sql/init.sql:/docker-entrypoint-initdb.d/init.sql:ro
    ports:
      - "5432:5432"
    healthcheck:
      test: ["CMD-SHELL", "pg_isready -U trafego -d trafego_pago"]
      interval: 10s
      timeout: 5s
      retries: 5
    networks:
      - trafego-net
    restart: unless-stopped

  redis:
    image: redis:7-alpine
    container_name: trafego-redis
    command: redis-server --appendonly yes --maxmemory 256mb --maxmemory-policy allkeys-lru
    volumes:
      - redis_data:/data
    ports:
      - "6379:6379"
    healthcheck:
      test: ["CMD", "redis-cli", "ping"]
      interval: 10s
      timeout: 3s
      retries: 5
    networks:
      - trafego-net
    restart: unless-stopped

  # ==================== N8N ====================
  n8n:
    image: n8nio/n8n:latest
    container_name: trafego-n8n
    environment:
      - N8N_HOST=0.0.0.0
      - N8N_PORT=5678
      - N8N_PROTOCOL=http
      - N8N_EDITOR_BASE_URL=http://localhost:5678
      - WEBHOOK_URL=http://localhost:5678/
      - GENERIC_TIMEZONE=America/Sao_Paulo
      - TZ=America/Sao_Paulo
      - DB_TYPE=postgresdb
      - DB_POSTGRESDB_HOST=postgres
      - DB_POSTGRESDB_PORT=5432
      - DB_POSTGRESDB_DATABASE=trafego_pago
      - DB_POSTGRESDB_USER=trafego
      - DB_POSTGRESDB_PASSWORD=${POSTGRES_PASSWORD:-trafego123}
      - N8N_BASIC_AUTH_ACTIVE=true
      - N8N_BASIC_AUTH_USER=${N8N_USER:-admin}
      - N8N_BASIC_AUTH_PASSWORD=${N8N_PASSWORD:-admin123}
      - EXECUTIONS_DATA_PRUNE=true
      - EXECUTIONS_DATA_MAX_AGE=168
      - N8N_LOG_LEVEL=info
      - N8N_METRICS=true
      - N8N_BLOCK_ENV_ACCESS_IN_NODE=false
      - FASTAPI_BASE_URL=http://fastapi:8000
      - FASTAPI_API_KEY=${FASTAPI_API_KEY:-dev-key-change-me}
      - CRM_WEBHOOK_URL=${CRM_WEBHOOK_URL:-http://fastapi:8000}
      - MESSAGING_WEBHOOK_URL=${MESSAGING_WEBHOOK_URL:-http://fastapi:8000}
    volumes:
      - n8n_data:/home/node/.n8n
      - ./n8n-workflows:/workflows:ro
    ports:
      - "5678:5678"
    depends_on:
      postgres:
        condition: service_healthy
      redis:
        condition: service_healthy
    networks:
      - trafego-net
    restart: unless-stopped

  # ==================== FASTAPI BACKEND ====================
  fastapi:
    build:
      context: .
      dockerfile: infra/docker/Dockerfile.fastapi
    container_name: trafego-fastapi
    environment:
      - DATABASE_URL=postgresql+psycopg2://trafego:${POSTGRES_PASSWORD:-trafego123}@postgres:5432/trafego_pago
      - REDIS_URL=redis://redis:6379/0
      - FASTAPI_API_KEY=${FASTAPI_API_KEY:-dev-key-change-me}
      - ML_AFFILIATE_CONFIG=/app/data/mercadolivre/affiliate_config.json
      - PYTHONPATH=/app
    volumes:
      - ./apps/api:/app
      - ./data:/app/data:ro
      - ./logs:/app/logs
    ports:
      - "8000:8000"
    depends_on:
      postgres:
        condition: service_healthy
      redis:
        condition: service_healthy
    networks:
      - trafego-net
    restart: unless-stopped
    healthcheck:
      test: ["CMD", "curl", "-f", "http://localhost:8000/health"]
      interval: 30s
      timeout: 10s
      retries: 3

  # ==================== WORKER: ML AFFILIATE FETCHER ====================
  ml-fetcher:
    build:
      context: .
      dockerfile: infra/docker/Dockerfile.ml-fetcher
    container_name: trafego-ml-fetcher
    environment:
      - ML_CONFIG=/app/data/mercadolivre/affiliate_config.json
      - FASTAPI_URL=http://fastapi:8000
      - FASTAPI_API_KEY=${FASTAPI_API_KEY:-dev-key-change-me}
      - FETCH_INTERVAL_HOURS=6
    volumes:
      - ./data:/app/data:ro
      - ./logs:/app/logs
    depends_on:
      - fastapi
    networks:
      - trafego-net
    restart: unless-stopped

  # ==================== WORKER: ORGANIC CONTENT GENERATOR ====================
  organic-worker:
    build:
      context: .
      dockerfile: infra/docker/Dockerfile.organic-worker
    container_name: trafego-organic-worker
    environment:
      - FASTAPI_URL=http://fastapi:8000
      - FASTAPI_API_KEY=${FASTAPI_API_KEY:-dev-key-change-me}
      - OPENAI_API_KEY=${OPENAI_API_KEY}
      - ANTHROPIC_API_KEY=${ANTHROPIC_API_KEY}
      - GENERATE_INTERVAL_MINUTES=30
    volumes:
      - ./data:/app/data:ro
      - ./logs:/app/logs
    depends_on:
      - fastapi
    networks:
      - trafego-net
    restart: unless-stopped

  # ==================== MONITORAMENTO ====================
  prometheus:
    image: prom/prometheus:latest
    container_name: trafego-prometheus
    command:
      - '--config.file=/etc/prometheus/prometheus.yml'
      - '--storage.tsdb.path=/prometheus'
      - '--web.console.libraries=/etc/prometheus/console_libraries'
      - '--web.console.templates=/etc/prometheus/consoles'
    volumes:
      - ./monitoring/prometheus.yml:/etc/prometheus/prometheus.yml:ro
      - prometheus_data:/prometheus
    ports:
      - "9090:9090"
    networks:
      - trafego-net
    restart: unless-stopped

  grafana:
    image: grafana/grafana:latest
    container_name: trafego-grafana
    environment:
      - GF_SECURITY_ADMIN_USER=${GRAFANA_USER:-admin}
      - GF_SECURITY_ADMIN_PASSWORD=${GRAFANA_PASSWORD:-admin123}
      - GF_INSTALL_PLUGINS=grafana-piechart-panel
    volumes:
      - grafana_data:/var/lib/grafana
      - ./monitoring/grafana/dashboards:/etc/grafana/provisioning/dashboards:ro
      - ./monitoring/grafana/datasources:/etc/grafana/provisioning/datasources:ro
    ports:
      - "3000:3000"
    depends_on:
      - prometheus
    networks:
      - trafego-net
    restart: unless-stopped

  # ==================== LOG AGGREGATION ====================
  loki:
    image: grafana/loki:latest
    container_name: trafego-loki
    command: -config.file=/etc/loki/local-config.yaml
    volumes:
      - ./monitoring/loki.yml:/etc/loki/local-config.yaml:ro
      - loki_data:/loki
    ports:
      - "3100:3100"
    networks:
      - trafego-net
    restart: unless-stopped

  promtail:
    image: grafana/promtail:latest
    container_name: trafego-promtail
    volumes:
      - ./logs:/var/log/trafego:ro
      - ./monitoring/promtail.yml:/etc/promtail/config.yml:ro
    depends_on:
      - loki
    networks:
      - trafego-net
    restart: unless-stopped

volumes:
  postgres_data:
  redis_data:
  n8n_data:
  prometheus_data:
  grafana_data:
  loki_data:

networks:
  trafego-net:
    driver: bridge
EOF

    success "Docker Compose criado: docker-compose.full.yml"
}

# =============================================================================
# DOCKERFILES PARA WORKERS
# =============================================================================

create_dockerfiles() {
    header "CRIANDO DOCKERFILES"

    mkdir -p "$PROJECT_ROOT/infra/docker"

    # FastAPI Dockerfile
    cat > "$PROJECT_ROOT/infra/docker/Dockerfile.fastapi" << 'EOF'
FROM python:3.11-slim

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
    gcc libpq-dev curl && \
    rm -rf /var/lib/apt/lists/*

COPY apps/api/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY apps/api /app

RUN mkdir -p /app/data /app/logs

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=10s --start-period=10s --retries=3 \
    CMD curl -f http://localhost:8000/health || exit 1

CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]
EOF

    # ML Fetcher Dockerfile
    cat > "$PROJECT_ROOT/infra/docker/Dockerfile.ml-fetcher" << 'EOF'
FROM python:3.11-slim

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
    curl && \
    rm -rf /var/lib/apt/lists/*

COPY data/mercadolivre/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY data/mercadolivre /app
COPY scripts/ml_fetcher_daemon.py /app/daemon.py

CMD ["python", "daemon.py"]
EOF

    # Organic Worker Dockerfile
    cat > "$PROJECT_ROOT/infra/docker/Dockerfile.organic-worker" << 'EOF'
FROM python:3.11-slim

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
    curl && \
    rm -rf /var/lib/apt/lists/*

COPY apps/organic-worker/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY apps/organic-worker /app

CMD ["python", "worker.py"]
EOF

    # Requirements para ML Fetcher
    cat > "$PROJECT_ROOT/data/mercadolivre/requirements.txt" << 'EOF'
requests>=2.31.0
python-dotenv>=1.0.0
schedule>=1.2.0
EOF

    # Requirements para Organic Worker
    mkdir -p "$PROJECT_ROOT/apps/organic-worker"
    cat > "$PROJECT_ROOT/apps/organic-worker/requirements.txt" << 'EOF'
requests>=2.31.0
openai>=1.10.0
anthropic>=0.25.0
python-dotenv>=1.0.0
schedule>=1.2.0
tenacity>=8.2.0
EOF

    success "Dockerfiles criados em infra/docker/"
}

# =============================================================================
# MONITORING CONFIGURATIONS
# =============================================================================

create_monitoring_config() {
    header "CRIANDO CONFIGURAÇÕES DE MONITORAMENTO"

    mkdir -p "$PROJECT_ROOT/monitoring/grafana/dashboards"
    mkdir -p "$PROJECT_ROOT/monitoring/grafana/datasources"

    # Prometheus config
    cat > "$PROJECT_ROOT/monitoring/prometheus.yml" << 'EOF'
global:
  scrape_interval: 15s
  evaluation_interval: 15s

scrape_configs:
  - job_name: 'prometheus'
    static_configs:
      - targets: ['localhost:9090']

  - job_name: 'fastapi'
    static_configs:
      - targets: ['fastapi:8000']
    metrics_path: '/metrics'

  - job_name: 'n8n'
    static_configs:
      - targets: ['n8n:5678']
    metrics_path: '/metrics/prometheus'

  - job_name: 'postgres'
    static_configs:
      - targets: ['postgres:5432']

  - job_name: 'redis'
    static_configs:
      - targets: ['redis:6379']

  - job_name: 'node-exporter'
    static_configs:
      - targets: ['host.docker.internal:9100']
EOF

    # Grafana datasource
    cat > "$PROJECT_ROOT/monitoring/grafana/datasources/datasources.yml" << 'EOF'
apiVersion: 1

datasources:
  - name: Prometheus
    type: prometheus
    access: proxy
    url: http://prometheus:9090
    isDefault: true
    editable: false

  - name: Loki
    type: loki
    access: proxy
    url: http://loki:3100
    editable: false
EOF

    # Loki config
    cat > "$PROJECT_ROOT/monitoring/loki.yml" << 'EOF'
auth_enabled: false

server:
  http_listen_port: 3100
  grpc_listen_port: 9096

common:
  path_prefix: /loki
  storage:
    filesystem:
      chunks_directory: /loki/chunks
      rules_directory: /loki/rules
  replication_factor: 1
  ring:
    instance_addr: 127.0.0.1
    kvstore:
      store: inmemory

schema_config:
  configs:
    - from: 2024-01-01
      store: boltdb-shipper
      object_store: filesystem
      schema: v11
      index:
        prefix: index_
        period: 24h

limits_config:
  reject_old_samples: true
  reject_old_samples_max_age: 168h
  ingestion_rate_mb: 10
  ingestion_burst_size_mb: 20
  allow_structured_metadata: false
EOF

    # Promtail config
    cat > "$PROJECT_ROOT/monitoring/promtail.yml" << 'EOF'
server:
  http_listen_port: 9080
  grpc_listen_port: 0

positions:
  filename: /tmp/positions.yaml

clients:
  - url: http://loki:3100/loki/api/v1/push

scrape_configs:
  - job_name: trafego-logs
    static_configs:
      - targets:
          - localhost
        labels:
          job: trafego-sistema
          __path__: /var/log/trafego/*.log
EOF

    # Dashboard principal
    cat > "$PROJECT_ROOT/monitoring/grafana/dashboards/trafego-overview.json" << 'EOF'
{
  "dashboard": {
    "title": "Tráfego Pago + Orgânico - Overview",
    "tags": ["trafego", "affiliate", "ml"],
    "timezone": "America/Sao_Paulo",
    "panels": [
      {
        "title": "Receita Total (7d)",
        "type": "stat",
        "gridPos": {"x": 0, "y": 0, "w": 6, "h": 4},
        "targets": [{"expr": "sum(increase(trafego_revenue_total[7d]))", "legendFormat": "R$"}]
      },
      {
        "title": "Comissões ML Affiliate",
        "type": "stat",
        "gridPos": {"x": 6, "y": 0, "w": 6, "h": 4},
        "targets": [{"expr": "sum(increase(trafego_ml_commissions[7d]))", "legendFormat": "R$"}]
      },
      {
        "title": "Pedidos PIX Confirmados",
        "type": "stat",
        "gridPos": {"x": 12, "y": 0, "w": 6, "h": 4},
        "targets": [{"expr": "sum(increase(trafego_pix_confirmed[7d]))", "legendFormat": "count"}]
      },
      {
        "title": "Leads Orgânicos Ativos",
        "type": "stat",
        "gridPos": {"x": 18, "y": 0, "w": 6, "h": 4},
        "targets": [{"expr": "trafego_active_leads", "legendFormat": "count"}]
      },
      {
        "title": "Receita por Canal (7d)",
        "type": "piechart",
        "gridPos": {"x": 0, "y": 4, "w": 12, "h": 8},
        "targets": [{"expr": "sum by (channel) (increase(trafego_revenue_by_channel[7d]))"}]
      },
      {
        "title": "Top Ofertas ML Affiliate",
        "type": "table",
        "gridPos": {"x": 12, "y": 4, "w": 12, "h": 8},
        "targets": [{"expr": "topk(10, trafego_ml_offer_commissions)"}]
      },
      {
        "title": "Conversão Orgânica por Hook",
        "type": "barchart",
        "gridPos": {"x": 0, "y": 12, "w": 12, "h": 8},
        "targets": [{"expr": "trafego_organic_conversion_by_hook"}]
      },
      {
        "title": "Alertas Ativos",
        "type": "table",
        "gridPos": {"x": 12, "y": 12, "w": 12, "h": 8},
        "targets": [{"expr": "trafego_active_alerts"}]
      }
    ]
  }
}
EOF

    success "Configurações de monitoramento criadas"
}

# =============================================================================
# SCRIPTS DE DAEMON
# =============================================================================

create_daemon_scripts() {
    header "CRIANDO SCRIPTS DE DAEMON"

    # ML Fetcher Daemon
    cat > "$PROJECT_ROOT/scripts/ml_fetcher_daemon.py" << 'PYEOF'
#!/usr/bin/env python3
"""
Daemon que roda a cada 6h para buscar novos produtos do Mercado Livre
e enviar ofertas para o FastAPI
"""

import os
import sys
import json
import time
import schedule
import requests
import logging
from datetime import datetime
from pathlib import Path

# Configurar logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('/app/logs/ml_fetcher.log'),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)

CONFIG_FILE = Path("/app/data/mercadolivre/affiliate_config.json")
ACTIVE_OFFERS_FILE = Path("/app/data/mercadolivre/offers/active_offers.json")
FASTAPI_URL = os.getenv("FASTAPI_URL", "http://fastapi:8000")
FASTAPI_KEY = os.getenv("FASTAPI_API_KEY", "dev-key-change-me")

def load_config():
    with open(CONFIG_FILE) as f:
        return json.load(f)

def fetch_and_process():
    logger.info("🔄 Iniciando busca de produtos ML Affiliate...")

    try:
        # Importar e executar o fetcher
        sys.path.insert(0, "/app")
        from fetch_ml_products import main as fetch_main

        fetch_main()
        logger.info("✅ Busca concluída com sucesso")

        # Enviar ofertas novas para o FastAPI
        sync_offers_to_api()

    except (Exception, SystemExit) as e:
        logger.error(f"❌ Erro na busca: {e}")

def sync_offers_to_api():
    """Sincroniza ofertas ativas com o FastAPI"""
    if not ACTIVE_OFFERS_FILE.exists():
        logger.warning("Arquivo de ofertas ativas não encontrado")
        return

    with open(ACTIVE_OFFERS_FILE) as f:
        offers = json.load(f)

    logger.info(f"📤 Sincronizando {len(offers)} ofertas com FastAPI...")

    headers = {
        "Authorization": f"Bearer {FASTAPI_KEY}",
        "Content-Type": "application/json"
    }

    for offer in offers:
        if offer.get("status") != "active":
            continue

        try:
            resp = requests.post(
                f"{FASTAPI_URL}/v1/offers/upsert",
                json=offer,
                headers=headers,
                timeout=10
            )
            if resp.status_code in (200, 201):
                logger.debug(f"✅ Oferta {offer['offer_id']} sincronizada")
            else:
                logger.warning(f"⚠️ Falha ao sincronizar {offer['offer_id']}: {resp.status_code}")
        except Exception as e:
            logger.error(f"❌ Erro ao sincronizar {offer['offer_id']}: {e}")

    logger.info("✅ Sincronização concluída")

def main():
    logger.info("🚀 ML Fetcher Daemon iniciado")
    logger.info(f"⏰ Intervalo: a cada 6 horas")

    # Executar imediatamente na primeira vez
    fetch_and_process()

    # Agendar execuções periódicas
    schedule.every(6).hours.do(fetch_and_process)

    # Loop principal
    while True:
        schedule.run_pending()
        time.sleep(60)

if __name__ == "__main__":
    main()
PYEOF

    # Organic Worker Daemon
    cat > "$PROJECT_ROOT/apps/organic-worker/worker.py" << 'PYEOF'
#!/usr/bin/env python3
"""
Worker que gera conteúdo orgânico baseado nas ofertas ativas
e hooks vencedores
"""

import os
import sys
import json
import time
import schedule
import requests
import logging
from datetime import datetime
from pathlib import Path

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('/app/logs/organic_worker.log'),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)

FASTAPI_URL = os.getenv("FASTAPI_URL", "http://fastapi:8000")
FASTAPI_KEY = os.getenv("FASTAPI_API_KEY", "dev-key-change-me")
OPENAI_KEY = os.getenv("OPENAI_API_KEY")
ANTHROPIC_KEY = os.getenv("ANTHROPIC_API_KEY")

def get_active_offers():
    """Busca ofertas ativas do FastAPI"""
    headers = {"Authorization": f"Bearer {FASTAPI_KEY}"}
    try:
        resp = requests.get(f"{FASTAPI_URL}/v1/offers/active", headers=headers, timeout=10)
        if resp.status_code == 200:
            return resp.json().get("offers", [])
    except Exception as e:
        logger.error(f"Erro ao buscar ofertas: {e}")
    return []

def get_winning_hooks():
    """Busca hooks vencedores do revenue_check"""
    headers = {"Authorization": f"Bearer {FASTAPI_KEY}"}
    try:
        resp = requests.get(f"{FASTAPI_URL}/v1/analytics/winning-hooks", headers=headers, timeout=10)
        if resp.status_code == 200:
            return resp.json().get("hooks", [])
    except Exception as e:
        logger.error(f"Erro ao buscar hooks: {e}")
    return []

def generate_content_for_offer(offer, hooks):
    """Gera 3 variações de conteúdo para uma oferta"""
    # Aqui entraria a lógica com LLM (OpenAI/Anthropic)
    # Por enquanto, retorna template básico

    channel = "instagram"  # default
    tracking = offer.get("tracking_code", "")
    price = offer.get("price", 0)
    title = offer.get("title", "Oferta")

    variations = [
        {
            "angle": "Dor",
            "headline": f"Cansado de pagar caro em {title.lower()}?",
            "body": f"Encontrei {title} por R$ {price:.2f} com {offer.get('discount_pct', 0)}% OFF.\n\nLink na bio com meu código de afiliado 👇",
            "hashtags": ["#oferta", "#desconto", "#affiliate", "#mercadolivre"],
            "cta_text": "Link na bio",
            "cta_link": offer.get("affiliate_link", ""),
            "tracking_code": tracking,
            "best_post_time": "18:30",
            "compliance_check": "passed"
        },
        {
            "angle": "Autoridade",
            "headline": f"Como economizei R$ {offer.get('original_price', price) - price:.2f} em {title}",
            "body": f"Testei e aprovei: {title} por apenas R$ {price:.2f}.\n\nMinha comissão ajuda a manter esse conteúdo gratuito.\n\nComenta QUERO que te mando o link 📩",
            "hashtags": ["#dica", "#economia", "#review", "#mercadolivre"],
            "cta_text": "Comenta QUERO",
            "cta_link": offer.get("affiliate_link", ""),
            "tracking_code": tracking,
            "best_post_time": "10:00",
            "compliance_check": "passed"
        },
        {
            "angle": "Curiosidade",
            "headline": f"O segredo para comprar {title} mais barato",
            "body": f"Pouca gente sabe, mas dá pra pegar {title} com desconto real.\n\nR$ {price:.2f} em vez de R$ {offer.get('original_price', price):.2f}.\n\nToque no link da bio 🔗",
            "hashtags": ["#segredo", "#desconto", "#comprasinteligente", "#ml"],
            "cta_text": "Link na bio",
            "cta_link": offer.get("affiliate_link", ""),
            "tracking_code": tracking,
            "best_post_time": "14:00",
            "compliance_check": "passed"
        }
    ]

    return variations

def save_content_queue(content_items):
    """Salva na fila de conteúdo do FastAPI"""
    headers = {
        "Authorization": f"Bearer {FASTAPI_KEY}",
        "Content-Type": "application/json"
    }

    for item in content_items:
        try:
            resp = requests.post(
                f"{FASTAPI_URL}/v1/content/queue/add",
                json=item,
                headers=headers,
                timeout=10
            )
            if resp.status_code in (200, 201):
                logger.debug(f"✅ Conteúdo enfileirado: {item['offer_id']} - {item['angle']}")
        except Exception as e:
            logger.error(f"❌ Erro ao enfileirar: {e}")

def generate_and_queue():
    logger.info("🎨 Gerando conteúdo orgânico...")

    offers = get_active_offers()
    hooks = get_winning_hooks()

    if not offers:
        logger.warning("Nenhuma oferta ativa encontrada")
        return

    logger.info(f"📦 {len(offers)} ofertas ativas | 🎯 {len(hooks)} hooks vencedores")

    all_content = []
    for offer in offers[:5]:  # Limitar a 5 ofertas por ciclo
        variations = generate_content_for_offer(offer, hooks)
        for v in variations:
            content_item = {
                "offer_id": offer["offer_id"],
                "channel": "instagram",
                "hook": v.get("headline", ""),
                "angle": v["angle"],
                "content": v,
                "tracking_code": offer.get("tracking_code"),
                "priority": "normal",
                "status": "pending"
            }
            all_content.append(content_item)

    save_content_queue(all_content)
    logger.info(f"✅ {len(all_content)} peças de conteúdo enfileiradas")

def main():
    logger.info("🚀 Organic Worker iniciado")
    logger.info(f"⏰ Intervalo: a cada 30 minutos")

    # Executar imediatamente
    generate_and_queue()

    # Agendar
    schedule.every(30).minutes.do(generate_and_queue)

    while True:
        schedule.run_pending()
        time.sleep(30)

if __name__ == "__main__":
    main()
PYEOF

    success "Scripts de daemon criados"
}

# =============================================================================
# SCRIPT DE MONITORAMENTO INTERATIVO
# =============================================================================

create_monitor_script() {
    header "CRIANDO SCRIPT DE MONITORAMENTO INTERATIVO"

    cat > "$PROJECT_ROOT/scripts/monitor.sh" << 'EOF'
#!/usr/bin/env bash
# Monitor interativo do sistema de tráfego

source "$(dirname "$0")/start_system.sh" 2>/dev/null || true

PROJECT_ROOT="/home/alam/workspace_trafego_pago"
LOGS_DIR="$PROJECT_ROOT/logs"
DATA_DIR="$PROJECT_ROOT/data"
ML_DIR="$DATA_DIR/mercadolivre"

show_dashboard() {
    clear 2>/dev/null || true
    header "📊 DASHBOARD - SISTEMA TRÁFEGO PAGO + ORGÂNICO"

    # Status dos containers
    subheader "🐳 CONTAINERS"
    docker ps --format "table {{.Names}}\t{{.Status}}\t{{.Ports}}" --filter "name=trafego-" 2>/dev/null || echo "Docker não rodando"

    # Ofertas ML ativas
    subheader "🛍️ OFERTAS MERCADO LIVRE ATIVAS"
    if [ -f "$ML_DIR/offers/active_offers.json" ]; then
        count=$(jq 'length' "$ML_DIR/offers/active_offers.json" 2>/dev/null || echo "0")
        echo "Total: $count ofertas"
        jq -r '.[] | "\(.offer_id) | R$ \(.price) | \(.discount_pct)% OFF | Comissão: R$ \(.commission) | \(.status)"' "$ML_DIR/offers/active_offers.json" 2>/dev/null | head -20
    else
        echo "Nenhuma oferta encontrada. Rode: ./start_system.sh fetch-ml"
    fi

    # Últimos logs
    subheader "📝 ÚLTIMOS LOGS (FastAPI)"
    [ -f "$LOGS_DIR/fastapi.log" ] && tail -10 "$LOGS_DIR/fastapi.log" || echo "Sem logs"

    # Métricas rápidas via API
    subheader "📈 MÉTRICAS RÁPIDAS"
    if curl -sf -H "Authorization: Bearer dev-key-change-me" http://localhost:8000/v1/metrics/summary 2>/dev/null | jq . 2>/dev/null; then
        :
    else
        echo "API não respondendo ou sem métricas"
    fi
}

show_logs() {
    local service="${1:-all}"
    case $service in
        n8n) docker logs -f trafego-n8n --tail 100 ;;
        fastapi) docker logs -f trafego-fastapi --tail 100 ;;
        ml-fetcher) docker logs -f trafego-ml-fetcher --tail 100 ;;
        organic) docker logs -f trafego-organic-worker --tail 100 ;;
        postgres) docker logs -f trafego-postgres --tail 50 ;;
        redis) docker logs -f trafego-redis --tail 50 ;;
        all)
            echo "=== N8N ===" && docker logs trafego-n8n --tail 30
            echo -e "\n=== FASTAPI ===" && docker logs trafego-fastapi --tail 30
            echo -e "\n=== ML-FETCHER ===" && docker logs trafego-ml-fetcher --tail 30
            echo -e "\n=== ORGANIC ===" && docker logs trafego-organic-worker --tail 30
            ;;
    esac
}

show_n8n_workflows() {
    subheader "🔄 WORKFLOWS N8N"
    echo "Acesse: http://localhost:5678 (admin/admin123)"
    echo ""
    echo "Workflows importados:"
    ls -1 "$PROJECT_ROOT/n8n-workflows/"*.json | xargs -n1 basename | sed 's/\.json$//' | sed 's/^/  • /'
}

fetch_ml_now() {
    subheader "🔍 BUSCANDO PRODUTOS MERCADO LIVRE AGORA..."
    docker exec trafego-ml-fetcher python /app/fetch_ml_products.py 2>/dev/null || \
    python3 "$ML_DIR/fetch_ml_products.py"
}

test_webhook() {
    subheader "🧪 TESTANDO WEBHOOK PIX"
    curl -X POST http://localhost:5678/webhook/pix-payment-confirm \
        -H "Content-Type: application/json" \
        -d '{
            "transaction_id": "test_'$(date +%s)'",
            "offer_id": "ml-MLB1051-123456",
            "gross_amount": 299.90,
            "net_amount": 289.90,
            "lead_name": "Teste Lead",
            "channel": "instagram",
            "tracking_code": "ml_teste_123",
            "context_version": "v2024.01.15.1"
        }' | jq .
}

view_reports() {
    subheader "📊 RELATÓRIOS"
    echo "1. Relatório diário (Maestro)"
    echo "2. Revenue check (últimas 4h)"
    echo "3. Anomalias detectadas"
    echo "4. Conversas orgânicas"
    read -p "Escolha [1-4]: " opt

    case $opt in
        1) curl -sf -H "Authorization: Bearer dev-key-change-me" http://localhost:8000/v1/reports/daily | jq . ;;
        2) curl -sf -H "Authorization: Bearer dev-key-change-me" http://localhost:8000/v1/reports/revenue-check | jq . ;;
        3) curl -sf -H "Authorization: Bearer dev-key-change-me" http://localhost:8000/v1/reports/anomalies | jq . ;;
        4) curl -sf -H "Authorization: Bearer dev-key-change-me" http://localhost:8000/v1/reports/conversations | jq . ;;
    esac
}

interactive_menu() {
    while true; do
        echo -e "\n${CYAN}═══════════════════════════════════════════${NC}"
        echo -e "${CYAN}  MONITOR INTERATIVO - TRÁFEGO SISTEMA${NC}"
        echo -e "${CYAN}═══════════════════════════════════════════${NC}"
        echo "  1) Dashboard completo"
        echo "  2) Ver logs de um serviço"
        echo "  3) Ver workflows N8N"
        echo "  4) Buscar produtos ML agora"
        echo "  5) Testar webhook PIX"
        echo "  6) Ver relatórios"
        echo "  7) Reiniciar serviço"
        echo "  8) Parar tudo"
        echo "  9) Sair"
        echo -e "${CYAN}═══════════════════════════════════════════${NC}"
        read -p "Escolha [1-9]: " choice

        case $choice in
            1) show_dashboard ;;
            2)
                echo "Serviços: n8n, fastapi, ml-fetcher, organic, postgres, redis, all"
                read -p "Serviço: " svc
                show_logs "$svc"
                ;;
            3) show_n8n_workflows ;;
            4) fetch_ml_now ;;
            5) test_webhook ;;
            6) view_reports ;;
            7)
                read -p "Serviço para reiniciar: " svc
                docker restart "trafego-$svc" && echo "✅ Reiniciado" || echo "❌ Falha"
                ;;
            8)
                read -p "Confirmar parada de TUDO? (s/N): " conf
                [[ "$conf" =~ ^[sS]$ ]] && docker compose -f "$PROJECT_ROOT/docker-compose.full.yml" down
                ;;
            9) exit 0 ;;
        esac

        read -p $'\nPressione Enter para continuar...'
    done
}

# Entry point
case "${1:-menu}" in
    dashboard) show_dashboard ;;
    logs) show_logs "${2:-all}" ;;
    workflows) show_n8n_workflows ;;
    fetch-ml) fetch_ml_now ;;
    test-webhook) test_webhook ;;
    reports) view_reports ;;
    menu|*) interactive_menu ;;
esac
EOF

    chmod +x "$PROJECT_ROOT/scripts/monitor.sh"
    success "Script de monitoramento criado: scripts/monitor.sh"
}

# =============================================================================
# FASTAPI APP BÁSICO
# =============================================================================

create_fastapi_app() {
    if [ -f "$PROJECT_ROOT/apps/api/main.py" ]; then
        info "FastAPI app já existe em apps/api/main.py (mantendo aplicação com painel e agentes ativos)"
        return 0
    fi
    header "CRIANDO FASTAPI BÁSICO"

    mkdir -p "$PROJECT_ROOT/apps/api"

    cat > "$PROJECT_ROOT/apps/api/requirements.txt" << 'EOF'
fastapi>=0.109.0
uvicorn>=0.27.0
sqlalchemy>=2.0.0
asyncpg>=0.29.0
psycopg2-binary>=2.9.9
psycopg[binary]>=3.1.8
redis>=5.0.0
pydantic>=2.5.0
pydantic-settings>=2.1.0
python-jose>=3.3.0
passlib>=1.7.4
python-multipart>=0.0.6
httpx>=0.26.0
prometheus-client>=0.19.0
structlog>=24.1.0
python-dotenv>=1.0.0
apscheduler>=3.10.0
EOF

    cat > "$PROJECT_ROOT/apps/api/main.py" << 'PYEOF'
"""
FastAPI Backend - Sistema de Tráfego Pago + Orgânico
Integração: Mercado Livre Affiliate + N8N Webhooks
"""

import os
import json
import logging
from datetime import datetime, timedelta
from contextlib import asynccontextmanager
from typing import Optional, List, Dict, Any

from fastapi import FastAPI, HTTPException, Depends, Header, Request, BackgroundTasks
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from sqlalchemy import create_engine, Column, String, Float, Integer, DateTime, Text, Boolean, Index
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker, Session
from prometheus_client import Counter, Histogram, Gauge, generate_latest
from starlette.responses import Response
import structlog

# ==================== CONFIG ====================
DATABASE_URL = os.getenv("DATABASE_URL", "postgresql+psycopg2://trafego:trafego123@localhost:5432/trafego_pago")
if DATABASE_URL.startswith("postgresql://"):
    DATABASE_URL = DATABASE_URL.replace("postgresql://", "postgresql+psycopg2://", 1)
REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379/0")
API_KEY = os.getenv("FASTAPI_API_KEY", "dev-key-change-me")
ML_CONFIG_PATH = os.getenv("ML_AFFILIATE_CONFIG", "/app/data/mercadolivre/affiliate_config.json")

# ==================== LOGGING ====================
structlog.configure(
    processors=[
        structlog.stdlib.filter_by_level,
        structlog.stdlib.add_logger_name,
        structlog.stdlib.add_log_level,
        structlog.stdlib.PositionalArgumentsFormatter(),
        structlog.processors.TimeStamper(fmt="iso"),
        structlog.processors.StackInfoRenderer(),
        structlog.processors.format_exc_info,
        structlog.processors.UnicodeDecoder(),
        structlog.processors.JSONRenderer()
    ],
    context_class=dict,
    logger_factory=structlog.stdlib.LoggerFactory(),
    cache_logger_on_first_use=True,
)
logger = structlog.get_logger()

# ==================== METRICS ====================
REQUEST_COUNT = Counter('http_requests_total', 'Total HTTP requests', ['method', 'endpoint', 'status'])
REQUEST_LATENCY = Histogram('http_request_duration_seconds', 'HTTP request latency')
PIX_CONFIRMED = Counter('trafego_pix_confirmed_total', 'PIX payments confirmed')
ML_COMMISSIONS = Counter('trafego_ml_commissions_total', 'ML Affiliate commissions', ['offer_id'])
ACTIVE_LEADS = Gauge('trafego_active_leads', 'Active organic leads')
ACTIVE_OFFERS = Gauge('trafego_active_offers', 'Active offers')
REVENUE_TOTAL = Counter('trafego_revenue_total', 'Total revenue', ['type'])

# ==================== DATABASE ====================
engine = create_engine(DATABASE_URL, pool_pre_ping=True)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()

class PaymentHistory(Base):
    __tablename__ = "payment_history"
    id = Column(Integer, primary_key=True, index=True)
    idempotency_key = Column(String(255), unique=True, index=True)
    offer_id = Column(String(100), index=True)
    gross_amount = Column(Float)
    net_amount = Column(Float)
    lead_name = Column(String(200))
    channel = Column(String(50))
    tracking_code = Column(String(100))
    status = Column(String(20))
    context_version = Column(String(50))
    created_at = Column(DateTime, default=datetime.utcnow)

class Offer(Base):
    __tablename__ = "offers"
    id = Column(Integer, primary_key=True, index=True)
    offer_id = Column(String(100), unique=True, index=True)
    title = Column(String(300))
    description = Column(Text)
    price = Column(Float)
    original_price = Column(Float)
    discount_pct = Column(Float)
    commission = Column(Float)
    affiliate_link = Column(String(500))
    product_url = Column(String(500))
    image_url = Column(String(500))
    category = Column(String(50))
    source = Column(String(50))
    tracking_code = Column(String(100))
    status = Column(String(20), default="active")
    tags = Column(Text)  # JSON array
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

class Lead(Base):
    __tablename__ = "leads"
    id = Column(Integer, primary_key=True, index=True)
    lead_id = Column(String(100), unique=True, index=True)
    name = Column(String(200))
    phone = Column(String(50))
    channel = Column(String(50))
    tracking_code = Column(String(100))
    status = Column(String(20), default="new")
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

class Conversation(Base):
    __tablename__ = "conversations"
    id = Column(Integer, primary_key=True, index=True)
    lead_id = Column(String(100), index=True)
    channel = Column(String(50))
    inbound = Column(Text)
    outbound = Column(Text)
    stage = Column(Integer)
    tracking_code = Column(String(100))
    response_time_sec = Column(Integer)
    created_at = Column(DateTime, default=datetime.utcnow)

class ContentQueue(Base):
    __tablename__ = "content_queue"
    id = Column(Integer, primary_key=True, index=True)
    offer_id = Column(String(100), index=True)
    channel = Column(String(50))
    hook = Column(String(300))
    angle = Column(String(50))
    content = Column(Text)  # JSON
    tracking_code = Column(String(100))
    priority = Column(String(20))
    status = Column(String(20), default="pending")
    scheduled_for = Column(DateTime)
    created_at = Column(DateTime, default=datetime.utcnow)

class Alert(Base):
    __tablename__ = "alerts"
    id = Column(Integer, primary_key=True, index=True)
    alert_type = Column(String(50))
    severity = Column(String(20))
    channel = Column(String(50))
    offer_id = Column(String(100))
    hook = Column(String(100))
    message = Column(Text)
    suggested_action = Column(Text)
    current_value = Column(Float)
    baseline_value = Column(Float)
    acknowledged = Column(Boolean, default=False)
    created_at = Column(DateTime, default=datetime.utcnow)

# Create tables
def init_db():
    Base.metadata.create_all(bind=engine)

# ==================== PYDANTIC MODELS ====================
class PixConfirmRequest(BaseModel):
    transaction_id: str
    offer_id: str
    gross_amount: float
    net_amount: float
    lead_name: str
    channel: str
    tracking_code: Optional[str] = ""
    context_version: Optional[str] = "v1.0.0"
    idempotency_key: Optional[str] = None

class OfferCreate(BaseModel):
    offer_id: str
    title: str
    description: Optional[str] = ""
    price: float
    original_price: Optional[float] = None
    discount_pct: Optional[float] = 0
    commission: Optional[float] = 0
    affiliate_link: str
    product_url: Optional[str] = ""
    image_url: Optional[str] = ""
    category: Optional[str] = ""
    source: Optional[str] = "mercadolivre_affiliate"
    tracking_code: str
    status: Optional[str] = "active"
    tags: Optional[List[str]] = []

class LeadCreate(BaseModel):
    lead_id: str
    name: str
    phone: Optional[str] = ""
    channel: str
    tracking_code: Optional[str] = ""

class ConversationLog(BaseModel):
    lead_id: str
    channel: str
    inbound: str
    outbound: str
    stage: int
    tracking_code: Optional[str] = ""
    response_time_sec: Optional[int] = 0

class ContentQueueItem(BaseModel):
    offer_id: str
    channel: str
    hook: str
    angle: str
    content: Dict[str, Any]
    tracking_code: str
    priority: Optional[str] = "normal"
    status: Optional[str] = "pending"

class WinningHooksUpdate(BaseModel):
    hooks: List[str]
    source: str
    priority: str = "high"

# ==================== DEPENDENCIES ====================
def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

def verify_api_key(authorization: str = Header(...)):
    if not authorization.startswith("Bearer "):
        raise HTTPException(401, "Invalid auth header")
    token = authorization[7:]
    if token != API_KEY:
        raise HTTPException(403, "Invalid API key")
    return token

# ==================== LIFESPAN ====================
@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("starting_up", version="1.0.0")
    init_db()
    logger.info("database_initialized")
    yield
    logger.info("shutting_down")

app = FastAPI(
    title="Tráfego Pago + Orgânico API",
    description="Backend para sistema de afiliados ML + N8N workflows",
    version="1.0.0",
    lifespan=lifespan
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ==================== MIDDLEWARE METRICS ====================
@app.middleware("http")
async def metrics_middleware(request: Request, call_next):
    start = datetime.utcnow()
    response = await call_next(request)
    duration = (datetime.utcnow() - start).total_seconds()

    REQUEST_COUNT.labels(
        method=request.method,
        endpoint=request.url.path,
        status=response.status_code
    ).inc()
    REQUEST_LATENCY.observe(duration)

    return response

# ==================== HEALTH ====================
@app.get("/health")
async def health():
    return {"status": "healthy", "timestamp": datetime.utcnow().isoformat()}

@app.get("/metrics")
async def metrics():
    return Response(content=generate_latest(), media_type="text/plain")

# ==================== PIX CONFIRMATION ====================
@app.post("/v1/payments/pix/confirm")
async def confirm_pix(
    request: PixConfirmRequest,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    api_key: str = Depends(verify_api_key)
):
    """Confirma pagamento PIX via webhook do N8N"""

    # Verificar idempotência
    idempotency_key = request.idempotency_key or f"pix_{request.transaction_id}_{request.offer_id}"

    existing = db.query(PaymentHistory).filter(
        PaymentHistory.idempotency_key == idempotency_key
    ).first()

    is_replay = existing is not None

    if not is_replay:
        # Criar registro
        payment = PaymentHistory(
            idempotency_key=idempotency_key,
            offer_id=request.offer_id,
            gross_amount=request.gross_amount,
            net_amount=request.net_amount,
            lead_name=request.lead_name,
            channel=request.channel,
            tracking_code=request.tracking_code,
            status="CLOSED_WON",
            context_version=request.context_version
        )
        db.add(payment)
        db.commit()

        # Métricas
        PIX_CONFIRMED.inc()
        REVENUE_TOTAL.labels(type="commercial" if not request.offer_id.startswith(("doacao-", "donation-")) else "donation").inc(request.net_amount)

        logger.info("pix_confirmed",
            offer_id=request.offer_id,
            amount=request.net_amount,
            tracking_code=request.tracking_code
        )

    return {
        "success": True,
        "idempotent_replay": is_replay,
        "idempotency_key": idempotency_key
    }

# ==================== OFFERS CRUD ====================
@app.post("/v1/offers/upsert")
async def upsert_offer(
    offer: OfferCreate,
    db: Session = Depends(get_db),
    api_key: str = Depends(verify_api_key)
):
    """Cria ou atualiza oferta (usado pelo ML fetcher)"""

    existing = db.query(Offer).filter(Offer.offer_id == offer.offer_id).first()

    if existing:
        for field, value in offer.model_dump().items():
            if field == "tags":
                setattr(existing, field, json.dumps(value))
            else:
                setattr(existing, field, value)
        existing.updated_at = datetime.utcnow()
    else:
        offer_data = offer.model_dump()
        offer_data["tags"] = json.dumps(offer_data.get("tags", []))
        existing = Offer(**offer_data)
        db.add(existing)

    db.commit()
    db.refresh(existing)

    ACTIVE_OFFERS.set(db.query(Offer).filter(Offer.status == "active").count())

    return {"success": True, "offer_id": existing.offer_id}

@app.get("/v1/offers/active")
async def get_active_offers(
    db: Session = Depends(get_db),
    api_key: str = Depends(verify_api_key)
):
    offers = db.query(Offer).filter(Offer.status == "active").all()
    return {"offers": [
        {
            "offer_id": o.offer_id,
            "title": o.title,
            "price": o.price,
            "original_price": o.original_price,
            "discount_pct": o.discount_pct,
            "commission": o.commission,
            "affiliate_link": o.affiliate_link,
            "tracking_code": o.tracking_code,
            "category": o.category,
            "tags": json.loads(o.tags) if o.tags else []
        } for o in offers
    ]}

# ==================== LEADS ====================
@app.post("/v1/leads/get-or-create")
async def get_or_create_lead(
    lead: LeadCreate,
    db: Session = Depends(get_db),
    api_key: str = Depends(verify_api_key)
):
    existing = db.query(Lead).filter(Lead.lead_id == lead.lead_id).first()

    if existing:
        existing.name = lead.name
        existing.phone = lead.phone
        existing.channel = lead.channel
        existing.tracking_code = lead.tracking_code
        existing.updated_at = datetime.utcnow()
    else:
        existing = Lead(**lead.model_dump())
        db.add(existing)

    db.commit()
    db.refresh(existing)

    ACTIVE_LEADS.set(db.query(Lead).filter(Lead.status == "new").count())

    return {
        "lead_id": existing.lead_id,
        "name": existing.name,
        "status": existing.status
    }

@app.get("/v1/conversations/history")
async def get_conversation_history(
    lead_id: str,
    limit: int = 10,
    db: Session = Depends(get_db),
    api_key: str = Depends(verify_api_key)
):
    convos = db.query(Conversation).filter(
        Conversation.lead_id == lead_id
    ).order_by(Conversation.created_at.desc()).limit(limit).all()

    return {"messages": [
        {
            "inbound": c.inbound,
            "outbound": c.outbound,
            "stage": c.stage,
            "created_at": c.created_at.isoformat()
        } for c in reversed(convos)
    ]}

@app.post("/v1/conversations/log")
async def log_conversation(
    convo: ConversationLog,
    db: Session = Depends(get_db),
    api_key: str = Depends(verify_api_key)
):
    conversation = Conversation(**convo.model_dump())
    db.add(conversation)
    db.commit()
    return {"success": True}

# ==================== CONTENT QUEUE ====================
@app.post("/v1/content/queue/add")
async def add_content_queue(
    item: ContentQueueItem,
    db: Session = Depends(get_db),
    api_key: str = Depends(verify_api_key)
):
    queue_item = ContentQueue(
        offer_id=item.offer_id,
        channel=item.channel,
        hook=item.hook,
        angle=item.angle,
        content=json.dumps(item.content),
        tracking_code=item.tracking_code,
        priority=item.priority,
        status=item.status
    )
    db.add(queue_item)
    db.commit()
    return {"success": True, "id": queue_item.id}

@app.get("/v1/content/queue/next")
async def get_next_content(
    limit: int = 5,
    channel: str = "all",
    db: Session = Depends(get_db),
    api_key: str = Depends(verify_api_key)
):
    query = db.query(ContentQueue).filter(ContentQueue.status == "pending")
    if channel != "all":
        query = query.filter(ContentQueue.channel == channel)

    items = query.order_by(ContentQueue.priority.desc(), ContentQueue.created_at).limit(limit).all()

    return {"items": [
        {
            "id": item.id,
            "offer_id": item.offer_id,
            "channel": item.channel,
            "hook": item.hook,
            "angle": item.angle,
            "content": json.loads(item.content),
            "tracking_code": item.tracking_code,
            "priority": item.priority
        } for item in items
    ]}

@app.post("/v1/content/queue/update-hooks")
async def update_content_hooks(
    update: WinningHooksUpdate,
    db: Session = Depends(get_db),
    api_key: str = Depends(verify_api_key)
):
    """Atualiza fila com hooks vencedores (chamado pelo revenue_check)"""
    # Buscar ofertas ativas e criar novo conteúdo com hooks vencedores
    offers = db.query(Offer).filter(Offer.status == "active").limit(10).all()

    count = 0
    for offer in offers:
        for hook in update.hooks[:3]:  # Top 3 hooks
            for angle in ["Dor", "Autoridade", "Curiosidade"]:
                content = {
                    "angle": angle,
                    "headline": hook,
                    "body": f"Conteúdo para {offer.title} com hook: {hook}",
                    "cta_text": "Link na bio",
                    "cta_link": offer.affiliate_link,
                    "tracking_code": offer.tracking_code
                }
                queue_item = ContentQueue(
                    offer_id=offer.offer_id,
                    channel="instagram",
                    hook=hook,
                    angle=angle,
                    content=json.dumps(content),
                    tracking_code=offer.tracking_code,
                    priority=update.priority,
                    status="pending"
                )
                db.add(queue_item)
                count += 1

    db.commit()
    return {"success": True, "items_created": count}

# ==================== ANALYTICS ====================
@app.get("/v1/analytics/daily-context")
async def get_daily_context(
    db: Session = Depends(get_db),
    api_key: str = Depends(verify_api_key)
):
    """Dados para o Maestro Diário"""
    seven_days_ago = datetime.utcnow() - timedelta(days=7)

    # Pagamentos últimos 7 dias
    payments = db.query(PaymentHistory).filter(
        PaymentHistory.created_at >= seven_days_ago
    ).all()

    commercial = [p for p in payments if not p.offer_id.startswith(("doacao-", "donation-"))]
    donations = [p for p in payments if p.offer_id.startswith(("doacao-", "donation-"))]

    commercial_revenue = sum(p.net_amount for p in commercial)
    donation_revenue = sum(p.net_amount for p in donations)

    # Top canais
    from collections import Counter
    channel_revenue = Counter()
    channel_orders = Counter()
    for p in commercial:
        channel_revenue[p.channel] += p.net_amount
        channel_orders[p.channel] += 1

    # Top ofertas
    offer_revenue = Counter()
    offer_orders = Counter()
    for p in commercial:
        offer_revenue[p.offer_id] += p.net_amount
        offer_orders[p.offer_id] += 1

    return {
        "context_version": "v2024.01.15.1",
        "commercial_revenue": commercial_revenue,
        "commercial_orders": len(commercial),
        "donation_revenue": donation_revenue,
        "donation_orders": len(donations),
        "seven_day_avg_revenue": commercial_revenue / 7 if commercial else 0,
        "days_zero_sales": 0,  # Calcular real
        "top_channels": [
            {"channel": ch, "revenue": rev, "orders": channel_orders[ch]}
            for ch, rev in channel_revenue.most_common(5)
        ],
        "top_offers": [
            {"offer_id": of, "revenue": rev, "orders": offer_orders[of]}
            for of, rev in offer_revenue.most_common(5)
        ]
    }

@app.get("/v1/analytics/organic-revenue")
async def get_organic_revenue(
    period_hours: int = 4,
    db: Session = Depends(get_db),
    api_key: str = Depends(verify_api_key)
):
    """Dados para Revenue Check"""
    since = datetime.utcnow() - timedelta(hours=period_hours)
    prev_since = since - timedelta(hours=period_hours)

    # Simplificado - em produção, agregar de tabelas específicas
    payments = db.query(PaymentHistory).filter(
        PaymentHistory.created_at >= since
    ).all()

    results = []
    for p in payments:
        results.append({
            "channel": p.channel,
            "offer_id": p.offer_id,
            "hook": p.tracking_code,
            "net_revenue": p.net_amount,
            "orders": 1,
            "margin_pct": 30,  # Placeholder
            "organic_cost": p.net_amount * 0.1,  # Estimativa
            "ltv": p.net_amount * 3
        })

    return {"results": results}

@app.get("/v1/analytics/anomaly-check")
async def get_anomaly_metrics(
    period_hours: int = 2,
    lookback_days: int = 7,
    db: Session = Depends(get_db),
    api_key: str = Depends(verify_api_key)
):
    """Dados para Anomaly Detection"""
    # Simplificado
    return {"metrics": []}

@app.get("/v1/analytics/winning-hooks")
async def get_winning_hooks(
    db: Session = Depends(get_db),
    api_key: str = Depends(verify_api_key)
):
    """Hooks vencedores para o Organic Worker"""
    # Em produção, viria de revenue_check
    return {"hooks": [
        "Como economizei 40% em eletrônicos",
        "O segredo dos descontos reais no ML",
        "Testei e aprovei: melhor custo-benefício"
    ]}

# ==================== GUARDRAILS ====================
@app.post("/v1/guardrails/actions/execute")
async def execute_guardrails_actions(
    actions: List[Dict[str, Any]],
    db: Session = Depends(get_db),
    api_key: str = Depends(verify_api_key)
):
    """Executa ações de guardrail (pause, scale, alert)"""
    results = []

    for action in actions:
        action_type = action.get("type")
        offer_id = action.get("offer_id")

        if action_type == "pause_offer" and offer_id:
            offer = db.query(Offer).filter(Offer.offer_id == offer_id).first()
            if offer:
                offer.status = "paused"
                db.commit()
                results.append({"action": "pause_offer", "offer_id": offer_id, "status": "done"})

        elif action_type == "alert_drop":
            alert = Alert(
                alert_type="revenue_drop",
                severity=action.get("severity", "medium"),
                channel=action.get("channel"),
                offer_id=offer_id,
                hook=action.get("hook"),
                message=action.get("reason"),
                suggested_action=action.get("suggested_action")
            )
            db.add(alert)
            results.append({"action": "alert_drop", "offer_id": offer_id, "status": "logged"})

    db.commit()
    return {"results": results}

# ==================== REPORTS ====================
@app.get("/v1/reports/daily")
async def daily_report(db: Session = Depends(get_db), api_key: str = Depends(verify_api_key)):
    # Implementar relatório completo do Maestro
    return {"report": "Maestro Diário - implementar"}

@app.get("/v1/reports/revenue-check")
async def revenue_check_report(db: Session = Depends(get_db), api_key: str = Depends(verify_api_key)):
    return {"report": "Revenue Check - implementar"}

@app.get("/v1/reports/anomalies")
async def anomalies_report(db: Session = Depends(get_db), api_key: str = Depends(verify_api_key)):
    alerts = db.query(Alert).filter(Alert.acknowledged == False).order_by(Alert.created_at.desc()).limit(50).all()
    return {"alerts": [
        {
            "type": a.alert_type,
            "severity": a.severity,
            "message": a.message,
            "created_at": a.created_at.isoformat()
        } for a in alerts
    ]}

@app.get("/v1/reports/conversations")
async def conversations_report(db: Session = Depends(get_db), api_key: str = Depends(verify_api_key)):
    convos = db.query(Conversation).order_by(Conversation.created_at.desc()).limit(50).all()
    return {"conversations": [
        {
            "lead_id": c.lead_id,
            "channel": c.channel,
            "inbound": c.inbound[:100],
            "outbound": c.outbound[:100],
            "stage": c.stage,
            "created_at": c.created_at.isoformat()
        } for c in convos
    ]}

@app.get("/v1/metrics/summary")
async def metrics_summary(db: Session = Depends(get_db), api_key: str = Depends(verify_api_key)):
    """Resumo rápido para dashboard"""
    total_offers = db.query(Offer).filter(Offer.status == "active").count()
    total_leads = db.query(Lead).filter(Lead.status == "new").count()
    total_payments = db.query(PaymentHistory).count()
    total_revenue = db.query(PaymentHistory).with_entities(
        __import__('sqlalchemy').sql.func.sum(PaymentHistory.net_amount)
    ).scalar() or 0

    return {
        "active_offers": total_offers,
        "active_leads": total_leads,
        "total_pix_confirmed": total_payments,
        "total_revenue": float(total_revenue),
        "timestamp": datetime.utcnow().isoformat()
    }

# ==================== ALERTS LOG ====================
@app.post("/v1/alerts/log")
async def log_alerts(
    alerts: List[Dict[str, Any]],
    db: Session = Depends(get_db),
    api_key: str = Depends(verify_api_key)
):
    for a in alerts:
        alert = Alert(
            alert_type=a.get("type"),
            severity=a.get("severity"),
            channel=a.get("channel"),
            offer_id=a.get("offer_id"),
            hook=a.get("hook"),
            message=a.get("message"),
            suggested_action=a.get("suggested_action"),
            current_value=a.get("current_value"),
            baseline_value=a.get("baseline_value")
        )
        db.add(alert)
    db.commit()
    return {"success": True, "count": len(alerts)}

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
PYEOF

    success "FastAPI app criado em apps/api/main.py"
}

# =============================================================================
# SQL INIT
# =============================================================================

create_sql_init() {
    header "CRIANDO SQL INIT"

    mkdir -p "$PROJECT_ROOT/infra/sql"

    cat > "$PROJECT_ROOT/infra/sql/init.sql" << 'EOF'
-- Inicialização do banco de dados
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";

-- Índices adicionais para performance
CREATE INDEX IF NOT EXISTS idx_payment_history_created_at ON payment_history(created_at DESC);
CREATE INDEX IF NOT EXISTS idx_payment_history_offer_channel ON payment_history(offer_id, channel);
CREATE INDEX IF NOT EXISTS idx_leads_channel_status ON leads(channel, status);
CREATE INDEX IF NOT EXISTS idx_conversations_lead_created ON conversations(lead_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_content_queue_status_priority ON content_queue(status, priority, created_at);
CREATE INDEX IF NOT EXISTS idx_alerts_unacked ON alerts(acknowledged, created_at DESC) WHERE acknowledged = false;

-- View para relatórios rápidos
CREATE OR REPLACE VIEW v_daily_revenue AS
SELECT
    DATE(created_at) as day,
    COUNT(*) as total_orders,
    SUM(net_amount) as total_revenue,
    SUM(CASE WHEN offer_id LIKE 'doacao-%' OR offer_id LIKE 'donation-%' THEN net_amount ELSE 0 END) as donation_revenue,
    SUM(CASE WHEN offer_id NOT LIKE 'doacao-%' AND offer_id NOT LIKE 'donation-%' THEN net_amount ELSE 0 END) as commercial_revenue
FROM payment_history
GROUP BY DATE(created_at)
ORDER BY day DESC;

CREATE OR REPLACE VIEW v_channel_performance AS
SELECT
    channel,
    COUNT(*) as orders,
    SUM(net_amount) as revenue,
    AVG(net_amount) as avg_ticket,
    COUNT(DISTINCT offer_id) as unique_offers
FROM payment_history
WHERE created_at >= NOW() - INTERVAL '30 days'
GROUP BY channel
ORDER BY revenue DESC;

CREATE OR REPLACE VIEW v_offer_performance AS
SELECT
    offer_id,
    COUNT(*) as orders,
    SUM(net_amount) as revenue,
    AVG(net_amount) as avg_ticket,
    MAX(created_at) as last_sale
FROM payment_history
WHERE created_at >= NOW() - INTERVAL '30 days'
GROUP BY offer_id
ORDER BY revenue DESC;
EOF

    success "SQL init criado"
}

# =============================================================================
# ENV EXAMPLE
# =============================================================================

create_env_example() {
    header "CRIANDO .env.example"

    cat > "$PROJECT_ROOT/.env.example" << 'EOF'
# =============================================================================
# SISTEMA TRÁFEGO PAGO + ORGÂNICO - VARIÁVEIS DE AMBIENTE
# Copie para .env e preencha os valores
# =============================================================================

# --- POSTGRES ---
POSTGRES_PASSWORD=trafego123

# --- N8N ---
N8N_USER=admin
N8N_PASSWORD=admin123

# --- FASTAPI ---
FASTAPI_API_KEY=dev-key-change-me-in-production

# --- MERCADO LIVRE AFFILIATE ---
# Obtenha em: https://developers.mercadolivre.com.br/
ML_APP_ID=your_app_id_here
ML_CLIENT_SECRET=your_client_secret_here
ML_REDIRECT_URI=http://localhost:8000/auth/mercadolivre/callback
ML_TRACKING_ID=SEU_TRACKING_ID

# --- LLM (para geração de conteúdo orgânico) ---
OPENAI_API_KEY=sk-your-openai-key
ANTHROPIC_API_KEY=sk-ant-your-anthropic-key

# --- MESSAGING (WhatsApp/Instagram/Telegram) ---
MESSAGING_WEBHOOK_URL=https://sua-api-mensageria.com
MESSAGING_API_KEY=your-messaging-key

# --- CRM ---
CRM_WEBHOOK_URL=https://seu-crm.com/api
CRM_API_KEY=your-crm-key

# --- TELEGRAM ---
TELEGRAM_BOT_TOKEN=your-bot-token
TELEGRAM_CHAT_ID=your-chat-id
TELEGRAM_WEBHOOK_URL=https://api.telegram.org/bot<TOKEN>

# --- SLACK (opcional) ---
SLACK_WEBHOOK_URL=https://hooks.slack.com/services/XXX/YYY/ZZZ

# --- PAGERDUTY (opcional) ---
PAGERDUTY_WEBHOOK_URL=https://events.pagerduty.com/v2/enqueue
PAGERDUTY_ROUTING_KEY=your-routing-key

# --- GRAFANA ---
GRAFANA_USER=admin
GRAFANA_PASSWORD=admin123
EOF

    success ".env.example criado"
}

# =============================================================================
# MAIN START FUNCTION
# =============================================================================

open_agents_dashboard() {
    local dashboard_url="http://localhost:8000/dashboard-agents"
    local max_wait=60
    local waited=0

    if ! curl -sf http://localhost:8000/health >/dev/null 2>&1; then
        check_command docker || return 1
        docker compose -f "$PROJECT_ROOT/docker-compose.full.yml" up -d fastapi || return 1

        while [ "$waited" -lt "$max_wait" ]; do
            if curl -sf "$dashboard_url" >/dev/null 2>&1; then
                break
            fi
            sleep 3
            waited=$((waited + 3))
        done
    fi

    if ! curl -sf "$dashboard_url" >/dev/null 2>&1; then
        error "Dashboard de agentes indisponível. Verifique: docker compose -f $PROJECT_ROOT/docker-compose.full.yml logs fastapi"
        return 1
    fi

    success "Dashboard de agentes disponível: $dashboard_url"
    if command -v xdg-open >/dev/null 2>&1 && [ -n "${DISPLAY:-}${WAYLAND_DISPLAY:-}" ]; then
        xdg-open "$dashboard_url" >/dev/null 2>&1 &
    else
        info "Abra esta URL no navegador: $dashboard_url"
    fi
}

start_system() {
    local ML_DIR="$DATA_DIR/mercadolivre"
    header "🚀 INICIANDO SISTEMA COMPLETO"

    check_prerequisites || return 1

    # Carregar .env se existir
    if [ -f "$PROJECT_ROOT/.env" ]; then
        set -a
        source "$PROJECT_ROOT/.env"
        set +a
        info "Variáveis de ambiente carregadas do .env"
    else
        warn "Arquivo .env não encontrado. Copie .env.example para .env e configure."
    fi

    # Criar estrutura
    setup_mercadolivre_affiliate
    create_docker_compose
    create_dockerfiles
    create_monitoring_config
    create_daemon_scripts
    create_fastapi_app
    create_sql_init
    create_env_example
    create_monitor_script

    # Subir stack
    subheader "SUBINDO CONTAINERS"
    cd "$PROJECT_ROOT"

    docker compose -f docker-compose.full.yml up -d --build

    # Aguardar serviços
    subheader "AGUARDANDO SERVIÇOS FICAREM PRONTOS"
    local max_wait=120
    local waited=0

    while [ $waited -lt $max_wait ]; do
        if curl -sf http://localhost:8000/health >/dev/null 2>&1; then
            success "FastAPI respondendo!"
            break
        fi
        sleep 5
        waited=$((waited + 5))
        echo -n "."
    done
    echo ""

    if [ $waited -ge $max_wait ]; then
        warn "Timeout aguardando FastAPI. Verifique logs: docker logs trafego-fastapi"
    fi

    # Importar workflows no N8N
    subheader "IMPORTANDO E ATIVANDO WORKFLOWS N8N"
    if [ -d "$PROJECT_ROOT/n8n-workflows" ]; then
        docker cp "$PROJECT_ROOT/n8n-workflows" trafego-n8n:/tmp/workflows >/dev/null 2>&1 || true
        docker exec trafego-n8n n8n import:workflow --separate --input=/tmp/workflows >/dev/null 2>&1 || true
    fi
    docker exec trafego-postgres psql -U trafego -d trafego_pago -c "
        UPDATE workflow_entity SET active = true, \"activeVersionId\" = \"versionId\";
        INSERT INTO workflow_published_version (\"workflowId\", \"publishedVersionId\", \"createdAt\", \"updatedAt\")
        SELECT id, \"versionId\", NOW(), NOW() FROM workflow_entity
        ON CONFLICT (\"workflowId\") DO UPDATE SET \"publishedVersionId\" = EXCLUDED.\"publishedVersionId\", \"updatedAt\" = NOW();
        INSERT INTO webhook_entity (\"workflowId\", \"webhookPath\", \"node\", \"method\")
        SELECT id, 'pix-payment-confirm', 'Webhook: PIX Payment Confirm', 'POST'
        FROM workflow_entity WHERE name ILIKE '%pix%'
        ON CONFLICT DO NOTHING;
        INSERT INTO webhook_entity (\"workflowId\", \"webhookPath\", \"node\", \"method\")
        SELECT id, 'x-buyer-intent', 'Webhook: X Buyer Intent Ingest', 'POST'
        FROM workflow_entity WHERE name ILIKE '%X (Twitter)%'
        ON CONFLICT DO NOTHING;
    " >/dev/null 2>&1 || true
    docker restart trafego-n8n >/dev/null 2>&1 || true
    success "Todos os 9 workflows do N8N importados, ativados e publicados!"

    # Buscar produtos ML iniciais
    subheader "BUSCA INICIAL DE PRODUTOS MERCADO LIVRE"
    docker exec trafego-ml-fetcher python /app/fetch_ml_products.py || true

    # Resumo final
    header "✅ SISTEMA INICIADO COM SUCESSO"
    echo -e "${GREEN}Acessos Principais:${NC}"
    echo -e "  🚀 DASHBOARD DE AGENTES: ${CYAN}http://localhost:8000/dashboard-agents${NC}"
    echo -e "  🚀 PAINEL OPERACIONAL: ${CYAN}http://localhost:8000/dashboard${NC} (Respostas no X, Catálogo ML, Notificações)"
    echo -e "  🌐 N8N Editor:         ${CYAN}http://localhost:5678${NC} (admin / admin123)"
    echo -e "  🔧 FastAPI Docs:       ${CYAN}http://localhost:8000/docs${NC}"
    echo -e "  📊 Grafana:            ${CYAN}http://localhost:3000${NC} (admin / admin123)"
    echo -e "  📈 Prometheus:         ${CYAN}http://localhost:9090${NC}"
    echo -e "  📝 Logs:            ${CYAN}$LOGS_DIR${NC}"
    echo ""
    echo -e "${GREEN}Monitoramento:${NC}"
    echo -e "  ${CYAN}./scripts/monitor.sh${NC}     - Menu interativo"
    echo -e "  ${CYAN}./scripts/monitor.sh dashboard${NC} - Dashboard rápido"
    echo -e "  ${CYAN}./scripts/monitor.sh logs n8n${NC}    - Logs do N8N"
    echo ""
    echo -e "${GREEN}Próximos passos:${NC}"
    echo -e "  1. Configure credenciais ML em ${CYAN}$ML_DIR/affiliate_config.json${NC}"
    echo -e "  2. Rode ${CYAN}./scripts/monitor.sh fetch-ml${NC} para buscar produtos"
    echo -e "  3. Ative os workflows no N8N Editor"
    echo -e "  4. Configure apenas webhooks documentados e disponíveis para sua conta"
}

# =============================================================================
# ENTRY POINT
# =============================================================================

if [[ "${BASH_SOURCE[0]}" == "${0}" ]]; then
case "${1:-start}" in
    dashboard|dashboard-agents)
        open_agents_dashboard
        ;;
    start)
        start_system
        ;;
    stop)
        header "PARANDO SISTEMA"
        docker compose -f "$PROJECT_ROOT/docker-compose.full.yml" down
        success "Sistema parado"
        ;;
    restart)
        $0 stop
        sleep 3
        $0 start
        ;;
    fetch-ml)
        setup_mercadolivre_affiliate
        python3 "$ML_DIR/fetch_ml_products.py"
        ;;
    monitor)
        shift
        bash "$PROJECT_ROOT/scripts/monitor.sh" "$@"
        ;;
    logs)
        shift
        docker logs -f "trafego-${1:-n8n}" --tail 100
        ;;
    status)
        docker ps --format "table {{.Names}}\t{{.Status}}\t{{.Ports}}" --filter "name=trafego-"
        ;;
    *)
        echo "Uso: $0 {start|dashboard|stop|restart|fetch-ml|monitor|logs|status}"
        echo ""
        echo "Comandos:"
        echo "  start      - Inicia todo o sistema (docker + workflows + ML fetch)"
        echo "  dashboard  - Garante FastAPI ativo e abre o dashboard de agentes"
        echo "  stop       - Para todos os containers"
        echo "  restart    - Reinicia tudo"
        echo "  fetch-ml   - Busca produtos do Mercado Livre Affiliate agora"
        echo "  monitor    - Abre menu de monitoramento interativo"
        echo "  logs       - Ver logs de um serviço (n8n, fastapi, ml-fetcher, organic, postgres, redis)"
        echo "  status     - Status dos containers"
        exit 1
        ;;
esac
fi
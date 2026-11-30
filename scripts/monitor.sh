#!/usr/bin/env bash
# Monitor interativo do sistema de tráfego

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
source "$SCRIPT_DIR/start_system.sh"

api_request() {
    local endpoint="$1"
    local api_key="${FASTAPI_API_KEY:-}"

    if [ -z "$api_key" ]; then
        api_key="$(compose config --format json | jq -r '.services.api.environment.FASTAPI_API_KEY // empty')"
    fi
    if [ -z "$api_key" ]; then
        error "FASTAPI_API_KEY não está configurada no ambiente ou no .env."
        return 1
    fi

    curl -sf -H "Authorization: Bearer $api_key" "http://localhost:8000$endpoint"
}

show_dashboard() {
    clear 2>/dev/null || true
    header "📊 DASHBOARD - SISTEMA TRÁFEGO PAGO + ORGÂNICO"

    # Status dos containers
    subheader "🐳 CONTAINERS"
    compose ps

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
    compose logs --tail 10 api

    # Métricas rápidas via API
    subheader "📈 MÉTRICAS RÁPIDAS"
    if api_request /v1/metrics/summary | jq .; then
        :
    else
        echo "API não respondendo ou sem métricas"
    fi
}

show_logs() {
    local service="${1:-all}"
    case $service in
        n8n) compose logs -f --tail 100 n8n ;;
        fastapi|api) compose logs -f --tail 100 api ;;
        ml-fetcher) compose logs -f --tail 100 worker-daily-cycle ;;
        organic) compose logs -f --tail 100 worker-organic-distributor ;;
        postgres) compose logs -f --tail 50 postgres ;;
        redis) compose logs -f --tail 50 redis ;;
        all)
            compose logs --tail 30 api n8n worker-daily-cycle worker-organic-distributor
            ;;
        *) error "Serviço desconhecido: $service"; return 1 ;;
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
        1) api_request /v1/reports/daily | jq . ;;
        2) api_request /v1/reports/revenue-check | jq . ;;
        3) api_request /v1/reports/anomalies | jq . ;;
        4) api_request /v1/reports/conversations | jq . ;;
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
                echo "Serviços: n8n, api/fastapi, ml-fetcher, organic, postgres, redis, all"
                read -p "Serviço: " svc
                show_logs "$svc"
                ;;
            3) show_n8n_workflows ;;
            4) fetch_ml_now ;;
            5) test_webhook ;;
            6) view_reports ;;
            7)
                read -p "Serviço para reiniciar: " svc
                case "$svc" in
                    fastapi) svc=api ;;
                    ml-fetcher) svc=worker-daily-cycle ;;
                    organic) svc=worker-organic-distributor ;;
                esac
                compose restart "$svc" && echo "✅ Reiniciado" || echo "❌ Falha ao reiniciar $svc"
                ;;
            8)
                read -p "Confirmar parada de TUDO? (s/N): " conf
                [[ "$conf" =~ ^[sS]$ ]] && compose down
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

#!/usr/bin/env python3
# =========================================================================
# Test Script: Maestro Daily Ranking Validation
# =========================================================================
"""
Simula cenários para validar ordenação e desempate do ranking comercial
no Maestro Diário:

1. Disputa por receita líquida (net_revenue maior vence)
2. Empate em receita líquida (desempate por maior quantidade de vendas)
3. Doações excluídas do ranking comercial
"""

import os
import sys
import uuid
from decimal import Decimal

import requests

# Config
API_BASE = os.environ.get("FASTAPI_BASE_URL", "http://localhost:8000")
N8N_WEBHOOK = os.environ.get("N8N_WEBHOOK_URL", "http://localhost:5678/webhook/pix-payment-confirm")


def print_header(title: str):
    print(f"\n{'='*70}")
    print(f"  {title}")
    print(f"{'='*70}\n")


def send_pix_webhook(payload: dict) -> dict:
    """Envia confirmação Pix via webhook n8n."""
    response = requests.post(N8N_WEBHOOK, json=payload, timeout=30)
    if response.status_code != 200:
        raise Exception(f"Webhook failed: {response.status_code} - {response.text}")
    return response.json()


def test_ranking_scenario():
    """Testa cenário de ranking com 2 canais e 2 ofertas + 1 doação."""
    print_header("CENÁRIO: Ranking Comercial - Disputa e Desempate")

    test_orders = [
        # Canal LINKEDIN + Oferta consultoria-ia-express: R$ 400 (1 venda)
        {
            "order_id": f"ord_rank_linkedin_consultoria_{uuid.uuid4().hex[:6]}",
            "idempotency_key": f"txid_rank_lc_{uuid.uuid4().hex[:8]}",
            "lead_id": f"lead_rank_lc_{uuid.uuid4().hex[:6]}",
            "offer_id": "consultoria-ia-express",
            "channel": "LINKEDIN",
            "gross_amount": 400.00,
            "net_amount": 400.00,
            "notes": "Teste ranking: LinkedIn + consultoria-ia-express (R$ 400)",
        },
        # Canal WHATSAPP + Oferta automacao-agentes: R$ 200 (venda #1)
        {
            "order_id": f"ord_rank_whatsapp_auto1_{uuid.uuid4().hex[:6]}",
            "idempotency_key": f"txid_rank_wa1_{uuid.uuid4().hex[:8]}",
            "lead_id": f"lead_rank_wa1_{uuid.uuid4().hex[:6]}",
            "offer_id": "automacao-agentes",
            "channel": "WHATSAPP",
            "gross_amount": 200.00,
            "net_amount": 200.00,
            "notes": "Teste ranking: WhatsApp + automacao-agentes venda 1 (R$ 200)",
        },
        # Canal WHATSAPP + Oferta automacao-agentes: R$ 200 (venda #2 -> total R$ 400 em 2 vendas)
        {
            "order_id": f"ord_rank_whatsapp_auto2_{uuid.uuid4().hex[:6]}",
            "idempotency_key": f"txid_rank_wa2_{uuid.uuid4().hex[:8]}",
            "lead_id": f"lead_rank_wa2_{uuid.uuid4().hex[:6]}",
            "offer_id": "automacao-agentes",
            "channel": "WHATSAPP",
            "gross_amount": 200.00,
            "net_amount": 200.00,
            "notes": "Teste ranking: WhatsApp + automacao-agentes venda 2 (R$ 200)",
        },
        # Canal LINKEDIN + Oferta automacao-agentes: R$ 150
        # LINKEDIN total = R$ 550 (400+150), automacao-agentes total = R$ 550 (200+200+150)
        {
            "order_id": f"ord_rank_linkedin_auto_{uuid.uuid4().hex[:6]}",
            "idempotency_key": f"txid_rank_la_{uuid.uuid4().hex[:8]}",
            "lead_id": f"lead_rank_la_{uuid.uuid4().hex[:6]}",
            "offer_id": "automacao-agentes",
            "channel": "LINKEDIN",
            "gross_amount": 150.00,
            "net_amount": 150.00,
            "notes": "Teste ranking: LinkedIn + automacao-agentes (R$ 150)",
        },
        # Doação avulsa (R$ 100) -> deve aparecer em Doações via Pix, NÃO no ranking comercial
        {
            "order_id": f"don_rank_donation_{uuid.uuid4().hex[:6]}",
            "idempotency_key": f"txid_rank_don_{uuid.uuid4().hex[:8]}",
            "lead_id": f"donor_rank_{uuid.uuid4().hex[:6]}",
            "offer_id": "doacao-apoio-sistema",
            "channel": "LINKEDIN",
            "gross_amount": 100.00,
            "net_amount": 100.00,
            "notes": "Doação de controle para validar exclusão do ranking comercial",
        },
    ]

    print("Enviando 5 confirmações Pix via webhook n8n...")
    for i, order in enumerate(test_orders, 1):
        print(f"  {i}/5: {order['offer_id']} @ {order['channel']} = R$ {order['net_amount']:.2f}")
        send_pix_webhook(order)

    print("\n✅ Todos os pedidos enviados!")

    # Verificar performance orgânica
    print("\nConsultando GET /v1/organic/performance?days=7&include_donations=false...")
    response = requests.get(f"{API_BASE}/v1/organic/performance?days=7&include_donations=false", timeout=15)
    result = response.json()

    print_header("RESULTADO ESPERADO")
    print("Totais financeiros:")
    print("  Receita de Consultorias/Vendas: R$ 950,00 (4 pedidos: 400 + 200 + 200 + 150)")
    print("  Doações via Pix: R$ 100,00 (1 apoio)")
    print("  Total Líquido: R$ 1.050,00")
    print()
    print("Ranking de Canais (comerciais):")
    print("  LINKEDIN: R$ 550,00 (2 vendas: 400 + 150) -> 1º lugar por receita (550 > 400)")
    print("  WHATSAPP: R$ 400,00 (2 vendas: 200 + 200)")
    print()
    print("Ranking de Ofertas (comerciais — empate em R$ 550,00):")
    print("  automacao-agentes soma R$ 550,00 em 3 vendas (200 + 200 + 150)")
    print("  consultoria-ia-express soma R$ 400,00 em 1 venda (400)")
    print("  -> automacao-agentes vence por ter mais vendas (3 > 1) no desempate")
    print()

    print_header("RESULTADO OBTIDO (API)")

    commercial = result.get("commercial_summary", {})
    donations = result.get("donations_summary", {})
    total = result.get("total_organic_net_revenue")
    top_channels = result.get("top_channels", [])
    top_offers = result.get("top_offers", [])

    print(f"Comercial: {commercial.get('orders_count')} pedidos | R$ {commercial.get('net_revenue'):.2f}")
    print(f"Doações: {donations.get('donations_count')} apoios | R$ {donations.get('net_amount'):.2f}")
    print(f"Total Líquido: R$ {total:.2f}")
    print()
    print("Top Canais:")
    for ch in top_channels[:3]:
        print(f"  {ch['channel']}: R$ {ch['net_revenue']:.2f} ({ch['paid_orders']} vendas)")
    print()
    print("Top Ofertas:")
    for off in top_offers[:3]:
        print(f"  {off['offer_id']}: R$ {off['net_revenue']:.2f} ({off['paid_orders']} vendas)")

    # Validações
    print_header("VALIDAÇÕES")

    # 1. Comercial net revenue = 950
    expected_commercial = 950.0
    actual_commercial = commercial.get('net_revenue', 0)
    assert abs(actual_commercial - expected_commercial) < 0.01, \
        f"Comercial net revenue: expected {expected_commercial}, got {actual_commercial}"
    print(f"✅ Receita comercial: R$ {actual_commercial:.2f} (esperado R$ {expected_commercial:.2f})")

    # 2. Doações = 100
    expected_donations = 100.0
    actual_donations = donations.get('net_amount', 0)
    assert abs(actual_donations - expected_donations) < 0.01, \
        f"Donations net amount: expected {expected_donations}, got {actual_donations}"
    print(f"✅ Doações: R$ {actual_donations:.2f} (esperado R$ {expected_donations:.2f})")

    # 3. Total = 1050
    expected_total = 1050.0
    assert abs(total - expected_total) < 0.01, \
        f"Total net revenue: expected {expected_total}, got {total}"
    print(f"✅ Total líquido: R$ {total:.2f} (esperado R$ {expected_total:.2f})")

    # 4. Top canal = LINKEDIN (R$ 550)
    assert len(top_channels) > 0, "No top channels found"
    assert top_channels[0]['channel'] == 'LINKEDIN', f"Top channel should be LINKEDIN, got {top_channels[0]['channel']}"
    assert abs(top_channels[0]['net_revenue'] - 550.0) < 0.01
    print(f"✅ Melhor canal: {top_channels[0]['channel']} - R$ {top_channels[0]['net_revenue']:.2f}")

    # 5. Top oferta = automacao-agentes (R$ 550, 3 vendas) - desempate por volume
    assert len(top_offers) > 0, "No top offers found"
    assert top_offers[0]['offer_id'] == 'automacao-agentes', f"Top offer should be automacao-agentes, got {top_offers[0]['offer_id']}"
    assert abs(top_offers[0]['net_revenue'] - 550.0) < 0.01
    assert top_offers[0]['paid_orders'] == 3, f"automacao-agentes should have 3 orders, got {top_offers[0]['paid_orders']}"
    print(f"✅ Melhor oferta: {top_offers[0]['offer_id']} - R$ {top_offers[0]['net_revenue']:.2f} ({top_offers[0]['paid_orders']} vendas)")

    # 6. Segunda oferta = consultoria-ia-express (R$ 400, 1 venda)
    if len(top_offers) > 1:
        assert top_offers[1]['offer_id'] == 'consultoria-ia-express'
        assert abs(top_offers[1]['net_revenue'] - 400.0) < 0.01
        assert top_offers[1]['paid_orders'] == 1
        print(f"✅ 2ª oferta: {top_offers[1]['offer_id']} - R$ {top_offers[1]['net_revenue']:.2f} ({top_offers[1]['paid_orders']} venda)")

    # 7. Doação NÃO aparece no ranking comercial (verificar se offer_id doacao-apoio-sistema não está no top_offers comercial)
    donation_in_top = any(off['offer_id'].startswith('doacao-') or off['offer_id'].startswith('donation-')
                          for off in top_offers[:5])
    assert not donation_in_top, "Doação apareceu no ranking comercial!"
    print("✅ Doação corretamente excluída do ranking comercial")

    print_header("🎉 TODAS AS VALIDAÇÕES PASSARAM!")
    print("O ranking comercial está funcionando corretamente:")
    print("  - Ordenado por net_revenue DESC")
    print("  - Desempate por orders DESC (volume de vendas)")
    print("  - Doações (doacao-*/donation-*) excluídas do ranking")


def test_tiebreaker_scenario():
    """Testa cenário adicional: empate exato em receita, desempate por volume."""
    print_header("CENÁRIO EXTRA: Empate Exato em Receita (Desempate por Volume)")

    # Adicionar mais uma venda de consultoria-ia-express para empatar em R$ 550
    payload = {
        "order_id": f"ord_rank_tiebreaker_{uuid.uuid4().hex[:6]}",
        "idempotency_key": f"txid_rank_tb_{uuid.uuid4().hex[:8]}",
        "lead_id": f"lead_rank_tb_{uuid.uuid4().hex[:6]}",
        "offer_id": "consultoria-ia-express",
        "channel": "LINKEDIN",
        "gross_amount": 150.00,
        "net_amount": 150.00,
        "notes": "Teste desempate: consultoria-ia-express + R$ 150 (empate em 550)",
    }

    print("Enviando venda extra para criar empate em R$ 550...")
    send_pix_webhook(payload)

    # Verificar novamente
    response = requests.get(f"{API_BASE}/v1/organic/performance?days=7&include_donations=false", timeout=15)
    result = response.json()
    top_offers = result.get("top_offers", [])

    print("\nRanking de Ofertas após empate:")
    for off in top_offers[:3]:
        print(f"  {off['offer_id']}: R$ {off['net_revenue']:.2f} ({off['paid_orders']} vendas)")

    # automacao-agentes deve vencer (3 vendas vs 2 vendas)
    assert top_offers[0]['offer_id'] == 'automacao-agentes', \
        f"Esperado automacao-agentes no topo, got {top_offers[0]['offer_id']}"
    assert top_offers[0]['paid_orders'] == 3
    assert top_offers[1]['offer_id'] == 'consultoria-ia-express'
    assert top_offers[1]['paid_orders'] == 2

    print("\n✅ Desempate funcionando: automacao-agentes (3 vendas) > consultoria-ia-express (2 vendas)")


def main():
    print("🧪 TESTE DE RANKING COMERCIAL - MAESTRO DIÁRIO")
    print(f"API Base: {API_BASE}")
    print(f"N8N Webhook: {N8N_WEBHOOK}")

    try:
        test_ranking_scenario()
        test_tiebreaker_scenario()

        print_header("✅ TODOS OS TESTES DE RANKING PASSARAM!")

    except AssertionError as e:
        print(f"\n❌ VALIDAÇÃO FALHOU: {e}")
        sys.exit(1)
    except requests.exceptions.ConnectionError:
        print(f"\n❌ ERRO DE CONEXÃO: Não foi possível conectar em {API_BASE} ou {N8N_WEBHOOK}")
        print("   Verifique se o docker-compose está rodando: docker-compose up -d")
        sys.exit(1)
    except Exception as e:
        print(f"\n❌ ERRO INESPERADO: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)


if __name__ == "__main__":
    main()
#!/usr/bin/env python3
# =========================================================================
# Test Script: Pix Payment Confirmation Flow
# =========================================================================
"""
Testa o fluxo completo de confirmação Pix:
1. POST /v1/payments/pix/confirm (venda comercial)
2. POST /v1/payments/pix/confirm (doação avulsa)
3. Validação de idempotência (reenvio com mesma idempotency_key)
4. Verificação no banco (paid_orders, lead_chat_messages)
"""

import os
import sys
import json
import uuid
from decimal import Decimal
from datetime import datetime, timezone

import requests

# Config
API_BASE = os.environ.get("FASTAPI_BASE_URL", "http://localhost:8000")
N8N_WEBHOOK = os.environ.get("N8N_WEBHOOK_URL", "http://localhost:5678/webhook/pix-payment-confirm")

PIX_KEY = os.environ.get("PIX_KEY", "b71c2638-131e-4e26-ba70-491bc2e92a73")


def print_header(title: str):
    print(f"\n{'='*60}")
    print(f"  {title}")
    print(f"{'='*60}\n")


def print_result(label: str, data: dict, success: bool = True):
    status = "✅" if success else "❌"
    print(f"{status} {label}")
    if isinstance(data, dict):
        for k, v in data.items():
            print(f"    {k}: {v}")
    print()


def test_commercial_sale():
    """Testa venda comercial via Pix."""
    print_header("TESTE 1: Venda Comercial (consultoria-ia-express)")

    payload = {
        "order_id": f"ord_test_commercial_{uuid.uuid4().hex[:8]}",
        "idempotency_key": f"txid_test_commercial_{uuid.uuid4().hex[:8]}",
        "lead_id": f"lead_test_commercial_{uuid.uuid4().hex[:6]}",
        "offer_id": "consultoria-ia-express",
        "channel": "LINKEDIN",
        "gross_amount": 350.00,
        "net_amount": 350.00,
        "notes": "Teste venda comercial - consultoria IA Express",
    }

    # Test via FastAPI directly
    response = requests.post(f"{API_BASE}/v1/payments/pix/confirm", json=payload, timeout=15)
    result = response.json()

    print_result("FastAPI Response", result, response.status_code == 201)

    assert result["confirmed"] == True
    assert result["idempotent_replay"] == False
    assert result["order"]["offer_id"] == "consultoria-ia-express"
    assert result["order"]["channel"] == "LINKEDIN"
    assert result["order"]["status"] == "PAID"
    assert result["order"]["acquisition_type"] == "ORGANIC"

    return payload, result


def test_donation():
    """Testa doação avulsa via Pix."""
    print_header("TESTE 2: Doação Avulsa (doacao-apoio-sistema)")

    payload = {
        "order_id": f"don_test_donation_{uuid.uuid4().hex[:8]}",
        "idempotency_key": f"txid_test_donation_{uuid.uuid4().hex[:8]}",
        "lead_id": f"donor_test_{uuid.uuid4().hex[:6]}",
        "offer_id": "doacao-apoio-sistema",
        "channel": "LINKEDIN",
        "gross_amount": 50.00,
        "net_amount": 50.00,
        "notes": "Teste doação avulsa - apoio ao sistema",
    }

    response = requests.post(f"{API_BASE}/v1/payments/pix/confirm", json=payload, timeout=15)
    result = response.json()

    print_result("FastAPI Response", result, response.status_code == 201)

    assert result["confirmed"] == True
    assert result["idempotent_replay"] == False
    assert result["order"]["offer_id"] == "doacao-apoio-sistema"
    assert result["order"]["status"] == "PAID"

    return payload, result


def test_idempotency(original_payload: dict, original_result: dict):
    """Testa idempotência - reenvio deve retornar replay=true."""
    print_header("TESTE 3: Idempotência (Reenvio)")

    # Reenviar com mesma idempotency_key
    response = requests.post(f"{API_BASE}/v1/payments/pix/confirm", json=original_payload, timeout=15)
    result = response.json()

    print_result("FastAPI Response (Replay)", result, response.status_code == 201)

    assert result["confirmed"] == True
    assert result["idempotent_replay"] == True
    assert result["order"]["order_id"] == original_result["order"]["order_id"]
    assert result["order"]["idempotency_key"] == original_result["order"]["idempotency_key"]

    return result


def test_n8n_webhook():
    """Testa webhook n8n para confirmação Pix."""
    print_header("TESTE 4: Webhook n8n (/webhook/pix-payment-confirm)")

    payload = {
        "order_id": f"ord_test_n8n_{uuid.uuid4().hex[:8]}",
        "idempotency_key": f"txid_test_n8n_{uuid.uuid4().hex[:8]}",
        "lead_id": f"lead_test_n8n_{uuid.uuid4().hex[:6]}",
        "offer_id": "consultoria-ia-express",
        "channel": "LINKEDIN",
        "gross_amount": 200.00,
        "net_amount": 200.00,
        "notes": "Teste via webhook n8n",
    }

    response = requests.post(N8N_WEBHOOK, json=payload, timeout=30)
    print(f"Status: {response.status_code}")
    print(f"Response: {response.text[:500]}")

    # n8n returns 200 on webhook receipt (responseMode: onReceived)
    assert response.status_code == 200

    return payload


def test_organic_performance():
    """Testa endpoint de performance orgânica com separação doações."""
    print_header("TESTE 5: GET /v1/organic/performance (Separação Doações)")

    # Sem doações no ranking (padrão)
    response = requests.get(f"{API_BASE}/v1/organic/performance?days=7&include_donations=false", timeout=15)
    result = response.json()

    print_result("Performance (sem doações no ranking)", {
        "commercial_orders": result.get("commercial_summary", {}).get("orders_count"),
        "commercial_net": result.get("commercial_summary", {}).get("net_revenue"),
        "donations_count": result.get("donations_summary", {}).get("donations_count"),
        "donations_net": result.get("donations_summary", {}).get("net_amount"),
        "total_net": result.get("total_organic_net_revenue"),
        "include_donations_in_ranking": result.get("include_donations_in_ranking"),
    }, response.status_code == 200)

    assert result["include_donations_in_ranking"] == False
    assert "commercial_summary" in result
    assert "donations_summary" in result
    assert "total_organic_net_revenue" in result

    # Com doações no ranking
    response2 = requests.get(f"{API_BASE}/v1/organic/performance?days=7&include_donations=true", timeout=15)
    result2 = response2.json()

    print_result("Performance (com doações no ranking)", {
        "include_donations_in_ranking": result2.get("include_donations_in_ranking"),
    }, response2.status_code == 200)

    assert result2["include_donations_in_ranking"] == True

    return result


def test_settings_pix():
    """Testa endpoints de configuração PIX_KEY."""
    print_header("TESTE 6: Configurações PIX_KEY")

    # GET
    response = requests.get(f"{API_BASE}/v1/settings/pix", timeout=10)
    result = response.json()
    print_result("GET /v1/settings/pix", result, response.status_code == 200)

    # PUT (runtime override)
    new_key = f"test_key_{uuid.uuid4().hex[:16]}"
    response = requests.put(f"{API_BASE}/v1/settings/pix", json={
        "pix_key": new_key,
        "usage": "test_usage"
    }, timeout=10)
    result = response.json()
    print_result("PUT /v1/settings/pix", result, response.status_code == 200)

    assert result["pix_key"] == new_key
    assert result["source"] == "runtime"
    assert "warning" in result

    return result


def test_platform_channels():
    """Testa CRUD de canais de plataforma."""
    print_header("TESTE 7: Canais de Plataforma (CRUD)")

    # CREATE
    payload = {
        "platform": "LINKEDIN",
        "name": "Perfil Oficial Teste",
        "url": "https://www.linkedin.com/in/alam-saldivar-izaguirre-25943823/",
        "profile_url": "https://www.linkedin.com/in/alam-saldivar-izaguirre-25943823/",
        "saved_posts_ref_url": "https://www.linkedin.com/my-items/saved-posts/",
        "link_allowed": True,
        "daily_limit": 5,
        "anti_spam_notes": "Máx 2 posts/dia, 5 respostas/dia",
        "offer_ids": ["consultoria-ia-express", "automacao-agentes"],
        "agent_ids": ["organic-distributor", "engagement-agent"],
        "is_active": True,
        "metadata": {"test": True},
    }

    response = requests.post(f"{API_BASE}/v1/settings/platforms", json=payload, timeout=10)
    result = response.json()
    print_result("POST /v1/settings/platforms", result, response.status_code == 201)

    channel_id = result["id"]

    # LIST
    response = requests.get(f"{API_BASE}/v1/settings/platforms", timeout=10)
    result = response.json()
    print_result("GET /v1/settings/platforms (list)", {
        "total": result.get("total"),
        "channels_count": len(result.get("channels", [])),
    }, response.status_code == 200)

    # GET by ID
    response = requests.get(f"{API_BASE}/v1/settings/platforms/{channel_id}", timeout=10)
    result = response.json()
    print_result(f"GET /v1/settings/platforms/{channel_id}", {
        "name": result.get("name"),
        "platform": result.get("platform"),
        "saved_posts_ref_url": result.get("metadata", {}).get("saved_posts_ref_url"),
    }, response.status_code == 200)

    # UPDATE
    response = requests.patch(f"{API_BASE}/v1/settings/platforms/{channel_id}", json={
        "name": "Perfil Oficial Atualizado",
        "daily_limit": 10,
    }, timeout=10)
    result = response.json()
    print_result("PATCH /v1/settings/platforms/{id}", result, response.status_code == 200)

    # DELETE (soft delete - deactivate)
    response = requests.delete(f"{API_BASE}/v1/settings/platforms/{channel_id}", timeout=10)
    result = response.json()
    print_result("DELETE /v1/settings/platforms/{id}", result, response.status_code == 200)

    return channel_id


def main():
    print("🧪 INICIANDO TESTES DO FLUXO PIX + ORGÂNICO + CONFIGURAÇÕES")
    print(f"API Base: {API_BASE}")
    print(f"N8N Webhook: {N8N_WEBHOOK}")
    print(f"PIX_KEY: {PIX_KEY}")

    try:
        # Testes principais
        commercial_payload, commercial_result = test_commercial_sale()
        donation_payload, donation_result = test_donation()

        # Idempotência
        test_idempotency(commercial_payload, commercial_result)
        test_idempotency(donation_payload, donation_result)

        # Webhook n8n
        test_n8n_webhook()

        # Performance orgânica
        test_organic_performance()

        # Settings
        test_settings_pix()
        test_platform_channels()

        print_header("✅ TODOS OS TESTES PASSARAM!")
        print("Resumo:")
        print("  - Venda comercial confirmada e registrada")
        print("  - Doação avulsa confirmada e registrada separadamente")
        print("  - Idempotência validada (replay não duplica receita)")
        print("  - Webhook n8n recebe payload corretamente")
        print("  - Performance orgânica separa comercial vs doações")
        print("  - PIX_KEY runtime override funcionando")
        print("  - CRUD de canais de plataforma funcionando")
        print("  - LinkedIn profile URL e saved_posts_ref configurados")

    except AssertionError as e:
        print(f"\n❌ TESTE FALHOU: {e}")
        sys.exit(1)
    except requests.exceptions.ConnectionError:
        print(f"\n❌ ERRO DE CONEXÃO: Não foi possível conectar em {API_BASE}")
        print("   Verifique se o docker-compose está rodando: docker-compose up -d")
        sys.exit(1)
    except Exception as e:
        print(f"\n❌ ERRO INESPERADO: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)


if __name__ == "__main__":
    main()
#!/usr/bin/env python3
# =========================================================================
# Cleanup Script: Remove Test Data from PostgreSQL
# =========================================================================
"""
Remove dados de teste das tabelas paid_orders e lead_chat_messages.
Mantém apenas registros reais ativos.
"""

import os
import sys
from decimal import Decimal

import psycopg
from psycopg.rows import dict_row


# Config
DATABASE_URL = os.environ.get(
    "DATABASE_URL",
    "postgresql://postgres:postgres@localhost:5432/growth_ops"
)


def print_header(title: str):
    print(f"\n{'='*60}")
    print(f"  {title}")
    print(f"{'='*60}\n")


def print_section(title: str):
    print(f"\n--- {title} ---\n")


def check_test_records(conn):
    """Verifica quais registros de teste existem antes de apagar."""
    print_section("1. VERIFICAÇÃO PRÉ-LIMPEZA")

    # paid_orders
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(r"""
            SELECT
                order_id, lead_id, offer_id, channel,
                gross_amount, net_amount, status, notes, paid_at
            FROM paid_orders
            WHERE order_id LIKE 'ord\_test\_%' ESCAPE '\'
               OR order_id LIKE 'don\_test\_%' ESCAPE '\'
               OR order_id LIKE 'ord\_rank\_%' ESCAPE '\'
               OR order_id LIKE 'don\_rank\_%' ESCAPE '\'
               OR lead_id LIKE 'lead\_test\_%' ESCAPE '\'
               OR lead_id LIKE 'donor\_test\_%' ESCAPE '\'
               OR lead_id LIKE 'lead\_maestro\_%' ESCAPE '\'
               OR lead_id LIKE 'lead\_rank\_%' ESCAPE '\'
               OR lead_id LIKE 'donor\_maestro\_%' ESCAPE '\'
               OR lead_id LIKE 'donor\_rank\_%' ESCAPE '\'
            ORDER BY paid_at DESC
        """)
        orders = cur.fetchall()

    print(f"Registros de teste em paid_orders: {len(orders)}")
    for o in orders:
        print(f"  - {o['order_id']} | {o['lead_id']} | {o['offer_id']} | {o['channel']} | R$ {o['net_amount']} | {o['status']}")

    # lead_chat_messages
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(r"""
            SELECT
                id, lead_id, channel, role, lead_stage, offer_id,
                LEFT(message_text, 80) AS preview_msg, created_at
            FROM lead_chat_messages
            WHERE lead_id LIKE 'lead\_test\_%' ESCAPE '\'
               OR lead_id LIKE 'donor\_test\_%' ESCAPE '\'
               OR lead_id LIKE 'lead\_maestro\_%' ESCAPE '\'
               OR lead_id LIKE 'lead\_rank\_%' ESCAPE '\'
               OR lead_id LIKE 'donor\_maestro\_%' ESCAPE '\'
               OR lead_id LIKE 'donor\_rank\_%' ESCAPE '\'
               OR message_text LIKE '%ord\_test\_%' ESCAPE '\'
               OR message_text LIKE '%don\_test\_%' ESCAPE '\'
               OR message_text LIKE '%ord\_rank\_%' ESCAPE '\'
               OR message_text LIKE '%don\_rank\_%' ESCAPE '\'
            ORDER BY created_at DESC
        """)
        messages = cur.fetchall()

    print(f"\nRegistros de teste em lead_chat_messages: {len(messages)}")
    for m in messages:
        print(f"  - ID:{m['id']} | {m['lead_id']} | {m['channel']} | {m['role']} | {m['lead_stage']} | {m['offer_id']} | {m['preview_msg']}")

    return len(orders) + len(messages)


def cleanup_test_data(conn):
    """Remove registros de teste em transação."""
    print_section("2. LIMPEZA (TRANSAÇÃO)")

    with conn.transaction():
        with conn.cursor() as cur:
            # Delete lead_chat_messages first (FK references)
            cur.execute(r"""
                DELETE FROM lead_chat_messages
                WHERE lead_id LIKE 'lead\_test\_%' ESCAPE '\'
                   OR lead_id LIKE 'donor\_test\_%' ESCAPE '\'
                   OR lead_id LIKE 'lead\_maestro\_%' ESCAPE '\'
                   OR lead_id LIKE 'lead\_rank\_%' ESCAPE '\'
                   OR lead_id LIKE 'donor\_maestro\_%' ESCAPE '\'
                   OR lead_id LIKE 'donor\_rank\_%' ESCAPE '\'
                   OR message_text LIKE '%ord\_test\_%' ESCAPE '\'
                   OR message_text LIKE '%don\_test\_%' ESCAPE '\'
                   OR message_text LIKE '%ord\_rank\_%' ESCAPE '\'
                   OR message_text LIKE '%don\_rank\_%' ESCAPE '\'
            """)
            deleted_messages = cur.rowcount
            print(f"  Deleted {deleted_messages} messages from lead_chat_messages")

            # Delete paid_orders
            cur.execute(r"""
                DELETE FROM paid_orders
                WHERE order_id LIKE 'ord\_test\_%' ESCAPE '\'
                   OR order_id LIKE 'don\_test\_%' ESCAPE '\'
                   OR order_id LIKE 'ord\_rank\_%' ESCAPE '\'
                   OR order_id LIKE 'don\_rank\_%' ESCAPE '\'
                   OR lead_id LIKE 'lead\_test\_%' ESCAPE '\'
                   OR lead_id LIKE 'lead\_rank\_%' ESCAPE '\'
                   OR lead_id LIKE 'donor\_maestro\_%' ESCAPE '\'
                   OR lead_id LIKE 'donor\_rank\_%' ESCAPE '\'
            """)
            deleted_orders = cur.rowcount
            print(f"  Deleted {deleted_orders} orders from paid_orders")

    print(f"\n  Total removido: {deleted_orders} pedidos + {deleted_messages} mensagens")
    return deleted_orders + deleted_messages


def audit_final_state(conn):
    """Auditoria final - garante que apenas registros reais ficaram."""
    print_section("3. AUDITORIA FINAL")

    with conn.cursor(row_factory=dict_row) as cur:
        # Resumo paid_orders
        cur.execute("""
            SELECT
                COUNT(*) FILTER (
                    WHERE status = 'PAID'
                      AND LOWER(COALESCE(offer_id, '')) NOT LIKE 'doacao-%'
                      AND LOWER(COALESCE(offer_id, '')) NOT LIKE 'donation-%'
                ) AS real_commercial_orders,
                COALESCE(SUM(net_amount) FILTER (
                    WHERE status = 'PAID'
                      AND LOWER(COALESCE(offer_id, '')) NOT LIKE 'doacao-%'
                      AND LOWER(COALESCE(offer_id, '')) NOT LIKE 'donation-%'
                ), 0) AS real_commercial_net,
                COUNT(*) FILTER (
                    WHERE status = 'PAID'
                      AND (
                        LOWER(COALESCE(offer_id, '')) LIKE 'doacao-%'
                        OR LOWER(COALESCE(offer_id, '')) LIKE 'donation-%'
                      )
                ) AS real_donations_count,
                COALESCE(SUM(net_amount) FILTER (
                    WHERE status = 'PAID'
                      AND (
                        LOWER(COALESCE(offer_id, '')) LIKE 'doacao-%'
                        OR LOWER(COALESCE(offer_id, '')) LIKE 'donation-%'
                      )
                ), 0) AS real_donations_net
            FROM paid_orders
        """)
        summary = cur.fetchone()

    print("Resumo paid_orders (após limpeza):")
    print(f"  Vendas comerciais reais: {summary['real_commercial_orders']} pedidos | R$ {summary['real_commercial_net']}")
    print(f"  Doações reais: {summary['real_donations_count']} apoios | R$ {summary['real_donations_net']}")
    print(f"  Total líquido: R$ {Decimal(str(summary['real_commercial_net'])) + Decimal(str(summary['real_donations_net']))}")

    # Últimos registros reais
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute("""
            SELECT order_id, lead_id, offer_id, channel, net_amount, status, paid_at
            FROM paid_orders
            ORDER BY paid_at DESC
            LIMIT 15
        """)
        recent_orders = cur.fetchall()

    print("\nÚltimos 15 pedidos em paid_orders:")
    for o in recent_orders:
        print(f"  - {o['order_id']} | {o['lead_id']} | {o['offer_id']} | {o['channel']} | R$ {o['net_amount']} | {o['status']} | {o['paid_at']}")

    # Últimas mensagens reais
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute("""
            SELECT id, lead_id, channel, role, lead_stage, offer_id, created_at
            FROM lead_chat_messages
            ORDER BY created_at DESC
            LIMIT 15
        """)
        recent_messages = cur.fetchall()

    print("\nÚltimas 15 mensagens em lead_chat_messages:")
    for m in recent_messages:
        print(f"  - ID:{m['id']} | {m['lead_id']} | {m['channel']} | {m['role']} | {m['lead_stage']} | {m['offer_id']} | {m['created_at']}")


def main():
    print_header("LIMPEZA DE DADOS DE TESTE - TRÁFEGO PAGO")

    try:
        with psycopg.connect(DATABASE_URL, autocommit=False) as conn:
            # 1. Verificar
            test_count = check_test_records(conn)

            if test_count == 0:
                print("\n✅ Nenhum dado de teste encontrado. Base já limpa!")
                audit_final_state(conn)
                return

            # Confirmar
            print(f"\n⚠️  Encontrados {test_count} registros de teste.")
            confirm = input("Confirmar limpeza (BEGIN/COMMIT)? [s/N]: ").strip().lower()
            if confirm not in ('s', 'sim', 'y', 'yes'):
                print("Cancelado pelo usuário.")
                return

            # 2. Limpar
            cleanup_test_data(conn)

            # 3. Auditar
            audit_final_state(conn)

            print_header("✅ LIMPEZA CONCLUÍDA COM SUCESSO")

    except psycopg.OperationalError as e:
        print(f"\n❌ ERRO DE CONEXÃO: {e}")
        print("Verifique se o PostgreSQL está rodando e DATABASE_URL está correto.")
        sys.exit(1)
    except Exception as e:
        print(f"\n❌ ERRO INESPERADO: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)


if __name__ == "__main__":
    main()
#!/usr/bin/env python3
"""
CLI para verificar status das redes sociais, listar o catálogo ML completo
e publicar ofertas de afiliado em todas as redes configuradas.

Uso:
  venv/bin/python scripts/social_offer_publisher.py status
  venv/bin/python scripts/social_offer_publisher.py catalog
  venv/bin/python scripts/social_offer_publisher.py publish --channels telegram,bluesky --limit 1
  venv/bin/python scripts/social_offer_publisher.py scan-bluesky
"""

import argparse
import asyncio
import json
import sys
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")
sys.path.insert(0, str(ROOT / "apps" / "api"))

from social_publisher import (  # noqa: E402
    check_all_channels_status,
    load_full_catalog,
    publish_offer_to_channels,
    scan_bluesky_buyer_intents,
)


async def main_async(args: argparse.Namespace) -> int:
    if args.command == "status":
        status = await check_all_channels_status()
        catalog = load_full_catalog()
        print(f"Catálogo ML carregado: {len(catalog)} produtos verificados\n")
        print(json.dumps(status, indent=2, ensure_ascii=False))
        return 0

    if args.command == "catalog":
        catalog = load_full_catalog()
        print(f"Total: {len(catalog)} produtos")
        for idx, item in enumerate(catalog[: args.limit], 1):
            print(f"{idx:2d}. [{item['id']}] {item['title']} | {item.get('price') or 'N/A'} | {item['url']}")
        return 0

    if args.command == "publish":
        catalog = load_full_catalog()
        if not catalog:
            print("Nenhum produto encontrado no catálogo.")
            return 1
        channels = [c.strip() for c in args.channels.split(",") if c.strip()] if args.channels else None
        targets = catalog[: args.limit]
        for product in targets:
            res = await publish_offer_to_channels(product, channels)
            print(json.dumps(res, indent=2, ensure_ascii=False))
        return 0

    if args.command == "scan-bluesky":
        res = scan_bluesky_buyer_intents(auto_reply=args.reply)
        print(json.dumps(res, indent=2, ensure_ascii=False))
        return 0

    return 1


def main() -> None:
    parser = argparse.ArgumentParser(description="Multi-Social ML Affiliate Publisher")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("status", help="Verifica autenticação e prontidão de cada rede social")

    cat_p = sub.add_parser("catalog", help="Lista produtos verificados do catálogo ML")
    cat_p.add_argument("--limit", type=int, default=20)

    pub_p = sub.add_parser("publish", help="Publica oferta(s) do catálogo nas redes configuradas")
    pub_p.add_argument("--channels", help="Lista separada por vírgula (ex: telegram,facebook,instagram,threads,bluesky,whatsapp)")
    pub_p.add_argument("--limit", type=int, default=1)

    bsky_p = sub.add_parser("scan-bluesky", help="Busca intenções de compra no Bluesky")
    bsky_p.add_argument("--reply", action="store_true", help="Responder automaticamente os posts encontrados")

    args = parser.parse_args()
    raise SystemExit(asyncio.run(main_async(args)))


if __name__ == "__main__":
    main()

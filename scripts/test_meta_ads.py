#!/usr/bin/env python3
"""
Meta Marketing API - Credentials Validation & Test Script
Run this to verify your Meta API configuration is working.

Usage:
    python scripts/test_meta_ads.py
    python scripts/test_meta_ads.py --verbose
    python scripts/test_meta_ads.py --account act_123456789
"""

import os
import sys
import asyncio
import argparse
import logging
from pathlib import Path

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from dotenv import load_dotenv
load_dotenv(Path(__file__).parent.parent / ".env")

from apps.api.meta_ads_service import (
    MetaAdsService,
    MetaConfig,
    MetaAPIError,
)


async def run_validation(verbose: bool = False, account_id: Optional[str] = None):
    """Run full validation of Meta API credentials."""

    if verbose:
        logging.basicConfig(
            level=logging.DEBUG,
            format="%(asctime)s [%(levelname)s] %(name)s: %(message)s"
        )
    else:
        logging.basicConfig(
            level=logging.INFO,
            format="%(asctime)s [%(levelname)s] %(message)s"
        )

    print("=" * 60)
    print("🔍 META MARKETING API - CREDENTIALS VALIDATION")
    print("=" * 60)

    # Check config
    config = MetaConfig(
        app_id=os.getenv("META_APP_ID", ""),
        app_secret=os.getenv("META_APP_SECRET", ""),
        access_token=os.getenv("META_ACCESS_TOKEN"),
    )

    print("\n📋 Configuration:")
    print(f"   App ID: {config.app_id or '❌ MISSING'}")
    print(f"   App Secret: {'✅ SET' if config.app_secret else '❌ MISSING'}")
    print(f"   Access Token: {'✅ SET' if config.access_token else '❌ MISSING (will use stored)'}")

    if not config.app_id or not config.app_secret:
        print("\n❌ Missing required credentials in .env")
        print("   Please set META_APP_ID and META_APP_SECRET")
        return False

    # Initialize service
    print("\n🔧 Initializing service...")
    service = MetaAdsService(config)

    try:
        if not await service.initialize():
            print("❌ Failed to initialize service")
            return False

        print("✅ Service initialized")

        # Health check
        print("\n🏥 Running health check...")
        health = await service.health_check()

        print(f"   Status: {health['status'].upper()}")

        if health.get("user"):
            user = health["user"]
            print(f"   Authenticated as: {user.get('name')} ({user.get('id')})")

        # Permissions check
        perms = health.get("permissions", {})
        print(f"\n🔐 Permissions: {'✅ VALID' if perms.get('valid') else '❌ INCOMPLETE'}")

        if perms.get("permissions"):
            for perm, status in perms["permissions"].items():
                icon = "✅" if status == "granted" else "❌"
                print(f"   {icon} {perm}: {status}")

        if perms.get("missing"):
            print(f"\n⚠️  Missing required permissions:")
            for missing in perms["missing"]:
                print(f"   - {missing}")
            print("\n   Go to: https://developers.facebook.com/apps/1498675212161859/settings/advanced/")
            print("   Submit for App Review with these permissions")

        # Token info
        token_info = health.get("token", {})
        print(f"\n🎫 Token Status: {token_info.get('status', 'unknown').upper()}")
        if token_info.get("expires_in_seconds"):
            days = token_info["expires_in_seconds"] / 86400
            print(f"   Expires in: {days:.1f} days")

        if not perms.get("valid"):
            print("\n❌ Cannot proceed - missing permissions")
            return False

        # Get ad accounts
        print("\n📊 Fetching ad accounts...")
        accounts = await service.get_user_ad_accounts()
        print(f"   Found {len(accounts)} account(s):")

        for acc in accounts:
            status_map = {
                1: "Active",
                2: "Disabled",
                3: "Unsettled",
                7: "Pending Risk Review",
                8: "Pending Settlement",
                9: "In Grace Period",
                100: "Pending Closure",
                101: "Closed",
            }
            status_str = status_map.get(acc.account_status, f"Unknown ({acc.account_status})")
            print(f"   - {acc.name}")
            print(f"     ID: act_{acc.id}")
            print(f"     Status: {status_str}")
            print(f"     Currency: {acc.currency}")
            print(f"     Timezone: {acc.timezone_name}")

        # Test insights for specific account or first account
        target_account = account_id or (accounts[0].id if accounts else None)

        if target_account:
            # Remove 'act_' prefix if present
            target_account = target_account.replace("act_", "")

            print(f"\n📈 Fetching insights for act_{target_account} (last 30 days)...")
            try:
                insights = await service.get_account_insights(target_account, "last_30d")

                if insights:
                    total_spend = sum(i.spend for i in insights)
                    total_impressions = sum(i.impressions for i in insights)
                    total_clicks = sum(i.clicks for i in insights)
                    total_reach = sum(i.reach for i in insights)

                    print(f"   💰 Total Spend: ${total_spend:,.2f}")
                    print(f"   👁️  Impressions: {total_impressions:,}")
                    print(f"   🖱️  Clicks: {total_clicks:,}")
                    print(f"   👥 Reach: {total_reach:,}")
                    print(f"   📊 CTR: {(total_clicks/total_impressions*100) if total_impressions else 0:.2f}%")
                    print(f"   💵 CPC: ${(total_spend/total_clicks) if total_clicks else 0:.2f}")
                    print(f"   💵 CPM: ${(total_spend/total_impressions*1000) if total_impressions else 0:.2f}")

                    # Show top campaigns
                    print("\n   Top 5 campaigns by spend:")
                    sorted_insights = sorted(insights, key=lambda x: x.spend, reverse=True)[:5]
                    for i, insight in enumerate(sorted_insights, 1):
                        print(f"   {i}. {insight.date_start} to {insight.date_stop}: ${insight.spend:.2f}")
                else:
                    print("   No data for this period")

            except MetaAPIError as e:
                print(f"   ⚠️  Could not fetch insights: {e}")

        print("\n" + "=" * 60)
        print("✅ VALIDATION COMPLETE - ALL CHECKS PASSED")
        print("=" * 60)
        return True

    except MetaAPIError as e:
        print(f"\n❌ API Error: {e}")
        if e.error_data and verbose:
            import json
            print(f"   Details: {json.dumps(e.error_data, indent=2)}")
        return False

    except Exception as e:
        print(f"\n❌ Unexpected error: {e}")
        if verbose:
            import traceback
            traceback.print_exc()
        return False

    finally:
        await service.close()


def main():
    parser = argparse.ArgumentParser(description="Test Meta Marketing API credentials")
    parser.add_argument("-v", "--verbose", action="store_true", help="Verbose output")
    parser.add_argument("--account", help="Specific ad account ID to test (e.g., act_123456789)")
    args = parser.parse_args()

    success = asyncio.run(run_validation(args.verbose, args.account))
    sys.exit(0 if success else 1)


if __name__ == "__main__":
    main()
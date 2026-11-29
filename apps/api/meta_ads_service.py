"""
Meta (Facebook/Instagram) Marketing API Service
Production-ready integration with token management, retry logic, and error handling.
"""

import os
import json
import logging
import asyncio
from datetime import datetime, timedelta
from typing import Dict, Any, Optional, List
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlencode

import httpx
from pydantic import BaseModel, Field

logger = logging.getLogger("meta_ads_service")

# ==================== CONFIG ====================
GRAPH_API_VERSION = "v19.0"
BASE_URL = f"https://graph.facebook.com/{GRAPH_API_VERSION}"
TOKEN_EXCHANGE_URL = f"https://graph.facebook.com/{GRAPH_API_VERSION}/oauth/access_token"

# Token storage path
TOKEN_STORAGE_PATH = Path("/app/data/meta_token.json")


# ==================== MODELS ====================
class MetaConfig(BaseModel):
    """Meta API configuration from environment."""
    app_id: str = Field(..., alias="META_APP_ID")
    app_secret: str = Field(..., alias="META_APP_SECRET")
    access_token: Optional[str] = Field(None, alias="META_ACCESS_TOKEN")

    class Config:
        populate_by_name = True
        extra = "ignore"


@dataclass
class TokenData:
    """Stored token with metadata."""
    access_token: str
    token_type: str = "bearer"
    expires_in: int = 5184000  # 60 days default
    obtained_at: datetime = field(default_factory=datetime.utcnow)
    scope: List[str] = field(default_factory=list)

    @property
    def is_expired(self) -> bool:
        expiry = self.obtained_at + timedelta(seconds=self.expires_in - 300)  # 5min buffer
        return datetime.utcnow() >= expiry

    @property
    def expires_at(self) -> datetime:
        return self.obtained_at + timedelta(seconds=self.expires_in)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "access_token": self.access_token,
            "token_type": self.token_type,
            "expires_in": self.expires_in,
            "obtained_at": self.obtained_at.isoformat(),
            "scope": self.scope,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "TokenData":
        return cls(
            access_token=data["access_token"],
            token_type=data.get("token_type", "bearer"),
            expires_in=data.get("expires_in", 5184000),
            obtained_at=datetime.fromisoformat(data["obtained_at"]),
            scope=data.get("scope", []),
        )


class MetaAPIError(Exception):
    """Custom exception for Meta API errors."""
    def __init__(self, message: str, code: Optional[int] = None, error_data: Optional[Dict] = None):
        super().__init__(message)
        self.code = code
        self.error_data = error_data or {}


class AdAccount(BaseModel):
    """Ad Account model."""
    id: str
    name: str
    account_status: int
    currency: str
    timezone_name: str
    business: Optional[Dict] = None


class Campaign(BaseModel):
    """Campaign model."""
    id: str
    name: str
    status: str
    objective: str
    daily_budget: Optional[float] = None
    lifetime_budget: Optional[float] = None
    start_time: Optional[str] = None
    stop_time: Optional[str] = None


class AdSet(BaseModel):
    """Ad Set model."""
    id: str
    name: str
    status: str
    campaign_id: str
    daily_budget: Optional[float] = None
    lifetime_budget: Optional[float] = None
    targeting: Optional[Dict] = None


class Ad(BaseModel):
    """Ad model."""
    id: str
    name: str
    status: str
    adset_id: str
    creative: Optional[Dict] = None


class InsightsData(BaseModel):
    """Insights/Metrics model."""
    date_start: str
    date_stop: str
    impressions: int = 0
    clicks: int = 0
    spend: float = 0.0
    cpm: float = 0.0
    cpc: float = 0.0
    ctr: float = 0.0
    reach: int = 0
    actions: List[Dict] = Field(default_factory=list)
    action_values: List[Dict] = Field(default_factory=list)


# ==================== TOKEN MANAGEMENT ====================
class TokenManager:
    """Handles token storage, refresh, and validation."""

    def __init__(self, config: MetaConfig):
        self.config = config
        self._token: Optional[TokenData] = None
        self._lock = asyncio.Lock()

    async def initialize(self) -> bool:
        """Load token from storage or environment."""
        # 1. Try loading from file
        if TOKEN_STORAGE_PATH.exists():
            try:
                with open(TOKEN_STORAGE_PATH, "r") as f:
                    data = json.load(f)
                    self._token = TokenData.from_dict(data)
                    logger.info("Loaded token from storage")
                    return True
            except Exception as e:
                logger.warning(f"Failed to load token from storage: {e}")

        # 2. Fallback to environment variable
        if self.config.access_token:
            self._token = TokenData(
                access_token=self.config.access_token,
                expires_in=5184000,  # Assume 60 days
            )
            logger.info("Using token from environment")
            return True

        logger.error("No token available")
        return False

    async def get_valid_token(self) -> str:
        """Get a valid access token, refreshing if needed."""
        async with self._lock:
            if not self._token:
                await self.initialize()

            if not self._token:
                raise MetaAPIError("No access token available")

            if self._token.is_expired:
                logger.info("Token expired, refreshing...")
                await self._refresh_token()

            return self._token.access_token

    async def _refresh_token(self) -> bool:
        """Exchange short-lived token for long-lived (60 days)."""
        if not self._token:
            return False

        params = {
            "grant_type": "fb_exchange_token",
            "client_id": self.config.app_id,
            "client_secret": self.config.app_secret,
            "fb_exchange_token": self._token.access_token,
        }

        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                resp = await client.get(TOKEN_EXCHANGE_URL, params=params)

                if resp.status_code != 200:
                    error = resp.json()
                    logger.error(f"Token refresh failed: {error}")
                    raise MetaAPIError(
                        f"Token refresh failed: {error.get('error', {}).get('message', 'Unknown')}",
                        code=resp.status_code,
                        error_data=error
                    )

                data = resp.json()
                self._token = TokenData(
                    access_token=data["access_token"],
                    token_type=data.get("token_type", "bearer"),
                    expires_in=data.get("expires_in", 5184000),
                )
                await self._persist_token()
                logger.info(f"Token refreshed successfully, expires in {self._token.expires_in}s")
                return True

        except httpx.RequestError as e:
            logger.error(f"Network error during token refresh: {e}")
            raise MetaAPIError(f"Network error: {e}")

    async def _persist_token(self) -> None:
        """Save token to file storage."""
        try:
            TOKEN_STORAGE_PATH.parent.mkdir(parents=True, exist_ok=True)
            with open(TOKEN_STORAGE_PATH, "w") as f:
                json.dump(self._token.to_dict(), f, indent=2)
        except Exception as e:
            logger.warning(f"Failed to persist token: {e}")

    def get_token_info(self) -> Dict[str, Any]:
        """Get current token status info."""
        if not self._token:
            return {"status": "not_initialized"}

        return {
            "status": "expired" if self._token.is_expired else "valid",
            "expires_at": self._token.expires_at.isoformat(),
            "expires_in_seconds": max(0, int((self._token.expires_at - datetime.utcnow()).total_seconds())),
            "scope": self._token.scope,
        }


# ==================== MAIN SERVICE ====================
class MetaAdsService:
    """
    Meta Marketing API Service.

    Features:
    - Automatic token refresh (60-day long-lived tokens)
    - Retry logic with exponential backoff
    - Rate limit handling
    - Structured error handling
    - Pagination support
    """

    # Rate limits (approximate)
    MAX_RETRIES = 3
    BASE_DELAY = 1.0  # seconds
    MAX_DELAY = 60.0

    # Required permissions for Marketing API
    REQUIRED_PERMISSIONS = [
        "ads_read",
        "ads_management",
        "business_management",
    ]

    def __init__(self, config: Optional[MetaConfig] = None):
        self.config = config or self._load_config()
        self.token_manager = TokenManager(self.config)
        self._client: Optional[httpx.AsyncClient] = None
        self._initialized = False

    @staticmethod
    def _load_config() -> MetaConfig:
        """Load config from environment variables."""
        return MetaConfig(
            app_id=os.getenv("META_APP_ID", ""),
            app_secret=os.getenv("META_APP_SECRET", ""),
            access_token=os.getenv("META_ACCESS_TOKEN"),
        )

    async def initialize(self) -> bool:
        """Initialize the service (load token, validate)."""
        if self._initialized:
            return True

        success = await self.token_manager.initialize()
        if not success:
            logger.error("Failed to initialize token manager")
            return False

        # Create HTTP client with defaults
        self._client = httpx.AsyncClient(
            timeout=httpx.Timeout(30.0, connect=10.0),
            limits=httpx.Limits(max_keepalive_connections=10, max_connections=20),
        )

        self._initialized = True
        logger.info("MetaAdsService initialized successfully")
        return True

    async def close(self) -> None:
        """Close HTTP client."""
        if self._client:
            await self._client.aclose()
            self._client = None
        self._initialized = False

    async def __aenter__(self) -> "MetaAdsService":
        await self.initialize()
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb) -> None:
        await self.close()

    # ==================== LOW-LEVEL REQUEST ====================
    async def _request(
        self,
        method: str,
        endpoint: str,
        params: Optional[Dict] = None,
        json_data: Optional[Dict] = None,
        retry_count: int = 0,
    ) -> Dict[str, Any]:
        """Execute HTTP request with retry logic and error handling."""
        if not self._initialized:
            await self.initialize()

        token = await self.token_manager.get_valid_token()

        url = f"{BASE_URL}/{endpoint.lstrip('/')}"
        headers = {
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
        }

        request_params = params or {}

        try:
            resp = await self._client.request(
                method=method.upper(),
                url=url,
                params=request_params,
                json=json_data,
                headers=headers,
            )

            # Handle rate limiting
            if resp.status_code == 429:
                retry_after = int(resp.headers.get("Retry-After", "60"))
                if retry_count < self.MAX_RETRIES:
                    logger.warning(f"Rate limited, waiting {retry_after}s (attempt {retry_count + 1})")
                    await asyncio.sleep(min(retry_after, self.MAX_DELAY))
                    return await self._request(method, endpoint, params, json_data, retry_count + 1)
                raise MetaAPIError("Rate limit exceeded", code=429)

            # Handle token expiration (should be caught by token manager, but safety net)
            if resp.status_code == 401 and retry_count == 0:
                error_data = resp.json()
                if "OAuthException" in str(error_data.get("error", {}).get("type", "")):
                    logger.warning("Token invalid, forcing refresh")
                    # Force token refresh by clearing it
                    self.token_manager._token = None
                    return await self._request(method, endpoint, params, json_data, retry_count + 1)

            # Parse response
            try:
                data = resp.json()
            except Exception:
                data = {"raw": resp.text}

            if resp.status_code >= 400:
                error_msg = data.get("error", {}).get("message", f"HTTP {resp.status_code}")
                error_code = data.get("error", {}).get("code", resp.status_code)
                logger.error(f"Meta API error [{resp.status_code}]: {error_msg}")
                raise MetaAPIError(error_msg, code=error_code, error_data=data)

            return data

        except httpx.TimeoutException:
            if retry_count < self.MAX_RETRIES:
                delay = min(self.BASE_DELAY * (2 ** retry_count), self.MAX_DELAY)
                logger.warning(f"Timeout, retrying in {delay}s (attempt {retry_count + 1})")
                await asyncio.sleep(delay)
                return await self._request(method, endpoint, params, json_data, retry_count + 1)
            raise MetaAPIError("Request timeout after retries")

        except httpx.RequestError as e:
            if retry_count < self.MAX_RETRIES:
                delay = min(self.BASE_DELAY * (2 ** retry_count), self.MAX_DELAY)
                logger.warning(f"Network error: {e}, retrying in {delay}s")
                await asyncio.sleep(delay)
                return await self._request(method, endpoint, params, json_data, retry_count + 1)
            raise MetaAPIError(f"Network error: {e}")

    async def _paginate(
        self,
        endpoint: str,
        params: Optional[Dict] = None,
        limit: int = 100,
    ) -> List[Dict[str, Any]]:
        """Handle cursor-based pagination."""
        all_results = []
        request_params = params or {}
        request_params["limit"] = min(limit, 100)  # API max is 100

        while len(all_results) < limit:
            data = await self._request("GET", endpoint, request_params)
            results = data.get("data", [])
            all_results.extend(results)

            # Check for next page
            paging = data.get("paging", {})
            cursors = paging.get("cursors", {})
            after = cursors.get("after")

            if not after or len(results) == 0:
                break

            request_params["after"] = after

        return all_results[:limit]

    # ==================== ACCOUNT MANAGEMENT ====================
    async def get_user_ad_accounts(self) -> List[AdAccount]:
        """Get all ad accounts accessible by the user."""
        data = await self._paginate("me/adaccounts", {
            "fields": "id,name,account_status,currency,timezone_name,business",
        })
        return [AdAccount(**acc) for acc in data]

    async def get_ad_account(self, account_id: str) -> AdAccount:
        """Get specific ad account details."""
        data = await self._request("GET", f"act_{account_id}", {
            "fields": "id,name,account_status,currency,timezone_name,business",
        })
        return AdAccount(**data)

    # ==================== CAMPAIGNS ====================
    async def get_campaigns(
        self,
        account_id: str,
        status_filter: Optional[List[str]] = None,
        limit: int = 100,
    ) -> List[Campaign]:
        """Get campaigns for an ad account."""
        params = {
            "fields": "id,name,status,objective,daily_budget,lifetime_budget,start_time,stop_time",
            "limit": min(limit, 100),
        }
        if status_filter:
            params["filtering"] = json.dumps([{
                "field": "status",
                "operator": "IN",
                "value": status_filter,
            }])

        data = await self._paginate(f"act_{account_id}/campaigns", params, limit)
        return [Campaign(**c) for c in data]

    async def get_campaign(self, campaign_id: str) -> Campaign:
        """Get single campaign details."""
        data = await self._request("GET", campaign_id, {
            "fields": "id,name,status,objective,daily_budget,lifetime_budget,start_time,stop_time",
        })
        return Campaign(**data)

    # ==================== AD SETS ====================
    async def get_ad_sets(
        self,
        campaign_id: str,
        status_filter: Optional[List[str]] = None,
        limit: int = 100,
    ) -> List[AdSet]:
        """Get ad sets for a campaign."""
        params = {
            "fields": "id,name,status,campaign_id,daily_budget,lifetime_budget,targeting",
            "limit": min(limit, 100),
        }
        if status_filter:
            params["filtering"] = json.dumps([{
                "field": "status",
                "operator": "IN",
                "value": status_filter,
            }])

        data = await self._paginate(f"{campaign_id}/adsets", params, limit)
        return [AdSet(**ad) for ad in data]

    # ==================== ADS ====================
    async def get_ads(
        self,
        adset_id: str,
        status_filter: Optional[List[str]] = None,
        limit: int = 100,
    ) -> List[Ad]:
        """Get ads for an ad set."""
        params = {
            "fields": "id,name,status,adset_id,creative",
            "limit": min(limit, 100),
        }
        if status_filter:
            params["filtering"] = json.dumps([{
                "field": "status",
                "operator": "IN",
                "value": status_filter,
            }])

        data = await self._paginate(f"{adset_id}/ads", params, limit)
        return [Ad(**ad) for ad in data]

    # ==================== INSIGHTS / METRICS ====================
    async def get_insights(
        self,
        object_id: str,
        level: str = "campaign",  # campaign, adset, ad
        date_preset: str = "last_7d",  # today, yesterday, last_7d, last_30d, this_month, etc.
        fields: Optional[List[str]] = None,
        breakdowns: Optional[List[str]] = None,
    ) -> List[InsightsData]:
        """
        Get insights/metrics for campaigns, ad sets, or ads.

        Args:
            object_id: The campaign/adset/ad ID (or act_XXX for account-level)
            level: Aggregation level
            date_preset: Predefined date range
            fields: Specific metrics to fetch
            breakdowns: Breakdown dimensions (age, gender, country, etc.)
        """
        default_fields = [
            "date_start", "date_stop",
            "impressions", "clicks", "spend",
            "cpm", "cpc", "ctr", "reach",
            "actions", "action_values",
        ]

        params = {
            "level": level,
            "date_preset": date_preset,
            "fields": ",".join(fields or default_fields),
            "limit": 100,
        }

        if breakdowns:
            params["breakdowns"] = ",".join(breakdowns)

        data = await self._paginate(f"{object_id}/insights", params)
        return [InsightsData(**item) for item in data]

    async def get_account_insights(
        self,
        account_id: str,
        date_preset: str = "last_30d",
        breakdowns: Optional[List[str]] = None,
    ) -> List[InsightsData]:
        """Get account-level insights."""
        return await self.get_insights(
            object_id=f"act_{account_id}",
            level="campaign",
            date_preset=date_preset,
            breakdowns=breakdowns,
        )

    # ==================== CREATIVES ====================
    async def get_ad_creatives(self, account_id: str, limit: int = 100) -> List[Dict]:
        """Get ad creatives for an account."""
        data = await self._paginate(f"act_{account_id}/adcreatives", {
            "fields": "id,name,title,body,image_url,video_id,object_story_spec",
            "limit": min(limit, 100),
        })
        return data

    # ==================== UTILITIES ====================
    async def validate_permissions(self) -> Dict[str, Any]:
        """Validate current token has required permissions."""
        try:
            data = await self._request("GET", "me/permissions")
            perms = {p["permission"]: p["status"] for p in data.get("data", [])}

            result = {
                "valid": True,
                "permissions": perms,
                "missing": [],
            }

            for required in self.REQUIRED_PERMISSIONS:
                if perms.get(required) != "granted":
                    result["missing"].append(required)
                    result["valid"] = False

            return result

        except MetaAPIError as e:
            return {
                "valid": False,
                "error": str(e),
                "missing": self.REQUIRED_PERMISSIONS,
            }

    async def get_token_info(self) -> Dict[str, Any]:
        """Get current token status and debug info."""
        info = self.token_manager.get_token_info()

        # Add debug token info if possible
        try:
            debug = await self._request("GET", "debug_token", {
                "input_token": await self.token_manager.get_valid_token(),
            })
            info["debug"] = debug.get("data", {})
        except Exception:
            pass

        return info

    async def health_check(self) -> Dict[str, Any]:
        """Full health check for monitoring."""
        try:
            # Test basic connectivity
            user = await self._request("GET", "me", {"fields": "id,name"})

            # Check permissions
            perms = await self.validate_permissions()

            # Get token info
            token_info = await self.get_token_info()

            return {
                "status": "healthy" if perms["valid"] else "degraded",
                "user": user,
                "permissions": perms,
                "token": token_info,
                "timestamp": datetime.utcnow().isoformat(),
            }

        except Exception as e:
            return {
                "status": "unhealthy",
                "error": str(e),
                "timestamp": datetime.utcnow().isoformat(),
            }


# ==================== FACTORY FUNCTION ====================
async def create_meta_ads_service() -> MetaAdsService:
    """Factory to create and initialize service."""
    service = MetaAdsService()
    await service.initialize()
    return service


# ==================== CLI / TESTING ====================
async def main():
    """Test the service."""
    import sys

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s"
    )

    service = MetaAdsService()

    try:
        if not await service.initialize():
            print("❌ Failed to initialize service")
            sys.exit(1)

        print("✅ Service initialized")

        # Health check
        health = await service.health_check()
        print(f"\n🏥 Health: {health['status']}")
        if health.get("user"):
            print(f"   User: {health['user'].get('name')} ({health['user'].get('id')})")

        perms = health.get("permissions", {})
        print(f"   Permissions valid: {perms.get('valid')}")
        if perms.get("missing"):
            print(f"   Missing: {perms['missing']}")

        token_info = health.get("token", {})
        print(f"   Token: {token_info.get('status')}")
        if token_info.get("expires_in_seconds"):
            days = token_info["expires_in_seconds"] / 86400
            print(f"   Expires in: {days:.1f} days")

        # Get ad accounts
        print("\n📊 Fetching ad accounts...")
        accounts = await service.get_user_ad_accounts()
        print(f"   Found {len(accounts)} account(s):")
        for acc in accounts:
            print(f"   - {acc.name} (act_{acc.id}) - {acc.currency} - Status: {acc.account_status}")

        # Test insights for first account
        if accounts:
            acc_id = accounts[0].id
            print(f"\n📈 Fetching insights for act_{acc_id} (last 7 days)...")
            insights = await service.get_account_insights(acc_id, "last_7d")
            if insights:
                total_spend = sum(i.spend for i in insights)
                total_impressions = sum(i.impressions for i in insights)
                total_clicks = sum(i.clicks for i in insights)
                print(f"   Spend: ${total_spend:.2f}")
                print(f"   Impressions: {total_impressions:,}")
                print(f"   Clicks: {total_clicks:,}")
                print(f"   CTR: {(total_clicks/total_impressions*100) if total_impressions else 0:.2f}%")
            else:
                print("   No data for this period")

        print("\n✅ All tests passed!")

    except MetaAPIError as e:
        print(f"\n❌ API Error: {e}")
        if e.error_data:
            print(f"   Details: {json.dumps(e.error_data, indent=2)}")
        sys.exit(1)

    except Exception as e:
        print(f"\n❌ Unexpected error: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)

    finally:
        await service.close()


if __name__ == "__main__":
    asyncio.run(main())
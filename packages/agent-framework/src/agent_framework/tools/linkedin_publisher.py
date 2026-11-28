# =========================================================================
# LinkedIn Publisher Tool - Organic Content Distribution
# =========================================================================

"""
LinkedIn publisher for organic content distribution.
Supports dry-run mode for testing and real publishing via LinkedIn API.
No domain required - uses profile URL and direct DM/conversation flow.
"""

from __future__ import annotations

import hashlib
import os
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

import requests


# =========================================================================
# Configuration
# =========================================================================

LINKEDIN_PROFILE_URL = os.environ.get(
    "LINKEDIN_PROFILE_URL",
    "https://www.linkedin.com/in/alam-saldivar-izaguirre-25943823/"
)
LINKEDIN_SAVED_POSTS_REF = os.environ.get(
    "LINKEDIN_SAVED_POSTS_REF_URL",
    "https://www.linkedin.com/my-items/saved-posts/"
)
LINKEDIN_ACCESS_TOKEN = os.environ.get("LINKEDIN_ACCESS_TOKEN", "")
LINKEDIN_API_BASE = "https://api.linkedin.com/v2"

# Dry-run mode (set to False for real publishing)
DRY_RUN = os.environ.get("LINKEDIN_PUBLISHER_DRY_RUN", "true").lower() == "true"


# =========================================================================
# Data Classes
# =========================================================================

@dataclass
class PublishResult:
    success: bool
    publication_id: str
    post_urn: Optional[str] = None
    url: Optional[str] = None
    error: Optional[str] = None
    dry_run: bool = DRY_RUN
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class LinkedInPost:
    content: str
    offer_id: Optional[str] = None
    context_version: Optional[str] = None
    cta_text: Optional[str] = None
    cta_url: Optional[str] = None
    visibility: str = "PUBLIC"  # PUBLIC, CONNECTIONS
    media_urns: List[str] = field(default_factory=list)


# =========================================================================
# Content Validation & Generation
# =========================================================================

PROHIBITED_TERMS = [
    "resultado garantido",
    "lucro certo",
    "dinheiro rápido",
    "ganhe dinheiro dormindo",
    "renda passiva garantida",
    "fique rico rápido",
]

REQUIRED_HOOK_ELEMENTS = [
    "gancho",  # Strong opening
    "valor",   # Practical value
    "cta",     # Clear call-to-action
]


def validate_content(content: str) -> List[str]:
    """Validate content against guardrails. Returns list of violations."""
    violations = []
    lower_content = content.lower()

    for term in PROHIBITED_TERMS:
        if term in lower_content:
            violations.append(f"Termo proibido detectado: '{term}'")

    if len(content) < 50:
        violations.append("Conteúdo muito curto (mínimo 50 caracteres)")

    if len(content) > 3000:
        violations.append("Conteúdo muito longo (máximo 3000 caracteres)")

    return violations


def generate_organic_copy(
    offer_id: str,
    context_version: str,
    angle: str = "educational",
    custom_hook: Optional[str] = None,
) -> str:
    """Generate organic LinkedIn copy optimized for visibility and conversion."""

    hooks = {
        "educational": (
            "A maioria erra aqui: acham que IA é só prompt engineering.\n\n"
            "Depois de implementar agentes autônomos em produção, "
            "aprendi que o segredo está na arquitetura de contexto, "
            "guardrails determinísticos e versionamento imutável."
        ),
        "case_study": (
            "Reduzimos 90% do custo de tokens em produção com uma mudança simples:\n\n"
            "Proxy inteligente que filtra output bash antes de mandar pro LLM. "
            "Resultado: mesmo resultado, fração do custo."
        ),
        "authority": (
            "Construí um sistema completo de tráfego pago + orgânico + Pix "
            "sem domínio, sem checkout, sem gateway complexo.\n\n"
            "Stack: n8n + FastAPI + PostgreSQL + ClickHouse + Redis + NATS.\n"
            "Tudo rodando local ou em túnel."
        ),
        "question": (
            "Já tentou escalar atendimento consultivo sem perder qualidade?\n\n"
            "O segredo não é mais humanos — é agentes com contexto versionado, "
            "guardrails de margem e fechamento direto via Pix na conversa."
        ),
    }

    hook = custom_hook or hooks.get(angle, hooks["educational"])

    cta_map = {
        "educational": "Quer ver a arquitetura? Comenta 'ARQUITETURA' que te mando o diagrama.",
        "case_study": "Testando localmente? Me avisa que compartilho o docker-compose.",
        "authority": "Precisa de ajuda pra implementar? Manda DM que a gente alinha.",
        "question": "Curioso sobre como funciona? Responde aqui que te explico.",
    }

    cta = cta_map.get(angle, cta_map["educational"])

    pix_key = os.environ.get("PIX_KEY", "b71c2638-131e-4e26-ba70-491bc2e92a73")
    pix_line = (
        f"\n\n💡 Pagamento direto via Pix (chave: {pix_key}) — "
        "sem site, sem checkout, sem gateway."
    )

    content = f"{hook}\n\n{cta}{pix_line}"

    # Add hashtags
    hashtags = "#IAAgents #Automacao #TráfegoPago #Consultoria #Python #Arquitetura"
    content = f"{content}\n\n{hashtags}"

    return content


# =========================================================================
# Publishing Functions
# =========================================================================

def _generate_publication_id() -> str:
    return f"pub_{uuid.uuid4().hex[:12]}"


def _content_hash(content: str) -> str:
    return hashlib.sha256(content.strip().encode("utf-8")).hexdigest()


def publish_to_linkedin(
    post: LinkedInPost,
    access_token: Optional[str] = None,
    dry_run: Optional[bool] = None,
) -> PublishResult:
    """
    Publish content to LinkedIn.

    In dry-run mode: returns success with mock URN, logs content.
    In real mode: calls LinkedIn API (requires valid access token).
    """
    is_dry = DRY_RUN if dry_run is None else dry_run
    token = access_token or LINKEDIN_ACCESS_TOKEN
    publication_id = _generate_publication_id()
    content_hash_val = _content_hash(post.content)

    # Validate content
    violations = validate_content(post.content)
    if violations:
        return PublishResult(
            success=False,
            publication_id=publication_id,
            error="; ".join(violations),
            dry_run=is_dry,
            metadata={"content_hash": content_hash_val, "violations": violations},
        )

    if is_dry:
        # Dry-run: simulate success
        mock_urn = f"urn:li:share:{uuid.uuid4().hex[:16]}"
        mock_url = f"https://www.linkedin.com/feed/update/{mock_urn.split(':')[-1]}"

        return PublishResult(
            success=True,
            publication_id=publication_id,
            post_urn=mock_urn,
            url=mock_url,
            dry_run=True,
            metadata={
                "content_hash": content_hash_val,
                "offer_id": post.offer_id,
                "context_version": post.context_version,
                "mode": "dry_run",
                "profile_url": LINKEDIN_PROFILE_URL,
                "saved_posts_ref": LINKEDIN_SAVED_POSTS_REF,
            },
        )

    # Real publishing via LinkedIn API
    if not token:
        return PublishResult(
            success=False,
            publication_id=publication_id,
            error="LinkedIn access token not configured",
            dry_run=False,
            metadata={"content_hash": content_hash_val},
        )

    try:
        # Build LinkedIn share payload
        share_payload = {
            "author": f"urn:li:person:{_get_person_id(token)}",
            "lifecycleState": "PUBLISHED",
            "specificContent": {
                "com.linkedin.ugc.ShareContent": {
                    "shareCommentary": {"text": post.content},
                    "shareMediaCategory": "NONE",
                }
            },
            "visibility": {
                "com.linkedin.ugc.MemberNetworkVisibility": post.visibility
            },
        }

        headers = {
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            "X-Restli-Protocol-Version": "2.0.0",
        }

        response = requests.post(
            f"{LINKEDIN_API_BASE}/ugcPosts",
            json=share_payload,
            headers=headers,
            timeout=30,
        )

        if response.status_code in (200, 201):
            data = response.json()
            post_urn = data.get("id", "")
            post_url = f"https://www.linkedin.com/feed/update/{post_urn.split(':')[-1]}" if post_urn else None

            return PublishResult(
                success=True,
                publication_id=publication_id,
                post_urn=post_urn,
                url=post_url,
                dry_run=False,
                metadata={
                    "content_hash": content_hash_val,
                    "offer_id": post.offer_id,
                    "context_version": post.context_version,
                    "profile_url": LINKEDIN_PROFILE_URL,
                    "saved_posts_ref": LINKEDIN_SAVED_POSTS_REF,
                },
            )
        else:
            return PublishResult(
                success=False,
                publication_id=publication_id,
                error=f"LinkedIn API error: {response.status_code} - {response.text}",
                dry_run=False,
                metadata={"content_hash": content_hash_val},
            )

    except requests.RequestException as e:
        return PublishResult(
            success=False,
            publication_id=publication_id,
            error=f"Network error: {str(e)}",
            dry_run=False,
            metadata={"content_hash": content_hash_val},
        )


def _get_person_id(token: str) -> str:
    """Get LinkedIn person ID from token."""
    try:
        headers = {"Authorization": f"Bearer {token}"}
        response = requests.get(f"{LINKEDIN_API_BASE}/me", headers=headers, timeout=10)
        if response.status_code == 200:
            return response.json().get("id", "")
    except Exception:
        pass
    return ""


def register_publication_in_db(
    publication_id: str,
    post: LinkedInPost,
    result: PublishResult,
    db_pool=None,
) -> bool:
    """Register publication in organic_publications_log table."""
    if db_pool is None:
        # Import here to avoid circular imports
        from psycopg_pool import ConnectionPool
        import os
        db_pool = ConnectionPool(
            conninfo=os.environ.get(
                "DATABASE_URL",
                "postgresql://postgres:postgres@localhost:5432/growth_ops"
            ),
            min_size=1,
            max_size=5,
            open=True,
        )

    try:
        with db_pool.connection() as conn:
            with conn.transaction():
                with conn.cursor() as cur:
                    cur.execute(
                        """
                        INSERT INTO organic_publications_log (
                            publication_id,
                            context_version,
                            offer_id,
                            mode,
                            channel,
                            community_or_topic,
                            source_prompt_ref,
                            content_hash,
                            published_text,
                            cta_included,
                            cta_target,
                            status,
                            published_at
                        )
                        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                        ON CONFLICT (content_hash) DO NOTHING
                        RETURNING publication_id
                        """,
                        (
                            publication_id,
                            post.context_version,
                            post.offer_id,
                            "POST",
                            "LINKEDIN",
                            "feed",
                            "linkedin_publisher",
                            result.metadata.get("content_hash", ""),
                            post.content,
                            bool(post.cta_text),
                            post.cta_url,
                            "PUBLISHED" if result.success else "FAILED",
                            datetime.now(timezone.utc) if result.success else None,
                        ),
                    )
                    inserted = cur.fetchone()
                    return inserted is not None
    except Exception as e:
        print(f"Failed to register publication: {e}")
        return False


# =========================================================================
# High-Level Workflow Function
# =========================================================================

def publish_organic_content(
    offer_id: str,
    context_version: str,
    angle: str = "educational",
    custom_content: Optional[str] = None,
    custom_hook: Optional[str] = None,
    cta_text: Optional[str] = None,
    cta_url: Optional[str] = None,
    access_token: Optional[str] = None,
    dry_run: Optional[bool] = None,
    db_pool=None,
) -> Dict[str, Any]:
    """
    Complete workflow: generate content -> validate -> publish -> register.

    Returns dict with publication details for logging/alerting.
    """
    # Generate content
    if custom_content:
        content = custom_content
    else:
        content = generate_organic_copy(
            offer_id=offer_id,
            context_version=context_version,
            angle=angle,
            custom_hook=custom_hook,
        )

    post = LinkedInPost(
        content=content,
        offer_id=offer_id,
        context_version=context_version,
        cta_text=cta_text,
        cta_url=cta_url,
    )

    # Publish
    result = publish_to_linkedin(post, access_token=access_token, dry_run=dry_run)

    # Register in DB
    if db_pool:
        register_publication_in_db(result.publication_id, post, result, db_pool)

    return {
        "publication_id": result.publication_id,
        "success": result.success,
        "post_urn": result.post_urn,
        "url": result.url,
        "error": result.error,
        "dry_run": result.dry_run,
        "content": content,
        "content_hash": result.metadata.get("content_hash"),
        "offer_id": offer_id,
        "context_version": context_version,
        "channel": "LINKEDIN",
        "profile_url": LINKEDIN_PROFILE_URL,
        "saved_posts_ref": LINKEDIN_SAVED_POSTS_REF,
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }


# =========================================================================
# CLI / Testing
# =========================================================================

if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="LinkedIn Publisher Test")
    parser.add_argument("--offer-id", default="consultoria-ia-express")
    parser.add_argument("--context-version", default="ctx_2026_11_19_v1")
    parser.add_argument("--angle", choices=["educational", "case_study", "authority", "question"], default="educational")
    parser.add_argument("--dry-run", action="store_true", default=True)
    parser.add_argument("--real", action="store_true", help="Force real publishing")
    parser.add_argument("--content", help="Custom content to publish")

    args = parser.parse_args()

    dry_run = not args.real if args.real else args.dry_run

    print(f"Publishing to LinkedIn (dry_run={dry_run})")
    print(f"Offer: {args.offer_id}")
    print(f"Context: {args.context_version}")
    print(f"Angle: {args.angle}")
    print("-" * 50)

    result = publish_organic_content(
        offer_id=args.offer_id,
        context_version=args.context_version,
        angle=args.angle,
        custom_content=args.content,
        dry_run=dry_run,
    )

    print(f"Success: {result['success']}")
    print(f"Publication ID: {result['publication_id']}")
    if result['url']:
        print(f"URL: {result['url']}")
    if result['error']:
        print(f"Error: {result['error']}")
    print("-" * 50)
    print("Content preview:")
    print(result['content'][:500] + ("..." if len(result['content']) > 500 else ""))
# =========================================================================
# Lead Chat Messages & CRM Routes
# =========================================================================

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field
from psycopg.rows import dict_row

from ..main import pool


router = APIRouter(prefix="/v1/lead", tags=["Lead Chat & CRM"])


# =========================================================================
# Pydantic Models
# =========================================================================

class LeadMessageCreate(BaseModel):
    lead_id: str = Field(..., min_length=1, max_length=128)
    channel: str = Field(..., min_length=2, max_length=32)
    role: str = Field(..., pattern="^(user|assistant)$")
    message_text: str = Field(..., min_length=1)
    context_version: Optional[str] = Field(default=None, max_length=64)
    offer_id: Optional[str] = Field(default=None, max_length=64)
    lead_stage: Optional[str] = Field(default=None, max_length=32)


class LeadMessageResponse(BaseModel):
    id: int
    lead_id: str
    channel: str
    role: str
    message_text: str
    context_version: Optional[str]
    offer_id: Optional[str]
    lead_stage: Optional[str]
    created_at: datetime


class LeadHistoryRequest(BaseModel):
    lead_id: str = Field(..., min_length=1, max_length=128)
    limit: int = Field(default=12, ge=1, le=50)


class CRMLeadUpdate(BaseModel):
    lead_id: str = Field(..., min_length=1, max_length=128)
    lead_stage: Optional[str] = Field(default=None, max_length=32)
    fit_score: Optional[int] = Field(default=None, ge=0, le=100)
    recommended_offer_id: Optional[str] = Field(default=None, max_length=64)
    objection_detected: Optional[str] = Field(default=None, max_length=64)


class HandoffAlertRequest(BaseModel):
    lead_id: str
    channel: str
    context_version: Optional[str] = None
    reason: str
    decision: Dict[str, Any]
    visible_reply: str


# =========================================================================
# Lead Chat Messages
# =========================================================================

@router.post("/messages", response_model=Dict[str, Any])
def save_lead_message(req: LeadMessageCreate) -> Dict[str, Any]:
    """Salva uma mensagem (user ou assistant) no histórico do lead"""
    try:
        with pool.connection() as conn:
            with conn.transaction():
                with conn.cursor(row_factory=dict_row) as cur:
                    cur.execute(
                        """
                        INSERT INTO lead_chat_messages (
                            lead_id, channel, role, message_text,
                            context_version, offer_id, lead_stage
                        )
                        VALUES (%s, %s, %s, %s, %s, %s, %s)
                        RETURNING id, created_at
                        """,
                        (
                            req.lead_id,
                            req.channel.upper(),
                            req.role,
                            req.message_text,
                            req.context_version,
                            req.offer_id,
                            req.lead_stage,
                        ),
                    )
                    inserted = cur.fetchone()

        return {
            "saved": True,
            "message_id": inserted["id"],
            "created_at": inserted["created_at"].isoformat(),
        }
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Failed to save message: {exc}") from exc


@router.post("/messages/history", response_model=List[LeadMessageResponse])
def get_lead_history(req: LeadHistoryRequest) -> List[Dict[str, Any]]:
    """Busca as últimas N mensagens do lead (ordem cronológica)"""
    try:
        with pool.connection() as conn:
            with conn.cursor(row_factory=dict_row) as cur:
                cur.execute(
                    """
                    SELECT id, lead_id, channel, role, message_text,
                           context_version, offer_id, lead_stage, created_at
                    FROM lead_chat_messages
                    WHERE lead_id = %s
                    ORDER BY created_at DESC
                    LIMIT %s
                    """,
                    (req.lead_id, req.limit),
                )
                rows = cur.fetchall()

        # Retorna em ordem cronológica (mais antiga primeiro)
        return list(reversed(rows))
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Failed to fetch history: {exc}") from exc


# =========================================================================
# CRM Integration
# =========================================================================

@router.post("/crm/update-lead", response_model=Dict[str, Any])
def update_crm_lead(req: CRMLeadUpdate) -> Dict[str, Any]:
    """
    Atualiza lead no CRM (Kommo/HubSpot/Pipedrive).
    Implementação real faria chamadas HTTP para as APIs dos CRMs.
    """
    try:
        # TODO: Implementar integração real com CRM
        # Por enquanto, apenas loga e retorna sucesso
        # Exemplo de estrutura para implementação futura:

        crm_updates = {
            "lead_id": req.lead_id,
            "updated_fields": {}
        }

        if req.lead_stage:
            crm_updates["updated_fields"]["lead_stage"] = req.lead_stage
        if req.fit_score is not None:
            crm_updates["updated_fields"]["fit_score"] = req.fit_score
        if req.recommended_offer_id:
            crm_updates["updated_fields"]["recommended_offer_id"] = req.recommended_offer_id
        if req.objection_detected:
            crm_updates["updated_fields"]["objection_detected"] = req.objection_detected

        # Aqui faria: await kommo_client.update_lead(...) ou hubspot_client.update_deal(...)

        return {
            "success": True,
            "crm_updates": crm_updates,
            "message": "Lead atualizado no CRM (simulado - implementar integração real)"
        }
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Failed to update CRM: {exc}") from exc


@router.post("/alerts/handoff", response_model=Dict[str, Any])
def alert_handoff(req: HandoffAlertRequest) -> Dict[str, Any]:
    """Envia alerta de handoff para Telegram/Slack via n8n ou direto"""
    try:
        # TODO: Implementar envio real para Telegram/Slack
        # Por enquanto, apenas loga

        alert_data = {
            "lead_id": req.lead_id,
            "channel": req.channel,
            "context_version": req.context_version,
            "reason": req.reason,
            "decision": req.decision,
            "preview_reply": req.visible_reply[:200] + ("..." if len(req.visible_reply) > 200 else ""),
            "timestamp": datetime.now(timezone.utc).isoformat()
        }

        return {
            "success": True,
            "alert_sent": True,
            "alert_data": alert_data,
            "message": "Alerta de handoff enviado (simulado - implementar integração real)"
        }
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Failed to send handoff alert: {exc}") from exc
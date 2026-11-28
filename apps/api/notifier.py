"""
Central Notification Service
Dispara notificações de recomendações, cliques e vendas para:
1. Banco de Dados (tabela activity_events)
2. Dashboard Feed em Tempo Real
3. Telegram Bot (se configurado)
"""

import os
import json
import logging
from datetime import datetime
from typing import Dict, Any, Optional, List
import urllib.request
import urllib.parse

logger = logging.getLogger("notifier")

# Buffer em memória dos últimos eventos para consulta ultra rápida do dashboard
RECENT_EVENTS: List[Dict[str, Any]] = []
MAX_BUFFER = 100

def get_telegram_config() -> Dict[str, str]:
    token = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
    chat_id = os.getenv("TELEGRAM_CHAT_ID", "").strip()
    return {"token": token, "chat_id": chat_id}

def send_telegram_alert(text: str) -> bool:
    """Envia notificação instantânea para o bot do Telegram se configurado."""
    cfg = get_telegram_config()
    if not cfg["token"] or not cfg["chat_id"] or "your-bot-token" in cfg["token"]:
        return False
    try:
        url = f"https://api.telegram.org/bot{cfg['token']}/sendMessage"
        payload = urllib.parse.urlencode({
            "chat_id": cfg["chat_id"],
            "text": text,
            "parse_mode": "HTML"
        }).encode("utf-8")
        req = urllib.request.Request(url, data=payload, method="POST")
        with urllib.request.urlopen(req, timeout=5) as resp:
            return resp.status == 200
    except Exception as e:
        logger.warning(f"Erro ao enviar alerta Telegram: {e}")
        return False

def record_event(
    event_type: str,
    title: str,
    description: str,
    details: Optional[Dict[str, Any]] = None,
    tracking_code: Optional[str] = None,
    db_session = None
) -> Dict[str, Any]:
    """
    Registra um novo evento no sistema (recomendação, clique ou venda),
    salva no banco e dispara alerta.
    """
    event = {
        "id": f"evt_{int(datetime.utcnow().timestamp() * 1000)}",
        "event_type": event_type,  # "recommendation", "click", "sale", "alert"
        "title": title,
        "description": description,
        "details": details or {},
        "tracking_code": tracking_code or "ml_x_alaizaguirre",
        "created_at": datetime.utcnow().isoformat()
    }

    # Armazena no buffer em memória
    RECENT_EVENTS.insert(0, event)
    if len(RECENT_EVENTS) > MAX_BUFFER:
        RECENT_EVENTS.pop()

    # Salva no banco de dados se a sessão estiver disponível
    if db_session:
        try:
            from main import ActivityEvent
            db_event = ActivityEvent(
                event_type=event_type,
                title=title,
                description=description,
                details=json.dumps(details or {}, ensure_ascii=False),
                tracking_code=tracking_code,
                status="unread",
                created_at=datetime.utcnow()
            )
            db_session.add(db_event)
            db_session.commit()
        except Exception as e:
            logger.warning(f"Erro ao persistir evento no banco: {e}")

    # Formata mensagem para o Telegram
    icons = {
        "recommendation": "🚀 <b>NOVA RECOMENDAÇÃO NO X</b>",
        "click": "🖱️ <b>NOVO CLIQUE NO LINK</b>",
        "sale": "💰 <b>VENDA CONFIRMADA!</b>",
        "alert": "⚠️ <b>ALERTA DO SISTEMA</b>"
    }
    icon_header = icons.get(event_type, "📢 <b>EVENTO</b>")
    
    tg_lines = [icon_header, f"<b>{title}</b>", description]
    if details:
        if details.get("product"):
            tg_lines.append(f"📦 <b>Produto:</b> {details['product']}")
        if details.get("author"):
            tg_lines.append(f"👤 <b>Autor:</b> @{details['author'].lstrip('@')}")
        if details.get("link"):
            tg_lines.append(f"🔗 <b>Link:</b> {details['link']}")
        if details.get("x_reply_url"):
            tg_lines.append(f"🐦 <b>Ver no X:</b> {details['x_reply_url']}")
        if details.get("amount"):
            tg_lines.append(f"💵 <b>Valor:</b> R$ {details['amount']:.2f}")

    tg_text = "\n".join(tg_lines)
    send_telegram_alert(tg_text)

    return event

def get_recent_events(limit: int = 50) -> List[Dict[str, Any]]:
    """Retorna os eventos mais recentes."""
    return RECENT_EVENTS[:limit]

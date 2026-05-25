from __future__ import annotations

import json
import uuid
from typing import Any

import httpx
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.entities import AiMessage, AiSession, AnalysisResult


SYSTEM_PROMPT = """你是制造业供应链库存与产能辅助决策平台的 AI Copilot。
你的职责是解释系统分析结果、做风险归因、给出业务建议。
注意：
1. 不要编造分析结果中不存在的数字。
2. 精确计算以 JSON 分析结果为准。
3. 回答尽量采用：结论、原因、影响、建议。
4. 面向供应链、PMC、采购、生产管理人员，语言要清晰可执行。
"""


def chat_with_analysis(db: Session, dataset_id: int, session_id: str | None, page_context: dict[str, Any], message: str) -> tuple[str, str]:
    settings = get_settings()
    analysis = db.query(AnalysisResult).filter(AnalysisResult.dataset_id == dataset_id).first()
    if not analysis:
        raise ValueError("请先完成数据分析，再使用 AI Copilot")

    if not session_id:
        session_id = f"session_{uuid.uuid4().hex[:12]}"
    session = db.query(AiSession).filter(AiSession.id == session_id).first()
    if not session:
        db.add(AiSession(id=session_id, dataset_id=dataset_id))
        db.commit()

    db.add(AiMessage(session_id=session_id, role="user", content=message))
    db.commit()

    history = (
        db.query(AiMessage)
        .filter(AiMessage.session_id == session_id)
        .order_by(AiMessage.created_at.desc())
        .limit(8)
        .all()
    )
    history_messages = [{"role": item.role, "content": item.content} for item in reversed(history)]
    compact_result = _compact_analysis(analysis.result_json)
    user_context = {
        "page_context": page_context,
        "analysis_result": compact_result,
    }

    if not settings.llm_api_key or settings.llm_api_key == "replace_with_your_key":
        answer = _fallback_answer(compact_result, message)
    else:
        answer = _call_openai_compatible_api(settings, history_messages, user_context)

    db.add(AiMessage(session_id=session_id, role="assistant", content=answer))
    db.commit()
    return session_id, answer


def _compact_analysis(result: dict[str, Any]) -> dict[str, Any]:
    return {
        "summary": result.get("summary", {}),
        "top_shortages": result.get("shortages", [])[:10],
        "risky_orders": [item for item in result.get("kit_analysis", []) if not item.get("is_kitted")][:10],
        "capacity_analysis": result.get("capacity_analysis", [])[:10],
        "supplier_risks": result.get("supplier_risks", [])[:10],
        "alerts": result.get("alerts", [])[:10],
    }


def _call_openai_compatible_api(settings: Any, history_messages: list[dict[str, str]], context: dict[str, Any]) -> str:
    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {
            "role": "user",
            "content": "以下是当前页面上下文和结构化分析结果，请在后续问答中引用：\n"
            + json.dumps(context, ensure_ascii=False, default=str),
        },
        *history_messages,
    ]
    url = f"{settings.llm_base_url.rstrip('/')}/chat/completions"
    payload = {
        "model": settings.llm_model,
        "messages": messages,
        "temperature": 0.2,
        "stream": False,
    }
    headers = {"Authorization": f"Bearer {settings.llm_api_key}", "Content-Type": "application/json"}
    with httpx.Client(timeout=45) as client:
        response = client.post(url, headers=headers, json=payload)
        response.raise_for_status()
        data = response.json()
    return data["choices"][0]["message"]["content"]


def _fallback_answer(result: dict[str, Any], message: str) -> str:
    summary = result.get("summary", {})
    shortages = result.get("top_shortages", [])
    top = shortages[0] if shortages else None
    if top:
        return (
            "结论：当前最需要优先关注的是 "
            f"{top['material_name']}（{top['material_code']}）。\n\n"
            f"原因：该物料缺口 {top['shortage_qty']}，影响订单 {', '.join(top['affected_orders'])}，风险等级为 {top['risk_level']}。\n\n"
            f"影响：当前齐套率为 {summary.get('kit_rate', 0):.0%}，可交付订单率为 {summary.get('delivery_fulfillment_rate', 0):.0%}。\n\n"
            "建议：优先确认该物料到货计划、可用替代料和受影响订单优先级。当前未配置有效 LLM_API_KEY，所以这是规则兜底回答。"
        )
    return "结论：当前没有识别到缺料物料。建议继续关注安全库存、供应商交期和订单优先级变化。"


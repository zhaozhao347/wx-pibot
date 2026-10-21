"""上下文与记忆层：组装「人设 + 滚动摘要 + 活跃消息」，供业务层调用。

把「上下文从哪来、摘要怎么滚」从业务胶水（Ask）里解耦出来。
只依赖 db 与 agentkit.llm，不含微信业务逻辑。
"""

from __future__ import annotations

from loguru import logger
from sqlalchemy import select

from agentkit.llm import LLMClient
from db.db import Summary, Wechat, WXMessage, WXPrompt
from db.session import SessionLocal

# ── 滚动摘要触发配置 ──────────────────────────────
# 水位线后的活跃消息超过这么多条就触发一次摘要
SUMMARY_MAX_ACTIVE = 30
# 触发后活跃窗口保留最近多少条（其余被压进摘要）
SUMMARY_KEEP = 10

# ── 摘要任务 prompt 配置 ──────────────────────────────
SUMMARY_SYSTEM_PROMPT = (
    "你是对话记忆压缩器。把聊天记录压缩成一段简洁、忠实的中文摘要。\n"
    "只保留：人物关系、用户提到的事实与偏好、重要约定、情绪变化、关键情节。\n"
    "不要编造记录里没有的内容；不要分点、列表或标题；用第三人称过去时写成一段连贯文字。"
)
SUMMARY_USER_PROMPT = "对话记录：\n{transcript}\n\n请输出摘要。"
SUMMARY_MERGE_USER_PROMPT = (
    "已有摘要：\n{previous_summary}\n\n"
    "新增对话：\n{transcript}\n\n"
    "请把新旧内容合并成一段更新后的完整摘要。"
)


class ContextManager:
    """记忆/上下文管理器：人设 + 滚动摘要 + 活跃消息的组装与滚动。"""

    def get_system_prompt(self, wxid: str) -> str:
        """按会话 wxid 查 WXPrompt 表拿人设；查不到返回空串。"""
        session = SessionLocal()
        try:
            prompt = session.scalars(
                select(WXPrompt.prompt)
                .join(Wechat, WXPrompt.Wechat_id == Wechat.id)
                .where(Wechat.wxid == wxid)
            ).first()
        finally:
            session.close()

        prompt = (prompt or "").strip()
        if prompt:
            logger.info(f"[{wxid}] 已加载人设（{len(prompt)} 字）")
        else:
            logger.info(f"[{wxid}] 未配置人设，本次 system prompt 为空")
        return prompt

    def load(self, wxid: str, limit: int = 30) -> list[dict]:
        """拼最终上下文：滚动摘要 + 水位线后的活跃消息。

        摘要作为 system 块放最前（人设由调用方作为 system_prompt 插在最前）。
        已摘要覆盖的旧消息（id <= watermark）不再取，避免重复塞给 LLM。
        """
        session = SessionLocal()
        try:
            summary_row = session.scalars(select(Summary).where(Summary.wxid == wxid)).first()
            summary_text = summary_row.summary if summary_row else ""
            watermark = summary_row.watermark_id if summary_row else 0

            rows = session.scalars(
                select(WXMessage)
                .where(WXMessage.wxid == wxid, WXMessage.id > watermark)
                .order_by(WXMessage.created_at.desc(), WXMessage.id.desc())
                .limit(limit)
            ).all()
        finally:
            session.close()

        # created_at 降序（最新在前）→ 反转为时间正序（最旧在前），符合对话习惯
        rows = list(reversed(rows))

        messages = []
        if summary_text:
            messages.append({"role": "system", "content": f"[记忆]\n{summary_text}"})

        for row in rows:
            for item in (row.message or []):
                # 存的消息 dict 里优先取 role；没有则按 type 推断
                role = item.get("role") or ("assistant" if item.get("type") == "self" else "user")
                messages.append({"role": role, "content": item.get("content", "")})
        return messages

    def summarize_older(self, wxid: str) -> None:
        """滚动摘要：水位线后的活跃消息超过阈值时，把最旧的一批压进摘要。

        触发后只保留最近 SUMMARY_KEEP 条继续活跃，其余旧消息的语义
        被合并进 Summary 表（原文仍留在 WXMessage，不物理删除）。
        """
        session = SessionLocal()
        try:
            summary_row = session.scalars(select(Summary).where(Summary.wxid == wxid)).first()
            watermark = summary_row.watermark_id if summary_row else 0
            prev_summary = summary_row.summary if summary_row else ""

            active = session.scalars(
                select(WXMessage)
                .where(WXMessage.wxid == wxid, WXMessage.id > watermark)
                .order_by(WXMessage.id.asc())
            ).all()
        finally:
            session.close()

        if len(active) <= SUMMARY_MAX_ACTIVE:
            return

        retire_count = len(active) - SUMMARY_KEEP
        retiring = active[:retire_count]
        new_watermark = retiring[-1].id

        history = []
        for row in retiring:
            for item in (row.message or []):
                role = item.get("role") or ("assistant" if item.get("type") == "self" else "user")
                history.append({"role": role, "content": item.get("content", "")})

        # 调 LLM（放在 session 之外，避免长事务持锁）
        new_summary = self._summarize(history, prev_summary)

        session = SessionLocal()
        try:
            summary_row = session.scalars(select(Summary).where(Summary.wxid == wxid)).first()
            if summary_row is None:
                session.add(Summary(wxid=wxid, summary=new_summary, watermark_id=new_watermark))
            else:
                summary_row.summary = new_summary
                summary_row.watermark_id = new_watermark
            session.commit()
        finally:
            session.close()
        logger.info(f"[{wxid}] 滚动摘要完成，水位线 → {new_watermark}（{len(retiring)} 条被压缩）")

    def _summarize(self, history: list[dict], previous_summary: str = "") -> str:
        """把一段对话历史压缩成一段忠实摘要（滚动摘要用）。

        history: 时间正序的 [{"role", "content"}, ...]
        previous_summary: 上一次的摘要；非空时做增量合并，避免长对话信息丢失
        返回摘要文本；无内容或调用失败时返回 previous_summary（或空串）。
        """
        transcript = "\n".join(
            f"{m.get('role') or 'user'}: {m.get('content') or ''}".strip()
            for m in history
        ).strip()
        if not transcript:
            return previous_summary or ""

        try:
            client = LLMClient.default()
        except Exception as exc:
            logger.warning(f"构造 LLMClient 失败，跳过摘要：{exc}")
            return previous_summary or ""

        if previous_summary:
            user = SUMMARY_MERGE_USER_PROMPT.format(
                previous_summary=previous_summary, transcript=transcript,
            )
        else:
            user = SUMMARY_USER_PROMPT.format(transcript=transcript)

        try:
            result = client.call(messages=[
                {"role": "system", "content": SUMMARY_SYSTEM_PROMPT},
                {"role": "user", "content": user},
            ])
        except Exception as exc:
            logger.warning(f"摘要调用失败：{exc}")
            return previous_summary or ""

        summary = (result.get("content") or "").strip()
        return summary or previous_summary or ""

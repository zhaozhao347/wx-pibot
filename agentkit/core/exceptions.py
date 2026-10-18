"""统一异常"""


class AgentKitError(Exception):
    """agentkit 基础异常"""


class ToolError(AgentKitError):
    """工具执行异常"""


class LLMNotConfiguredError(AgentKitError):
    """LLM 未配置（缺 api key）"""

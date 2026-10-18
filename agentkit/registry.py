"""通用工具注册表：@tool 声明即注册。

- 工具 handler 统一签名 (ctx, args) -> dict
- @tool 装饰器把 schema / collect 与 handler 绑在一起，注册名 = 函数名去 handle_ 前缀
- collect 结果收集器：让"工具结果 → 最终响应"的投影逻辑与工具定义同源
- 重名工具抛错（注册契约）

用法：
    TOOLS = ToolKit()

    @TOOLS.tool(schema={...}, collect=lambda r: {...})
    def handle_my_tool(ctx, args): ...

    TOOLS.execute("my_tool", ctx, args)
"""

from __future__ import annotations

from typing import Any, Callable, Dict, Optional

ToolHandler = Callable[["ToolContext", dict], dict]
ToolCollector = Callable[[dict], Optional[Dict[str, Any]]]


class ToolContext:
    """工具执行上下文：开放依赖注入容器。

    框架不关心具体字段，二次开发自由挂载：
        ctx = ToolContext(db=session, user_id=1, ...)
    也支持构造后动态赋值。
    """

    def __init__(self, **kwargs: Any) -> None:
        self.__dict__.update(kwargs)

    def get(self, key: str, default: Any = None) -> Any:
        return self.__dict__.get(key, default)

    def set(self, key: str, value: Any) -> None:
        self.__dict__[key] = value


class ToolKit:
    def __init__(self) -> None:
        self._registry: Dict[str, ToolHandler] = {}
        self._schemas: Dict[str, dict] = {}
        self._collectors: Dict[str, ToolCollector] = {}

    def tool(
        self,
        fn: Optional[ToolHandler] = None,
        *,
        name: Optional[str] = None,
        schema: Optional[dict] = None,
        collect: Optional[ToolCollector] = None,
    ) -> Any:
        """工具装饰器。注册名 = name 或 函数名去掉 handle_ 前缀。"""

        def _register(f: ToolHandler) -> ToolHandler:
            reg_name = name or f.__name__
            if reg_name.startswith("handle_"):
                reg_name = reg_name[len("handle_"):]
            if reg_name in self._registry:
                raise ValueError(f"工具重名: {reg_name}")
            self._registry[reg_name] = f
            if schema is not None:
                self._schemas[reg_name] = schema
            if collect is not None:
                self._collectors[reg_name] = collect
            f._tool_name = reg_name  # type: ignore[attr-defined]
            return f

        if fn is not None:
            return _register(fn)
        return _register

    @property
    def names(self) -> list[str]:
        return list(self._registry.keys())

    def has(self, name: str) -> bool:
        return name in self._registry

    def get_schema(self, name: str) -> Optional[dict]:
        return self._schemas.get(name)

    def get_schemas(self) -> list[dict]:
        """所有工具的 LLM schema（传给 LLM 的 tools 参数）"""
        return list(self._schemas.values())

    def get_collector(self, name: str) -> Optional[ToolCollector]:
        return self._collectors.get(name)

    def execute(self, name: str, ctx: ToolContext, args: dict) -> dict:
        """按名称执行工具，未注册返回 handled=False（不抛错）"""
        handler = self._registry.get(name)
        if handler is None:
            return {"handled": False, "name": name}
        return handler(ctx, args)

    def collect(self, name: str, tool_result: dict) -> Optional[dict]:
        """调用某工具的收集器；未注册返回 None"""
        collector = self._collectors.get(name)
        if collector is None:
            return None
        return collector(tool_result)

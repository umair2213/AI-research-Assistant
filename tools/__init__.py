# Loaded on first use, so that importing tools.safe_http (as the standalone MCP
# server does) does not pull in LangChain and every tool.
__all__ = ["get_custom_tools", "get_builtin_tools"]


def __getattr__(name: str):
    if name == "get_custom_tools":
        from .custom_tools import get_custom_tools
        return get_custom_tools
    if name == "get_builtin_tools":
        from .builtin_tools import get_builtin_tools
        return get_builtin_tools
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")

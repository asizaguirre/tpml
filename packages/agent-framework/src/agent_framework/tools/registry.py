# =========================================================================
# Tool Registry - Tool Management
# =========================================================================

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Type

import structlog

from .base import BaseTool, ToolResult, ToolSpec

logger = structlog.get_logger(__name__)


class ToolRegistry:
    """Registry for managing available tools."""

    def __init__(self):
        self._tools: Dict[str, BaseTool] = {}
        self._specs: Dict[str, ToolSpec] = {}

    def register(self, tool: BaseTool) -> None:
        """Register a tool."""
        spec = tool.get_spec()
        self._tools[spec.name] = tool
        self._specs[spec.name] = spec
        logger.debug("tool_registered", name=spec.name)

    def register_class(self, tool_class: Type[BaseTool], **kwargs) -> None:
        """Register a tool class with initialization kwargs."""
        tool = tool_class(**kwargs)
        self.register(tool)

    def get(self, name: str) -> Optional[BaseTool]:
        """Get a tool by name."""
        return self._tools.get(name)

    def get_spec(self, name: str) -> Optional[ToolSpec]:
        """Get tool specification by name."""
        return self._specs.get(name)

    def get_tools(self, tool_names: List[str]) -> Dict[str, BaseTool]:
        """Get multiple tools by name."""
        return {name: self._tools[name] for name in tool_names if name in self._tools}

    def get_all_specs(self) -> List[ToolSpec]:
        """Get all tool specifications."""
        return list(self._specs.values())

    def list_names(self) -> List[str]:
        """List all registered tool names."""
        return list(self._tools.keys())

    def unregister(self, name: str) -> bool:
        """Unregister a tool."""
        if name in self._tools:
            del self._tools[name]
            del self._specs[name]
            return True
        return False
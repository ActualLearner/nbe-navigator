"""Lightweight prompt templating replacing LangChain's ChatPromptTemplate.

Supports system, human/user, and assistant messages, placeholders for chat history,
and string interpolation.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any


@dataclass
class BaseMessage:
    content: str
    role: str

    def to_dict(self) -> dict[str, str]:
        return {"role": self.role, "content": self.content}

    def __str__(self) -> str:
        return self.content


class HumanMessage(BaseMessage):
    def __init__(self, content: str):
        super().__init__(content=content, role="user")


class AIMessage(BaseMessage):
    def __init__(self, content: str):
        super().__init__(content=content, role="assistant")


class SystemMessage(BaseMessage):
    def __init__(self, content: str):
        super().__init__(content=content, role="system")


class MessagesPlaceholder:
    def __init__(self, variable_name: str):
        self.variable_name = variable_name


class TemplatePrompt:
    """Helper representing a message template exposing .prompt.template."""

    def __init__(self, template: str):
        self.template = template


class SystemMessagePromptTemplate:
    def __init__(self, template: str):
        self.prompt = TemplatePrompt(template)
        self.role = "system"

    def format(self, **kwargs: Any) -> str:
        return self.prompt.template.format(**kwargs)


MessageTemplate = (
    tuple[str, str] | MessagesPlaceholder | BaseMessage | SystemMessagePromptTemplate
)


class PromptTemplate:
    """Prompt template managing structured chat messages."""

    def __init__(self, messages: Sequence[MessageTemplate]):
        self.messages: list[MessageTemplate] = []
        for m in messages:
            if isinstance(m, tuple) and m[0] == "system":
                self.messages.append(SystemMessagePromptTemplate(m[1]))
            else:
                self.messages.append(m)

    @classmethod
    def from_messages(cls, messages: Sequence[MessageTemplate]) -> PromptTemplate:
        return cls(messages)

    def format_messages(self, **kwargs: Any) -> list[dict[str, str]]:
        """Render message template list into a list of role/content dicts."""
        formatted: list[dict[str, str]] = []
        for msg in self.messages:
            if isinstance(msg, MessagesPlaceholder):
                history = kwargs.get(msg.variable_name, [])
                for item in history:
                    if isinstance(item, BaseMessage):
                        formatted.append(item.to_dict())
                    elif isinstance(item, dict):
                        role = item.get("role", "user")
                        content = item.get("content", "")
                        formatted.append({"role": role, "content": content})
                    elif hasattr(item, "role") and hasattr(item, "content"):
                        formatted.append({"role": item.role, "content": item.content})
            elif isinstance(msg, SystemMessagePromptTemplate):
                formatted.append({"role": "system", "content": msg.format(**kwargs)})
            elif isinstance(msg, tuple):
                role, template_str = msg
                std_role = (
                    "user"
                    if role in ("human", "user")
                    else ("assistant" if role in ("ai", "assistant") else role)
                )
                content = template_str.format(**kwargs)
                formatted.append({"role": std_role, "content": content})
            elif isinstance(msg, BaseMessage):
                formatted.append(msg.to_dict())
            elif isinstance(msg, dict):
                formatted.append(msg)
        return formatted

    def format_prompt(self, **kwargs: Any) -> str:
        """Render all messages joined as a single prompt string."""
        msgs = self.format_messages(**kwargs)
        return "\n\n".join(f"{m['role'].upper()}: {m['content']}" for m in msgs)

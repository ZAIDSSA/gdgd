"""Pydantic contracts: untrusted input, typed tools, and the final UI response."""
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field

Category = Literal['network', 'account', 'vpn', 'email', 'printer', 'application', 'security', 'other']

class Contract(BaseModel):
    model_config = ConfigDict(extra='forbid')

class SearchInput(Contract):
    query: str = Field(min_length=2, max_length=500, description='سؤال بحث محدد بالعربية أو الإنجليزية')

class PriorityInput(Contract):
    affected_users: int = Field(ge=1, le=100000, description='عدد المتأثرين المذكور صراحة، لا تخمن')
    service_down: bool = Field(description='True عند انعدام الخدمة، False للبطء أو سؤال معلومات')
    security_incident: bool = Field(description='وجود اشتباه صريح بحادث أمني')
    information_only: bool = Field(description='طلب معلومات فقط، لا يوجد عطل فعلي')

class TicketInput(Contract):
    ticket_id: str = Field(pattern=r'^FR-\d{4}$')

class DraftInput(Contract):
    title: str = Field(min_length=5, max_length=120)
    description: str = Field(min_length=10, max_length=1000)
    category: Category

class Answer(Contract):
    answer: str = Field(min_length=1, max_length=2500)
    category: Category
    priority: Literal['P1', 'P2', 'P3', 'P4', 'unknown']
    steps: list[str] = Field(max_length=6)
    sources: list[str] = Field(max_length=6, description='معرفات المقاطع المسترجعة فعلاً، بلا مصادر مختلقة')
    needs_person: bool
    follow_up: list[str] = Field(max_length=3)

class ChatTurn(Contract):
    role: Literal['user', 'assistant']
    content: str = Field(min_length=1, max_length=3000)

class ChatInput(Contract):
    message: str = Field(min_length=1, max_length=3000)
    history: list[ChatTurn] = Field(default_factory=list, max_length=12)
    prompt_version: Literal['A', 'B'] = 'B'

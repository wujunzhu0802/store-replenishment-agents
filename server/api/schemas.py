"""Request schemas for the operational API."""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


class RunRequest(BaseModel):
    scenario_key: Optional[str] = None
    snapshot: Optional[Dict[str, Any]] = None


class ContractRequest(BaseModel):
    snapshot: Dict[str, Any]


class SearchRequest(BaseModel):
    q: str
    top_k: int = 5


class PlanRequest(BaseModel):
    snapshot: Dict[str, Any]
    note: str = ""


class OrderDecisionRequest(BaseModel):
    task_id: str
    sku: str
    decision: str
    transfer_qty: int = 0
    purchase_qty: int = 0
    approver: str = ""
    note: str = ""
    reason: str = ""
    transfer_plan: Optional[List[Dict[str, Any]]] = None
    target_store: str = ""


class StoreRequest(BaseModel):
    code: str
    name: str
    role: str = "邻店"
    transfer_group: str = "SH-A"


class SkuRequest(BaseModel):
    code: str
    name: str
    unit: str = "件"
    category: str = "普通商品"
    transferable: bool = True


class LoginRequest(BaseModel):
    username: str
    password: str


class ResetChallengeRequest(BaseModel):
    username: str


class ResetPasswordRequest(BaseModel):
    username: str
    answer: str
    new_password: str


class ChangePasswordRequest(BaseModel):
    old_password: str
    new_password: str


class InventoryPolicyRequest(BaseModel):
    snapshot: Dict[str, Any]
    z: float = Field(default=1.65, gt=0)
    order_cost: float = Field(default=50.0, gt=0)
    holding_cost_rate: float = Field(default=0.25, gt=0)
    default_lead_time_days: float = Field(default=3.0, gt=0)

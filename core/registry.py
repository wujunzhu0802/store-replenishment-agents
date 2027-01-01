"""Agent & Skill component registry with capability descriptors.

Pattern adapted from crewAI (MIT) and deepset-ai/haystack (Apache-2.0):
explicit role/permission declarations and discoverable component catalogs,
implemented here without third-party dependencies.
"""

from __future__ import annotations

import importlib
import threading
from dataclasses import dataclass, field, asdict
from typing import Any, Callable, Dict, List, Optional

from core.errors import FrameworkError

AgentRunner = Callable[[Any, Dict[str, Any]], Any]
SkillRunner = Callable[..., Any]


@dataclass
class AgentSpec:
    agent_id: str
    name: str
    owner: str = ""
    stage: str = "fanout"
    read: List[str] = field(default_factory=list)
    write: List[str] = field(default_factory=list)
    expected_output: str = ""
    completion_criteria: List[str] = field(default_factory=list)
    runner: Optional[AgentRunner] = field(default=None, repr=False, compare=False)

    def to_dict(self) -> Dict[str, Any]:
        data = asdict(self)
        data.pop("runner", None)
        return data


@dataclass
class SkillSpec:
    name: str
    version: str = "1.0.0"
    description: str = ""
    owner: str = ""
    stage: str = "foundation"
    inputs: List[str] = field(default_factory=list)
    outputs: List[str] = field(default_factory=list)
    tags: List[str] = field(default_factory=list)
    runner: Optional[SkillRunner] = field(default=None, repr=False, compare=False)
    doc_path: str = ""

    def to_dict(self) -> Dict[str, Any]:
        data = asdict(self)
        data.pop("runner", None)
        return data


class ComponentRegistry:
    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._agents: Dict[str, AgentSpec] = {}
        self._skills: Dict[str, SkillSpec] = {}
        self._discovered = False

    def register_agent(self, spec: AgentSpec, *, runner: Optional[AgentRunner] = None) -> AgentSpec:
        if runner is not None:
            spec.runner = runner
        with self._lock:
            existing = self._agents.get(spec.agent_id)
            if existing and existing.runner and spec.runner is None:
                spec.runner = existing.runner
            self._agents[spec.agent_id] = spec
        return spec

    def register_skill(self, spec: SkillSpec, *, runner: Optional[SkillRunner] = None) -> SkillSpec:
        if runner is not None:
            spec.runner = runner
        with self._lock:
            existing = self._skills.get(spec.name)
            if existing and existing.runner and spec.runner is None:
                spec.runner = existing.runner
            self._skills[spec.name] = spec
        return spec

    def get_agent(self, agent_id: str) -> AgentSpec:
        with self._lock:
            spec = self._agents.get(agent_id)
        if spec is None:
            raise FrameworkError(f"未注册的 Agent: {agent_id}")
        return spec

    def get_skill(self, name: str) -> SkillSpec:
        with self._lock:
            spec = self._skills.get(name)
        if spec is None:
            raise FrameworkError(f"未注册的 Skill: {name}")
        return spec

    def agent_runner(self, agent_id: str) -> AgentRunner:
        runner = self.get_agent(agent_id).runner
        if runner is None:
            raise FrameworkError(f"Agent 未绑定执行器: {agent_id}")
        return runner

    def skill_runner(self, name: str) -> SkillRunner:
        runner = self.get_skill(name).runner
        if runner is None:
            raise FrameworkError(f"Skill 未绑定执行器: {name}")
        return runner

    def agents(self) -> List[AgentSpec]:
        with self._lock:
            return [self._agents[k] for k in sorted(self._agents)]

    def skills(self) -> List[SkillSpec]:
        with self._lock:
            return [self._skills[k] for k in sorted(self._skills)]

    def describe(self) -> Dict[str, Any]:
        self.discover()
        return {
            "agents": [a.to_dict() for a in self.agents()],
            "skills": [s.to_dict() for s in self.skills()],
            "counts": {"agents": len(self._agents), "skills": len(self._skills)},
        }

    def discover(self) -> None:
        """Import known component modules so decorators populate the catalog."""
        with self._lock:
            if self._discovered:
                return
            self._discovered = True
        modules = ["orchestrator.runner", "skills.catalog"]
        for name in modules:
            try:
                importlib.import_module(name)
            except ImportError:
                continue


registry = ComponentRegistry()


def skill(
    name: str,
    *,
    version: str = "1.0.0",
    description: str = "",
    owner: str = "",
    stage: str = "foundation",
    inputs: Optional[List[str]] = None,
    outputs: Optional[List[str]] = None,
    tags: Optional[List[str]] = None,
    doc_path: str = "",
) -> Callable[[SkillRunner], SkillRunner]:
    def decorator(fn: SkillRunner) -> SkillRunner:
        registry.register_skill(
            SkillSpec(
                name=name,
                version=version,
                description=description or (fn.__doc__ or "").strip().splitlines()[0],
                owner=owner,
                stage=stage,
                inputs=inputs or [],
                outputs=outputs or [],
                tags=tags or [],
                runner=fn,
                doc_path=doc_path,
            )
        )
        return fn

    return decorator


def agent(
    agent_id: str,
    *,
    name: str,
    owner: str = "",
    stage: str = "fanout",
    read: Optional[List[str]] = None,
    write: Optional[List[str]] = None,
    expected_output: str = "",
    completion_criteria: Optional[List[str]] = None,
) -> Callable[[AgentRunner], AgentRunner]:
    def decorator(fn: AgentRunner) -> AgentRunner:
        registry.register_agent(
            AgentSpec(
                agent_id=agent_id,
                name=name,
                owner=owner,
                stage=stage,
                read=read or [],
                write=write or [],
                expected_output=expected_output,
                completion_criteria=completion_criteria or [],
                runner=fn,
            )
        )
        return fn

    return decorator

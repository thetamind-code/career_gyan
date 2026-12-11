"""All model calls go through LLMClient. Default: Claude API. Offline HeuristicClient when no key is set."""
import json
import re
from abc import ABC, abstractmethod
from dataclasses import dataclass, field

from pydantic import BaseModel, Field, ValidationError

from ..config import settings

PROMPT_VERSION = "v1"
HOOK_TYPES = ["shock stat", "don't do this", "question", "myth-bust", "POV", "story-time", "listicle",
              "cost reveal", "transformation", "statement"]
FORMATS = ["green-screen news breakdown", "myth vs reality", "day-in-the-life", "listicle / mistakes to avoid",
           "POV skit", "interview", "story-time", "talking-head explainer"]


class ItemIn(BaseModel):
    id: int
    platform: str
    text: str
    hashtags: str = ""
    transcript: str = ""
    keyword_score: float = 0.0


class ItemOut(BaseModel):
    id: int
    is_relevant: bool
    relevance_score: float = Field(ge=0, le=1)
    relevance_reason: str = ""
    country: str | None = None
    category: str | None = None
    language: str | None = None
    audience: str = "student"  # student / parent / both
    themes: list[str] = []
    topics: list[str] = []
    hook_type: str | None = None
    hook_text: str | None = None
    storytelling_format: str | None = None
    cta_type: str | None = None
    sentiment: str | None = None


class ClassifyBatch(BaseModel):
    items: list[ItemOut]


class ConceptOut(BaseModel):
    title: str
    platform: str  # instagram | facebook | youtube | cross-platform
    format: str    # reel | short | facebook reel | video
    hook: str
    visual_cue: str = ""
    outline: str
    cta: str
    target_country: str
    audience: str = "student"
    rationale: str
    repurpose_on: str = ""


class ConceptBatch(BaseModel):
    concepts: list[ConceptOut]


@dataclass
class Ctx:
    countries: dict[str, list[str]] = field(default_factory=dict)  # country -> aliases
    themes: dict[str, str] = field(default_factory=dict)           # theme -> student/parent
    keywords: tuple[tuple[str, float], ...] = ()


class LLMClient(ABC):
    name = "base"

    @abstractmethod
    def classify(self, items: list[ItemIn], ctx: Ctx) -> list[ItemOut]: ...

    @abstractmethod
    def interpret(self, kind: str, data: dict) -> dict: ...

    @abstractmethod
    def generate_concepts(self, findings: dict, n: int = 10) -> list[ConceptOut]: ...


def _extract_json(text: str) -> object:
    m = re.search(r"```(?:json)?\s*(.*?)```", text, re.S)
    body = m.group(1) if m else text
    start = min([i for i in (body.find("{"), body.find("[")) if i >= 0], default=0)
    return json.loads(body[start:])


class ClaudeClient(LLMClient):
    name = "claude"

    def __init__(self) -> None:
        import anthropic
        self.api = anthropic.Anthropic(api_key=settings.anthropic_api_key)

    def _call(self, model: str, system: str, user: str, schema: type[BaseModel], max_tokens: int = 8000):
        last: Exception | None = None
        for attempt in range(2):  # retry once on invalid JSON
            msg = self.api.messages.create(
                model=model, max_tokens=max_tokens, system=system + "\nReturn ONLY valid JSON, no prose.",
                messages=[{"role": "user", "content": user + ("" if attempt == 0 else "\n\nYour last reply was invalid JSON. Return only valid JSON matching the schema.")}])
            text = "".join(b.text for b in msg.content if getattr(b, "type", "") == "text")
            try:
                return schema.model_validate(_extract_json(text))
            except (ValueError, ValidationError) as e:
                last = e
        raise RuntimeError(f"LLM returned invalid JSON twice: {last}")

    def classify(self, items: list[ItemIn], ctx: Ctx) -> list[ItemOut]:
        system = (
            "You classify short-form social videos for Career Gyan, an Indian study-abroad brand. "
            "For each item decide if it is relevant to Indian students considering overseas education. "
            f"hook_type must be one of {HOOK_TYPES}. storytelling_format one of {FORMATS}. "
            f"Themes must come from this list (theme: audience): {json.dumps(ctx.themes)}; pick one or two. "
            "audience is student, parent or both. country is the destination country discussed (or null). "
            "category is a short label like Scholarship, Visa, Part-time jobs, Cost & finance, Exams, University selection, PR & settlement, Student life, Career. "
            "Output {\"items\":[{id,is_relevant,relevance_score(0-1),relevance_reason,country,category,language,audience,themes,topics,hook_type,hook_text,storytelling_format,cta_type,sentiment}]}.")
        user = json.dumps([i.model_dump() for i in items], ensure_ascii=False)
        out = self._call(settings.llm_bulk_model, system, user, ClassifyBatch)
        return out.items

    def interpret(self, kind: str, data: dict) -> dict:
        system = ("You are a content strategist for Career Gyan. Use ONLY the computed tables provided; never invent numbers. "
                  "Output {\"summary\": str, \"bullets\": [str]} with 3-6 concrete, actionable bullets.")

        class Out(BaseModel):
            summary: str
            bullets: list[str]
        r = self._call(settings.llm_analysis_model, system, json.dumps({"analysis": kind, "tables": data}, default=str), Out, 3000)
        return r.model_dump()

    def generate_concepts(self, findings: dict, n: int = 10) -> list[ConceptOut]:
        system = (f"Create {n} original content concepts for Indian study-abroad creators, grounded ONLY in the findings given. "
                  "Each: title, platform (instagram|facebook|youtube|cross-platform), format (reel|short|facebook reel|video), "
                  "hook (first 3 seconds; for YouTube also a title suggestion), visual_cue, outline, cta, target_country, "
                  "audience (student|parent), rationale (why it should work, citing the findings), repurpose_on. "
                  "At least two concepts must be built to repurpose across platforms (platform=cross-platform). "
                  "Output {\"concepts\":[...]}.")
        out = self._call(settings.llm_analysis_model, system, json.dumps(findings, default=str), ConceptBatch)
        return out.concepts[:n]


def get_client() -> LLMClient:
    if settings.llm_provider == "claude" and settings.anthropic_api_key:
        try:
            return ClaudeClient()
        except Exception:
            pass
    from .heuristic import HeuristicClient
    return HeuristicClient()

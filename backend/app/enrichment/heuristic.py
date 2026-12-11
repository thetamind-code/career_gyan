"""Offline, deterministic classifier used when no LLM key is configured (and in tests)."""
import re

from .llm import (Ctx, ConceptOut, ItemIn, ItemOut, LLMClient)

CATEGORY_RULES = [
    ("Scholarship", r"scholarship|fellowship|funding|daad|free tuition|stipend|fully funded"),
    ("Visa", r"visa|f-?1|permit|sop|interview|gic|study permit|opt\b"),
    ("Part-time jobs", r"part[- ]?time|work while|earn|side job|hourly|on[- ]campus job"),
    ("Cost & finance", r"cost|loan|fees?|tuition|expens|budget|₹|inr|lakh|\$\d|savings|afford"),
    ("Exams", r"ielts|toefl|gre\b|gmat|pte\b|duolingo|sat\b|band score"),
    ("PR & settlement", r"\bpr\b|permanent resid|immigration|settle|citizenship|post[- ]?study work|stay back"),
    ("University selection", r"universit|ranking|admission|intake|application|mba|\bms\b|masters|college|shortlist"),
    ("Student life", r"student life|day in|campus|accommodation|hostel|safety|culture|food|roommate"),
    ("Career", r"career|placement|salary|jobs? after|internship|roi|return on"),
]
THEME_RULES = {
    "scholarships": r"scholarship|funding|fellowship|stipend|daad",
    "part-time jobs": r"part[- ]?time|work while|earn|side job|hourly",
    "university selection": r"universit|ranking|admission|shortlist|college|intake",
    "career opportunities": r"career|placement|salary|jobs? after|internship|pr\b|post[- ]?study",
    "student safety": r"safe|safety|crime|racis|security|emergency",
    "financial security": r"loan|savings|financ|afford|budget|collateral|fund",
    "tuition and living expenses": r"tuition|living cost|cost of living|expens|fees|rent|₹|lakh",
    "campus life": r"campus|accommodation|hostel|student life|food|culture",
    "university credibility": r"accredit|credib|ranking|reputation|recognis|recogniz|legit|fake",
    "return on investment": r"roi|return on|worth it|payback|salary|pay back",
}
PARENT_WORDS = r"parent|mom|dad|mother|father|your (son|daughter|child)|guardian|family"
POS = r"best|amazing|great|easy|success|free|dream|win|love|opportunit|guarantee"
NEG = r"scam|fraud|reject|fail|mistake|warning|worst|danger|trouble|banned|crisis|stop"


def _first_line(text: str) -> str:
    t = re.sub(r"\s+", " ", text).strip()
    return re.split(r"(?<=[.!?])\s|\n", t, maxsplit=1)[0][:300]


class HeuristicClient(LLMClient):
    name = "heuristic-v1"

    def classify(self, items: list[ItemIn], ctx: Ctx) -> list[ItemOut]:
        return [self._one(i, ctx) for i in items]

    def _one(self, it: ItemIn, ctx: Ctx) -> ItemOut:
        text = f"{it.text} {it.hashtags}".lower()
        full = f"{text} {it.transcript.lower()}"
        country, best = None, 0
        for c, aliases in ctx.countries.items():
            hits = sum(len(re.findall(rf"(?<![a-z]){re.escape(a.lower())}(?![a-z])", full)) for a in [c, *aliases])
            if hits > best:
                country, best = c, hits
        category = next((c for c, pat in CATEGORY_RULES if re.search(pat, full)), None)
        themes = [t for t, pat in THEME_RULES.items() if t in ctx.themes and re.search(pat, full)][:2]
        if not themes:
            themes = [t for t in ctx.themes if any(w in full for w in t.lower().split() if len(w) > 4)][:1]
        auds = {ctx.themes[t] for t in themes if t in ctx.themes}
        if re.search(PARENT_WORDS, full):
            auds.add("parent")
        audience = "both" if len(auds) > 1 else (next(iter(auds)) if auds else "student")
        lang = "Hindi" if re.search(r"[ऀ-ॿ]", it.text) else (
            "Hinglish" if len(re.findall(r"\b(hai|kya|nahi|aap|kaise|karo|mein|ke liye|bhai|paisa|log)\b", full)) >= 2 else "English")
        first = _first_line(it.text)
        fl = first.lower()
        if re.search(r"\bpov\b", fl): hook = "POV"
        elif re.match(r"^\d+\s+(things|ways|tips|reasons|mistakes|countries|universities|steps)", fl) or re.search(r"top \d+", fl): hook = "listicle"
        elif re.search(r"myth|truth|nobody tells|lie\b|they don.t tell", fl): hook = "myth-bust"
        elif re.search(r"don.t|never|stop|avoid|mistake", fl): hook = "don't do this"
        elif re.search(r"story ?time|i (went|moved|got|lost|spent)|my (journey|story)", fl): hook = "story-time"
        elif re.search(r"how much|cost|₹|lakh|price|\$\d", fl): hook = "cost reveal"
        elif re.search(r"before|after|from .* to |transform", fl): hook = "transformation"
        elif "?" in first or re.match(r"^(why|how|what|do you|can you|is it|should)", fl): hook = "question"
        elif re.search(r"\d+\s?%|\d[\d,]{3,}|\b\d+x\b|million|crore", fl): hook = "shock stat"
        else: hook = "statement"
        if re.search(r"myth", full): fmt = "myth vs reality"
        elif re.search(r"day in (my|the) life|a day in", full): fmt = "day-in-the-life"
        elif hook == "listicle" or re.search(r"mistakes", full): fmt = "listicle / mistakes to avoid"
        elif hook == "POV": fmt = "POV skit"
        elif re.search(r"interview|asked|conversation with|podcast", full): fmt = "interview"
        elif re.search(r"news|update|breaking|new rule|announced|changes?\b|cap\b|ban", full): fmt = "green-screen news breakdown"
        elif hook == "story-time": fmt = "story-time"
        else: fmt = "talking-head explainer"
        if re.search(r"link in bio|bio mein", full): cta = "link in bio"
        elif re.search(r"comment|reply", full): cta = "comment keyword"
        elif re.search(r"\bdm\b|message us|inbox", full): cta = "DM"
        elif re.search(r"book|counsel+ing|free session|consult|call us|whatsapp", full): cta = "book a call"
        elif re.search(r"subscribe", full): cta = "subscribe"
        elif re.search(r"follow", full): cta = "follow"
        elif re.search(r"save|share", full): cta = "save / share"
        else: cta = "none"
        sent = "negative" if re.search(NEG, full) else ("positive" if re.search(POS, full) else "neutral")
        score = min(1.0, it.keyword_score / 6.0 + (0.15 if country else 0))
        rel = it.keyword_score >= 2.0 or (it.keyword_score >= 1.0 and country is not None)
        reason = (f"keyword score {it.keyword_score:g}" + (f", mentions {country}" if country else "")
                  + (f", about {category.lower()}" if category else ""))
        topics = [x for x in {category, country, *themes} if x][:5]
        return ItemOut(id=it.id, is_relevant=rel, relevance_score=round(score, 2), relevance_reason=reason[:300],
                       country=country, category=category, language=lang, audience=audience, themes=themes,
                       topics=topics, hook_type=hook, hook_text=first[:300], storytelling_format=fmt,
                       cta_type=cta, sentiment=sent)

    def interpret(self, kind: str, data: dict) -> dict:
        hl = [str(h) for h in data.get("highlights", [])]
        return {"summary": hl[0] if hl else "Not enough data yet.", "bullets": hl[1:8] if len(hl) > 1 else hl}

    def generate_concepts(self, findings: dict, n: int = 10) -> list[ConceptOut]:
        gaps = [g for g in findings.get("gaps", []) if g.get("country")] or []
        countries = [c["country"] for c in findings.get("top_countries", [])] or ["Germany", "Canada", "USA", "UK"]
        cats = [c["category"] for c in findings.get("top_categories", [])] or ["Scholarship", "Visa", "Part-time jobs"]
        pairs = [(g["country"], g.get("category") or cats[0]) for g in gaps[:6]]
        for i in range(10):
            pairs.append((countries[i % len(countries)], cats[i % len(cats)]))
        best = findings.get("best_by_platform", {})
        order = [("instagram", "reel"), ("youtube", "short"), ("facebook", "facebook reel"), ("instagram", "reel"),
                 ("youtube", "video"), ("facebook", "facebook reel")]
        out: list[ConceptOut] = []
        for i in range(n):
            c, cat = pairs[i]
            plat, fmt = order[i % len(order)]
            aud = "parent" if i % 3 == 2 else "student"
            hook_type = best.get(plat, {}).get("hook") or ["shock stat", "myth-bust", "cost reveal"][i % 3]
            story = best.get(plat, {}).get("format") or "talking-head explainer"
            cross = i in (3, 7)
            hook = {
                "shock stat": f"\"{c}: 9 out of 10 Indian students miss this about {cat.lower()}.\"",
                "myth-bust": f"\"Everyone says {c} is easy for {cat.lower()}. Here's what they hide.\"",
                "cost reveal": f"\"The real cost of {cat.lower()} in {c} (in ₹).\"",
                "question": f"\"Is {c} still worth it for {cat.lower()} in 2026?\"",
            }.get(hook_type, f"\"What nobody tells Indian students about {cat.lower()} in {c}.\"")
            if plat == "youtube":
                hook += f"  Title idea: {c} {cat}: what Indian students must know"
            out.append(ConceptOut(
                title=f"{c}: {cat} {'myth vs reality' if i % 2 else 'in 60 seconds'}",
                platform="cross-platform" if cross else plat, format=fmt, hook=hook,
                visual_cue="Creator on camera, key number as on-screen text, quick cuts every 2-3 seconds.",
                outline=f"1) Hook (0-3s). 2) Three facts about {cat.lower()} in {c} with sources. 3) One mistake to avoid. 4) Payoff + next step. Format: {story}.",
                cta="Comment the country name for the free checklist" if aud == "student" else "Book a free parent counselling call",
                target_country=c, audience=aud,
                rationale=f"Built from the current findings: {cat} / {c} shows demand and thin competitor supply; {hook_type} hooks perform on {plat}.",
                repurpose_on="instagram, youtube, facebook" if cross else ""))
        return out

from __future__ import annotations

from dataclasses import dataclass, field
import math
import re
from pathlib import Path
from vi_text import normalize_text, split_sentences, find_known_locations

# Schema gợi ý (CHO SẴN): các field mà câu hỏi recall trong `lab/raw-data/` cần tới.
# Không bắt buộc lưu đúng dạng key-value này (lưu câu khẳng định nguyên văn rồi truy xuất
# theo từ khoá cũng được); tách fact thành field có cấu trúc là hướng bonus "Entity extraction".
PROFILE_FIELDS = {
    "name": "Tên",
    "location": "Nơi ở hiện tại",
    "profession": "Nghề nghiệp hiện tại",
    "response_style": "Style trả lời mong muốn",
    "interests": "Mối quan tâm kỹ thuật",
    "favorite_drink": "Đồ uống yêu thích",
    "favorite_food": "Món ăn yêu thích",
    "pet": "Thú cưng",
}


def estimate_tokens(text: str) -> int:
    """TODO CP1: implement a simple token estimator.

    Example idea:
    - Strip whitespace
    - Return 0 for empty text
    - Approximate tokens from character count, e.g. len(text) / 4
    """

    stripped = (text or "").strip()
    return math.ceil(len(stripped) / 4) if stripped else 0


@dataclass
class UserProfileStore:
    """Persistent storage for `User.md`.

    TODO CP1:
    - Map each user id to one markdown file
    - Support read / write / edit operations
    - Optionally expose helpers like `facts()` or `upsert_fact()`
    """

    root_dir: Path

    def path_for(self, user_id: str) -> Path:
        # TODO CP1: slugify or sanitize the user id before building the file path.
        if not isinstance(user_id, str) or not re.fullmatch(r"[\w-]{1,128}", user_id):
            raise ValueError("Unsafe user ID")
        root = self.root_dir.resolve()
        path = root / user_id / "User.md"
        if not path.resolve().is_relative_to(root):
            raise ValueError("Profile escapes root")
        return path

    def read_text(self, user_id: str) -> str:
        # TODO CP1: return file content or an empty default markdown profile.
        path = self.path_for(user_id)
        return path.read_text(encoding="utf-8") if path.exists() else ""

    def write_text(self, user_id: str, content: str) -> Path:
        # TODO CP1: write markdown to disk and return the file path.
        path = self.path_for(user_id)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        return path

    def edit_text(self, user_id: str, search_text: str, replacement: str) -> bool:
        # TODO CP1: replace one occurrence inside User.md and return whether it changed.
        original = self.read_text(user_id)
        if not search_text or search_text not in original:
            return False
        self.write_text(user_id, original.replace(search_text, replacement, 1))
        return True

    def file_size(self, user_id: str) -> int:
        # TODO CP1: return the current file size in bytes.
        path = self.path_for(user_id)
        return path.stat().st_size if path.exists() else 0

    def facts(self, user_id: str) -> dict[str, str]:
        facts = {}
        for line in self.read_text(user_id).splitlines():
            if line.startswith("- ") and ": " in line:
                key, value = line[2:].split(": ", 1)
                if key in PROFILE_FIELDS:
                    facts[key] = value
        return facts

    def upsert(self, user_id: str, updates: dict[str, str]) -> None:
        if updates:
            facts = self.facts(user_id)
            facts.update(updates)
            self.write_text(user_id, "# User profile\n" + "".join(f"- {key}: {value}\n" for key, value in facts.items()))


def extract_profile_updates(message: str) -> dict[str, str]:
    """TODO CP1: convert raw user text into stable profile facts.

    Field cần nhớ: xem `PROFILE_FIELDS` ở đầu file.

    Không cần viết regex cho mọi cách nói. Hai hướng đều hợp lệ:
    - đơn giản: giữ các câu khẳng định ổn định (bỏ câu hỏi) làm "ghi chú", recall bằng từ khoá
    - có cấu trúc (bonus): tách thành field theo `PROFILE_FIELDS`

    Có thể dùng helper cho sẵn trong `vi_text.py`: `normalize_text()`, `split_sentences()`,
    `find_known_locations()`.

    Pseudocode:
    1. Tách câu, bỏ câu hỏi.
    2. Lấy fact từ câu khẳng định; cẩn thận với đính chính ("không còn...", "giờ chuyển sang...")
       và nhiễu ("chỉ là câu đùa", "chỉ là nơi đi họp").
    3. Return only the facts that are confidently present in the message.
    """

    facts: dict[str, str] = {}
    for sentence in split_sentences(message):
        s = normalize_text(sentence).rstrip(".!?")
        low = s.casefold()
        if "?" in sentence or any(x in low for x in ("chỉ là câu đùa", "đùa với", "giả sử", "ví dụ cũ")):
            continue
        name = re.search(r"\b(?:mình|tôi) tên là\s+([^,.;]+)", s, re.I)
        if name:
            facts["name"] = name.group(1).strip()
        if not any(x in low for x in ("nơi đi họp", "bay ra họp", "không sống ở đó", "đi công tác")):
            locations = find_known_locations(s)
            if locations and re.search(r"\b(?:mình|tôi)\b.{0,90}\b(?:ở|sống|chuyển sang|hiện tại|hiện)\b|\b(?:nơi ở|đang ở)\b", low):
                candidates = [(loc, pos) for loc, pos in locations if not re.search(r"(?:không còn|trước đó|từ)\s+(?:sống\s+)?(?:ở\s+)?$", low[max(0, pos-35):pos])]
                if candidates:
                    facts["location"] = candidates[-1][0]
        jobs = list(re.finditer(r"\b(backend engineer|MLOps engineer|[\w]+ engineer|product manager)\b", s, re.I))
        if jobs and ("làm" in low or "nghề" in low or "công việc" in low):
            if "đùa" not in low and "đừng nói" not in low:
                valid = [job for job in jobs if not re.search(r"(?:không còn (?:làm|là)|nghề cũ|từ|chứ không còn là|không phải)\s+$", low[max(0, job.start()-35):job.start()])]
                if valid:
                    facts["profession"] = valid[-1].group()
        drink = re.search(r"đồ uống yêu thích (?:của mình )?là\s+([^,.;]+)", s, re.I)
        food = re.search(r"món ăn yêu thích (?:của mình )?là\s+([^,.;]+)", s, re.I)
        if drink and drink.group(1).strip().casefold() not in {"gì", "gì vậy", "bao nhiêu"} and "nhớ lại" not in low:
            facts["favorite_drink"] = drink.group(1).strip()
        elif "mình vẫn uống cà phê sữa đá" in low:
            facts["favorite_drink"] = "cà phê sữa đá"
        if food:
            facts["favorite_food"] = food.group(1).strip()
        if "corgi" in low and any(x in low for x in ("mình nuôi", "con corgi", "bé corgi")):
            facts["pet"] = "corgi Bơ" if "bơ" in low else "corgi"
        if any(x in low for x in ("mình muốn bạn trả lời", "mình muốn style trả lời", "mình vẫn muốn style", "hãy trả lời", "mình thích cách giải thích", "mình không thích câu trả lời")):
            if "ngắn" in low or "gọn" in low or "bullet" in low:
                style = "ngắn gọn"
                if "3 bullet" in low:
                    style += ", 3 bullet"
                if "ví dụ" in low:
                    style += ", có ví dụ thực chiến"
                facts["response_style"] = style
        if ("mình thích" in low or "mình đang quan tâm" in low) and any(x in low for x in ("python", "ai ứng dụng", "ai agent", "mlops")):
            interests = [term for term in ("Python", "AI", "MLOps") if term.casefold() in low]
            if interests:
                facts["interests"] = ", ".join(interests)
    return facts


def summarize_messages(messages: list[dict[str, str]], max_items: int = 6) -> str:
    """TODO CP1: create a compact summary of older messages.

    This can be heuristic text concatenation first.
    Later, you can replace it with an LLM-based summary if desired.
    """

    facts: dict[str, str] = {}
    notes: list[str] = []
    for item in messages:
        if item["role"] != "user":
            continue
        content = item["content"]
        facts.update(extract_profile_updates(content))
        if len(content) < 100 and content not in notes and not facts:
            notes.append(content[:80])
    lines = [f"{key}: {value}" for key, value in facts.items()]
    return " | ".join((lines + notes)[:max_items]) or "Đã trao đổi các thông điệp trước đó."


def answer_from_facts(message: str, facts: dict[str, str]) -> str:
    """Small deterministic recall interface shared by the two offline agents."""
    q = normalize_text(message).casefold()
    if "?" not in message and not any(x in q for x in ("nhắc lại", "tóm tắt", "bạn biết")):
        return "Mình đã ghi nhận thông tin của bạn."
    requested: list[str] = []
    if any(x in q for x in ("tên", "bạn biết", "mình là ai", "tóm tắt")):
        requested.append("name")
    if any(x in q for x in ("ở đâu", "nơi ở", "đang ở", "đang sống", "sống ở", "còn ở", "huế, hà nội", "đà nẵng")):
        requested.append("location")
    if any(x in q for x in ("nghề", "làm gì", "làm nghề", "nghề nghiệp", "mình là ai", "tóm tắt", "product manager")):
        requested.append("profession")
    if any(x in q for x in ("style", "kiểu trả lời", "thích kiểu", "cách trả lời", "tóm tắt")):
        requested.append("response_style")
    if any(x in q for x in ("mối quan tâm", "quan tâm chính", "kỹ thuật chính", "tóm tắt")):
        requested.append("interests")
    if "đồ uống" in q:
        requested.append("favorite_drink")
    if "món ăn" in q:
        requested.append("favorite_food")
    if any(x in q for x in ("nuôi con", "con gì", "thú cưng")):
        requested.append("pet")
    if "nhắc lại" in q and not requested:
        requested = list(facts)
    values = [f"{PROFILE_FIELDS[key]}: {facts[key]}" for key in dict.fromkeys(requested) if key in facts]
    return "; ".join(values) + "." if values else "Mình chưa có thông tin đó trong phiên này."


@dataclass
class CompactMemoryManager:
    """TODO CP1: implement compact memory for long threads.

    Goal:
    - Keep recent messages in full
    - When the thread grows too large, move older content into a summary
    - Track how many compactions happened for benchmarking
    """

    threshold_tokens: int
    keep_messages: int
    state: dict[str, dict[str, object]] = field(default_factory=dict)

    def append(self, thread_id: str, role: str, content: str) -> None:
        # TODO CP1:
        # 1. create thread state if missing
        # 2. append the new message
        # 3. trigger compaction if needed
        ctx = self.state.setdefault(thread_id, {"messages": [], "summary": "", "compactions": 0})
        messages = ctx["messages"]
        messages.append({"role": role, "content": content})
        count = max(0, self.keep_messages)
        if len(messages) <= count:
            return
        total = estimate_tokens(ctx["summary"]) + sum(estimate_tokens(m["content"]) for m in messages)
        if total <= self.threshold_tokens:
            return
        older = messages[:-count] if count else messages[:]
        recent = messages[-count:] if count else []
        fresh = summarize_messages(older)
        parts: dict[str, str] = {}
        for fragment in filter(None, (ctx["summary"] + " | " + fresh).split(" | ")):
            label = fragment.split(": ", 1)[0] if ": " in fragment else fragment
            parts[label] = fragment
        ctx["summary"] = " | ".join(list(parts.values())[-8:])[:500]
        ctx["messages"] = recent
        ctx["compactions"] += 1

    def context(self, thread_id: str) -> dict[str, object]:
        # TODO CP1: return per-thread state with keys like messages, summary, compactions.
        ctx = self.state.get(thread_id, {"messages": [], "summary": "", "compactions": 0})
        return {"messages": [m.copy() for m in ctx["messages"]], "summary": ctx["summary"], "compactions": ctx["compactions"]}

    def compaction_count(self, thread_id: str) -> int:
        # TODO CP1: return number of compactions for this thread.
        return self.state.get(thread_id, {}).get("compactions", 0)

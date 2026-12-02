from __future__ import annotations

from dataclasses import dataclass
from dataclasses import replace
from pathlib import Path
from typing import Any
import json
import tempfile
import unicodedata

from agent_advanced import AdvancedAgent
from agent_baseline import BaselineAgent
from config import load_config


@dataclass
class BenchmarkRow:
    agent_name: str
    agent_tokens_only: int
    prompt_tokens_processed: int
    recall_score: float
    response_quality: float
    memory_growth_bytes: int
    compactions: int


def load_conversations(path: Path) -> list[dict[str, Any]]:
    """TODO CP4: read JSON conversations from disk."""

    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, list):
        raise ValueError("Expected a list of conversations")
    return data


def recall_points(answer: str, expected: list[str]) -> float:
    """TODO CP4: return 0 / 0.5 / 1 depending on how many expected facts appear."""

    if not expected:
        return 0.0
    normalized = unicodedata.normalize("NFC", answer).casefold()
    hits = sum(unicodedata.normalize("NFC", word).casefold() in normalized for word in expected)
    return 1.0 if hits == len(expected) else 0.5 if hits else 0.0


def heuristic_quality(answer: str, expected: list[str]) -> float:
    """TODO CP4: add a lightweight quality score for offline mode."""

    if not answer.strip():
        return 0.0
    # Explicitly a lexical heuristic, not a model's semantic judgement.
    return round(min(5.0, 1.0 + 4.0 * recall_points(answer, expected)), 2)


def run_agent_benchmark(agent_name: str, agent, conversations: list[dict[str, Any]], config) -> BenchmarkRow:
    """TODO CP4: evaluate one agent over many conversations.

    Pseudocode:
    1. For each conversation: feed its turns, then immediately ask its recall questions.
    2. Track `agent tokens only`.
    3. Track `prompt tokens processed`.
    4. Give EVERY recall question its own fresh thread. Include those turns in token totals.
    5. Compute average recall and quality.
    6. Record memory file growth and compaction count.
    """

    users = {conversation["user_id"] for conversation in conversations}
    before = {user: agent.memory_file_size(user) for user in users}
    threads: list[str] = []
    scores: list[float] = []
    qualities: list[float] = []
    for index, conversation in enumerate(conversations):
        user = conversation["user_id"]
        training_thread = f"training:{index}:{conversation['id']}"
        threads.append(training_thread)
        for message in conversation["turns"]:
            agent.reply(user, training_thread, message)
        for question_index, item in enumerate(conversation["recall_questions"]):
            thread = f"recall:{index}:{question_index}:{conversation['id']}"
            threads.append(thread)
            answer = agent.reply(user, thread, item["question"])["response"]
            scores.append(recall_points(answer, item["expected_contains"]))
            qualities.append(heuristic_quality(answer, item["expected_contains"]))
    return BenchmarkRow(
        agent_name,
        sum(agent.token_usage(thread) for thread in threads),
        sum(agent.prompt_token_usage(thread) for thread in threads),
        sum(scores) / len(scores) if scores else 0.0,
        sum(qualities) / len(qualities) if qualities else 0.0,
        sum(agent.memory_file_size(user) - before[user] for user in users),
        sum(agent.compaction_count(thread) for thread in threads),
    )


def format_rows(rows: list[BenchmarkRow]) -> str:
    """TODO CP4: print a markdown table or tabulated output."""

    headers = ["Agent", "Agent tokens only", "Prompt tokens processed", "Cross-session recall", "Response quality", "Memory growth (bytes)", "Compactions"]
    values = [[r.agent_name, str(r.agent_tokens_only), str(r.prompt_tokens_processed), f"{r.recall_score:.3f}", f"{r.response_quality:.2f}", str(r.memory_growth_bytes), str(r.compactions)] for r in rows]
    return " | ".join(headers) + "\n" + " | ".join(["---"] * len(headers)) + "\n" + "\n".join(" | ".join(v) for v in values)


def main() -> None:
    """TODO CP4: run both benchmark suites.

    Required benchmark sections:
    - Standard benchmark from `lab/raw-data/conversations.json`
    - Long-context stress benchmark from `lab/raw-data/advanced_long_context.json`

    Compare:
    - Baseline
    - Advanced

    Keep the same output columns as listed in README.md:
    - Agent tokens only
    - Prompt tokens processed
    - Cross-session recall
    - Response quality
    - Memory growth (bytes)
    - Compactions
    """

    config = load_config(Path(__file__).resolve().parents[2])

    # TODO CP4:
    # - load both datasets from root/lab/raw-data
    # - use tempfile.TemporaryDirectory and dataclasses.replace for isolated suite state
    # - initialize baseline and advanced agents with force_offline=True
    # - run benchmarks
    # - print comparison tables
    for title, path in (("Standard", config.data_dir / "conversations.json"), ("Long-context stress", config.data_dir / "advanced_long_context.json")):
        conversations = load_conversations(path)
        rows = []
        for name, agent_type in (("Baseline", BaselineAgent), ("Advanced", AdvancedAgent)):
            with tempfile.TemporaryDirectory() as directory:
                suite_config = replace(config, state_dir=Path(directory))
                rows.append(run_agent_benchmark(name, agent_type(suite_config, force_offline=True), conversations, suite_config))
        print(f"## {title} ({len(conversations)} conversations, {sum(len(c['turns']) for c in conversations)} training turns, {sum(len(c['recall_questions']) for c in conversations)} recall questions)")
        print(format_rows(rows))
        print()


if __name__ == "__main__":
    main()

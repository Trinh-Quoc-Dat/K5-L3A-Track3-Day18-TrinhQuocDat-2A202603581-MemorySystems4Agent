from __future__ import annotations

from pathlib import Path
from dataclasses import replace

from agent_advanced import AdvancedAgent
from agent_baseline import BaselineAgent
from config import load_config
from memory_store import CompactMemoryManager, UserProfileStore


def make_config(tmp_path: Path):
    """TODO CP5: build an isolated config for tests."""

    # Hint:
    # - point `state_dir` into tmp_path
    # - reduce compact threshold so compaction happens quickly in tests
    config = load_config(Path(__file__).resolve().parents[3])
    return replace(config, state_dir=tmp_path / "state", compact_threshold_tokens=80, compact_keep_messages=2)


def test_user_markdown_read_write_edit(tmp_path: Path) -> None:
    """TODO CP5: verify `User.md` can be created, updated, and edited."""

    store = UserProfileStore(tmp_path / "profiles")
    path = store.write_text("one", "Huế và Huế")
    assert path.name == "User.md" and store.read_text("one") == "Huế và Huế"
    assert store.edit_text("one", "Huế", "Đà Lạt")
    assert store.read_text("one") == "Đà Lạt và Huế"
    assert not store.edit_text("one", "Hà Nội", "Tokyo")
    assert store.read_text("two") == ""


def test_compact_trigger(tmp_path: Path) -> None:
    """TODO CP5: verify long threads trigger compaction."""

    manager = CompactMemoryManager(threshold_tokens=80, keep_messages=2)
    manager.append("one", "user", "Mình tên là Ngọc An.")
    for number in range(12):
        manager.append("one", "user", "Nội dung kỹ thuật rất dài. " * 15 + str(number))
    ctx = manager.context("one")
    assert ctx["compactions"] >= 2 and "Ngọc An" in ctx["summary"]
    assert [m["content"].split()[-1] for m in ctx["messages"]] == ["10", "11"]
    assert manager.compaction_count("other") == 0


def test_cross_session_recall(tmp_path: Path) -> None:
    """TODO CP5: verify advanced remembers across sessions and baseline does not."""

    config = make_config(tmp_path)
    advanced = AdvancedAgent(config, force_offline=True)
    baseline = BaselineAgent(config, force_offline=True)
    for agent in (advanced, baseline):
        agent.reply("person", "learn", "Mình tên là Lan Anh. Mình đang sống ở Huế.")
    assert "Lan Anh" in AdvancedAgent(config, force_offline=True).reply("person", "fresh", "Tên mình là gì và đang ở đâu?")["response"]
    assert "Lan Anh" not in baseline.reply("person", "fresh", "Tên mình là gì và đang ở đâu?")["response"]
    assert "Lan Anh" not in AdvancedAgent(config, force_offline=True).reply("other", "fresh-other", "Tên mình là gì?")["response"]


def test_compact_reduces_prompt_load_on_long_thread(tmp_path: Path) -> None:
    """TODO CP5: compare prompt load of baseline vs advanced on a long thread."""

    config = make_config(tmp_path)
    baseline = BaselineAgent(config, force_offline=True)
    advanced = AdvancedAgent(config, force_offline=True)
    for index in range(24):
        message = "Bối cảnh dài về kỹ thuật và vận hành. " * 12 + str(index)
        baseline.reply("person", "long", message)
        advanced.reply("person", "long", message)
    assert advanced.compaction_count("long") > 0
    assert 0 < advanced.prompt_token_usage("long") < baseline.prompt_token_usage("long")

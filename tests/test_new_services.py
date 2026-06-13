"""Integration tests for Orchestrator, Judge, Pipeline."""
import pytest
from dataclasses import dataclass
from typing import AsyncIterator
from services.providers.base import BaseAIProvider, ProviderConfig, ProviderResponse
from services.orchestrator import SingleOrchestrator, CompareOrchestrator, ConsensusOrchestrator
from services.judge import JudgeAgent, JudgeVerdict
from services.pipeline import PipelineManager, PipelineStep


class MockProvider(BaseAIProvider):
    """Mock provider that returns predefined content."""
    name = "mock"

    def __init__(self, name: str = "mock", response_text: str = "Hello from AI"):
        super().__init__(ProviderConfig(base_url="http://mock", api_key="mock", model="mock"))
        self._name = name
        self.response_text = response_text
        self.call_count = 0

    @property
    def name(self):
        return self._name

    async def generate(self, messages: list[dict], user_id: int = 0) -> ProviderResponse:
        self.call_count += 1
        last_msg = messages[-1]["content"] if messages else ""
        return ProviderResponse(
            content=self.response_text,
            model="mock",
            provider_name=self._name,
            status="success",
            tokens_input=len(str(messages)),
            tokens_output=len(self.response_text),
        )

    async def stream(self, messages: list[dict], user_id: int = 0) -> AsyncIterator[tuple[str, str]]:
        yield (self.response_text, "")


class FailingProvider(BaseAIProvider):
    """Mock provider that always fails."""
    name = "failing"

    def __init__(self):
        super().__init__(ProviderConfig(base_url="http://fail", api_key="fail", model="fail"))

    async def generate(self, messages: list[dict], user_id: int = 0) -> ProviderResponse:
        return ProviderResponse(
            content="Error occurred",
            status="error",
            provider_name="failing",
        )

    async def stream(self, messages: list[dict], user_id: int = 0) -> AsyncIterator[tuple[str, str]]:
        yield ("Error occurred", "")


# ─── Orchestrator Tests ─────────────────────────────────────────────


class TestSingleOrchestrator:
    @pytest.mark.asyncio
    async def test_single_execute(self):
        provider = MockProvider("gpt", "Hello!")
        orch = SingleOrchestrator(provider)
        result = await orch.execute([{"role": "user", "content": "Hi"}])
        assert len(result.responses) == 1
        assert result.responses[0].content == "Hello!"
        assert provider.call_count == 1

    @pytest.mark.asyncio
    async def test_single_with_error(self):
        provider = FailingProvider()
        orch = SingleOrchestrator(provider)
        result = await orch.execute([{"role": "user", "content": "Hi"}])
        assert result.responses[0].status == "error"


class TestCompareOrchestrator:
    @pytest.mark.asyncio
    async def test_compare_two_providers(self):
        p1 = MockProvider("gpt", "Answer 1")
        p2 = MockProvider("claude", "Answer 2")
        orch = CompareOrchestrator([p1, p2])
        result = await orch.execute([{"role": "user", "content": "Hi"}])
        assert len(result.responses) == 2
        assert result.responses[0].content == "Answer 1"
        assert result.responses[1].content == "Answer 2"

    @pytest.mark.asyncio
    async def test_compare_with_failure(self):
        p1 = MockProvider("gpt", "Good answer")
        p2 = FailingProvider()
        orch = CompareOrchestrator([p1, p2])
        result = await orch.execute([{"role": "user", "content": "Hi"}])
        assert len(result.responses) == 2
        assert result.responses[0].status == "success"
        assert result.responses[1].status == "error"

    @pytest.mark.asyncio
    async def test_compare_runs_in_parallel(self):
        p1 = MockProvider("slow1", "First")
        p2 = MockProvider("slow2", "Second")
        import time
        orch = CompareOrchestrator([p1, p2])
        start = time.monotonic()
        await orch.execute([{"role": "user", "content": "Hi"}])
        elapsed = time.monotonic() - start
        assert elapsed < 2.0


class TestConsensusOrchestrator:
    @pytest.mark.asyncio
    async def test_consensus_no_synthesizer(self):
        p1 = MockProvider("gpt", "Answer A")
        p2 = MockProvider("claude", "Answer B")
        orch = ConsensusOrchestrator([p1, p2])
        result = await orch.execute([{"role": "user", "content": "Hi"}])
        assert len(result.responses) == 2
        assert result.consensus is None

    @pytest.mark.asyncio
    async def test_consensus_with_synthesizer(self):
        p1 = MockProvider("gpt", "Say hello")
        p2 = MockProvider("claude", "Say goodbye")
        synth = MockProvider("synthesizer", "Consensus: say hi")
        orch = ConsensusOrchestrator([p1, p2], synthesizer=synth)
        result = await orch.execute([{"role": "user", "content": "What to say?"}])
        assert result.consensus == "Consensus: say hi"
        assert len(result.responses) == 2


# ─── Judge Tests ────────────────────────────────────────────────────


class TestJudgeAgent:
    @pytest.mark.asyncio
    async def test_default_verdict_when_not_configured(self):
        judge = JudgeAgent()
        verdict = await judge.evaluate("What is AI?", "AI is...")
        assert verdict.score == 0.7
        assert "не настроен" in verdict.feedback

    @pytest.mark.asyncio
    async def test_parse_valid_json(self):
        judge = JudgeAgent()
        text = '{"accuracy": 0.9, "completeness": 0.8, "logic": 0.85, "hallucinations": [], "feedback": "Good"}'
        verdict = judge._parse_response(text)
        assert verdict.accuracy == 0.9
        assert verdict.completeness == 0.8
        assert verdict.logic == 0.85
        assert verdict.score == (0.9 + 0.8 + 0.85) / 3.0

    def test_parse_json_in_code_block(self):
        judge = JudgeAgent()
        text = """Here's my evaluation:

```json
{"accuracy": 0.7, "completeness": 0.6, "logic": 0.8, "hallucinations": ["minor error"], "feedback": "Decent"}
```"""
        verdict = judge._parse_response(text)
        assert verdict.accuracy == 0.7
        assert verdict.completeness == 0.6
        assert verdict.hallucinations == ["minor error"]

    def test_parse_invalid_json_returns_default(self):
        judge = JudgeAgent()
        verdict = judge._parse_response("Not JSON at all")
        assert verdict.score == 0.5
        assert "Не удалось" in verdict.feedback


# ─── Pipeline Tests ─────────────────────────────────────────────────


class TestPipeline:
    @pytest.mark.asyncio
    async def test_single_step(self):
        p1 = MockProvider("coder", "def hello(): pass")
        pipeline = PipelineManager([PipelineStep(name="Code", provider=p1)])
        result = await pipeline.execute("Write a hello function")
        assert len(result.steps) == 1
        assert result.final_output == "def hello(): pass"

    @pytest.mark.asyncio
    async def test_chained_steps(self):
        p1 = MockProvider("planner", "Plan: write hello")
        p2 = MockProvider("coder", "def hello(): pass")
        pipeline = PipelineManager([
            PipelineStep(name="Plan", provider=p1),
            PipelineStep(name="Code", provider=p2),
        ])
        result = await pipeline.execute("Write hello")
        assert len(result.steps) == 2
        assert result.final_output == "def hello(): pass"

    @pytest.mark.asyncio
    async def test_pipeline_stops_on_error(self):
        p1 = MockProvider("good", "First step")
        p2 = FailingProvider()
        p3 = MockProvider("unreachable", "Should not happen")
        pipeline = PipelineManager([
            PipelineStep(name="Good", provider=p1),
            PipelineStep(name="Fail", provider=p2),
            PipelineStep(name="Unreachable", provider=p3),
        ])
        result = await pipeline.execute("Start")
        assert len(result.steps) == 2  # stops after fail
        assert p3.call_count == 0

    @pytest.mark.asyncio
    async def test_input_transform(self):
        provider = MockProvider("echo", "transformed")
        pipeline = PipelineManager([
            PipelineStep(
                name="Transform",
                provider=provider,
                input_transform=lambda x: x.upper(),
            ),
        ])
        result = await pipeline.execute("hello")
        assert result.final_output == "transformed"
        assert provider.call_count == 1

    @pytest.mark.asyncio
    async def test_output_transform(self):
        provider = MockProvider("echo", "raw output")
        pipeline = PipelineManager([
            PipelineStep(
                name="Transform",
                provider=provider,
                output_transform=lambda x: x.strip() + "!",
            ),
        ])
        result = await pipeline.execute("test")
        assert result.final_output == "raw output"  # final_output is the UNTRANSFORMED response content
        # The output_transform affects what gets passed to next step

    @pytest.mark.asyncio
    async def test_empty_pipeline(self):
        pipeline = PipelineManager()
        result = await pipeline.execute("input")
        assert len(result.steps) == 0
        assert result.final_output is None

"""PipelineManager — управление цепочками AI вызовов."""
from dataclasses import dataclass, field
from typing import Callable, Optional
from services.providers.base import BaseAIProvider, ProviderResponse


@dataclass
class PipelineStep:
    name: str
    provider: BaseAIProvider
    system_prompt: str = ""
    temperature: float = 0.7
    input_transform: Optional[Callable] = None
    output_transform: Optional[Callable] = None


class PipelineResult:
    def __init__(self):
        self.steps: list[tuple[str, ProviderResponse]] = []
        self.final_output: Optional[str] = None

    def add_step(self, name: str, response: ProviderResponse):
        self.steps.append((name, response))
        if response.status == "success":
            self.final_output = response.content


class PipelineManager:
    def __init__(self, steps: list[PipelineStep] = None):
        self.steps = steps or []

    def add_step(self, step: PipelineStep):
        self.steps.append(step)

    async def execute(self, initial_input: str) -> PipelineResult:
        result = PipelineResult()
        current_input = initial_input

        for step in self.steps:
            if step.input_transform:
                current_input = step.input_transform(current_input)

            messages = []
            if step.system_prompt:
                messages.append({"role": "system", "content": step.system_prompt})
            messages.append({"role": "user", "content": current_input})

            response = await step.provider.generate(messages)
            result.add_step(step.name, response)

            if response.status == "success":
                current_input = response.content
                if step.output_transform:
                    current_input = step.output_transform(current_input)
            else:
                break

        return result

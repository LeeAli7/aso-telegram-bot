"""JudgeAgent — оценка качества ответов AI."""
from dataclasses import dataclass, field
from services.providers.base import BaseAIProvider, ProviderConfig
from services.providers.openai_compat import OpenAICompatibleProvider


@dataclass
class JudgeVerdict:
    score: float = 0.0
    accuracy: float = 0.0
    completeness: float = 0.0
    logic: float = 0.0
    hallucinations: list[str] = field(default_factory=list)
    feedback: str = ""


JUDGE_SYSTEM_PROMPT = """Ты — Judge AI, эксперт по оценке качества ответов языковых моделей.
Оценивай ответ по критериям:
1. Точность (accuracy) — насколько ответ соответствует фактам
2. Полнота (completeness) — насколько ответ покрывает вопрос
3. Логичность (logic) — насколько ответ логически связен
4. Галлюцинации (hallucinations) — выяви любые фактические ошибки

Формат ответа (строго JSON):
{
    "accuracy": 0.0-1.0,
    "completeness": 0.0-1.0,
    "logic": 0.0-1.0,
    "hallucinations": ["описание ошибки 1", ...],
    "feedback": "текстовый отзыв"
}"""


class JudgeAgent:
    def __init__(self, judge_provider: BaseAIProvider = None):
        self.judge = judge_provider

    @classmethod
    def from_config(cls, base_url: str, api_key: str, model: str = "gpt-4"):
        config = ProviderConfig(base_url=base_url, api_key=api_key, model=model)
        provider = OpenAICompatibleProvider(config)
        return cls(judge_provider=provider)

    async def evaluate(self, question: str, answer: str, context: str = "") -> JudgeVerdict:
        if not self.judge:
            return JudgeVerdict(
                score=0.7, accuracy=0.7, completeness=0.7, logic=0.7,
                feedback="Judge не настроен — оценка по умолчанию.",
            )

        prompt = f"""Вопрос: {question}

Ответ для оценки: {answer}

{f'Контекст: {context}' if context else ''}

Оцени ответ по критериям выше. Верни ТОЛЬКО JSON."""
        messages = [
            {"role": "system", "content": JUDGE_SYSTEM_PROMPT},
            {"role": "user", "content": prompt},
        ]

        response = await self.judge.generate(messages)
        return self._parse_response(response.content)

    def _parse_response(self, text: str) -> JudgeVerdict:
        import json, re
        try:
            match = re.search(r'\{[\s\S]*\}', text)
            if match:
                data = json.loads(match.group(0))
            else:
                data = json.loads(text)
            accuracy = float(data.get("accuracy", 0.5))
            completeness = float(data.get("completeness", 0.5))
            logic = float(data.get("logic", 0.5))
            hallucinations = data.get("hallucinations", [])
            feedback = data.get("feedback", "")
            score = (accuracy + completeness + logic) / 3.0
            return JudgeVerdict(
                score=score, accuracy=accuracy,
                completeness=completeness, logic=logic,
                hallucinations=hallucinations, feedback=feedback,
            )
        except Exception:
            return JudgeVerdict(
                score=0.5, accuracy=0.5, completeness=0.5, logic=0.5,
                feedback="Не удалось распарсить оценку.",
            )

"""FSM-состояния для режима оркестратора."""
from aiogram.fsm.state import State, StatesGroup


class OrchestratorMode(StatesGroup):
    """Состояния оркестратора."""
    selecting_providers = State()
    selecting_model = State()       # выбор модели для провайдера
    compare_active = State()

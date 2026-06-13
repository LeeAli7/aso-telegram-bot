from aiogram.fsm.state import State, StatesGroup


class ChatMode(StatesGroup):
    """FSM states for dedicated chat mode (вход по кнопке Чат)."""
    active = State()  # пользователь в режиме чата

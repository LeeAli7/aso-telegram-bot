"""FSM states for session management."""
from aiogram.fsm.state import State, StatesGroup


class SessionRename(StatesGroup):
    """FSM for renaming a session inline."""
    waiting_for_name = State()

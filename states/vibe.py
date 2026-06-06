from aiogram.fsm.state import State, StatesGroup


class CreateProjectFSM(StatesGroup):
    """FSM для создания нового проекта."""
    name = State()
    description = State()


class VibeMode(StatesGroup):
    """Активный вайбкодинг-режим."""
    coding = State()


class TerminalMode(StatesGroup):
    """Ручной терминал — каждая команда выполняется в папке проекта."""
    active = State()


class InteractiveSession(StatesGroup):
    """Интерактивный режим — сообщения пользователя идут в stdin процесса."""
    active = State()

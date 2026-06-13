from aiogram.fsm.state import State, StatesGroup


class AddProviderFSM(StatesGroup):
    name = State()
    base_url = State()
    api_key = State()


class EditProviderFSM(StatesGroup):
    """Редактирование полей провайдера (только серверные параметры)."""
    edit_name = State()
    edit_url = State()
    edit_key = State()

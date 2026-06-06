from aiogram.fsm.state import State, StatesGroup


class AddProviderFSM(StatesGroup):
    name = State()
    base_url = State()
    api_key = State()
    model = State()
    system_prompt = State()
    temperature = State()
    context_length = State()


class EditProviderFSM(StatesGroup):
    """Редактирование полей провайдера."""
    edit_name = State()
    edit_url = State()
    edit_key = State()
    edit_model = State()
    edit_prompt = State()
    edit_temp = State()
    edit_ctx = State()

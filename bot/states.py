"""FSM state definitions for the interactive generation wizard."""

from __future__ import annotations

from aiogram.fsm.state import State, StatesGroup


class GenerationFlow(StatesGroup):
    """States guiding users through model selection, tuning, and prompt input."""

    choosing_model = State()
    configuring_options = State()
    waiting_prompt = State()
    waiting_photo = State()

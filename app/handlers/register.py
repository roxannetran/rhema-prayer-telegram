from __future__ import annotations

from aiogram import Router
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import (KeyboardButton, Message, ReplyKeyboardMarkup,
                           ReplyKeyboardRemove)
from sqlalchemy.ext.asyncio import AsyncSession

from app.services.auth_service import (create_user, get_user_by_telegram_id,
                                       is_valid_email)

router = Router()


class RegisterFSM(StatesGroup):
    name = State()
    phone = State()
    email = State()


@router.message(Command("register"))
async def register_cmd(message: Message, db: AsyncSession, state: FSMContext):
    tg_id = message.from_user.id
    existing = await get_user_by_telegram_id(db, tg_id)
    if existing:
        await message.answer(
            f"You have already registered ✅\nRoom: <code>prayer_room_{existing.id}</code>"
        )
        await state.clear()
        return

    await state.set_state(RegisterFSM.name)
    await message.answer("Enter your <b>name</b>:")


@router.message(RegisterFSM.name)
async def register_name(message: Message, state: FSMContext):
    name = (message.text or "").strip()
    if len(name) < 2:
        await message.answer("Name is too short, please try again.")
        return
    await state.update_data(full_name=name)
    await state.set_state(RegisterFSM.phone)

    kb = ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text="Send phone number", request_contact=True)]],
        resize_keyboard=True,
        one_time_keyboard=True,
    )
    await message.answer("Send <b>phone number</b>:", reply_markup=kb)


@router.message(RegisterFSM.phone)
async def register_phone(message: Message, state: FSMContext):
    phone = None
    if message.contact and message.contact.phone_number:
        phone = message.contact.phone_number
    else:
        phone = (message.text or "").strip()

    if not phone or len(phone) < 10:
        await message.answer("Wrong number, try again.")
        return

    await state.update_data(phone=phone)
    await state.set_state(RegisterFSM.email)
    await message.answer("Enter your <b>email</b>:", reply_markup=ReplyKeyboardRemove())


@router.message(RegisterFSM.email)
async def register_email(message: Message, db: AsyncSession, state: FSMContext):
    email = (message.text or "").strip()
    if not is_valid_email(email):
        await message.answer("Incorrect email, please try again.")
        return

    data = await state.get_data()
    tg_id = message.from_user.id

    async with db.begin():
        user = await create_user(
            db,
            telegram_user_id=tg_id,
            full_name=data["full_name"],
            phone=data["phone"],
            email=email,
        )

    await state.clear()
    await message.answer(
        f"Registered successfully ✅\n"
        f"Your room: <code>prayer_room_{user.id}</code>\n\n"
        "Please use /book to schedule for next 24 hours."
    )

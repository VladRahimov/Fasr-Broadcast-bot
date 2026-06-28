import asyncio

from aiogram import Bot, F, Router
from aiogram.exceptions import TelegramBadRequest, TelegramForbiddenError, TelegramRetryAfter
from aiogram.filters import Command, CommandStart, StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, Message

from config import ADMIN_IDS, BROADCAST_DELAY
from database import deactivate_chat, get_active_chats, get_active_chats_preview, get_chats_stats
from keyboards import admin_menu_kb, confirm_broadcast_kb

router = Router(name="admin")


class BroadcastState(StatesGroup):
    waiting_content = State()
    waiting_confirm = State()


def is_admin(user_id: int | None) -> bool:
    return user_id in ADMIN_IDS


async def deny_message(message: Message) -> None:
    await message.answer("❌ У тебя нет доступа к админ-панели.")


async def deny_callback(callback: CallbackQuery) -> None:
    await callback.answer("Нет доступа", show_alert=True)


@router.message(CommandStart())
async def start(message: Message, state: FSMContext) -> None:
    await state.clear()

    if not is_admin(message.from_user.id if message.from_user else None):
        await message.answer("Бот работает. Для добавления в рассылку добавьте его в чат и выдайте право писать сообщения.")
        return

    stats = await get_chats_stats()
    await message.answer(
        "<b>Админ-панель рассылки</b>\n\n"
        f"Активных чатов: <b>{stats['active']}</b>\n"
        f"Всего в базе: <b>{stats['total']}</b>\n\n"
        "Отправь /broadcast или нажми кнопку ниже, чтобы создать рассылку.",
        reply_markup=admin_menu_kb(),
    )


@router.message(Command("cancel"))
async def cancel(message: Message, state: FSMContext) -> None:
    if not is_admin(message.from_user.id if message.from_user else None):
        await deny_message(message)
        return

    await state.clear()
    await message.answer("✅ Действие отменено.", reply_markup=admin_menu_kb())


@router.message(Command("broadcast"))
async def broadcast_command(message: Message, state: FSMContext) -> None:
    if not is_admin(message.from_user.id if message.from_user else None):
        await deny_message(message)
        return

    await state.set_state(BroadcastState.waiting_content)
    await message.answer(
        "📢 Отправь сообщение для рассылки.\n\n"
        "Можно отправить:\n"
        "• обычный текст;\n"
        "• фото с подписью.\n\n"
        "Для отмены: /cancel"
    )


@router.callback_query(F.data == "broadcast:start")
async def broadcast_start(callback: CallbackQuery, state: FSMContext) -> None:
    if not is_admin(callback.from_user.id):
        await deny_callback(callback)
        return

    await state.set_state(BroadcastState.waiting_content)
    await callback.message.answer(
        "📢 Отправь сообщение для рассылки.\n\n"
        "Можно отправить текст или фото с подписью.\n"
        "Для отмены: /cancel"
    )
    await callback.answer()


@router.message(BroadcastState.waiting_content)
async def catch_broadcast_content(message: Message, state: FSMContext) -> None:
    if not is_admin(message.from_user.id if message.from_user else None):
        await deny_message(message)
        return

    if not (message.text or message.photo):
        await message.answer("❌ Сейчас поддерживается только текст или фото с подписью. Отправь другое сообщение или /cancel.")
        return

    stats = await get_chats_stats()
    await state.update_data(from_chat_id=message.chat.id, message_id=message.message_id)
    await state.set_state(BroadcastState.waiting_confirm)

    await message.answer(
        "✅ Сообщение принято.\n\n"
        f"Активных чатов для рассылки: <b>{stats['active']}</b>\n"
        "Запустить рассылку?",
        reply_markup=confirm_broadcast_kb(),
    )


@router.callback_query(F.data == "broadcast:cancel")
async def broadcast_cancel(callback: CallbackQuery, state: FSMContext) -> None:
    if not is_admin(callback.from_user.id):
        await deny_callback(callback)
        return

    await state.clear()
    await callback.message.edit_text("❌ Рассылка отменена.")
    await callback.message.answer("Меню:", reply_markup=admin_menu_kb())
    await callback.answer()


@router.callback_query(F.data == "broadcast:confirm", StateFilter(BroadcastState.waiting_confirm))
async def broadcast_confirm(callback: CallbackQuery, state: FSMContext, bot: Bot) -> None:
    if not is_admin(callback.from_user.id):
        await deny_callback(callback)
        return

    data = await state.get_data()
    from_chat_id = data.get("from_chat_id")
    message_id = data.get("message_id")

    if not from_chat_id or not message_id:
        await state.clear()
        await callback.message.answer("❌ Не нашёл сообщение для рассылки. Попробуй заново: /broadcast")
        await callback.answer()
        return

    await callback.message.edit_text("⏳ Рассылка запущена...")
    result = await send_broadcast(bot, from_chat_id, message_id)
    await state.clear()

    await callback.message.answer(
        "✅ <b>Рассылка завершена</b>\n\n"
        f"Всего активных чатов было: <b>{result['total']}</b>\n"
        f"Успешно отправлено: <b>{result['sent']}</b>\n"
        f"Ошибок: <b>{result['failed']}</b>\n"
        f"Отключено из базы: <b>{result['deactivated']}</b>",
        reply_markup=admin_menu_kb(),
    )
    await callback.answer()


@router.callback_query(F.data == "chats:list")
async def chats_list(callback: CallbackQuery) -> None:
    if not is_admin(callback.from_user.id):
        await deny_callback(callback)
        return

    stats = await get_chats_stats()
    chats = await get_active_chats_preview(limit=20)

    if not chats:
        text = (
            "💬 <b>Чаты</b>\n\n"
            "Активных чатов пока нет.\n\n"
            "Добавь бота в группу/канал, выдай право писать сообщения и отправь там /addchat."
        )
    else:
        lines = []
        for index, chat in enumerate(chats, start=1):
            username = f" @{chat['username']}" if chat.get("username") else ""
            lines.append(f"{index}. {chat['title']} — <code>{chat['chat_id']}</code>{username}")

        text = (
            "💬 <b>Чаты</b>\n\n"
            f"Активных: <b>{stats['active']}</b>\n"
            f"Неактивных: <b>{stats['inactive']}</b>\n\n"
            + "\n".join(lines)
        )

        if stats["active"] > 20:
            text += "\n\nПоказаны последние 20 активных чатов."

    await callback.message.answer(text, reply_markup=admin_menu_kb())
    await callback.answer()


@router.callback_query(F.data == "chats:help")
async def chats_help(callback: CallbackQuery) -> None:
    if not is_admin(callback.from_user.id):
        await deny_callback(callback)
        return

    await callback.message.answer(
        "➕ <b>Как добавить чат</b>\n\n"
        "1. Добавь бота в нужную группу/канал.\n"
        "2. Выдай ему право писать сообщения.\n"
        "3. В группе напиши <code>/addchat</code>.\n\n"
        "Также бот сам добавляет чат в базу, когда его добавили в группу/канал. "
        "Если бота удалили или он не может писать, чат будет отключён из рассылки."
    )
    await callback.answer()


async def send_broadcast(bot: Bot, from_chat_id: int, message_id: int) -> dict:
    chats = await get_active_chats()

    result = {
        "total": len(chats),
        "sent": 0,
        "failed": 0,
        "deactivated": 0,
    }

    for chat in chats:
        chat_id = chat["chat_id"]

        try:
            await bot.copy_message(
                chat_id=chat_id,
                from_chat_id=from_chat_id,
                message_id=message_id,
            )
            result["sent"] += 1

        except TelegramRetryAfter as error:
            await asyncio.sleep(error.retry_after + 1)
            try:
                await bot.copy_message(
                    chat_id=chat_id,
                    from_chat_id=from_chat_id,
                    message_id=message_id,
                )
                result["sent"] += 1
            except Exception:
                result["failed"] += 1

        except TelegramForbiddenError:
            await deactivate_chat(chat_id)
            result["failed"] += 1
            result["deactivated"] += 1

        except TelegramBadRequest as error:
            error_text = str(error).lower()
            result["failed"] += 1

            inactive_markers = (
                "chat not found",
                "bot was kicked",
                "not enough rights",
                "have no rights",
                "need administrator rights",
                "forbidden",
            )
            if any(marker in error_text for marker in inactive_markers):
                await deactivate_chat(chat_id)
                result["deactivated"] += 1

        except Exception:
            result["failed"] += 1

        await asyncio.sleep(BROADCAST_DELAY)

    return result

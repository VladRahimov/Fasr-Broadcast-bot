from aiogram import Bot, F, Router
from aiogram.enums import ChatType
from aiogram.filters import Command
from aiogram.types import Chat, ChatMemberUpdated, Message

from database import deactivate_chat, upsert_chat

router = Router(name="chats")

TRACKED_CHAT_TYPES = {"group", "supergroup", "channel"}
ACTIVE_STATUSES = {"member", "administrator"}
INACTIVE_STATUSES = {"left", "kicked"}
ADMIN_STATUSES = {"creator", "administrator"}


def enum_value(value) -> str:
    return value.value if hasattr(value, "value") else str(value)


async def save_chat(chat: Chat) -> None:
    chat_type = enum_value(chat.type)
    if chat_type not in TRACKED_CHAT_TYPES:
        return

    await upsert_chat(
        chat_id=chat.id,
        title=chat.title or str(chat.id),
        chat_type=chat_type,
        username=chat.username,
        is_active=1,
    )


@router.my_chat_member()
async def bot_status_changed(event: ChatMemberUpdated) -> None:
    """Автоматически добавляет чат, когда бота добавили, и выключает, когда удалили."""
    chat_type = enum_value(event.chat.type)
    if chat_type not in TRACKED_CHAT_TYPES:
        return

    new_status = enum_value(event.new_chat_member.status)

    if new_status in ACTIVE_STATUSES:
        await save_chat(event.chat)
    elif new_status in INACTIVE_STATUSES:
        await deactivate_chat(event.chat.id)


@router.message(F.new_chat_members)
async def bot_added_by_service_message(message: Message, bot: Bot) -> None:
    """Дополнительная страховка для групп: ловит сервисное сообщение о добавлении бота."""
    me = await bot.get_me()
    if any(user.id == me.id for user in message.new_chat_members):
        await save_chat(message.chat)
        await message.answer("✅ Чат добавлен в базу для рассылки.")


@router.message(F.left_chat_member)
async def bot_removed_by_service_message(message: Message, bot: Bot) -> None:
    me = await bot.get_me()
    if message.left_chat_member and message.left_chat_member.id == me.id:
        await deactivate_chat(message.chat.id)


@router.message(Command("addchat"))
async def add_chat_command(message: Message, bot: Bot) -> None:
    """Ручное добавление/обновление текущего чата в базе."""
    chat_type = enum_value(message.chat.type)

    if chat_type == "private":
        await message.answer(
            "Эту команду нужно отправить в группе/канале, куда добавлен бот.\n\n"
            "1. Добавь бота в чат.\n"
            "2. Дай ему право писать сообщения.\n"
            "3. Напиши в этом чате /addchat."
        )
        return

    if message.from_user:
        try:
            member = await bot.get_chat_member(message.chat.id, message.from_user.id)
            member_status = enum_value(member.status)
            if member_status not in ADMIN_STATUSES:
                await message.answer("❌ Добавлять чат в базу может только администратор этого чата.")
                return
        except Exception:
            # Если Telegram не дал проверить права, не ломаем команду.
            pass

    await save_chat(message.chat)
    await message.answer("✅ Чат добавлен/обновлён в базе для рассылки.")


@router.message(Command("delchat"))
async def del_chat_command(message: Message, bot: Bot) -> None:
    """Ручное выключение текущего чата из рассылки."""
    chat_type = enum_value(message.chat.type)

    if chat_type == "private":
        await message.answer("Эту команду нужно отправить в чате, который надо убрать из рассылки.")
        return

    if message.from_user:
        try:
            member = await bot.get_chat_member(message.chat.id, message.from_user.id)
            member_status = enum_value(member.status)
            if member_status not in ADMIN_STATUSES:
                await message.answer("❌ Убирать чат из базы может только администратор этого чата.")
                return
        except Exception:
            pass

    await deactivate_chat(message.chat.id)
    await message.answer("✅ Чат выключен из рассылки.")


@router.message(F.chat.type.in_([ChatType.GROUP, ChatType.SUPERGROUP]))
async def auto_init_chat_on_any_message(message: Message) -> None:
    """Если бот уже был в группе, он обновит запись в базе по любому видимому сообщению."""
    await save_chat(message.chat)

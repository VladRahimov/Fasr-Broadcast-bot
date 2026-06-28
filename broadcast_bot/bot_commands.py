from aiogram import Bot
from aiogram.types import BotCommand
from aiogram.types import BotCommandScopeAllGroupChats, BotCommandScopeAllPrivateChats


async def set_bot_commands(bot: Bot) -> None:
    private_commands = [
        BotCommand(command="start", description="Открыть админ-панель"),
        BotCommand(command="broadcast", description="Создать рассылку"),
        BotCommand(command="chats", description="Показать список чатов"),
        BotCommand(command="cancel", description="Отменить действие"),
    ]

    group_commands = [
        BotCommand(command="addchat", description="Добавить чат в рассылку"),
        BotCommand(command="delchat", description="Убрать чат из рассылки"),
    ]

    await bot.set_my_commands(
        commands=private_commands,
        scope=BotCommandScopeAllPrivateChats(),
    )

    await bot.set_my_commands(
        commands=group_commands,
        scope=BotCommandScopeAllGroupChats(),
    )
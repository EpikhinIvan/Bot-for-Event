import asyncio
import os
from datetime import datetime, date
import pytz
import sys
import django
from asgiref.sync import sync_to_async
from aiogram import Bot, Dispatcher, F
from aiogram.filters import Command
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup
from aiogram.utils.keyboard import InlineKeyboardBuilder
from aiogram.exceptions import TelegramBadRequest

# Django setup
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'dailyquiz.settings')
django.setup()

from django.conf import settings
from quiz.models import Question, AnswerOption, TelegramUser, UserAnswer

TZ = pytz.timezone(getattr(settings, 'TIME_ZONE', 'Asia/Almaty'))
bot = Bot(token=settings.TELEGRAM_BOT_TOKEN)
dp = Dispatcher()


def today_local():
    return datetime.now(TZ).date()


@sync_to_async
def get_options_for_question(q: Question):
    return list(q.options.all())


@sync_to_async
def get_or_create_user(message: Message) -> TelegramUser:
    tg_user, _ = TelegramUser.objects.get_or_create(
        chat_id=message.chat.id,
        defaults={'username': message.from_user.username or ''}
    )
    if message.from_user.username and tg_user.username != message.from_user.username:
        tg_user.username = message.from_user.username
        tg_user.save(update_fields=['username'])
    return tg_user


async def build_options_kb(q: Question) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    options = await get_options_for_question(q)
    for opt in options:
        kb.button(text=opt.text, callback_data=f"answer:{q.id}:{opt.id}")
    kb.adjust(1)
    return kb.as_markup()


@dp.message(Command('start'))
async def cmd_start(message: Message):
    if not settings.TELEGRAM_BOT_TOKEN:
        await message.answer('Ошибка: токен бота не задан в настройках.')
        return
    tg_user = await get_or_create_user(message)
    await message.answer(
        'Привет! Это ежедневный опрос.\n'
        'Команды:\n'
        '/today — вопросы на сегодня\n'
        '/question YYYY-MM-DD — вопросы за прошлую дату (будущее запрещено)'
    )


@dp.message(Command('today'))
async def cmd_today(message: Message):
    tg_user = await get_or_create_user(message)
    d = today_local()
    questions = await sync_to_async(lambda: list(Question.objects.filter(date=d).order_by('id')))()
    if not questions:
        await message.answer('На сегодня вопросы не запланированы.')
        return

    unanswered = False
    for q in questions:
        if not await sync_to_async(UserAnswer.objects.filter(user=tg_user, question=q).exists)():
            unanswered = True
            await message.answer(f"Вопрос ({q.date}):\n{q.text}", reply_markup=await build_options_kb(q))

    if not unanswered:
        await message.answer('Вы уже ответили на все сегодняшние вопросы. Спасибо!')


@dp.message(Command('question'))
async def cmd_question(message: Message):
    tg_user = await get_or_create_user(message)
    parts = message.text.strip().split()
    if len(parts) != 2:
        await message.answer('Использование: /question YYYY-MM-DD')
        return
    try:
        req_date = date.fromisoformat(parts[1])
    except ValueError:
        await message.answer('Неверный формат даты. Нужно YYYY-MM-DD.')
        return

    if req_date > today_local():
        await message.answer('Нельзя открывать будущие вопросы.')
        return

    questions = await sync_to_async(lambda: list(Question.objects.filter(date=req_date).order_by('id')))()
    if not questions:
        await message.answer('На эту дату вопросы не найдены.')
        return

    for q in questions:
        if not await sync_to_async(UserAnswer.objects.filter(user=tg_user, question=q).exists)():
            await message.answer(f"Вопрос ({q.date}):\n{q.text}", reply_markup=await build_options_kb(q))


@dp.callback_query(F.data.startswith("answer:"))
async def on_answer(callback: CallbackQuery):
    try:
        _, qid, oid = callback.data.split(":")
        qid, oid = int(qid), int(oid)
    except ValueError:
        await callback.answer('Некорректные данные', show_alert=True)
        return

    tg_user = (await sync_to_async(lambda: TelegramUser.objects.get_or_create(
        chat_id=callback.message.chat.id,
        defaults={'username': callback.from_user.username or ''}
    ))())[0]

    q = await sync_to_async(lambda: Question.objects.filter(id=qid).first())()
    if not q or q.date > today_local():
        await callback.answer('Вопрос недоступен', show_alert=True)
        return

    opt = await sync_to_async(lambda: AnswerOption.objects.filter(id=oid, question=q).first())()
    if not opt:
        await callback.answer('Вариант не найден', show_alert=True)
        return

    _, created = await sync_to_async(UserAnswer.objects.get_or_create)(
        user=tg_user, question=q, defaults={'option': opt}
    )
    if not created:
        await callback.answer('Вы уже ответили на этот вопрос', show_alert=True)
        return

    try:
        await callback.message.edit_reply_markup(reply_markup=None)
    except TelegramBadRequest:
        pass

    msg = getattr(opt, "final_message", None) or "Спасибо!"
    await callback.message.answer(msg)
    await callback.answer()


async def main():
    if not settings.TELEGRAM_BOT_TOKEN:
        raise RuntimeError("TELEGRAM_BOT_TOKEN не задан.")
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())

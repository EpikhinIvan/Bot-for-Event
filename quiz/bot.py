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
from quiz.models import (
    Question, AnswerOption, TelegramUser, UserAnswer,
    DailyResultMessage, DailyFinalMessage
)

TZ = pytz.timezone(getattr(settings, 'TIME_ZONE', 'Asia/Almaty'))
bot = Bot(token=settings.TELEGRAM_BOT_TOKEN)
dp = Dispatcher()

import random

def random_intro():
    intros = [
        "💭 Вопрос для тебя:",
        "🎯 Следующий вопрос:"
    ]
    return random.choice(intros)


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


@sync_to_async
def get_answered_count(user: TelegramUser, d: date) -> int:
    return UserAnswer.objects.filter(user=user, question__date=d).count()


@sync_to_async
def get_first_unanswered_question(user: TelegramUser, d: date):
    answered_ids = list(UserAnswer.objects.filter(user=user, question__date=d)
                        .values_list('question_id', flat=True))
    return Question.objects.filter(date=d).exclude(id__in=answered_ids).order_by('id').first()


@sync_to_async
def count_correct_answers(user: TelegramUser, d: date) -> int:
    return UserAnswer.objects.filter(
        user=user,
        question__date=d,
        option__is_correct=True
    ).count()


@sync_to_async
def get_result_message(correct_count: int) -> str:
    msg = DailyResultMessage.objects.filter(correct_count=correct_count).first()
    if msg:
        return msg.text
    # запасной вариант, если нет записей
    default = {
        0: "😐 Сегодня не твой день. Не расстраивайся, завтра будет лучше!",
        1: "🙂 Один правильный ответ — уже результат!",
        2: "😄 Отлично! Два из трёх — почти идеально!",
        3: "🤩 Вау! Все ответы верные! Ты сегодня в ударе!"
    }
    return default.get(correct_count, "Спасибо за участие!")


@sync_to_async
def get_final_message_for_day(d: date) -> str:
    msg = DailyFinalMessage.objects.filter(date=d).first()
    return msg.text if msg else ""


async def build_options_kb(q: Question) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    options = await get_options_for_question(q)
    for opt in options:
        kb.button(text=opt.text, callback_data=f"answer:{q.id}:{opt.id}")
    kb.adjust(1)
    return kb.as_markup()


async def send_next_question(user: TelegramUser, chat_id: int, d: date):
    """Отправляет следующий вопрос или итог"""
    count = await get_answered_count(user, d)
    total_q = await sync_to_async(Question.objects.filter(date=d).count)()

    # если все вопросы пройдены
    if count >= total_q or count >= 3:
        correct = await count_correct_answers(user, d)
        result_text = await get_result_message(correct)
        final_msg = await get_final_message_for_day(d)

        text = result_text
        if final_msg:
            text += f"\n\n{final_msg}"

        await bot.send_message(chat_id, text)
        return

    # иначе — следующий вопрос
    next_q = await get_first_unanswered_question(user, d)
    if not next_q:
        await bot.send_message(
            chat_id,
            "✅ Всё! На сегодня вопросов больше нет 🧠\n"
            "Ты отлично справился 👏\n"
            "Завтра будет новый день и новые истории 😉"
        )
        return

    await bot.send_message(
        chat_id,
        f"{random_intro()}\n\n{next_q.text}",
        reply_markup=await build_options_kb(next_q)
    )


@dp.message(Command('start'))
async def cmd_start(message: Message):
    if not settings.TELEGRAM_BOT_TOKEN:
        await message.answer('Ошибка: токен бота не задан в настройках.')
        return
    await get_or_create_user(message)
    await message.answer(
        "Привет, Расул!\n"
        "До твоего дня рождения осталось совсем немного \n"
        "Каждый день я буду присылать тебе вопросы - немного весёлые, немного личные \n"
        "Хочешь начать? Нажимай /today 🚀"
    )


@dp.message(Command('today'))
async def cmd_today(message: Message):
    tg_user = await get_or_create_user(message)
    d = today_local()
    questions_exist = await sync_to_async(Question.objects.filter(date=d).exists)()
    if not questions_exist:
        await message.answer(
            "🕓 Сегодня я отдыхаю - вопросов пока нет 😌\n"
            "Загляни завтра, у меня уже будет новая порция весёлых задачек 🎈(возможно)"
        )
        return

    await send_next_question(tg_user, message.chat.id, d)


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

    # Показываем сообщение варианта, только если оно указано
    if opt.final_message.strip():
        await callback.message.answer(opt.final_message)

    await callback.answer()
    await send_next_question(tg_user, callback.message.chat.id, q.date)


async def main():
    if not settings.TELEGRAM_BOT_TOKEN:
        raise RuntimeError("TELEGRAM_BOT_TOKEN не задан.")
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())

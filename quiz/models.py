from django.db import models
from django.contrib.auth import get_user_model

class Question(models.Model):
    text = models.CharField('Текст вопроса', max_length=255)
    date = models.DateField('Дата доступности', help_text='С этой даты вопрос доступен пользователям')

    class Meta:
        ordering = ['date', 'id']
        verbose_name = 'Вопрос'
        verbose_name_plural = 'Вопросы'

    def __str__(self):
        return f"{self.date}: {self.text}"


class AnswerOption(models.Model):
    question = models.ForeignKey(Question, on_delete=models.CASCADE, related_name='options', verbose_name='Вопрос')
    text = models.CharField('Текст варианта', max_length=255)
    is_correct = models.BooleanField('Правильный ответ', default=False)
    final_message = models.TextField('Финальное сообщение при выборе', blank=True, default='')

    class Meta:
        verbose_name = 'Вариант ответа'
        verbose_name_plural = 'Варианты ответа'

    def __str__(self):
        return f"{self.question.date} — {self.text}"


class TelegramUser(models.Model):
    chat_id = models.BigIntegerField('Chat ID', unique=True, db_index=True)
    username = models.CharField('Username', max_length=255, blank=True, null=True)

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = 'Telegram пользователь'
        verbose_name_plural = 'Telegram пользователи'

    def __str__(self):
        return f"{self.username or self.chat_id}"

class UserAnswer(models.Model):
    user = models.ForeignKey(TelegramUser, on_delete=models.CASCADE, related_name='answers', verbose_name='Пользователь')
    question = models.ForeignKey(Question, on_delete=models.CASCADE, related_name='answers', verbose_name='Вопрос')
    option = models.ForeignKey(AnswerOption, on_delete=models.CASCADE, related_name='answers', verbose_name='Выбранный вариант')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ('user', 'question')
        verbose_name = 'Ответ пользователя'
        verbose_name_plural = 'Ответы пользователей'

    def __str__(self):
        return f"{self.user} -> {self.question} = {self.option}"

class DailyResultMessage(models.Model):
    correct_count = models.PositiveSmallIntegerField(
        'Количество правильных ответов',
        choices=[(0, '0'), (1, '1'), (2, '2'), (3, '3')],
        unique=True
    )
    text = models.TextField('Текст сообщения')

    class Meta:
        verbose_name = 'Сообщение по результатам дня'
        verbose_name_plural = 'Сообщения по результатам дня'

    def __str__(self):
        return f"{self.correct_count} правильных"


class DailyFinalMessage(models.Model):
    date = models.DateField('Дата дня', unique=True)
    text = models.TextField('Финальное сообщение дня', help_text='Показывается после последнего ответа этого дня')

    class Meta:
        verbose_name = 'Финальное сообщение дня'
        verbose_name_plural = 'Финальные сообщения дней'

    def __str__(self):
        return f"{self.date}: {self.text[:50]}..."

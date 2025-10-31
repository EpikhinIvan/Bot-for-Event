from django.contrib import admin
from .models import Question, AnswerOption, TelegramUser, UserAnswer, DailyResultMessage, DailyFinalMessage

class AnswerOptionInline(admin.TabularInline):
    model = AnswerOption
    extra = 2

@admin.register(Question)
class QuestionAdmin(admin.ModelAdmin):
    list_display = ('date', 'text')
    list_filter = ('date',)
    search_fields = ('text',)
    inlines = [AnswerOptionInline]

@admin.register(TelegramUser)
class TelegramUserAdmin(admin.ModelAdmin):
    list_display = ('chat_id', 'username', 'created_at')
    search_fields = ('chat_id', 'username')

@admin.register(UserAnswer)
class UserAnswerAdmin(admin.ModelAdmin):
    list_display = ('user', 'question', 'option', 'created_at')
    list_filter = ('question__date',)
    search_fields = ('user__username', 'question__text', 'option__text')

admin.site.register(DailyResultMessage)
admin.site.register(DailyFinalMessage)
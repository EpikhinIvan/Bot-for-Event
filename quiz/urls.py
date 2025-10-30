from django.urls import path
from django.http import HttpResponse

def index(request):
    return HttpResponse("DailyQuiz работает. Зайдите в /admin для управления.")

urlpatterns = [
    path('', index, name='index'),
]

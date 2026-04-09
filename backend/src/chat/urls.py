from django.urls import path
from .views import chat_endpoint

urlpatterns = [
    path("ask/", chat_endpoint, name="ask_nbe"),
]

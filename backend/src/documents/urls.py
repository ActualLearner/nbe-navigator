from django.urls import path

from .views import DocumentDetailView, DocumentIndexView

urlpatterns = [
    path("", DocumentIndexView.as_view(), name="document-index"),
    path("<int:pk>/", DocumentDetailView.as_view(), name="document-detail"),
]

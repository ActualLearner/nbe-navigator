from django.urls import path

from .views import (
    DocumentDetailView,
    DocumentIndexView,
    LibraryStatusView,
    SavedDocumentListView,
    SavedDocumentToggleView,
    SourceCategoryGroupsView,
)

urlpatterns = [
    path("", DocumentIndexView.as_view(), name="document-index"),
    path("status/", LibraryStatusView.as_view(), name="library-status"),
    path("saved/", SavedDocumentListView.as_view(), name="saved-documents"),
    path(
        "categories/",
        SourceCategoryGroupsView.as_view(),
        name="document-category-groups",
    ),
    path("<int:pk>/", DocumentDetailView.as_view(), name="document-detail"),
    path("<int:pk>/save/", SavedDocumentToggleView.as_view(), name="document-save"),
]

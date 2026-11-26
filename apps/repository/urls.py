from django.urls import path

from . import views

app_name = "repository"

urlpatterns = [
    path("", views.search, name="search"),
    path("published/", views.search, name="published_list"),
    path("records/<int:pk>/", views.record_detail, name="record_detail"),
    path("documents/<int:pk>/", views.document_download, name="document_download"),
    path("project/", views.project_edit, name="project_edit"),
    path("project/submit/", views.project_submit, name="project_submit"),
    path("project/document/", views.document_upload, name="document_upload"),
    path("reviews/", views.review_queue, name="review_queue"),
    path("reviews/<int:pk>/", views.review_detail, name="review_detail"),
    path("catalogue/", views.catalogue_queue, name="catalogue_queue"),
    path("catalogue/<int:pk>/", views.catalogue_detail, name="catalogue_detail"),
]

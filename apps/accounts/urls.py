from django.urls import path

from . import views

app_name = "accounts"

urlpatterns = [
    path("register/", views.register, name="register"),
    path("login/", views.login_selector, name="login"),
    path("login/student/", views.student_login, name="student_login"),
    path("login/staff/", views.staff_login, name="staff_login"),
]

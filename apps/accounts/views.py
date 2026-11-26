"""Authentication and registration views."""

from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.views import LoginView
from django.shortcuts import redirect, render

from .forms import StaffLoginForm, StudentLoginForm, StudentRegistrationForm


def login_selector(request):
    if request.user.is_authenticated:
        return redirect("reporting:dashboard")
    return render(request, "registration/login_selector.html", {})


student_login = LoginView.as_view(
    template_name="registration/login.html",
    authentication_form=StudentLoginForm,
    extra_context={
        "login_role": "student",
        "login_title": "Student sign in",
        "login_subtitle": "Use your registration number and password",
    },
)

staff_login = LoginView.as_view(
    template_name="registration/login.html",
    authentication_form=StaffLoginForm,
    extra_context={
        "login_role": "staff",
        "login_title": "Staff sign in",
        "login_subtitle": "Lecturer, librarian and department staff",
    },
)


def register(request):
    """Student self-registration.

    ``?role=staff`` shows the same page with a staff heading and an explanation
    instead of the student form: staff accounts carry authority (librarian,
    lecturer) and are created by an administrator, never self-assigned.
    """
    if request.user.is_authenticated:
        return redirect("core:home")

    if request.GET.get("role") == "staff":
        return render(
            request,
            "accounts/register.html",
            {"form": None, "staff_registration": True},
        )

    form = StudentRegistrationForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        user = form.save()
        login(request, user)
        messages.success(
            request,
            f"Welcome, {user.get_full_name() or user.username}. Your account is ready.",
        )
        return redirect("core:home")

    return render(
        request,
        "accounts/register.html",
        {"form": form, "staff_registration": False},
    )

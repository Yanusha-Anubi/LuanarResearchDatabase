"""Registration forms.

Only students may self-register. Staff, librarian and administrator accounts
are provisioned by an administrator, because the institution already knows who
those people are and what unit they belong to.
"""

from django import forms
from django.contrib.auth.forms import AuthenticationForm
from django.contrib.auth.password_validation import validate_password
from django.db import transaction

from apps.academics.models import AcademicYear, Programme

from .models import User, UserRole


class RoleAuthenticationForm(AuthenticationForm):
    """Authenticate a user only when they belong to the selected login role."""

    allowed_role = None
    role_error = "Your credentials are not valid for this sign-in section."

    def confirm_login_allowed(self, user):
        super().confirm_login_allowed(user)
        if self.allowed_role is not None:
            if isinstance(self.allowed_role, (list, tuple, set)):
                allowed = self.allowed_role
            else:
                allowed = (self.allowed_role,)
            if user.role not in allowed:
                raise forms.ValidationError(
                    self.role_error,
                    code="invalid_role",
                )


class StudentLoginForm(RoleAuthenticationForm):
    allowed_role = UserRole.STUDENT
    role_error = "Student access is only available from the Student sign-in section."


class StaffLoginForm(RoleAuthenticationForm):
    allowed_role = (
        UserRole.LECTURER,
        UserRole.LIBRARIAN,
        UserRole.DEPARTMENT_STAFF,
        UserRole.ADMINISTRATOR,
    )
    role_error = "Staff access is only available from the Staff sign-in section."


class StudentRegistrationForm(forms.Form):
    """Creates a STUDENT user and its StudentProfile in one transaction."""

    first_name = forms.CharField(max_length=150)
    last_name = forms.CharField(max_length=150)
    email = forms.EmailField()
    registration_number = forms.CharField(
        max_length=30,
        help_text="Your institutional registration number. This becomes your username.",
    )
    programme = forms.ModelChoiceField(
        queryset=Programme.objects.filter(is_active=True).select_related("department"),
    )
    admission_year = forms.ModelChoiceField(queryset=AcademicYear.objects.all())
    year_of_study = forms.IntegerField(min_value=1, max_value=10, initial=1)
    password1 = forms.CharField(label="Password", widget=forms.PasswordInput)
    password2 = forms.CharField(label="Confirm password", widget=forms.PasswordInput)

    def clean_registration_number(self):
        value = self.cleaned_data["registration_number"].strip()
        if User.objects.filter(username__iexact=value).exists():
            raise forms.ValidationError(
                "An account with this registration number already exists."
            )
        return value

    def clean(self):
        cleaned = super().clean()
        password1 = cleaned.get("password1")
        password2 = cleaned.get("password2")

        if password1 and password2 and password1 != password2:
            self.add_error("password2", "The two passwords do not match.")

        if password1:
            candidate = User(
                username=cleaned.get("registration_number", ""),
                first_name=cleaned.get("first_name", ""),
                last_name=cleaned.get("last_name", ""),
                email=cleaned.get("email", ""),
            )
            validate_password(password1, user=candidate)

        return cleaned

    @transaction.atomic
    def save(self):
        data = self.cleaned_data
        user = User.objects.create_user(
            username=data["registration_number"],
            email=data["email"],
            first_name=data["first_name"],
            last_name=data["last_name"],
            password=data["password1"],
            role=UserRole.STUDENT,
        )
        # Imported here so the accounts app carries no module-level dependency
        # on academics beyond this form.
        from apps.academics.models import StudentProfile

        StudentProfile.objects.create(
            user=user,
            registration_number=data["registration_number"],
            programme=data["programme"],
            admission_year=data["admission_year"],
            year_of_study=data["year_of_study"],
        )
        return user

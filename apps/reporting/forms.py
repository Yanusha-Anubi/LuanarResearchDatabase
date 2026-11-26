"""Profile forms shared by every role."""

from django import forms

from apps.academics.models import StaffProfile, StudentProfile
from apps.accounts.models import User


class AccountForm(forms.ModelForm):
    class Meta:
        model = User
        fields = ["first_name", "last_name", "email"]


class StudentProfileForm(forms.ModelForm):
    class Meta:
        model = StudentProfile
        fields = ["phone"]


class StaffProfileForm(forms.ModelForm):
    class Meta:
        model = StaffProfile
        fields = ["phone", "job_title"]

"""Forms a student uses to submit and describe their project."""

from django import forms
from django.db import IntegrityError

from apps.academics.models import AcademicYear, Department, StaffProfile

from .models import Keyword, Project, ProjectDocument, ProjectReview, ResearchField


class ProjectForm(forms.ModelForm):
    """The project details a student may edit.

    Students choose an eligible supervisor; status and access level remain
    staff and library decisions.

    Research field and keywords are free text: students describe their own work
    and the vocabulary builds itself. Both are matched case-insensitively, so
    "Crop Science" and "crop science" never become two entries.
    """

    research_field = forms.CharField(
        max_length=120,
        label="Research field",
        help_text=(
            "Type the field in your own words. An existing field is reused "
            "rather than duplicated, whatever the capitalisation."
        ),
        widget=forms.TextInput(
            attrs={
                "list": "research-field-options",
                "autocomplete": "off",
                "placeholder": "Start typing, for example Crop",
            }
        ),
    )

    keywords = forms.CharField(
        required=False,
        label="Keywords",
        help_text="Separate keywords with commas, for example: soil, maize, irrigation.",
        widget=forms.TextInput(
            attrs={
                "list": "keyword-options",
                "autocomplete": "off",
                "placeholder": "soil, maize, irrigation",
            }
        ),
    )

    supervisor = forms.ModelChoiceField(
        queryset=StaffProfile.objects.filter(
            can_supervise=True,
            user__is_active=True,
        ).select_related("user"),
        help_text="Choose an active lecturer who is available to supervise.",
    )

    class Meta:
        model = Project
        fields = [
            "title",
            "abstract",
            "academic_year",
            "supervisor",
            "research_field",
            "keywords",
        ]
        widgets = {
            "abstract": forms.Textarea(attrs={"rows": 8}),
        }
        help_texts = {
            "title": "The title as it should appear in the repository.",
            "abstract": "A short summary of the project.",
        }

    def __init__(self, *args, student=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.student = student
        if not self.fields["supervisor"].queryset.exists():
            self.fields["supervisor"].help_text = (
                "No eligible supervisors are currently available. "
                "Contact your department before saving."
            )
        if student is not None and self.instance.pk is None:
            self.instance.student = student
        if self.instance.pk:
            if self.instance.research_field_id:
                self.initial["research_field"] = self.instance.research_field.name
            self.initial["keywords"] = ", ".join(
                self.instance.keywords.values_list("name", flat=True)
            )

    def clean_research_field(self):
        raw = self.cleaned_data["research_field"]
        name = " ".join(raw.split()).strip()
        if not name:
            raise forms.ValidationError("Please enter a research field.")

        existing = ResearchField.objects.filter(name__iexact=name).first()
        if existing is not None:
            return existing

        try:
            return ResearchField.objects.create(name=name)
        except IntegrityError:
            return ResearchField.objects.get(name__iexact=name)

    def clean_keywords(self):
        raw = self.cleaned_data.get("keywords", "")
        if not isinstance(raw, str):
            return raw

        seen = set()
        keywords = []
        for part in raw.split(","):
            name = " ".join(part.split()).strip()
            if not name or name.lower() in seen:
                continue
            seen.add(name.lower())

            existing = Keyword.objects.filter(name__iexact=name).first()
            if existing is None:
                try:
                    existing = Keyword.objects.create(name=name)
                except IntegrityError:
                    existing = Keyword.objects.get(name__iexact=name)
            keywords.append(existing)

        return keywords


class ProjectDocumentForm(forms.ModelForm):
    """Upload one file against a project.

    The file type and size rules live on the model (ProjectDocument.clean), so
    this form stays deliberately thin: there is one place to change those rules.
    """

    class Meta:
        model = ProjectDocument
        fields = ["file"]
        widgets = {
            "file": forms.ClearableFileInput(attrs={"accept": ".pdf,.doc,.docx"}),
        }


class ReviewForm(forms.ModelForm):
    """A supervisor's decision. A comment is always required."""

    class Meta:
        model = ProjectReview
        fields = ["decision", "comment"]
        widgets = {
            "comment": forms.Textarea(
                attrs={
                    "rows": 6,
                    "placeholder": "Say what is good, and what must change if revision is required.",
                }
            ),
        }

    def clean_comment(self):
        comment = self.cleaned_data["comment"].strip()
        if len(comment) < 10:
            raise forms.ValidationError(
                "Please write at least a full sentence so the student knows what to do."
            )
        return comment


class CatalogueDecisionForm(forms.Form):
    """A librarian's decision: publish, return for metadata revision, or withdraw.

    Publishing is the moment the record becomes visible, so the access level is
    chosen here rather than being editable from the admin afterwards.
    """

    ACTION_PUBLISH = "publish"
    ACTION_RETURN = "return"
    ACTION_WITHDRAW = "withdraw"

    ACTION_CHOICES = [
        (ACTION_PUBLISH, "Publish to the repository"),
        (ACTION_RETURN, "Return to the student for metadata revision"),
        (ACTION_WITHDRAW, "Withdraw from the repository"),
    ]

    action = forms.ChoiceField(
        choices=ACTION_CHOICES,
        widget=forms.RadioSelect,
        label="Decision",
    )
    access_level = forms.ChoiceField(
        choices=Project.AccessLevel.choices,
        label="Access level (used when publishing)",
    )
    comment = forms.CharField(
        widget=forms.Textarea(attrs={"rows": 5}),
        label="Comment",
        help_text="Recorded in the project history and visible to the student.",
    )

    def clean_comment(self):
        comment = self.cleaned_data["comment"].strip()
        if len(comment) < 10:
            raise forms.ValidationError(
                "Please write at least a full sentence explaining the decision."
            )
        return comment


class SearchForm(forms.Form):
    """Filters for the public repository. Every field is optional."""

    q = forms.CharField(
        required=False,
        label="Search",
        widget=forms.TextInput(attrs={"placeholder": "Title, student or registration number"}),
    )
    department = forms.ModelChoiceField(
        queryset=Department.objects.order_by("name"),
        required=False,
        empty_label="All departments",
    )
    academic_year = forms.ModelChoiceField(
        queryset=AcademicYear.objects.order_by("-start_date"),
        required=False,
        empty_label="All academic years",
    )
    research_field = forms.ModelChoiceField(
        queryset=ResearchField.objects.order_by("name"),
        required=False,
        empty_label="All research fields",
    )
    keyword = forms.CharField(
        required=False,
        label="Keyword",
        widget=forms.TextInput(attrs={"placeholder": "e.g. irrigation"}),
    )
    student = forms.CharField(
        required=False,
        label="Student",
        widget=forms.TextInput(attrs={"placeholder": "Name or registration number"}),
    )

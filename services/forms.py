from django import forms
from django.forms import inlineformset_factory

from .models import Service, ServiceCategory, Unit


class ServiceForm(forms.ModelForm):
    class Meta:
        model = Service
        fields = [
            "category", "code", "title", "subtitle", "short_description", "description", "audience",
            "fee", "duration_weeks", "duration_label", "capacity",
            "delivery_online", "delivery_physical", "delivery_corporate",
            "image", "is_active", "is_featured", "accepts_enrolment", "auto_approve_enrolment", "order",
        ]
        widgets = {
            "description": forms.Textarea(attrs={"rows": 4}),
            "short_description": forms.TextInput(),
        }
        labels = {"fee": "Tuition fee", "duration_weeks": "Duration (weeks)"}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["category"].queryset = ServiceCategory.objects.all()

    def clean_code(self):
        return self.cleaned_data["code"].strip().upper()


class UnitForm(forms.ModelForm):
    class Meta:
        model = Unit
        fields = ["order", "title", "hours", "summary", "learning_outcomes", "content", "resource_url"]
        widgets = {
            "summary": forms.Textarea(attrs={"rows": 2}),
            "learning_outcomes": forms.Textarea(attrs={"rows": 2, "placeholder": "Separate outcomes with semicolons"}),
            "content": forms.Textarea(attrs={"rows": 3, "placeholder": "Study notes for enrolled learners"}),
        }

    def has_changed(self):
        # A new row left without a title or summary is treated as blank and skipped,
        # even if the order number was pre-filled by the "Add unit" button.
        if not self.instance.pk and self.is_bound:
            title = self.data.get(self.add_prefix("title"), "").strip()
            summary = self.data.get(self.add_prefix("summary"), "").strip()
            if not title and not summary:
                return False
        return super().has_changed()


UnitFormSet = inlineformset_factory(
    Service, Unit, form=UnitForm, extra=1, can_delete=True, min_num=0, validate_min=False
)

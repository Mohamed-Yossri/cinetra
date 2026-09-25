from django import forms
from django.contrib.auth.forms import UserCreationForm, AuthenticationForm
from django.contrib.auth.models import User


class SignupForm(UserCreationForm):
    first_name = forms.CharField(label="Your name", max_length=60)
    username = forms.EmailField(label="Email address", max_length=150)

    class Meta:
        model = User
        fields = ("first_name", "username", "password1", "password2")

    def clean_username(self):
        email = self.cleaned_data["username"].strip().lower()
        if User.objects.filter(username=email).exists():
            raise forms.ValidationError(
                "An account already uses this email. Please sign in."
            )
        return email

    def save(self, commit=True):
        user = super().save(commit=False)
        user.email = user.username
        if commit:
            user.save()
        return user


class SigninForm(AuthenticationForm):
    username = forms.EmailField(
        label="Email address",
        max_length=150,
        widget=forms.EmailInput(attrs={"autofocus": True}),
    )

    def clean_username(self):
        return self.cleaned_data["username"].strip().lower()


class ProjectForm(forms.Form):
    title = forms.CharField(
        max_length=100,
        label="Video title",
        widget=forms.TextInput(attrs={"placeholder": "A little idea with a big story"}),
    )
    prompt = forms.CharField(
        max_length=6000,
        label="What should happen?",
        widget=forms.Textarea(
            attrs={
                "rows": 6,
                "placeholder": "A teal planet circles a bright star. Show its orbit, then bring in the title: Gravity in motion.",
            }
        ),
    )
    mode = forms.ChoiceField(
        label="Creation mode",
        choices=[
            ("generated", "AI animation · uses free-tier NIM credits"),
            ("template", "Motion template · no API calls"),
        ],
    )
    format = forms.ChoiceField(
        choices=[
            ("landscape", "Landscape · 16:9"),
            ("portrait", "Portrait · 9:16"),
            ("square", "Square · 1:1"),
        ]
    )
    duration = forms.TypedChoiceField(
        coerce=int,
        label="Scene length",
        choices=[(5, "5 seconds"), (8, "8 seconds"), (12, "12 seconds")],
    )
    theme = forms.ChoiceField(
        choices=[
            ("midnight", "Midnight & mint"),
            ("paper", "Paper & ink"),
            ("plum", "Plum & peach"),
        ]
    )
    outro = forms.BooleanField(
        required=False, label="Add a closing title card", initial=True
    )

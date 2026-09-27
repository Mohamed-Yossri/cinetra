from django import forms
from django.contrib.auth.forms import UserCreationForm, AuthenticationForm
from django.contrib.auth.models import User


LESSON_MODES = (
    ("educational", "Educational video"),
    ("fun", "Fun explainer"),
)
LESSON_AUDIENCES = (
    ("general", "General audience"),
    ("beginners", "Beginners"),
    ("students", "Students"),
    ("advanced", "Advanced learners"),
)
LESSON_VOICES = (
    ("af_heart", "Heart · American English"),
    ("af_bella", "Bella · American English"),
    ("am_michael", "Michael · American English"),
)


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


class LessonForm(forms.Form):
    duration_mode = forms.ChoiceField(label="How should we choose the length?", required=False, initial="auto", choices=[
        ("auto", "Automatic · fit the explanation"), ("aim", "Aim for a time"),
        ("budget", "Time budget · keep it concise"),
    ])
    target_seconds = forms.TypedChoiceField(label="Approximate time", coerce=int, required=False, empty_value=None,
        initial=150, choices=[(60, "1 minute"), (150, "2½ minutes"), (270, "4½ minutes")])
    mode = forms.ChoiceField(label="What are we making?", choices=LESSON_MODES, required=False, initial="educational")
    title = forms.CharField(max_length=100, label="Video title")
    subject = forms.CharField(min_length=3, max_length=300, label="What should this explain?",
                              widget=forms.TextInput(attrs={"placeholder": "How black holes bend light"}))
    script = forms.CharField(required=False, max_length=6000, label="Your script (optional)",
                             widget=forms.Textarea(attrs={"rows": 8, "placeholder": "Paste your narration here, or leave this blank and we’ll draft one for you."}))
    audience = forms.ChoiceField(label="Who is watching?", choices=LESSON_AUDIENCES, required=False, initial="general")
    voice = forms.ChoiceField(label="Narrator", choices=LESSON_VOICES, required=False, initial="af_heart")
    density = forms.ChoiceField(label="Explanation depth", required=False, choices=[
        ("accessible", "Accessible · start with the basics"),
        ("balanced", "Balanced · clear with useful detail"),
        ("detailed", "Detailed · explain the mechanisms"),
    ])
    length = forms.ChoiceField(label="Target length", required=False, choices=[
        ("short", "Short · about 1 minute"),
        ("standard", "Standard · about 2–3 minutes"),
        ("deep", "Deep dive · about 4–5 minutes"),
    ])

    def clean_mode(self):
        return self.cleaned_data["mode"] or "educational"

    def clean_audience(self):
        return self.cleaned_data["audience"] or "general"

    def clean_density(self):
        return self.cleaned_data["density"] or "balanced"

    def clean_voice(self):
        return self.cleaned_data["voice"] or "af_heart"

    def clean_length(self):
        return self.cleaned_data["length"] or "standard"

    def clean(self):
        data = super().clean()
        if "duration_mode" in self.data:
            mode = data.get("duration_mode") or "auto"
            data["duration_mode"] = mode
            if mode == "auto":
                data["target_seconds"] = None
            elif not data.get("target_seconds"):
                self.add_error("target_seconds", "Choose an approximate time.")
        return data

    def clean_script(self):
        script = self.cleaned_data["script"].strip()
        if script and not 20 <= len(script.split()) <= 800:
            raise forms.ValidationError("Your script should be between 20 and 800 words.")
        return script

from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.forms import UserCreationForm

User = get_user_model()


class DecimalInput(forms.TextInput):
    input_type = "text"


class StyledFormMixin:
    """Aplica a classe CSS padrão e o teclado decimal aos campos."""

    def apply_styles(self):
        for field in self.fields.values():
            field.widget.attrs.setdefault("class", "control")
            if isinstance(field.widget, (forms.NumberInput, DecimalInput)):
                field.widget.attrs.setdefault("inputmode", "decimal")


class SignUpForm(StyledFormMixin, UserCreationForm):
    email = forms.EmailField(required=False, widget=forms.EmailInput(attrs={"class": "control"}))

    class Meta(UserCreationForm.Meta):
        model = User
        fields = ("username", "email", "password1", "password2")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.apply_styles()

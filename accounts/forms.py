from django.contrib.auth.forms import UserCreationForm


class RegisterForm(UserCreationForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["username"].help_text = (
            "Letters, digits and @ . + - _ are allowed."
        )
        self.fields["password2"].label = "Confirm password"
        self.fields["password2"].help_text = ""

from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.forms import UserCreationForm

from .models import TelegramChannels, TelegramGroups
from .utils import normalize_telegram_identifier

User = get_user_model()


class RegisterForm(UserCreationForm):
    class Meta(UserCreationForm.Meta):
        model = User
        fields = ("username",)


class ChannelAddForm(forms.ModelForm):
    class Meta:
        model = TelegramChannels
        fields = ["channel_id"]
        widgets = {
            "channel_id": forms.TextInput(
                attrs={"placeholder": "@channel_name, ID или t.me/channel_name"}
            ),
        }
        labels = {"channel_id": "Username, ID или ссылка на канал"}

    def clean_channel_id(self):
        raw = self.cleaned_data["channel_id"]
        try:
            return normalize_telegram_identifier(raw)
        except ValueError as e:
            raise forms.ValidationError(str(e))


class GroupAddForm(forms.ModelForm):
    class Meta:
        model = TelegramGroups
        fields = ["group_id"]
        widgets = {
            "group_id": forms.TextInput(
                attrs={"placeholder": "@group_name, ID или t.me/group_name"}
            ),
        }
        labels = {"group_id": "Username, ID или ссылка на группу"}

    def clean_group_id(self):
        raw = self.cleaned_data["group_id"]
        try:
            return normalize_telegram_identifier(raw)
        except ValueError as e:
            raise forms.ValidationError(str(e))


class ChannelSearchForm(forms.Form):
    search_query = forms.CharField(
        label="Username, ID или ссылка на канал/группу",
        max_length=100,
        widget=forms.TextInput(attrs={"placeholder": "@channel_name, ID или t.me/..."}),
    )

    def clean_search_query(self):
        raw = self.cleaned_data["search_query"]
        try:
            return normalize_telegram_identifier(raw)
        except ValueError as e:
            raise forms.ValidationError(str(e))


class PhoneForm(forms.Form):
    phone = forms.CharField(
        label="Номер телефона",
        max_length=20,
        widget=forms.TextInput(attrs={"placeholder": "+380501234567"}),
    )


class CodeForm(forms.Form):
    code = forms.CharField(
        label="Код из Telegram",
        max_length=10,
        widget=forms.TextInput(attrs={"placeholder": "12345", "autocomplete": "one-time-code"}),
    )


class PasswordForm(forms.Form):
    password = forms.CharField(
        label="Пароль двухфакторной аутентификации (2FA)",
        widget=forms.PasswordInput(attrs={"placeholder": "••••••••"}),
        required=False,
    )
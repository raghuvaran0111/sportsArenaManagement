from django import forms
from django.contrib.auth.forms import UserCreationForm
from django.contrib.auth.models import User
from .models import MembershipApplication, Sport, UserProfile


class ProfileImageField(forms.ImageField):
    def clean(self, data, initial=None):
        image = super().clean(data, initial)
        if (
            image
            and not getattr(image, '_committed', False)
            and image.size > 5 * 1024 * 1024
        ):
            raise forms.ValidationError("Profile images must be 5 MB or smaller.")
        return image


def _is_uploaded_profile_image(image):
    return bool(image) and not getattr(image, '_committed', False)


def _save_profile_image(profile, image, remove_image, previous_name=None):
    if previous_name is None:
        previous_name = profile.profile_image.name

    if _is_uploaded_profile_image(image):
        profile.profile_image = image
    elif remove_image:
        profile.profile_image = ''

    profile.save()
    current_name = profile.profile_image.name
    if previous_name and previous_name != current_name:
        profile.profile_image.storage.delete(previous_name)


class UserSignupForm(UserCreationForm):
    name = forms.CharField(
        max_length=100,
        required=True,
        label="Full Name",
        widget=forms.TextInput(attrs={'placeholder': 'Enter your full name'})
    )
    email = forms.EmailField(
        required=True,
        label="Email",
        widget=forms.EmailInput(attrs={'placeholder': 'Enter your email'})
    )
    phone = forms.CharField(
        max_length=15,
        required=True,
        label="Phone Number",
        widget=forms.TextInput(attrs={'placeholder': 'Enter your phone number'})
    )

    class Meta(UserCreationForm.Meta):
        model = User
        fields = ('name', 'email', 'phone', 'username')

    def clean_name(self):
        name = self.cleaned_data.get('name', '').strip()
        if not name:
            raise forms.ValidationError("Please enter your full name.")
        return name

    def clean_email(self):
        return self.cleaned_data.get('email', '').strip()

    def clean_phone(self):
        phone = self.cleaned_data.get('phone', '').strip()
        digits = [ch for ch in phone if ch.isdigit()]
        if len(digits) < 7:
            raise forms.ValidationError("Please enter a valid phone number.")
        return phone

    def save(self, commit=True):
        user = super().save(commit=False)
        name = self.cleaned_data['name']
        email = self.cleaned_data['email']
        phone = self.cleaned_data['phone']

        user.email = email
        user.first_name = name[:150]

        if commit:
            user.save()
            UserProfile.objects.create(
                user=user,
                name=name,
                phone=phone
            )

        return user


class MembershipApplicationForm(forms.ModelForm):
    class Meta:
        model = MembershipApplication
        fields = ('aadhar_image',)
        labels = {
            'aadhar_image': 'Upload Aadhar Card Image',
        }


class UserProfileForm(forms.ModelForm):
    email = forms.EmailField(required=True, label="Email")
    profile_image = ProfileImageField(
        required=False,
        label="Profile image",
    )
    remove_profile_image = forms.BooleanField(
        required=False,
        label="Remove current profile image",
    )

    class Meta:
        model = UserProfile
        fields = ('name', 'phone', 'profile_image')
        labels = {
            'name': 'Full Name',
            'phone': 'Phone Number',
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['profile_image'].initial = None
        self._original_profile_image_name = self.instance.profile_image.name

    def clean(self):
        cleaned_data = super().clean()
        if (
            _is_uploaded_profile_image(cleaned_data.get('profile_image'))
            and cleaned_data.get('remove_profile_image')
        ):
            self.add_error(
                'remove_profile_image',
                "Choose either a new image or removal, not both.",
            )
        return cleaned_data

    def clean_name(self):
        name = self.cleaned_data.get('name', '').strip()
        if not name:
            raise forms.ValidationError("Please enter your full name.")
        return name

    def clean_phone(self):
        phone = self.cleaned_data.get('phone', '').strip()
        digits = [ch for ch in phone if ch.isdigit()]
        if len(digits) < 7:
            raise forms.ValidationError("Please enter a valid phone number.")
        return phone

    def save(self, user, commit=True):
        profile = super().save(commit=False)
        profile.user = user
        if commit:
            _save_profile_image(
                profile,
                self.cleaned_data.get('profile_image'),
                self.cleaned_data.get('remove_profile_image'),
                previous_name=self._original_profile_image_name,
            )
            user.email = self.cleaned_data['email']
            user.first_name = profile.name[:150]
            user.save(update_fields=['email', 'first_name'])
        return profile


class AdminUserForm(forms.ModelForm):
    name = forms.CharField(max_length=100, label="Full Name")
    phone = forms.CharField(max_length=15, label="Phone Number")
    profile_image = ProfileImageField(
        required=False,
        label="Profile image",
    )
    remove_profile_image = forms.BooleanField(
        required=False,
        label="Remove current profile image",
    )

    class Meta:
        model = User
        fields = ('username', 'email')

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        try:
            profile = self.instance.profile
        except UserProfile.DoesNotExist:
            profile = None

        self.fields['name'].initial = (
            profile.name if profile else
            (self.instance.get_full_name() or self.instance.username)
        )
        self.fields['phone'].initial = profile.phone if profile else ''

    def clean(self):
        cleaned_data = super().clean()
        if (
            _is_uploaded_profile_image(cleaned_data.get('profile_image'))
            and cleaned_data.get('remove_profile_image')
        ):
            self.add_error(
                'remove_profile_image',
                "Choose either a new image or removal, not both.",
            )
        return cleaned_data

    def save(self, commit=True):
        user = super().save(commit=False)
        user.first_name = self.cleaned_data['name']

        if commit:
            user.save()
            profile, _ = UserProfile.objects.get_or_create(
                user=user,
                defaults={
                    'name': self.cleaned_data['name'],
                    'phone': self.cleaned_data['phone'],
                },
            )
            profile.name = self.cleaned_data['name']
            profile.phone = self.cleaned_data['phone']
            _save_profile_image(
                profile,
                self.cleaned_data.get('profile_image'),
                self.cleaned_data.get('remove_profile_image'),
            )

        return user


class BookingFilterForm(forms.Form):
    start_date = forms.DateField(
        required=False,
        label='From date',
        input_formats=['%Y-%m-%d'],
        widget=forms.DateInput(
            attrs={'type': 'date'},
            format='%Y-%m-%d',
        ),
    )
    end_date = forms.DateField(
        required=False,
        label='To date',
        input_formats=['%Y-%m-%d'],
        widget=forms.DateInput(
            attrs={'type': 'date'},
            format='%Y-%m-%d',
        ),
    )
    sport = forms.ModelChoiceField(
        queryset=Sport.objects.none(),
        required=False,
        empty_label='All sports',
    )
    remember_filters = forms.BooleanField(
        required=False,
        label='Remember these filters for this session',
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['sport'].queryset = Sport.objects.order_by('name')

    def clean(self):
        cleaned_data = super().clean()
        start_date = cleaned_data.get('start_date')
        end_date = cleaned_data.get('end_date')
        if start_date and end_date and start_date > end_date:
            raise forms.ValidationError(
                'The start date must be on or before the end date.'
            )
        return cleaned_data

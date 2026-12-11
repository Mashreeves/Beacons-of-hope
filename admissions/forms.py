from django import forms
from django.db.models import Count, Q
from django.utils import timezone
from .models import Cohort, TraineeApplication
from programs.models import Program


def get_annotated_public_cohorts_queryset(program_id=None):
    """
    Build per-request queryset of visible website cohorts (excluding Draft/hidden),
    with Program preloaded and accepted student counts annotated in a single query.
    """
    qs = (
        Cohort.objects.select_related('program')
        .annotate(
            _accepted_count=Count(
                'applications',
                filter=Q(
                    applications__status=TraineeApplication.STATUS_ACCEPTED,
                    applications__is_deleted=False,
                ),
            )
        )
        .filter(is_active=True, program__is_active=True)
        .exclude(status=Cohort.STATUS_DRAFT)
        .order_by('-start_date', 'name')
    )
    if program_id:
        try:
            qs = qs.filter(program_id=int(program_id))
        except (TypeError, ValueError):
            pass
    return qs


class TraineeApplicationForm(forms.ModelForm):
    # Honeypot field for anti-spam bots
    company_site = forms.CharField(
        required=False,
        widget=forms.TextInput(attrs={'class': 'hidden', 'tabindex': '-1', 'autocomplete': 'off'}),
    )

    class Meta:
        model = TraineeApplication
        fields = [
            'full_name', 'email', 'phone_whatsapp', 'date_of_birth', 'age', 'gender',
            'sub_county_ward', 'guardian_name', 'guardian_phone', 'guardian_consent',
            'guardian_name_contact', 'referred_by', 'referred_by_details', 'program',
            'cohort', 'education_background', 'motivation_statement',
            'has_computer_access',
        ]
        widgets = {
            'full_name': forms.TextInput(attrs={
                'class': 'w-full px-4 py-3 rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 text-slate-900 dark:text-white text-sm focus:ring-2 focus:ring-brand-500',
                'placeholder': 'Your Full Official Name (as on ID / Birth Cert)',
                'required': True,
            }),
            'email': forms.EmailInput(attrs={
                'class': 'w-full px-4 py-3 rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 text-slate-900 dark:text-white text-sm focus:ring-2 focus:ring-brand-500',
                'placeholder': 'email@example.com (optional, for decision letters)',
            }),
            'phone_whatsapp': forms.TextInput(attrs={
                'class': 'w-full px-4 py-3 rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 text-slate-900 dark:text-white text-sm focus:ring-2 focus:ring-brand-500',
                'placeholder': '07XX XXX XXX / +254 7XX XXX XXX',
                'required': True,
            }),
            'date_of_birth': forms.DateInput(attrs={
                'type': 'date',
                'class': 'w-full px-4 py-3 rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 text-slate-900 dark:text-white text-sm focus:ring-2 focus:ring-brand-500',
                'required': True,
            }),
            'age': forms.NumberInput(attrs={
                'class': 'w-full px-4 py-3 rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 text-slate-900 dark:text-white text-sm focus:ring-2 focus:ring-brand-500',
                'placeholder': 'Calculated from Date of Birth',
                'min': 17,
                'max': 24,
            }),
            'gender': forms.Select(attrs={
                'class': 'w-full px-4 py-3 rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 text-slate-900 dark:text-white text-sm focus:ring-2 focus:ring-brand-500',
            }),
            'sub_county_ward': forms.TextInput(attrs={
                'class': 'w-full px-4 py-3 rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 text-slate-900 dark:text-white text-sm focus:ring-2 focus:ring-brand-500',
                'placeholder': 'e.g. Kitutu Chache South, Nyaribari Chache, Bonchari...',
                'required': True,
            }),
            'guardian_name': forms.TextInput(attrs={
                'class': 'w-full px-4 py-3 rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 text-slate-900 dark:text-white text-sm focus:ring-2 focus:ring-brand-500',
                'placeholder': 'Parent / Guardian / Next of Kin Full Name',
            }),
            'guardian_phone': forms.TextInput(attrs={
                'class': 'w-full px-4 py-3 rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 text-slate-900 dark:text-white text-sm focus:ring-2 focus:ring-brand-500',
                'placeholder': 'Parent / Guardian / Next of Kin Phone Number',
            }),
            'guardian_consent': forms.CheckboxInput(attrs={
                'class': 'mt-0.5 w-4 h-4 rounded border-slate-300 text-brand-600 focus:ring-brand-500',
            }),
            'guardian_name_contact': forms.TextInput(attrs={
                'class': 'w-full px-4 py-3 rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 text-slate-900 dark:text-white text-sm focus:ring-2 focus:ring-brand-500',
                'placeholder': 'Parent / Guardian / Next of Kin Name and Phone Number',
            }),
            'referred_by': forms.Select(attrs={
                'class': 'w-full px-4 py-3 rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 text-slate-900 dark:text-white text-sm focus:ring-2 focus:ring-brand-500',
            }),
            'referred_by_details': forms.TextInput(attrs={
                'class': 'w-full px-4 py-3 rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 text-slate-900 dark:text-white text-sm focus:ring-2 focus:ring-brand-500',
                'placeholder': "Name of church, chief's office, school, CHP, social worker, or other referrer",
            }),
            'program': forms.Select(attrs={
                'class': 'w-full px-4 py-3 rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 text-slate-900 dark:text-white text-sm focus:ring-2 focus:ring-brand-500 font-semibold',
                'required': True,
            }),
            'cohort': forms.Select(attrs={
                'class': 'w-full px-4 py-3 rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 text-slate-900 dark:text-white text-sm focus:ring-2 focus:ring-brand-500',
            }),
            'education_background': forms.Textarea(attrs={
                'class': 'w-full px-4 py-3 rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 text-slate-900 dark:text-white text-sm focus:ring-2 focus:ring-brand-500',
                'rows': 3,
                'placeholder': 'e.g. Completed KCSE, left secondary school early, or prior short training...',
                'required': True,
            }),
            'motivation_statement': forms.Textarea(attrs={
                'class': 'w-full px-4 py-3 rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 text-slate-900 dark:text-white text-sm focus:ring-2 focus:ring-brand-500',
                'rows': 4,
                'placeholder': 'Tell us what you hope to learn and how it will help you build an income or support your household...',
                'required': True,
            }),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['program'].queryset = Program.objects.filter(is_active=True).order_by('order', 'title')
        # Build fresh per-request queryset from DB; never cached at import/module load
        self.fields['cohort'].queryset = get_annotated_public_cohorts_queryset()
        self.fields['cohort'].label_from_instance = lambda obj: obj.public_option_label
        self.fields['cohort'].required = False
        self.fields['cohort'].empty_label = 'Earliest Available Open Cohort'
        # Date of birth drives age verification; keep age/guardian subfields validated dynamically in clean()
        self.fields['date_of_birth'].required = False
        self.fields['age'].required = False
        self.fields['guardian_name'].required = False
        self.fields['guardian_phone'].required = False
        self.fields['guardian_consent'].required = False
        self.fields['guardian_name_contact'].required = False
        self.fields['referred_by'].required = False
        self.fields['referred_by_details'].required = False

    @staticmethod
    def calculate_age_from_dob(dob, today=None) -> int:
        ref = today or timezone.localdate()
        return ref.year - dob.year - ((ref.month, ref.day) < (dob.month, dob.day))

    def clean_cohort(self):
        cohort = self.cleaned_data.get('cohort')
        if cohort is not None:
            if not cohort.is_open_for_applications:
                if cohort.is_full:
                    raise forms.ValidationError(
                        f'"{cohort.name}" is currently Full ({cohort.accepted_count}/{cohort.capacity} seats filled). Please select an open cohort.'
                    )
                raise forms.ValidationError(
                    f'"{cohort.name}" is currently {cohort.public_status_label} and not accepting applications. Please select an open cohort.'
                )
        return cohort

    def clean(self):
        cleaned_data = super().clean()
        if cleaned_data.get('company_site'):
            raise forms.ValidationError('Automated submission detected.')

        program = cleaned_data.get('program')
        cohort = cleaned_data.get('cohort')
        if program and cohort and cohort.program_id != program.id:
            self.add_error(
                'cohort',
                f'"{cohort.name}" belongs to "{cohort.program.title}". Please select a cohort for "{program.title}" or leave it on Earliest Available Open Cohort.',
            )

        # Eligibility age check against Date of Birth (young people aged 17 to 24 in Kisii County)
        dob = cleaned_data.get('date_of_birth')
        raw_age = cleaned_data.get('age')
        today = timezone.localdate()
        effective_age = None

        if dob is not None:
            if dob > today:
                self.add_error('date_of_birth', 'Date of birth cannot be in the future. Please check and enter a valid date.')
            else:
                effective_age = self.calculate_age_from_dob(dob, today=today)
                cleaned_data['age'] = effective_age
        elif raw_age is not None:
            effective_age = int(raw_age)
        else:
            self.add_error(
                'date_of_birth',
                'Please enter your date of birth so we can confirm eligibility (young people aged 17 to 24 in Kisii County).',
            )

        if effective_age is not None:
            if effective_age < 17:
                msg = (
                    f'Our training programmes are open to young people aged 17 to 24 in Kisii County. '
                    f'Based on the date of birth entered, you are currently {effective_age} years old. '
                    f'Please apply once you turn 17, or reach out to our team if you need guidance.'
                )
                self.add_error('date_of_birth' if dob is not None else 'age', msg)
            elif effective_age > 24:
                msg = (
                    f'Our trainee programmes are designed for young people aged 17 to 24 in Kisii County. '
                    f'Based on the date of birth entered, you are currently {effective_age} years old. '
                    f'You are warmly welcome to explore our Volunteer, Mentor or Partnership opportunities instead.'
                )
                self.add_error('date_of_birth' if dob is not None else 'age', msg)

        # Under-18 safeguarding check: require guardian name, guardian contact, and explicit consent
        g_name = (cleaned_data.get('guardian_name') or '').strip()
        g_phone = (cleaned_data.get('guardian_phone') or '').strip()
        g_consent = bool(cleaned_data.get('guardian_consent'))
        g_legacy = (cleaned_data.get('guardian_name_contact') or '').strip()

        if effective_age is not None and effective_age < 18:
            if not g_name:
                self.add_error('guardian_name', 'For applicants under 18, please provide your parent or guardian’s full name.')
            if not g_phone:
                self.add_error('guardian_phone', 'For applicants under 18, please provide your parent or guardian’s phone number.')
            if not g_consent:
                self.add_error('guardian_consent', 'For applicants under 18, parent or guardian consent is required before submitting.')

        # Keep legacy guardian_name_contact populated for all records & exports
        if g_name or g_phone:
            combined_guardian = ' — '.join(p for p in (g_name, g_phone) if p)
            cleaned_data['guardian_name_contact'] = combined_guardian
        elif not g_legacy:
            self.add_error(
                'guardian_name',
                'Please enter a parent, guardian or next-of-kin name and phone number.',
            )

        # Referral details validation when "Other" is selected
        ref_by = (cleaned_data.get('referred_by') or '').strip()
        ref_details = (cleaned_data.get('referred_by_details') or '').strip()
        if ref_by == TraineeApplication.REF_OTHER and not ref_details:
            self.add_error(
                'referred_by_details',
                'Please tell us who referred you in the referral details box.',
            )

        return cleaned_data


class CohortForm(forms.ModelForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['program'].queryset = Program.objects.all().order_by('order', 'title')
        if not self.instance or not self.instance.pk:
            self.fields['is_active'].initial = True
            self.fields['status'].initial = Cohort.STATUS_OPEN
            self.fields['capacity'].initial = 30
        self.fields['application_opens_date'].required = False
        self.fields['application_deadline'].required = False
        self.fields['status'].required = False
        self.fields['is_active'].required = False

    def clean_status(self):
        val = (self.cleaned_data.get('status') or '').strip()
        if not val:
            return Cohort.STATUS_OPEN
        return val

    def clean(self):
        cleaned_data = super().clean()
        start_date = cleaned_data.get('start_date')
        end_date = cleaned_data.get('end_date')
        opens_date = cleaned_data.get('application_opens_date')
        closes_date = cleaned_data.get('application_deadline')

        if start_date and end_date and end_date < start_date:
            self.add_error('end_date', 'End date cannot be earlier than the start date.')
        if opens_date and closes_date and closes_date < opens_date:
            self.add_error('application_deadline', 'Application closing date cannot be earlier than the opening date.')

        # If submitted without explicit visibility controls marker (or when creating a new cohort),
        # default Show on website (is_active) to True unless explicitly unchecked.
        if self.data and '_cohort_visibility_controls_present' not in self.data:
            if not self.instance or not self.instance.pk:
                if 'is_active' not in self.data:
                    cleaned_data['is_active'] = True
                elif str(self.data.get('is_active')).lower() in ('false', '0', 'off', ''):
                    cleaned_data['is_active'] = False

        # When creating a new cohort with no status specified, default to Open when dates allow
        if not cleaned_data.get('status'):
            today = timezone.localdate()
            if closes_date and closes_date < today:
                cleaned_data['status'] = Cohort.STATUS_CLOSED
            else:
                cleaned_data['status'] = Cohort.STATUS_OPEN
        return cleaned_data

    class Meta:
        model = Cohort
        fields = [
            'program',
            'name',
            'status',
            'application_opens_date',
            'application_deadline',
            'capacity',
            'start_date',
            'end_date',
            'is_active',
        ]
        labels = {
            'program': 'Program Pathway',
            'name': 'Cohort Name',
            'status': 'Application Status',
            'application_opens_date': 'Application Opens Date',
            'application_deadline': 'Application Closes Date',
            'capacity': 'Seat Capacity',
            'start_date': 'Training Start Date',
            'end_date': 'Training End Date',
            'is_active': 'Show on website',
        }
        widgets = {
            'program': forms.Select(attrs={
                'class': 'w-full px-4 py-2.5 rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 text-slate-900 dark:text-white text-sm focus:ring-2 focus:ring-brand-500',
            }),
            'name': forms.TextInput(attrs={
                'class': 'w-full px-4 py-2.5 rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 text-slate-900 dark:text-white text-sm focus:ring-2 focus:ring-brand-500',
                'placeholder': 'e.g. Cohort 9 — Summer 2026',
            }),
            'start_date': forms.DateInput(attrs={
                'class': 'w-full px-4 py-2.5 rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 text-slate-900 dark:text-white text-sm focus:ring-2 focus:ring-brand-500',
                'type': 'date',
            }),
            'end_date': forms.DateInput(attrs={
                'class': 'w-full px-4 py-2.5 rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 text-slate-900 dark:text-white text-sm focus:ring-2 focus:ring-brand-500',
                'type': 'date',
            }),
            'capacity': forms.NumberInput(attrs={
                'class': 'w-full px-4 py-2.5 rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 text-slate-900 dark:text-white text-sm focus:ring-2 focus:ring-brand-500',
                'min': 1,
            }),
            'application_opens_date': forms.DateInput(attrs={
                'class': 'w-full px-4 py-2.5 rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 text-slate-900 dark:text-white text-sm focus:ring-2 focus:ring-brand-500',
                'type': 'date',
            }),
            'application_deadline': forms.DateInput(attrs={
                'class': 'w-full px-4 py-2.5 rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 text-slate-900 dark:text-white text-sm focus:ring-2 focus:ring-brand-500',
                'type': 'date',
            }),
            'status': forms.Select(attrs={
                'class': 'w-full px-4 py-2.5 rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 text-slate-900 dark:text-white text-sm focus:ring-2 focus:ring-brand-500',
            }),
            'is_active': forms.CheckboxInput(attrs={
                'class': 'w-4 h-4 rounded border-slate-300 text-brand-600 focus:ring-brand-500 mt-0.5',
            }),
        }


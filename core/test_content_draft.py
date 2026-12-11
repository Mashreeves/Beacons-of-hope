"""
Comprehensive regression tests for the Beacons of Hope Network Website Content Draft load:
1. Zero [...] placeholder text and zero raw escaped HTML visible on any public page.
2. Dashboard-managed content (Vision, Mission, Who We Are, About Us, Our Story, Where We Work,
   What We Do, Our Beneficiaries, Core Values, 5 Programmes, 6 Program Tracks, KARI, Keep Her in School).
3. Unfilled placeholder fields hidden publicly and surfaced in Dashboard "Content to complete" panel.
4. Trainee application eligibility: DOB age check (17-24), under-18 guardian name/phone/consent,
   and "Referred by" field stored and shown in dashboard views.
5. Alumni / Graduate status unlocking 90-day after-training support in Member Portal,
   strict audience isolation from non-alumni students, and Student-to-Mentor promotion.
"""
import re
from datetime import date

from django.contrib.auth.models import User
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from accounts.models import MemberAnnouncement, MemberResource, Profile
from admissions.models import TraineeApplication
from core.content_checklist import get_open_content_items
from core.models import AuditLog, ContentPage, CoreValue, OurStoryPage, SiteSetting, TypedOption
from donations.models import FundraisingCampaign
from partnerships.models import PartnerOrganization
from programs.models import Program


def _dob_for_age(years: int) -> date:
    today = timezone.localdate()
    try:
        return today.replace(year=today.year - years)
    except ValueError:
        # Feb 29 safety
        return today.replace(year=today.year - years, day=28)


class BoHNContentDraftIntegrationTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command('load_bohn_content_draft')

    def setUp(self):
        self.admin = User.objects.create_superuser(
            username='superadmin_content',
            email='superadmin_content@example.org',
            password='StrongPassword123!',
        )
        Profile.objects.update_or_create(
            user=self.admin,
            defaults={'role': Profile.ROLE_SUPER_ADMIN, 'status': Profile.STATUS_APPROVED},
        )

    def test_no_placeholder_brackets_or_raw_html_on_any_public_page(self):
        """No [...] draft placeholder text or escaped raw HTML tags may appear on any public page."""
        public_urls = [
            reverse('home'),
            reverse('about'),
            reverse('our_story'),
            reverse('programs'),
            reverse('programs:list'),
            reverse('admissions:apply'),
            reverse('volunteers:list'),
            reverse('partnerships:list'),
            reverse('donate'),
            reverse('transparency'),
            reverse('gallery:index'),
            reverse('news'),
            reverse('contact'),
        ]
        # Also test each of the 5 official programme detail pages
        for prog in Program.objects.filter(is_active=True):
            public_urls.append(prog.get_absolute_url())

        raw_html_pattern = re.compile(r'&lt;/?(?:p|ul|ol|li|strong|em|b|i|h[1-6]|div|span|br)\b', re.IGNORECASE)
        # Bracket placeholder pattern matching draft instructions like [Add founding year ...]
        placeholder_pattern = re.compile(r'\[(?:Add|Insert|TODO|TBD|Placeholder)[^\]]*\]', re.IGNORECASE)

        for url in public_urls:
            resp = self.client.get(url)
            self.assertEqual(resp.status_code, 200, f'Expected HTTP 200 on {url}, got {resp.status_code}')
            html = resp.content.decode('utf-8', errors='replace')
            # Strip <script> and <style> blocks before checking visible HTML
            visible_html = re.sub(r'<(script|style)\b[^>]*>.*?</\1>', '', html, flags=re.IGNORECASE | re.DOTALL)
            self.assertIsNone(
                placeholder_pattern.search(visible_html),
                f'Unfilled bracket placeholder text leaked onto public page {url}',
            )
            self.assertIsNone(
                raw_html_pattern.search(visible_html),
                f'Raw escaped HTML tags appeared visibly on public page {url}',
            )
            # Confirm Open Graph metadata is present on every public page
            self.assertIn('property="og:title"', html, f'Missing og:title on {url}')
            self.assertIn('property="og:description"', html, f'Missing og:description on {url}')
            self.assertIn('Beacons of Hope Network', html, f'Missing BoHN site name on {url}')

    def test_dashboard_managed_content_core_values_our_story_and_placeholders(self):
        """All draft sections, 7 Core Values, Founder Evans Mosima, KARI, and Keep Her in School render from DB."""
        self.assertEqual(CoreValue.objects.filter(is_active=True).count(), 7)
        self.assertEqual(Program.objects.filter(is_active=True).count(), 5)
        self.assertTrue(FundraisingCampaign.objects.filter(slug='keep-her-in-school', is_active=True).exists())
        kari = PartnerOrganization.objects.filter(name__icontains='Kisii Agriculture and Research Institute').first()
        self.assertIsNotNone(kari)
        self.assertEqual(kari.website_url, '')
        self.assertFalse(bool(kari.logo))

        # Check all 6 official program tracks exist in order
        tracks = list(
            TypedOption.objects.filter(scope=TypedOption.SCOPE_PROGRAM_TRACK, is_deleted=False)
            .order_by('display_order', 'name')
            .values_list('name', flat=True)
        )
        self.assertEqual(
            tracks,
            [
                'Virtual Assistant',
                'AI Automation',
                'Social Media Management',
                'Data & AI Analytics',
                'Creative Media & Design',
                'Hydroponics',
            ],
        )

        # Public About page displays Vision, Mission, Who We Are, How we work, 7 Core Values, Where We Work, Beneficiaries
        about_resp = self.client.get(reverse('about'))
        self.assertEqual(about_resp.status_code, 200)
        for expected in (
            'A Kenya where every young person',
            'To equip orphans and vulnerable youth in Kisii County',
            'Compassion',
            'Dignity &amp; Inclusion',
            'Integrity &amp; Transparency',
            'Empowerment',
            'Innovation',
            'Partnership',
            'Sustainability',
            'How we work',
            'Where We Work',
            'Our Beneficiaries',
        ):
            self.assertContains(about_resp, expected)
        # Empty first_cohort_locations must be hidden publicly
        self.assertNotContains(about_resp, 'First Cohort Sub-Counties, Wards &amp; Towns')

        # Public Our Story page displays founder Evans Mosima and hides empty founding_year / quote / timeline
        story_resp = self.client.get(reverse('our_story'))
        self.assertEqual(story_resp.status_code, 200)
        self.assertContains(story_resp, 'Evans Mosima')
        self.assertContains(story_resp, 'Every beacon we light helps others find their way.')
        self.assertNotContains(story_resp, 'Founded ')
        self.assertNotContains(story_resp, 'Milestones')

        # Dashboard Home displays "Content to Complete" panel with open draft placeholders
        self.client.force_login(self.admin)
        dash_resp = self.client.get(reverse('dashboard:overview'))
        self.assertEqual(dash_resp.status_code, 200)
        self.assertContains(dash_resp, 'Content to Complete')
        self.assertContains(dash_resp, 'Founding Year')
        self.assertContains(dash_resp, 'First Cohort Sub-Counties, Wards or Towns')

        # Filling in those editable fields immediately shows them publicly and clears them from open checklist
        sp = OurStoryPage.get_solo()
        sp.founding_year = '2025'
        sp.featured_quote = 'Practical skills gave me the confidence to earn my own income.'
        sp.featured_quote_author = 'Cohort Graduate'
        sp.save()
        ss = SiteSetting.get_solo(use_cache=False)
        ss.first_cohort_locations = 'Kitutu Chache South and Nyaribari Chache'
        ss.save()

        story_resp_filled = self.client.get(reverse('our_story'))
        self.assertContains(story_resp_filled, 'Founded 2025')
        self.assertContains(story_resp_filled, 'Practical skills gave me the confidence')

        about_resp_filled = self.client.get(reverse('about'))
        self.assertContains(about_resp_filled, 'Kitutu Chache South and Nyaribari Chache')

        open_keys = {it['key'] for it in get_open_content_items()}
        self.assertNotIn('founding_year', open_keys)
        self.assertNotIn('featured_quote', open_keys)
        self.assertNotIn('first_cohort_locations', open_keys)

    def test_trainee_eligibility_dob_age_check_under18_guardian_and_referral(self):
        """Verify DOB 17-24 check, under-18 guardian name/phone/consent requirement, and Referred by field."""
        prog = Program.objects.filter(slug='the-digital-lab').first()
        self.assertIsNotNone(prog)
        apply_url = reverse('admissions:apply')

        # Eligibility note appears on GET
        get_resp = self.client.get(apply_url)
        self.assertEqual(get_resp.status_code, 200)
        self.assertContains(get_resp, 'young people aged 17 to 24 in Kisii County')

        base_payload = {
            'full_name': 'Mercy Kemunto',
            'email': 'mercy.test@example.org',
            'phone_whatsapp': '0712345678',
            'gender': TraineeApplication.GENDER_FEMALE,
            'sub_county_ward': 'Kitutu Chache South, Bogusero Ward',
            'guardian_name': 'Jane Moraa',
            'guardian_phone': '0722111222',
            'referred_by': TraineeApplication.REF_CHURCH,
            'referred_by_details': 'Kisii Central Parish',
            'program': prog.id,
            'education_background': 'Completed KCSE 2024',
            'motivation_statement': 'I want to learn Virtual Assistant skills to support my family.',
        }

        # 1. Under 17 (age 16) -> rejected with friendly message
        r_young = self.client.post(apply_url, {**base_payload, 'date_of_birth': _dob_for_age(16).isoformat(), 'guardian_consent': 'on'})
        self.assertEqual(r_young.status_code, 200)
        self.assertContains(r_young, 'aged 17 to 24 in Kisii County')
        self.assertFalse(TraineeApplication.objects.filter(email='mercy.test@example.org').exists())

        # 2. Over 24 (age 25) -> rejected with friendly message
        r_old = self.client.post(apply_url, {**base_payload, 'date_of_birth': _dob_for_age(25).isoformat()})
        self.assertEqual(r_old.status_code, 200)
        self.assertContains(r_old, 'aged 17 to 24 in Kisii County')
        self.assertFalse(TraineeApplication.objects.filter(email='mercy.test@example.org').exists())

        # 3. Age 17 WITHOUT guardian consent -> rejected
        r_u18_no_consent = self.client.post(apply_url, {**base_payload, 'date_of_birth': _dob_for_age(17).isoformat()})
        self.assertEqual(r_u18_no_consent.status_code, 200)
        self.assertContains(r_u18_no_consent, 'parent or guardian consent is required')
        self.assertFalse(TraineeApplication.objects.filter(email='mercy.test@example.org').exists())

        # 4. Age 17 WITHOUT guardian phone -> rejected
        r_u18_no_phone = self.client.post(
            apply_url,
            {**base_payload, 'date_of_birth': _dob_for_age(17).isoformat(), 'guardian_phone': '', 'guardian_consent': 'on'},
        )
        self.assertEqual(r_u18_no_phone.status_code, 200)
        self.assertContains(r_u18_no_phone, 'parent or guardian’s phone number')

        # 5. Age 17 WITH guardian name, phone & consent -> accepted!
        r_u18_ok = self.client.post(
            apply_url,
            {**base_payload, 'date_of_birth': _dob_for_age(17).isoformat(), 'guardian_consent': 'on'},
        )
        self.assertEqual(r_u18_ok.status_code, 302)
        app = TraineeApplication.objects.get(email='mercy.test@example.org')
        self.assertEqual(app.age, 17)
        self.assertTrue(app.guardian_consent)
        self.assertEqual(app.guardian_name, 'Jane Moraa')
        self.assertEqual(app.guardian_phone, '0722111222')
        self.assertEqual(app.referred_by, TraineeApplication.REF_CHURCH)
        self.assertEqual(app.referred_by_details, 'Kisii Central Parish')

        # 6. Referred by "other" without details -> rejected
        r_other = self.client.post(
            apply_url,
            {
                **base_payload,
                'full_name': 'David Omwenga',
                'email': 'david.other@example.org',
                'date_of_birth': _dob_for_age(20).isoformat(),
                'referred_by': TraineeApplication.REF_OTHER,
                'referred_by_details': '',
            },
        )
        self.assertEqual(r_other.status_code, 200)
        self.assertContains(r_other, 'Please tell us who referred you')

        # 7. Dashboard Admissions list & detail view show the referral and guardian consent clearly
        self.client.force_login(self.admin)
        list_resp = self.client.get(reverse('dashboard:admissions'))
        self.assertContains(list_resp, 'Kisii Central Parish')
        self.assertContains(list_resp, 'Guardian Consent: Yes')

        detail_resp = self.client.get(reverse('dashboard:admissions_detail', kwargs={'application_id': app.pk}))
        self.assertEqual(detail_resp.status_code, 200)
        self.assertContains(detail_resp, 'Church — Kisii Central Parish')
        self.assertContains(detail_resp, 'Guardian Consent: Confirmed')

    def test_alumni_status_unlocks_90_day_portal_and_student_to_mentor_promotion(self):
        """Alumni/Graduate status unlocks 90-day support in Member Portal & allows Student-to-Mentor promotion."""
        prog = Program.objects.filter(slug='the-digital-lab').first()

        # Regular active student (NOT alumni)
        student_user = User.objects.create_user(
            username='active_trainee',
            email='active_trainee@example.org',
            password='StrongPassword123!',
            first_name='Brian',
            last_name='Nyabuto',
        )
        Profile.objects.update_or_create(
            user=student_user,
            defaults={
                'role': Profile.ROLE_USER,
                'status': Profile.STATUS_APPROVED,
                'user_type': Profile.TYPE_STUDENT,
                'is_student': True,
                'is_alumni': False,
                'is_mentor': False,
            },
        )
        app = TraineeApplication.objects.create(
            user=student_user,
            full_name='Brian Nyabuto',
            email='active_trainee@example.org',
            phone_whatsapp='0711999888',
            date_of_birth=_dob_for_age(21),
            age=21,
            sub_county_ward='Nyaribari Chache',
            guardian_name='Peter Nyabuto',
            guardian_phone='0722999888',
            guardian_name_contact='Peter Nyabuto — 0722999888',
            program=prog,
            education_background='KCSE',
            motivation_statement='Ready to learn.',
            status=TraineeApplication.STATUS_ACCEPTED,
        )

        # Before graduation: student MUST NOT see Alumni 90-day support content
        self.client.force_login(student_user)
        portal_before = self.client.get(reverse('accounts:portal') + '?tab=alumni')
        self.assertEqual(portal_before.status_code, 200)
        self.assertNotContains(portal_before, 'Welcome to Your 90-Day After-Training Support')
        self.assertNotContains(portal_before, '90-Day After-Training Support &amp; 60-Day Action Plan Guide')

        # Admin transitions student -> Completed -> Alumni / Graduate via dashboard endpoint
        self.client.force_login(self.admin)
        r_comp = self.client.post(
            reverse('dashboard:admissions_status_update', kwargs={'application_id': app.pk}),
            {'status': TraineeApplication.STATUS_COMPLETED, 'admin_feedback': 'Finished all Digital Lab projects.'},
        )
        self.assertEqual(r_comp.status_code, 302)
        app.refresh_from_db()
        self.assertEqual(app.status, TraineeApplication.STATUS_COMPLETED)
        self.assertIsNotNone(app.graduated_at)

        r_alum = self.client.post(
            reverse('dashboard:admissions_status_update', kwargs={'application_id': app.pk}),
            {'status': TraineeApplication.STATUS_ALUMNI, 'admin_feedback': 'Welcome to BoHN Alumni Network!'},
        )
        self.assertEqual(r_alum.status_code, 302)
        app.refresh_from_db()
        student_user.profile.refresh_from_db()
        self.assertEqual(app.status, TraineeApplication.STATUS_ALUMNI)
        self.assertTrue(student_user.profile.is_alumni)
        self.assertIsNotNone(student_user.profile.alumni_since)

        # After Alumni status: Member Portal unlocks 90-day support announcements & resources!
        self.client.force_login(student_user)
        portal_after = self.client.get(reverse('accounts:portal') + '?tab=alumni')
        self.assertEqual(portal_after.status_code, 200)
        self.assertContains(portal_after, '90-Day After-Training Support')
        self.assertContains(portal_after, 'Welcome to Your 90-Day After-Training Support')
        self.assertContains(portal_after, '90-Day After-Training Support &amp; 60-Day Action Plan Guide')

        # Admin promotes graduate directly from the graduate's record to Peer Mentor
        self.client.force_login(self.admin)
        r_prom = self.client.post(
            reverse('dashboard:admissions_promote_mentor', kwargs={'application_id': app.pk}),
        )
        self.assertEqual(r_prom.status_code, 302)
        student_user.profile.refresh_from_db()
        self.assertTrue(student_user.profile.is_mentor)
        self.assertTrue(student_user.profile.is_alumni)
        self.assertTrue(student_user.groups.filter(name='Mentor').exists())
        self.assertTrue(
            AuditLog.objects.filter(
                action='ALUMNI_PROMOTED_TO_MENTOR',
                target_id=str(app.pk),
            ).exists()
        )

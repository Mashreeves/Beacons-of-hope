"""
Regression test: /dashboard/users/<id>/ crashed with
FieldError "Cannot resolve keyword 'email' into field" because the donations
count queried Donation.email instead of Donation.donor_email.
"""
from decimal import Decimal

from django.contrib.auth.models import User
from django.test import TestCase, override_settings
from django.urls import reverse

from donations.models import Donation


@override_settings(PASSWORD_HASHERS=['django.contrib.auth.hashers.MD5PasswordHasher'])
class UserDetailDonationCountRegressionTests(TestCase):
    def setUp(self):
        self.superadmin = User.objects.create_superuser(
            username='ud_superadmin', email='ud_superadmin@example.org', password='Password123!'
        )
        self.member = User.objects.create_user(
            username='ud_member', email='Donor.Member@example.org', password='Password123!'
        )
        self.no_email_member = User.objects.create_user(username='ud_noemail', email='', password='Password123!')

        # Linked by user FK
        Donation.objects.create(
            user=self.member, donor_name='Member', donor_email='other@example.org',
            amount=Decimal('100'), transaction_reference='UD-REF-1',
        )
        # Guest donation linked only by matching email (case-insensitive)
        Donation.objects.create(
            donor_name='Member Guest', donor_email='donor.member@EXAMPLE.org',
            amount=Decimal('50'), transaction_reference='UD-REF-2',
        )
        # Unrelated donation must not be counted
        Donation.objects.create(
            donor_name='Someone Else', donor_email='someone@example.org',
            amount=Decimal('25'), transaction_reference='UD-REF-3',
        )
        self.client.force_login(self.superadmin)

    def test_user_detail_and_edit_render_and_count_donations_by_user_or_donor_email(self):
        for name in ('dashboard:user_detail', 'dashboard:user_edit'):
            res = self.client.get(reverse(name, kwargs={'user_id': self.member.pk}))
            self.assertEqual(res.status_code, 200, msg=name)
            self.assertEqual(res.context['donations_count'], 2)

    def test_user_detail_renders_for_user_without_email(self):
        res = self.client.get(reverse('dashboard:user_detail', kwargs={'user_id': self.no_email_member.pk}))
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.context['donations_count'], 0)

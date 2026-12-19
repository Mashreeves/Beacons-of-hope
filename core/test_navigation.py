"""
Part 5 Automated Verification Suite for Grouped Information Architecture,
Admin-Managed Navigation (Menu Manager), 301 Redirects, Leadership & Team,
Audience Visibility, SEO/Sitemap, Accessibility, and Zero-Query Caching.
"""

import json
import re

from django.contrib.auth.models import User
from django.core.cache import cache
from django.test import Client, RequestFactory, TestCase, override_settings
from django.urls import reverse

from accounts.models import Profile, RolePermission
from core.models import (
    AuditLog,
    ContentPage,
    FAQ,
    NavigationGroup,
    NavigationItem,
    OurStoryPage,
    Story,
    TeamMember,
)
from core.navigation import (
    build_navigation_context,
    get_raw_navigation_tree,
    seed_default_navigation,
)
from gallery.models import Album
from programs.models import Program


@override_settings(PASSWORD_HASHERS=['django.contrib.auth.hashers.MD5PasswordHasher'])
class NavigationArchitectureAndMenuManagerTests(TestCase):
    def setUp(self):
        cache.clear()
        seed_default_navigation(reset=True)

        self.superadmin = User.objects.create_superuser(
            username='nav_superadmin', email='nav_super@example.org', password='Password123!'
        )
        self.superadmin.profile.role = Profile.ROLE_SUPER_ADMIN
        self.superadmin.profile.status = Profile.STATUS_APPROVED
        self.superadmin.profile.save()

        self.admin = User.objects.create_user(
            username='nav_admin', email='nav_admin@example.org', password='Password123!', is_staff=True
        )
        self.admin.profile.role = Profile.ROLE_ADMIN
        self.admin.profile.status = Profile.STATUS_APPROVED
        self.admin.profile.save()

        self.member = User.objects.create_user(
            username='nav_member', email='nav_member@example.org', password='Password123!'
        )
        self.member.profile.role = Profile.ROLE_USER
        self.member.profile.status = Profile.STATUS_APPROVED
        self.member.profile.user_type = Profile.TYPE_STUDENT
        self.member.profile.is_student = True
        self.member.profile.save()

        self.pending_user = User.objects.create_user(
            username='nav_pending', email='nav_pending@example.org', password='Password123!'
        )
        self.pending_user.profile.role = Profile.ROLE_USER
        self.pending_user.profile.status = Profile.STATUS_PENDING
        self.pending_user.profile.save()

        self.program = Program.objects.create(
            title='The Digital Lab',
            slug='the-digital-lab',
            tagline='Practical digital skills for Kisii youth.',
            summary='Hands-on training in virtual assistance and AI automation.',
            is_active=True,
        )
        self.story = Story.objects.create(
            title='A Beacon of Change',
            slug='a-beacon-of-change',
            author='BoHN Team',
            summary='Community story summary.',
            content='Real community story body.',
            status=Story.STATUS_PUBLISHED,
        )
        self.album = Album.objects.create(title='Kisii Cohort Showcase', slug='kisii-cohort-showcase')
        self.faq = FAQ.objects.create(
            question='Who is eligible to apply?',
            answer='Young people aged 17 to 24 in Kisii County.',
            category='Admissions',
            is_active=True,
        )
        ContentPage.objects.get_or_create(
            slug='privacy',
            defaults={'title': 'Privacy Policy', 'content': 'We protect your personal data.'},
        )
        ContentPage.objects.get_or_create(
            slug='terms',
            defaults={'title': 'Terms of Service', 'content': 'Terms governing website use.'},
        )
        osp = OurStoryPage.get_solo()
        osp.founder_name = 'Evans Mosima'
        osp.founder_role = 'Founder'
        osp.subtitle = 'Born from a desire to give back.'
        osp.save()

    def test_crawler_visits_every_menu_and_footer_link_with_seo_accessibility_and_no_placeholders(self):
        """Every menu/footer link returns 200 (no 404/500), has canonical/meta/landmarks, and no placeholders."""
        anon = Client()
        home_resp = anon.get('/')
        self.assertEqual(home_resp.status_code, 200)
        home_html = home_resp.content.decode('utf-8')
        self.assertIn('Skip to main content', home_html)
        self.assertIn('<main id="main-content"', home_html)
        self.assertIn('aria-label="Main navigation"', home_html)
        self.assertIn('aria-label="Footer navigation"', home_html)

        tree = get_raw_navigation_tree(use_cache=False)
        urls_to_crawl = {'/', '/search/', '/contact/'}
        for g in tree:
            if g['audience'] != NavigationGroup.AUDIENCE_PUBLIC:
                continue
            if g['url']:
                urls_to_crawl.add(g['url'])
            for it in g['items']:
                if it['audience'] != NavigationGroup.AUDIENCE_PUBLIC or it['is_external']:
                    continue
                urls_to_crawl.add(it['url'].split('#', 1)[0])

        titles_seen = {}
        placeholder_re = re.compile(r'\[(?:INSERT|TBD|TODO|PLACEHOLDER|FOUNDING|QUOTE|SUB-COUNT)[^\]]*\]', re.I)

        for url in sorted(urls_to_crawl):
            resp = anon.get(url)
            self.assertEqual(resp.status_code, 200, msg=f'Menu/Footer URL {url} returned HTTP {resp.status_code}')
            html = resp.content.decode('utf-8')
            self.assertIn('<link rel="canonical"', html, msg=f'Missing canonical tag on {url}')
            self.assertIn('<meta name="description"', html, msg=f'Missing meta description on {url}')
            self.assertNotRegex(html, placeholder_re, msg=f'Placeholder text leaked on {url}')
            self.assertNotIn('&lt;p&gt;', html, msg=f'Raw escaped HTML leaked on {url}')
            m_title = re.search(r'<title>(.*?)</title>', html, re.S | re.I)
            self.assertIsNotNone(m_title, msg=f'Missing <title> on {url}')
            title_val = re.sub(r'\s+', ' ', m_title.group(1)).strip()
            self.assertNotIn(title_val, titles_seen, msg=f'Duplicate page title {title_val!r} on {url} and {titles_seen.get(title_val)}')
            titles_seen[title_val] = url

        # Grouped inner page has BreadcrumbList JSON-LD, sticky sub-nav, and Prev/Next
        about_html = anon.get('/who-we-are/about/').content.decode('utf-8')
        self.assertIn('BreadcrumbList', about_html)
        self.assertIn('In Who We Are', about_html)
        self.assertIn('Next in Who We Are', about_html)

        # Sitemap.xml includes grouped structure & detail pages
        sm = anon.get('/sitemap.xml')
        self.assertEqual(sm.status_code, 200)
        sm_xml = sm.content.decode('utf-8')
        self.assertIn('/who-we-are/', sm_xml)
        self.assertIn('/who-we-are/leadership/', sm_xml)
        self.assertIn('/what-we-do/programmes/the-digital-lab/', sm_xml)
        self.assertIn('/our-impact/stories/a-beacon-of-change/', sm_xml)
        self.assertIn('/transparency/privacy/', sm_xml)
        self.assertNotIn('/accounts/portal/', sm_xml)

    def test_all_legacy_urls_return_permanent_301_and_preserve_query_strings(self):
        """Every old flat URL permanently 301-redirects to its clean grouped canonical URL."""
        redirect_map = [
            ('/about/', '/who-we-are/about/'),
            ('/our-story/', '/who-we-are/our-story/'),
            ('/partners/', '/who-we-are/partners/'),
            ('/partnerships/', '/who-we-are/partners/'),
            ('/programs/', '/what-we-do/programmes/'),
            (f'/programs/{self.program.slug}/', f'/what-we-do/programmes/{self.program.slug}/'),
            ('/admissions/apply/', '/what-we-do/apply/'),
            ('/admissions/status/', '/what-we-do/application-status/'),
            ('/news/', '/our-impact/stories/'),
            ('/stories/', '/our-impact/stories/'),
            (f'/stories/{self.story.slug}/', f'/our-impact/stories/{self.story.slug}/'),
            ('/gallery/', '/our-impact/gallery/'),
            (f'/gallery/album/{self.album.slug}/', f'/our-impact/gallery/album/{self.album.slug}/'),
            ('/submit/', '/our-impact/share-story/'),
            ('/donate/', '/get-involved/donate/'),
            ('/donations/donate/', '/get-involved/donate/'),
            ('/donations/transparency/', '/transparency/reports/'),
            ('/volunteers/', '/get-involved/volunteer/'),
            ('/volunteers/apply/', '/get-involved/volunteer/apply/'),
        ]
        anon = Client()
        for old_url, expected_target in redirect_map:
            resp = anon.get(old_url)
            self.assertEqual(resp.status_code, 301, msg=f'{old_url} did not return 301 (got {resp.status_code})')
            self.assertEqual(resp['Location'], expected_target, msg=f'{old_url} redirected to {resp["Location"]}')
            # Confirm destination itself loads 200 OK
            dest_resp = anon.get(resp['Location'])
            self.assertEqual(dest_resp.status_code, 200, msg=f'Redirect destination {expected_target} returned {dest_resp.status_code}')

        # Query string preservation check
        qs_resp = anon.get('/donate/?campaign=keep-her-in-school')
        self.assertEqual(qs_resp.status_code, 301)
        self.assertEqual(qs_resp['Location'], '/get-involved/donate/?campaign=keep-her-in-school')

    def test_menu_manager_permissions_and_audience_visibility(self):
        """Non-admins get 403 on Menu Manager; members-only & role-specific items respect audience rules."""
        nav_url = reverse('dashboard:navigation_manager')
        reorder_url = reverse('dashboard:navigation_reorder_ajax')

        # Anonymous -> redirected to login
        self.assertEqual(self.client.get(nav_url).status_code, 302)
        self.assertEqual(self.client.post(reorder_url, '{}', content_type='application/json').status_code, 302)

        # Normal approved member -> 403
        self.client.force_login(self.member)
        self.assertEqual(self.client.get(nav_url).status_code, 403)
        self.assertEqual(self.client.post(reorder_url, '{}', content_type='application/json').status_code, 403)

        # Admin without permission -> 403
        admin_perm = RolePermission.get_for_role(Profile.ROLE_ADMIN)
        admin_perm.can_manage_navigation = False
        admin_perm.save()
        self.client.force_login(self.admin)
        self.assertEqual(self.client.get(nav_url).status_code, 403)

        # Admin with permission -> 200
        admin_perm.can_manage_navigation = True
        admin_perm.save()
        self.assertEqual(self.client.get(nav_url).status_code, 200)

        # Super Admin -> 200
        self.client.force_login(self.superadmin)
        self.assertEqual(self.client.get(nav_url).status_code, 200)

        # Audience visibility: "Member Portal" item in Get Involved
        anon_html = Client().get('/get-involved/').content.decode('utf-8')
        self.assertNotIn('Member Portal', anon_html)

        pending_client = Client()
        pending_client.force_login(self.pending_user)
        pending_html = pending_client.get('/get-involved/').content.decode('utf-8')
        self.assertNotIn('Member Portal', pending_html)

        member_client = Client()
        member_client.force_login(self.member)
        member_html = member_client.get('/get-involved/').content.decode('utf-8')
        self.assertIn('Member Portal', member_html)

    def test_menu_manager_crud_reorder_xss_block_and_reset_default(self):
        """Admin can add/reorder/toggle/reset menu items, unsafe javascript: URLs are blocked, and audit logs record actions."""
        self.client.force_login(self.superadmin)
        nav_url = reverse('dashboard:navigation_manager')
        reorder_url = reverse('dashboard:navigation_reorder_ajax')
        group = NavigationGroup.objects.get(slug='who-we-are')

        # Reject unsafe javascript: external link
        self.client.post(nav_url, {
            'action': 'create_item',
            'group_id': group.id,
            'label': 'Evil Link',
            'target_type': NavigationItem.TARGET_EXTERNAL,
            'external_url': 'javascript:alert(1)',
        })
        self.assertFalse(NavigationItem.objects.filter(label='Evil Link').exists())

        # Create valid external link
        self.client.post(nav_url, {
            'action': 'create_item',
            'group_id': group.id,
            'label': 'Partner Portal External',
            'description': 'External verified resource.',
            'target_type': NavigationItem.TARGET_EXTERNAL,
            'external_url': 'https://example.org/docs',
            'show_in_header': 'on',
            'show_in_footer': 'on',
            'is_active': 'on',
        })
        created_item = NavigationItem.objects.get(label='Partner Portal External')
        self.assertTrue(AuditLog.objects.filter(action='NAVIGATION_ITEM_CREATED', target_id=str(created_item.pk)).exists())

        # Verify external link renders safely with rel="noopener noreferrer"
        home_html = Client().get('/').content.decode('utf-8')
        self.assertIn('https://example.org/docs', home_html)
        self.assertIn('rel="noopener noreferrer"', home_html)

        # Drag-and-drop reorder via JSON endpoint
        all_groups = list(NavigationGroup.objects.order_by('order', 'id'))
        reversed_ids = [g.id for g in reversed(all_groups)]
        res_reorder = self.client.post(
            reorder_url,
            data=json.dumps({'group_order': reversed_ids, 'items_by_group': {}}),
            content_type='application/json',
        )
        self.assertEqual(res_reorder.status_code, 200)
        self.assertEqual(NavigationGroup.objects.order_by('order', 'id').first().id, reversed_ids[0])

        # Reset to default restores exact blueprint
        self.client.post(nav_url, {'action': 'reset_default'})
        self.assertFalse(NavigationItem.objects.filter(label='Partner Portal External').exists())
        self.assertEqual(NavigationGroup.objects.order_by('order', 'id').first().slug, 'who-we-are')
        self.assertTrue(AuditLog.objects.filter(action='NAVIGATION_RESET_DEFAULT').exists())

    def test_leadership_page_hides_empty_sections_and_shows_real_data_only(self):
        """Leadership page displays real Founder (Evans Mosima) and hides empty sections until real records exist."""
        TeamMember.objects.all().delete()
        resp = Client().get('/who-we-are/leadership/')
        self.assertEqual(resp.status_code, 200)
        html = resp.content.decode('utf-8')
        self.assertIn('Evans Mosima', html)
        self.assertIn('Founder', html)
        self.assertNotIn('Board &amp; Governance', html)
        self.assertNotIn('Management', html)
        self.assertNotIn('Program Staff', html)

        # Adding a real active Board member reveals ONLY Board & Governance alongside Founder
        TeamMember.objects.create(
            name='Grace Kemunto',
            role='Board Chair',
            section=TeamMember.SECTION_BOARD,
            bio='Community education advocate in Kisii County.',
            email='grace@beaconsofhope.org',
            photo_focal_point='center top',
            is_active=True,
            order=1,
        )
        resp2 = Client().get('/who-we-are/leadership/')
        html2 = resp2.content.decode('utf-8')
        self.assertIn('Board &amp; Governance', html2)
        self.assertIn('Grace Kemunto', html2)
        self.assertIn('mailto:grace@beaconsofhope.org', html2)
        self.assertNotIn('Program Staff', html2)

    def test_site_search_finds_pages_programmes_stories_and_faqs(self):
        resp = Client().get('/search/?q=Digital')
        self.assertEqual(resp.status_code, 200)
        html = resp.content.decode('utf-8')
        self.assertIn('The Digital Lab', html)

        resp_faq = Client().get('/search/?q=eligible')
        self.assertEqual(resp_faq.status_code, 200)
        self.assertIn('Who is eligible to apply?', resp_faq.content.decode('utf-8'))

    def test_navigation_menu_adds_zero_per_page_database_queries_when_cached(self):
        """Once cached, building the entire navigation context adds 0 SQL queries per page regardless of item count."""
        factory = RequestFactory()
        # Warm cache once
        req_warm = factory.get('/who-we-are/about/')
        req_warm.user = self.member
        build_navigation_context(req_warm)

        # Anonymous requests across multiple grouped pages must execute ZERO DB queries for navigation
        from django.contrib.auth.models import AnonymousUser
        for path in ('/', '/who-we-are/', '/who-we-are/about/', '/what-we-do/programmes/', '/our-impact/stories/', '/transparency/privacy/'):
            req = factory.get(path)
            req.user = AnonymousUser()
            with self.assertNumQueries(0):
                ctx = build_navigation_context(req)
            self.assertTrue(len(ctx['nav_header_groups']) >= 5)

        # Adding 25 more navigation items and re-warming cache still adds 0 queries per page
        grp = NavigationGroup.objects.get(slug='who-we-are')
        NavigationItem.objects.bulk_create([
            NavigationItem(
                group=grp,
                label=f'Extra Link {i}',
                target_type=NavigationItem.TARGET_INTERNAL,
                internal_target='about',
                order=100 + i,
            )
            for i in range(25)
        ])
        NavigationGroup.invalidate_cache()
        req_rewarm = factory.get('/who-we-are/about/')
        req_rewarm.user = AnonymousUser()
        build_navigation_context(req_rewarm)

        with self.assertNumQueries(0):
            ctx2 = build_navigation_context(req_rewarm)
        self.assertTrue(len(ctx2['nav_header_groups']) >= 5)

"""
Single-source-of-truth navigation engine for Beacons of Hope Network (BoHN).
Powers the desktop mega-menu header, mobile accordion drawer, footer columns,
group landing pages, breadcrumbs (HTML + JSON-LD), and sticky 'In this section'
sibling sub-navigation — all cached with zero per-page database queries.
"""

from __future__ import annotations

import json
import re
from urllib.parse import urlparse

from django.conf import settings
from django.core.cache import cache
from django.db import connection, transaction
from django.urls import NoReverseMatch, reverse

from core.models import NavigationGroup, NavigationItem

CACHE_TTL_SECONDS = 3600

# Curated registry of real internal pages selectable in the Dashboard Menu Manager.
# Tuple format: (key, human_label, url_name, default_description, default_icon)
INTERNAL_PAGE_REGISTRY = [
    ('home', 'Home Page', 'home', 'Return to the Beacons of Hope Network home page.', 'home'),
    # Who We Are
    ('about', 'About Us (Vision, Mission, Values & Where We Work)', 'about', 'Our vision, mission, core values, Kisii County roots and who we serve.', 'heart'),
    ('our_story', 'Our Story (Founder & Journey)', 'our_story', 'How founder Evans Mosima started Beacons of Hope Network in Kisii County.', 'book-open'),
    ('leadership', 'Leadership & Team', 'leadership', 'Meet the founder, board, management, staff and mentors guiding our work.', 'users'),
    ('partners', 'Partners & Collaborations', 'partnerships:list', 'Community and institutional partners walking with us — plus partnership proposals.', 'handshake'),
    # What We Do
    ('programmes', 'Programmes & Training Tracks', 'programs:list', 'The Digital Lab, Hydroponics Livelihoods, Peer Mentorship, After-Training Support & Wellbeing.', 'compass'),
    ('trainee_apply', 'Apply as a Trainee (Aged 17–24)', 'admissions:apply', 'Apply for an upcoming Digital Lab or Hydroponics training cohort in Kisii County.', 'graduation-cap'),
    ('application_status', 'Check Application Status', 'admissions:check_status', 'Look up your trainee application status using your reference code.', 'search-check'),
    ('faqs', 'Frequently Asked Questions (FAQs)', 'faqs', 'Plain-English answers about eligibility, referrals, training cohorts and support.', 'help-circle'),
    # Our Impact
    ('stories', 'Stories & Community News', 'news', 'Real stories of change, youth voices and community updates from Kisii County.', 'newspaper'),
    ('gallery', 'Photo & Video Gallery', 'gallery:index', 'High-definition photo and video albums from training sessions and graduations.', 'images'),
    ('share_story', 'Share Your Story', 'story_submit', 'Submit a community story or personal journey for review and publication.', 'sparkles'),
    # Get Involved
    ('donate', 'Donate & Support (M-Pesa / PayPal)', 'donate', 'Fund youth training, tools and Keep Her in School through M-Pesa or PayPal.', 'heart-handshake'),
    ('volunteer', 'Volunteer & Mentor Opportunities', 'volunteers:list', 'Share practical digital, agricultural or career mentorship skills with young people.', 'hand-helping'),
    ('volunteer_apply', 'Volunteer / Mentor Application', 'volunteers:apply', 'Apply to join our volunteer and mentor fellowship in Kisii County or remotely.', 'clipboard-check'),
    # Transparency
    ('transparency_reports', 'Financial Transparency & Reports', 'transparency', 'Audited financial records, public accountability summaries and governance reports.', 'file-check-2'),
    ('privacy_policy', 'Privacy Policy', 'privacy_policy', 'How Beacons of Hope Network protects your personal data and privacy.', 'shield'),
    ('terms_of_service', 'Terms of Service', 'terms_of_service', 'Terms governing use of the Beacons of Hope Network website and member portal.', 'scale'),
    # Direct / Utility / Members
    ('contact', 'Contact Us', 'contact', 'Reach our Kisii County team regarding admissions, referrals, volunteering or partnerships.', 'mail'),
    ('site_search', 'Site Search', 'site_search', 'Search programmes, pages, stories and FAQs across the website.', 'search'),
    ('member_portal', 'Member Portal (Approved Members)', 'accounts:portal', 'Access announcements, resources, events, alumni support and your applications.', 'user-circle'),
    ('my_donations', 'My Donations & Receipts (Members)', 'accounts:my_donations', 'Download PDF donation receipts, annual statements and manage recurring gifts.', 'receipt'),
]

INTERNAL_PAGE_MAP = {row[0]: row for row in INTERNAL_PAGE_REGISTRY}

ICON_CHOICES = [
    'compass', 'heart', 'book-open', 'users', 'handshake', 'graduation-cap',
    'search-check', 'help-circle', 'newspaper', 'images', 'sparkles',
    'heart-handshake', 'hand-helping', 'clipboard-check', 'file-check-2',
    'shield', 'scale', 'mail', 'search', 'user-circle', 'receipt',
    'target', 'map-pin', 'award', 'globe', 'external-link', 'file-text',
    'layers', 'lightbulb', 'sprout', 'building-2', 'phone',
]

# Built-in group landing slugs mapped to named routes (custom groups fall back to /section/<slug>/)
BUILTIN_GROUP_URL_NAMES = {
    'who-we-are': 'group_who_we_are',
    'what-we-do': 'group_what_we_do',
    'our-impact': 'group_our_impact',
    'get-involved': 'group_get_involved',
    'transparency': 'group_transparency',
}

# Default Part 1 Information Architecture seed definition
DEFAULT_NAVIGATION_BLUEPRINT = [
    {
        'slug': 'who-we-are',
        'title': 'Who We Are',
        'description': 'Our roots in Kisii County, our values, the people guiding our work and the partners walking with us.',
        'icon': 'heart',
        'has_landing_page': True,
        'direct_target': '',
        'show_in_header': True,
        'show_in_footer': True,
        'audience': NavigationGroup.AUDIENCE_PUBLIC,
        'order': 10,
        'items': [
            {
                'label': 'About Us & Values',
                'description': 'Our vision, mission, 7 core values, where we work and the young people we serve.',
                'icon': 'heart',
                'target_type': NavigationItem.TARGET_INTERNAL,
                'internal_target': 'about',
                'anchor': '',
                'is_primary_location': True,
                'show_in_header': True,
                'show_in_footer': True,
                'show_in_subnav': True,
                'audience': NavigationGroup.AUDIENCE_PUBLIC,
                'order': 10,
            },
            {
                'label': 'Our Story',
                'description': 'Born from a desire to give back — Founder Evans Mosima and our journey in Kisii County.',
                'icon': 'book-open',
                'target_type': NavigationItem.TARGET_INTERNAL,
                'internal_target': 'our_story',
                'anchor': '',
                'is_primary_location': True,
                'show_in_header': True,
                'show_in_footer': True,
                'show_in_subnav': True,
                'audience': NavigationGroup.AUDIENCE_PUBLIC,
                'order': 20,
            },
            {
                'label': 'Leadership & Team',
                'description': 'The founder, governance leaders, staff and mentors guiding Beacons of Hope Network.',
                'icon': 'users',
                'target_type': NavigationItem.TARGET_INTERNAL,
                'internal_target': 'leadership',
                'anchor': '',
                'is_primary_location': True,
                'show_in_header': True,
                'show_in_footer': True,
                'show_in_subnav': True,
                'audience': NavigationGroup.AUDIENCE_PUBLIC,
                'order': 30,
            },
            {
                'label': 'Partners',
                'description': 'Local institutions, research bodies and community partners collaborating with our youth.',
                'icon': 'handshake',
                'target_type': NavigationItem.TARGET_INTERNAL,
                'internal_target': 'partners',
                'anchor': '',
                'is_primary_location': True,
                'show_in_header': True,
                'show_in_footer': True,
                'show_in_subnav': True,
                'audience': NavigationGroup.AUDIENCE_PUBLIC,
                'order': 40,
            },
            {
                'label': 'Vision, Mission & Values',
                'description': 'Jump straight to our vision, mission and seven guiding core values.',
                'icon': 'target',
                'target_type': NavigationItem.TARGET_ANCHOR,
                'internal_target': 'about',
                'anchor': 'vision-mission',
                'is_primary_location': False,
                'show_in_header': True,
                'show_in_footer': False,
                'show_in_subnav': False,
                'audience': NavigationGroup.AUDIENCE_PUBLIC,
                'order': 50,
            },
            {
                'label': 'Where We Work',
                'description': 'How our cohorts serve vulnerable youth across Kisii County, south-western Kenya.',
                'icon': 'map-pin',
                'target_type': NavigationItem.TARGET_ANCHOR,
                'internal_target': 'about',
                'anchor': 'where-we-work',
                'is_primary_location': False,
                'show_in_header': True,
                'show_in_footer': False,
                'show_in_subnav': False,
                'audience': NavigationGroup.AUDIENCE_PUBLIC,
                'order': 60,
            },
        ],
    },
    {
        'slug': 'what-we-do',
        'title': 'What We Do',
        'description': 'Practical skills training in digital work and hydroponics, peer mentorship, after-training support and youth wellbeing.',
        'icon': 'compass',
        'has_landing_page': True,
        'direct_target': '',
        'show_in_header': True,
        'show_in_footer': True,
        'audience': NavigationGroup.AUDIENCE_PUBLIC,
        'order': 20,
        'items': [
            {
                'label': 'Programmes',
                'description': 'Explore our 5 practical pathways: The Digital Lab, Hydroponics, Mentorship, After-Training Support & Wellbeing.',
                'icon': 'compass',
                'target_type': NavigationItem.TARGET_INTERNAL,
                'internal_target': 'programmes',
                'anchor': '',
                'is_primary_location': True,
                'show_in_header': True,
                'show_in_footer': True,
                'show_in_subnav': True,
                'audience': NavigationGroup.AUDIENCE_PUBLIC,
                'order': 10,
            },
            {
                'label': 'Apply as a Trainee',
                'description': 'Open to young people aged 17 to 24 in Kisii County seeking practical digital or hydroponics training.',
                'icon': 'graduation-cap',
                'target_type': NavigationItem.TARGET_INTERNAL,
                'internal_target': 'trainee_apply',
                'anchor': '',
                'is_primary_location': True,
                'show_in_header': True,
                'show_in_footer': True,
                'show_in_subnav': True,
                'audience': NavigationGroup.AUDIENCE_PUBLIC,
                'order': 20,
            },
            {
                'label': 'Check Application Status',
                'description': 'Track your trainee admission status anytime using your application reference code.',
                'icon': 'search-check',
                'target_type': NavigationItem.TARGET_INTERNAL,
                'internal_target': 'application_status',
                'anchor': '',
                'is_primary_location': True,
                'show_in_header': True,
                'show_in_footer': True,
                'show_in_subnav': True,
                'audience': NavigationGroup.AUDIENCE_PUBLIC,
                'order': 30,
            },
            {
                'label': 'FAQs',
                'description': 'Answers to common questions about eligibility, referrals, training fees and mentorship.',
                'icon': 'help-circle',
                'target_type': NavigationItem.TARGET_INTERNAL,
                'internal_target': 'faqs',
                'anchor': '',
                'is_primary_location': True,
                'show_in_header': True,
                'show_in_footer': True,
                'show_in_subnav': True,
                'audience': NavigationGroup.AUDIENCE_PUBLIC,
                'order': 40,
            },
        ],
    },
    {
        'slug': 'our-impact',
        'title': 'Our Impact',
        'description': 'Stories of change, community news and photo chronicles from young people across Kisii County.',
        'icon': 'sparkles',
        'has_landing_page': True,
        'direct_target': '',
        'show_in_header': True,
        'show_in_footer': True,
        'audience': NavigationGroup.AUDIENCE_PUBLIC,
        'order': 30,
        'items': [
            {
                'label': 'Stories & News',
                'description': 'Voices of resilience, youth journeys and official updates from our community in Kisii County.',
                'icon': 'newspaper',
                'target_type': NavigationItem.TARGET_INTERNAL,
                'internal_target': 'stories',
                'anchor': '',
                'is_primary_location': True,
                'show_in_header': True,
                'show_in_footer': True,
                'show_in_subnav': True,
                'audience': NavigationGroup.AUDIENCE_PUBLIC,
                'order': 10,
            },
            {
                'label': 'Photo & Video Gallery',
                'description': 'Visual chronicles documenting workshops, graduations and community empowerment.',
                'icon': 'images',
                'target_type': NavigationItem.TARGET_INTERNAL,
                'internal_target': 'gallery',
                'anchor': '',
                'is_primary_location': True,
                'show_in_header': True,
                'show_in_footer': True,
                'show_in_subnav': True,
                'audience': NavigationGroup.AUDIENCE_PUBLIC,
                'order': 20,
            },
            {
                'label': 'Share Your Story',
                'description': 'Have a story of hope or community impact? Submit it for our team to review and share.',
                'icon': 'sparkles',
                'target_type': NavigationItem.TARGET_INTERNAL,
                'internal_target': 'share_story',
                'anchor': '',
                'is_primary_location': True,
                'show_in_header': True,
                'show_in_footer': True,
                'show_in_subnav': True,
                'audience': NavigationGroup.AUDIENCE_PUBLIC,
                'order': 30,
            },
        ],
    },
    {
        'slug': 'get-involved',
        'title': 'Get Involved',
        'description': 'Walk alongside young people in Kisii County — donate, volunteer, mentor or partner with our network.',
        'icon': 'heart-handshake',
        'has_landing_page': True,
        'direct_target': '',
        'show_in_header': True,
        'show_in_footer': True,
        'audience': NavigationGroup.AUDIENCE_PUBLIC,
        'order': 40,
        'items': [
            {
                'label': 'Donate & Support',
                'description': 'Give via M-Pesa or PayPal to support training cohorts and Keep Her in School.',
                'icon': 'heart-handshake',
                'target_type': NavigationItem.TARGET_INTERNAL,
                'internal_target': 'donate',
                'anchor': '',
                'is_primary_location': True,
                'show_in_header': True,
                'show_in_footer': True,
                'show_in_subnav': True,
                'audience': NavigationGroup.AUDIENCE_PUBLIC,
                'order': 10,
            },
            {
                'label': 'Volunteer & Mentor',
                'description': 'Join practitioners sharing digital, agricultural and life-skills mentorship.',
                'icon': 'hand-helping',
                'target_type': NavigationItem.TARGET_INTERNAL,
                'internal_target': 'volunteer',
                'anchor': '',
                'is_primary_location': True,
                'show_in_header': True,
                'show_in_footer': True,
                'show_in_subnav': True,
                'audience': NavigationGroup.AUDIENCE_PUBLIC,
                'order': 20,
            },
            {
                'label': 'Volunteer Application',
                'description': 'Apply directly to volunteer or mentor with Beacons of Hope Network.',
                'icon': 'clipboard-check',
                'target_type': NavigationItem.TARGET_INTERNAL,
                'internal_target': 'volunteer_apply',
                'anchor': '',
                'is_primary_location': True,
                'show_in_header': True,
                'show_in_footer': True,
                'show_in_subnav': True,
                'audience': NavigationGroup.AUDIENCE_PUBLIC,
                'order': 30,
            },
            {
                'label': 'Partner With Us',
                'description': 'Propose an institutional, research, equipment or community collaboration.',
                'icon': 'handshake',
                'target_type': NavigationItem.TARGET_ANCHOR,
                'internal_target': 'partners',
                'anchor': 'submit-proposal',
                'is_primary_location': False,
                'show_in_header': True,
                'show_in_footer': True,
                'show_in_subnav': False,
                'audience': NavigationGroup.AUDIENCE_PUBLIC,
                'order': 40,
            },
            {
                'label': 'Member Portal',
                'description': 'Announcements, learning resources, alumni 90-day support and your records.',
                'icon': 'user-circle',
                'target_type': NavigationItem.TARGET_INTERNAL,
                'internal_target': 'member_portal',
                'anchor': '',
                'is_primary_location': False,
                'show_in_header': True,
                'show_in_footer': False,
                'show_in_subnav': False,
                'audience': NavigationGroup.AUDIENCE_MEMBERS,
                'order': 50,
            },
        ],
    },
    {
        'slug': 'transparency',
        'title': 'Transparency',
        'description': 'Financial accountability, audited reports and our privacy and service commitments.',
        'icon': 'shield',
        'has_landing_page': True,
        'direct_target': '',
        'show_in_header': True,
        'show_in_footer': True,
        'audience': NavigationGroup.AUDIENCE_PUBLIC,
        'order': 50,
        'items': [
            {
                'label': 'Financial Reports',
                'description': 'Verified public donation summaries, governance disclosures and downloadable reports.',
                'icon': 'file-check-2',
                'target_type': NavigationItem.TARGET_INTERNAL,
                'internal_target': 'transparency_reports',
                'anchor': '',
                'is_primary_location': True,
                'show_in_header': True,
                'show_in_footer': True,
                'show_in_subnav': True,
                'audience': NavigationGroup.AUDIENCE_PUBLIC,
                'order': 10,
            },
            {
                'label': 'Privacy Policy',
                'description': 'How we protect donor, trainee, volunteer and community personal information.',
                'icon': 'shield',
                'target_type': NavigationItem.TARGET_INTERNAL,
                'internal_target': 'privacy_policy',
                'anchor': '',
                'is_primary_location': True,
                'show_in_header': True,
                'show_in_footer': True,
                'show_in_subnav': True,
                'audience': NavigationGroup.AUDIENCE_PUBLIC,
                'order': 20,
            },
            {
                'label': 'Terms of Service',
                'description': 'Terms governing use of our website, applications and community member portal.',
                'icon': 'scale',
                'target_type': NavigationItem.TARGET_INTERNAL,
                'internal_target': 'terms_of_service',
                'anchor': '',
                'is_primary_location': True,
                'show_in_header': True,
                'show_in_footer': True,
                'show_in_subnav': True,
                'audience': NavigationGroup.AUDIENCE_PUBLIC,
                'order': 30,
            },
        ],
    },
    {
        'slug': 'contact',
        'title': 'Contact',
        'description': 'Reach our Kisii County team regarding admissions, referrals, volunteering, partnerships or general enquiries.',
        'icon': 'mail',
        'has_landing_page': False,
        'direct_target': 'contact',
        'show_in_header': True,
        'show_in_footer': False,
        'audience': NavigationGroup.AUDIENCE_PUBLIC,
        'order': 60,
        'items': [],
    },
]


def sanitize_external_url(raw_url: str) -> str:
    """Allow only safe http(s) external links; return empty string for javascript:/data:/invalid URLs."""
    val = (raw_url or '').strip()
    if not val:
        return ''
    parsed = urlparse(val)
    if parsed.scheme.lower() not in ('http', 'https') or not parsed.netloc:
        return ''
    return val


def sanitize_anchor(raw_anchor: str) -> str:
    """Keep clean HTML anchor slugs only (alphanumeric, hyphens, underscores)."""
    val = (raw_anchor or '').strip().lstrip('#')
    val = re.sub(r'[^a-zA-Z0-9_-]', '', val)
    return val[:80]


def resolve_internal_target_url(target_key: str) -> str:
    """Resolve an internal page key (registry key, content_page:<slug>, or program:<slug>) safely."""
    key = (target_key or '').strip()
    if not key:
        return '/'
    if key in INTERNAL_PAGE_MAP:
        url_name = INTERNAL_PAGE_MAP[key][2]
        try:
            return reverse(url_name)
        except NoReverseMatch:
            return '/'
    if key.startswith('program:'):
        slug = key.split(':', 1)[1].strip()
        if slug:
            try:
                return reverse('programs:detail', kwargs={'slug': slug})
            except NoReverseMatch:
                return '/'
    if key.startswith('group:'):
        slug = key.split(':', 1)[1].strip()
        return resolve_group_url(slug)
    return '/'


def resolve_group_url(slug: str, direct_target: str = '', has_landing_page: bool = True) -> str:
    """Resolve a NavigationGroup's canonical landing URL or direct target URL."""
    if direct_target:
        return resolve_internal_target_url(direct_target)
    if not has_landing_page:
        return ''
    url_name = BUILTIN_GROUP_URL_NAMES.get(slug)
    if url_name:
        try:
            return reverse(url_name)
        except NoReverseMatch:
            pass
    try:
        return reverse('group_landing', kwargs={'group_slug': slug})
    except NoReverseMatch:
        return f'/{slug}/'


def resolve_item_url(item: NavigationItem) -> tuple[str, str, bool]:
    """Return (full_href, base_path_without_anchor, is_external)."""
    if item.target_type == NavigationItem.TARGET_EXTERNAL:
        safe = sanitize_external_url(item.external_url)
        return (safe or '#', '', True)
    base = resolve_internal_target_url(item.internal_target)
    anchor = sanitize_anchor(item.anchor)
    if item.target_type == NavigationItem.TARGET_ANCHOR and anchor:
        return (f'{base}#{anchor}', base, False)
    if anchor:
        return (f'{base}#{anchor}', base, False)
    return (base, base, False)


def seed_default_navigation(*, reset: bool = False) -> list[NavigationGroup]:
    """
    Populate the Menu Manager with the Part 1 default site structure using only real pages.
    When reset=True, replaces existing menu groups and items atomically.
    """
    with transaction.atomic():
        if reset:
            NavigationGroup.objects.all().delete()
        elif NavigationGroup.objects.exists():
            return list(NavigationGroup.objects.prefetch_related('items').order_by('order', 'id'))

        created_groups = []
        for g_spec in DEFAULT_NAVIGATION_BLUEPRINT:
            items_specs = g_spec.get('items', [])
            group = NavigationGroup.objects.create(
                slug=g_spec['slug'],
                title=g_spec['title'],
                description=g_spec['description'],
                icon=g_spec['icon'],
                has_landing_page=g_spec['has_landing_page'],
                direct_target=g_spec.get('direct_target', ''),
                show_in_header=g_spec['show_in_header'],
                show_in_footer=g_spec['show_in_footer'],
                is_active=True,
                audience=g_spec['audience'],
                order=g_spec['order'],
            )
            item_objs = [
                NavigationItem(
                    group=group,
                    label=it['label'],
                    description=it['description'],
                    icon=it['icon'],
                    target_type=it['target_type'],
                    internal_target=it.get('internal_target', ''),
                    anchor=it.get('anchor', ''),
                    external_url=it.get('external_url', ''),
                    is_primary_location=it.get('is_primary_location', True),
                    show_in_header=it.get('show_in_header', True),
                    show_in_footer=it.get('show_in_footer', True),
                    show_in_subnav=it.get('show_in_subnav', True),
                    is_active=True,
                    audience=it.get('audience', NavigationGroup.AUDIENCE_PUBLIC),
                    order=it['order'],
                )
                for it in items_specs
            ]
            if item_objs:
                NavigationItem.objects.bulk_create(item_objs)
            created_groups.append(group)

    NavigationGroup.invalidate_cache()
    return created_groups


def get_raw_navigation_tree(use_cache: bool = True) -> list[dict]:
    """
    Return the serialized navigation tree (list of group dicts with resolved URLs).
    Cached in Django's cache so public page requests perform ZERO menu queries.
    """
    if use_cache:
        try:
            cached = cache.get(NavigationGroup.CACHE_KEY)
            if isinstance(cached, list) and cached:
                return cached
        except Exception:
            pass

    groups = list(
        NavigationGroup.objects.filter(is_active=True)
        .prefetch_related('items')
        .order_by('order', 'id')
    )
    if not groups and not NavigationGroup.objects.exists():
        seed_default_navigation(reset=False)
        groups = list(
            NavigationGroup.objects.filter(is_active=True)
            .prefetch_related('items')
            .order_by('order', 'id')
        )

    tree: list[dict] = []
    for g in groups:
        g_url = resolve_group_url(g.slug, g.direct_target, g.has_landing_page)
        hero_img_url = ''
        try:
            if g.hero_image and g.hero_image.name:
                hero_img_url = g.hero_image.url
        except Exception:
            hero_img_url = ''

        resolved_items: list[dict] = []
        active_items = sorted(
            [it for it in g.items.all() if it.is_active],
            key=lambda x: (x.order, x.id),
        )
        for it in active_items:
            href, base_path, is_external = resolve_item_url(it)
            if is_external and href == '#':
                continue
            resolved_items.append({
                'id': it.id,
                'label': it.label,
                'description': it.description,
                'icon': it.icon or 'file-text',
                'target_type': it.target_type,
                'internal_target': it.internal_target,
                'anchor': it.anchor,
                'url': href,
                'base_path': base_path,
                'is_external': is_external,
                'is_primary_location': it.is_primary_location,
                'show_in_header': it.show_in_header,
                'show_in_footer': it.show_in_footer,
                'show_in_subnav': it.show_in_subnav,
                'audience': it.audience,
                'order': it.order,
            })

        tree.append({
            'id': g.id,
            'slug': g.slug,
            'title': g.title,
            'description': g.description,
            'icon': g.icon or 'compass',
            'hero_image_url': hero_img_url,
            'has_landing_page': g.has_landing_page,
            'direct_target': g.direct_target,
            'url': g_url,
            'show_in_header': g.show_in_header,
            'show_in_footer': g.show_in_footer,
            'audience': g.audience,
            'order': g.order,
            'items': resolved_items,
        })

    if use_cache:
        try:
            cache.set(NavigationGroup.CACHE_KEY, tree, CACHE_TTL_SECONDS)
        except Exception:
            pass
    return tree


def is_visible_to_user(audience: str, user) -> bool:
    """Enforce audience visibility rules without introducing extra DB queries for visitors."""
    if not audience or audience == NavigationGroup.AUDIENCE_PUBLIC:
        return True
    if not user or not getattr(user, 'is_authenticated', False):
        return False

    is_staff = bool(getattr(user, 'is_staff', False) or getattr(user, 'is_superuser', False))
    if audience == NavigationGroup.AUDIENCE_STAFF:
        return is_staff

    if is_staff:
        return True

    profile = getattr(user, 'profile', None)
    if not profile or getattr(profile, 'status', '') != 'approved':
        return False

    if audience == NavigationGroup.AUDIENCE_MEMBERS:
        return True
    if audience == NavigationGroup.AUDIENCE_STUDENT:
        return bool(getattr(profile, 'is_student', False) or getattr(profile, 'user_type', '') == 'student')
    if audience == NavigationGroup.AUDIENCE_VOLUNTEER:
        return bool(
            getattr(profile, 'is_volunteer', False)
            or getattr(profile, 'is_mentor', False)
            or getattr(profile, 'user_type', '') in ('volunteer', 'mentor', 'intern')
        )
    if audience == NavigationGroup.AUDIENCE_PARTNER:
        return bool(getattr(profile, 'is_partner', False) or getattr(profile, 'user_type', '') == 'partner')
    return False


def _normalize_path(path: str) -> str:
    p = (path or '/').split('?', 1)[0].split('#', 1)[0]
    if not p.startswith('/'):
        p = '/' + p
    if p != '/' and not p.endswith('/'):
        p += '/'
    return p


def build_navigation_context(request) -> dict:
    """
    Build all template navigation structures for the current request using the cached tree.
    Performs zero database queries once the navigation cache is warm.
    """
    user = getattr(request, 'user', None)
    req_path = _normalize_path(getattr(request, 'path', '/'))

    raw_tree = get_raw_navigation_tree()
    header_groups: list[dict] = []
    footer_columns: list[dict] = []

    matched_group: dict | None = None
    matched_item: dict | None = None
    matched_is_detail = False

    # First pass: filter by audience & find active group/item match
    visible_groups: list[dict] = []
    for g in raw_tree:
        if not is_visible_to_user(g['audience'], user):
            continue
        visible_items = [it for it in g['items'] if is_visible_to_user(it['audience'], user)]
        g_copy = {
            **g,
            'items': visible_items,
            'header_items': [it for it in visible_items if it['show_in_header']],
            'footer_items': [it for it in visible_items if it['show_in_footer']],
            'subnav_items': [
                it for it in visible_items
                if it['show_in_subnav'] and it['is_primary_location'] and not it['is_external'] and not it['anchor']
            ],
            'is_current': False,
        }
        visible_groups.append(g_copy)

        g_norm = _normalize_path(g['url']) if g['url'] else ''
        if g_norm and req_path == g_norm and matched_group is None:
            matched_group = g_copy
            matched_item = None

    # Exact primary-item match takes priority over prefix detail match
    best_prefix_len = 0
    for g_copy in visible_groups:
        for it in g_copy['items']:
            if it['is_external'] or not it['is_primary_location'] or it['anchor']:
                continue
            item_path = _normalize_path(it['base_path'])
            if not item_path or item_path == '/':
                continue
            if req_path == item_path:
                matched_group = g_copy
                matched_item = it
                matched_is_detail = False
                best_prefix_len = 10_000
                break
            elif req_path.startswith(item_path) and len(item_path) > best_prefix_len:
                matched_group = g_copy
                matched_item = it
                matched_is_detail = True
                best_prefix_len = len(item_path)

    if matched_group is not None:
        matched_group['is_current'] = True

    for g_copy in visible_groups:
        if g_copy['show_in_header']:
            header_groups.append(g_copy)
        if g_copy['show_in_footer'] and g_copy['footer_items']:
            footer_columns.append(g_copy)

    # Build breadcrumbs, section sub-nav, and Prev/Next sibling links
    breadcrumbs: list[dict] = []
    section_items: list[dict] = []
    prev_item: dict | None = None
    next_item: dict | None = None

    if matched_group is not None and req_path != '/':
        breadcrumbs.append({'label': 'Home', 'url': '/'})
        if matched_item is not None:
            if matched_group['url']:
                breadcrumbs.append({'label': matched_group['title'], 'url': matched_group['url']})
            breadcrumbs.append({
                'label': matched_item['label'],
                'url': matched_item['url'] if matched_is_detail else '',
            })
        else:
            # On the group landing page or direct page (e.g. /who-we-are/ or /contact/)
            breadcrumbs.append({'label': matched_group['title'], 'url': ''})

        subnav_src = matched_group['subnav_items']
        if subnav_src:
            current_idx = -1
            for idx, sib in enumerate(subnav_src):
                is_cur = matched_item is not None and sib['id'] == matched_item['id']
                if is_cur:
                    current_idx = idx
                section_items.append({**sib, 'is_current': is_cur})
            if current_idx > 0:
                prev_item = section_items[current_idx - 1]
            if 0 <= current_idx < len(section_items) - 1:
                next_item = section_items[current_idx + 1]

    # Build canonical URL & JSON-LD BreadcrumbList
    site_base = (getattr(settings, 'SITE_URL', '') or '').rstrip('/')
    try:
        if site_base and site_base.startswith(('http://', 'https://')) and '127.0.0.1' not in site_base and 'localhost' not in site_base:
            canonical_url = f'{site_base}{req_path}'
        else:
            canonical_url = request.build_absolute_uri(req_path)
    except Exception:
        canonical_url = req_path

    breadcrumb_jsonld = ''
    if len(breadcrumbs) >= 2:
        ld_items = []
        for pos, crumb in enumerate(breadcrumbs, start=1):
            crumb_url = crumb['url'] or req_path
            if crumb_url.startswith('/'):
                if site_base and site_base.startswith(('http://', 'https://')) and '127.0.0.1' not in site_base and 'localhost' not in site_base:
                    abs_url = f'{site_base}{crumb_url}'
                else:
                    try:
                        abs_url = request.build_absolute_uri(crumb_url)
                    except Exception:
                        abs_url = crumb_url
            else:
                abs_url = crumb_url
            ld_items.append({
                '@type': 'ListItem',
                'position': pos,
                'name': crumb['label'],
                'item': abs_url,
            })
        breadcrumb_jsonld = json.dumps({
            '@context': 'https://schema.org',
            '@type': 'BreadcrumbList',
            'itemListElement': ld_items,
        })

    # Legal links for footer bottom bar
    legal_links = []
    for key, label in (('privacy_policy', 'Privacy Policy'), ('terms_of_service', 'Terms of Service')):
        legal_links.append({'label': label, 'url': resolve_internal_target_url(key)})

    return {
        'nav_header_groups': header_groups,
        'nav_footer_columns': footer_columns,
        'nav_legal_links': legal_links,
        'nav_current_group': matched_group,
        'nav_current_item': matched_item,
        'nav_breadcrumbs': breadcrumbs,
        'nav_breadcrumb_jsonld': breadcrumb_jsonld,
        'nav_section_items': section_items,
        'nav_prev_item': prev_item,
        'nav_next_item': next_item,
        'nav_canonical_url': canonical_url,
        'nav_is_group_landing': bool(matched_group and matched_item is None and matched_group.get('has_landing_page')),
    }

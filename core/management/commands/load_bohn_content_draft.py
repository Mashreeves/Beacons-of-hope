"""
Idempotent management command to load the official Beacons of Hope Network (BoHN)
Website Content Draft into admin-editable database models without deleting any
historical records or inventing placeholder content.
"""
from django.core.management.base import BaseCommand
from django.db import transaction

from accounts.models import MemberAnnouncement, MemberResource
from core.models import (
    AuditLog,
    ContentPage,
    CoreValue,
    FAQ,
    HomeSection,
    ImpactStat,
    OurStoryPage,
    SiteSetting,
    Story,
    TeamMember,
    Testimonial,
    TypedOption,
)
from core.sanitizer import sanitize_rich_text
from core.taxonomy import (
    create_typed_option,
    invalidate_scope_suggestions_cache,
    merge_typed_options,
    rename_typed_option,
)
from donations.models import FundraisingCampaign
from partnerships.models import PartnerOrganization
from programs.models import Program


CONTENT_PAGES_SPEC = [
    {
        'slug': 'vision',
        'title': 'Vision',
        'subtitle': '',
        'display_order': 1,
        'meta_description': 'The vision of Beacons of Hope Network for young people in Kenya.',
        'content': (
            '<p>A Kenya where every young person, whatever their background, has the skills, '
            'support and opportunity to build a hopeful and independent future.</p>'
        ),
    },
    {
        'slug': 'mission',
        'title': 'Mission',
        'subtitle': '',
        'display_order': 2,
        'meta_description': 'The mission of Beacons of Hope Network in Kisii County, Kenya.',
        'content': (
            '<p>To equip orphans and vulnerable youth in Kisii County with practical digital '
            'and agricultural skills, mentorship and real income opportunities, working hand in '
            'hand with our community and institutional partners.</p>'
        ),
    },
    {
        'slug': 'who-we-are',
        'title': 'Who We Are',
        'subtitle': 'A community-rooted network lighting the way for young people.',
        'display_order': 3,
        'meta_description': (
            'Beacons of Hope Network (BoHN) is a registered charity community-based organisation '
            '(CBO) in Kisii County, Kenya serving young people aged 17 to 24.'
        ),
        'content': (
            '<p>Beacons of Hope Network (BoHN) is a registered charity community-based organisation '
            '(CBO) in Kisii County, Kenya. We exist for young people aged 17 to 24 who have fallen '
            'through the net: orphans, youth-headed households, young people living with disability, '
            'and those facing extreme poverty and unemployment.</p>'
            '<p>We are teachers, mentors, digital professionals, farmers, church and community '
            'leaders, and young people themselves. Together we turn skills into livelihoods, and '
            'livelihoods into hope.</p>'
            '<p>Our work centres on four areas:</p>'
            '<ul>'
            '<li><strong>Digital empowerment:</strong> free, job-linked digital skills training.</li>'
            '<li><strong>Modern agriculture:</strong> low-cost, home-based hydroponic farming.</li>'
            '<li><strong>Sustainable livelihoods:</strong> mentorship, real client work and shared enterprise.</li>'
            '<li><strong>Mental health support:</strong> care for the wellbeing of the young people we serve.</li>'
            '</ul>'
        ),
    },
    {
        'slug': 'about',
        'title': 'About Us',
        'subtitle': 'A community-rooted network lighting the way for young people.',
        'display_order': 4,
        'meta_description': (
            'Beacons of Hope Network works to reduce economic vulnerability among young people '
            'in Kisii by giving them skills the market actually wants and the connections to use them.'
        ),
        'content': (
            '<p>Beacons of Hope Network works to reduce economic vulnerability among young people '
            'in Kisii by giving them skills the market actually wants and the connections to use them.</p>'
            '<p>Our approach is practical and community-led. Instead of lectures in a classroom, '
            'young people learn by doing: working on live projects for local businesses, community '
            'organisations and NGOs. They graduate with a portfolio, references and a clear action '
            'plan for work or income. Our top graduates return as peer mentors, so each cohort '
            'strengthens the next, and graduates can join a shared digital collective that wins '
            'contracts together and reinvests in new learners.</p>'
            '<p>We do not work alone. Churches, schools, the chief’s office, community health '
            'promoters and social workers help us reach the right young people and keep every '
            'young person safe. Institutions such as the Kisii Agriculture and Research Institute '
            '(KARI) bring technical expertise. Local businesses open the door to work and markets.</p>'
            '<h3>How we work</h3>'
            '<ul>'
            '<li><strong>Learning by doing:</strong> hands-on learning circles and real-client project labs.</li>'
            '<li><strong>Peer leadership:</strong> graduates become mentors for the next cohort.</li>'
            '<li><strong>Shared enterprise:</strong> an optional digital collective that turns skills into income.</li>'
            '<li><strong>Community partnership:</strong> churches, schools, chiefs and businesses at the heart of delivery.</li>'
            '<li><strong>Transparency:</strong> open selection, clear agreements and honest reporting of results.</li>'
            '</ul>'
        ),
    },
    {
        'slug': 'our-story',
        'title': 'Our Story',
        'subtitle': 'Born from a desire to give back.',
        'display_order': 5,
        'meta_description': (
            'How Beacons of Hope Network began as founder Evans Mosima’s way of giving back '
            'to vulnerable youth in Kisii County.'
        ),
        'content': (
            '<p>Beacons of Hope Network began as one educator’s way of giving back. Our founder, '
            'Evans Mosima, is a teacher, school administrator and programme manager who has spent '
            'his career alongside young people, including vulnerable youth in Nairobi’s informal '
            'settlements, orphaned children and persons with disabilities.</p>'
            '<p>Again and again he saw talented young people held back, not by lack of ability but '
            'by lack of opportunity: no training, no equipment, no one to open the first door. '
            'Many in Kisii County were finishing school, or leaving it early, with nowhere to go next.</p>'
            '<p>So he started a network built on a simple idea: if young people are given practical '
            'skills, a mentor and a real chance to earn, they can light the way for others. Today '
            'that idea shapes everything we do, from our free Digital Lab to our hydroponics '
            'partnership with KARI, and our graduates are already designed to become the mentors of tomorrow.</p>'
            '<p>Every beacon we light helps others find their way.</p>'
        ),
    },
    {
        'slug': 'where-we-work',
        'title': 'Where We Work',
        'subtitle': 'Kisii County, south-western Kenya',
        'display_order': 6,
        'meta_description': (
            'Where Beacons of Hope Network works in rural and peri-urban communities across Kisii County, Kenya.'
        ),
        'content': (
            '<p>We work in Kisii County, in south-western Kenya, in rural and peri-urban '
            'communities where young people have little access to skills training or stable income.</p>'
            '<p>Our programmes run in trusted community spaces: partner schools and churches host '
            'our Digital Lab learning stations, and young people travel together to the Kisii '
            'Agriculture and Research Institute (KARI) for hydroponics training. From there, they '
            'build practical units and start digital work from their own homes and communities.</p>'
        ),
    },
    {
        'slug': 'what-we-do',
        'title': 'What We Do',
        'subtitle': 'Practical skills. Real work. Lasting livelihoods.',
        'display_order': 7,
        'meta_description': (
            'Explore Beacons of Hope Network programmes: The Digital Lab, Hydroponics Livelihoods, '
            'Peer Mentorship and the Digital Collective, After-Training Support, and Wellbeing and Keep Her in School.'
        ),
        'content': (
            '<p>Practical skills. Real work. Lasting livelihoods. Through hands-on learning stations '
            'in partner schools and churches, our hydroponics partnership with KARI, peer mentorship, '
            'and 90-day after-training support, we help young people aged 17 to 24 in Kisii County '
            'move from vulnerability to lasting income.</p>'
        ),
    },
    {
        'slug': 'our-beneficiaries',
        'title': 'Our Beneficiaries',
        'subtitle': 'Young people who have fallen through the net.',
        'display_order': 8,
        'meta_description': (
            'Beacons of Hope Network serves young people aged 17 to 24 in Kisii County, recruited '
            'fairly through trusted community structures.'
        ),
        'content': (
            '<p>We serve young people aged 17 to 24 in Kisii County who have had little or no '
            'access to skills training or stable income, including:</p>'
            '<ul>'
            '<li>Orphans and vulnerable youth.</li>'
            '<li>Youth living in youth-headed households.</li>'
            '<li>Young people living in extreme poverty.</li>'
            '<li>Young people living with disability.</li>'
            '<li>Unemployed youth with no clear path to income.</li>'
            '</ul>'
            '<p>To make sure support reaches the right young people, we recruit through trusted '
            'community structures. Churches, chiefs, community health promoters and social workers '
            'refer or assess young people, which keeps our selection fair and transparent.</p>'
            '<h3>What our young people gain</h3>'
            '<ul>'
            '<li>Practical, in-demand digital and agricultural skills.</li>'
            '<li>Real project experience, with client feedback and references.</li>'
            '<li>An online portfolio, case study and service statement.</li>'
            '<li>A personal 60-day action plan for work or income.</li>'
            '<li>Mentorship, a peer network and a path to leadership.</li>'
            '<li>Opportunities for freelancing, internships, shared contracts and home-based farming income.</li>'
            '</ul>'
        ),
    },
    {
        'slug': 'programs',
        'title': 'What We Do — Programmes',
        'subtitle': 'Practical skills. Real work. Lasting livelihoods.',
        'display_order': 9,
        'meta_description': (
            'Practical digital skills, hydroponics livelihoods, peer mentorship, after-training '
            'support, and wellbeing programmes in Kisii County.'
        ),
        'content': (
            '<p>Practical skills. Real work. Lasting livelihoods. Our programmes equip young people '
            'aged 17 to 24 in Kisii County with job-linked digital skills, home-based hydroponic '
            'farming, peer mentorship, 90-day after-training support, and holistic wellbeing.</p>'
        ),
    },
]

CORE_VALUES_SPEC = [
    (1, 'Compassion', 'We meet every young person with empathy, patience and respect for their story.', 'heart'),
    (2, 'Dignity & Inclusion', 'No young person is left behind because of poverty, disability, gender or circumstance.', 'users'),
    (3, 'Integrity & Transparency', 'We are open and accountable to the youth we serve, our partners and our donors.', 'shield-check'),
    (4, 'Empowerment', 'We build skills, confidence and ownership so that young people lead their own change.', 'sparkles'),
    (5, 'Innovation', 'We use technology and practical, low-cost ideas to open new doors to income.', 'lightbulb'),
    (6, 'Partnership', 'We work hand in hand with churches, schools, chiefs, institutions and local businesses.', 'handshake'),
    (7, 'Sustainability', 'We design every programme so that it can grow, renew itself and last.', 'sprout'),
]

OFFICIAL_TRACKS_ORDER = [
    ('Virtual Assistant', 1),
    ('AI Automation', 2),
    ('Social Media Management', 3),
    ('Data & AI Analytics', 4),
    ('Creative Media & Design', 5),
    ('Hydroponics', 6),
]

OFFICIAL_PROGRAMS_SPEC = [
    {
        'slug': 'the-digital-lab',
        'title': 'The Digital Lab',
        'track': 'Virtual Assistant',
        'additional_tracks': [
            'Virtual Assistant',
            'AI Automation',
            'Social Media Management',
            'Data & AI Analytics',
            'Creative Media & Design',
        ],
        'tagline': 'Free, job-linked digital skills training in trusted community spaces.',
        'summary': (
            '<p>A free digital skills lab for young people, delivered through hands-on learning '
            'stations in partner schools and churches. Volunteer digital professionals guide '
            'learners through five job-linked tracks:</p>'
            '<ul>'
            '<li><strong>Virtual Assistant:</strong> email, scheduling and customer chat handling.</li>'
            '<li><strong>AI Automation:</strong> using free AI tools to automate simple, repetitive tasks.</li>'
            '<li><strong>Social Media Management:</strong> content planning, posting and basic analytics for local businesses.</li>'
            '<li><strong>Data &amp; AI Analytics:</strong> spreadsheets, data entry and cleaning, and an introduction to AI-assisted analysis.</li>'
            '<li><strong>Creative Media &amp; Design:</strong> phone photography and video editing, and graphic design.</li>'
            '</ul>'
            '<p>Every learner completes real micro-projects for local businesses and organisations. '
            'They leave with client-backed project experience, an online portfolio, a case study, '
            'a service statement and a personal 60-day action plan for employment, freelancing or income.</p>'
        ),
        'curriculum_pathways': '\n'.join([
            'Virtual Assistant: email, scheduling and customer chat handling.',
            'AI Automation: using free AI tools to automate simple, repetitive tasks.',
            'Social Media Management: content planning, posting and basic analytics for local businesses.',
            'Data & AI Analytics: spreadsheets, data entry and cleaning, and an introduction to AI-assisted analysis.',
            'Creative Media & Design: phone photography and video editing, and graphic design.',
        ]),
        'objectives': '\n'.join([
            'Complete real micro-projects for local businesses, community organisations and NGOs.',
            'Build practical digital skills the market actually wants through learning circles and project labs.',
            'Work alongside volunteer digital professionals and peer mentors.',
        ]),
        'outcomes_achieved': '\n'.join([
            'Client-backed project experience and references.',
            'An online portfolio, case study and service statement.',
            'A personal 60-day action plan for employment, freelancing or income.',
        ]),
        'location': 'Partner schools and churches, Kisii County',
        'duration': 'Hands-on cohort learning stations',
        'placement_rate': '',
        'tuition_status': 'Free',
        'icon_name': 'laptop',
        'badge_color': 'brand',
        'order': 1,
    },
    {
        'slug': 'hydroponics-livelihoods',
        'title': 'Hydroponics Livelihoods',
        'track': 'Hydroponics',
        'additional_tracks': ['Hydroponics'],
        'tagline': 'Low-cost, home-based hydroponic farming in partnership with KARI.',
        'summary': (
            '<p>In partnership with the Kisii Agriculture and Research Institute (KARI), we link '
            'young people to short technical training and live practicals in low-cost hydroponic '
            'farming. We then support them to build their own unit at home, with field officers '
            'following up on their progress. Hotels, groceries and supermarkets provide a market '
            'for the fresh produce.</p>'
        ),
        'curriculum_pathways': '\n'.join([
            'Short technical training and live practicals at the Kisii Agriculture and Research Institute (KARI).',
            'Home-based low-cost hydroponic unit setup and crop management.',
            'Field officer progress follow-up and fresh produce market linkage with hotels, groceries and supermarkets.',
        ]),
        'objectives': '\n'.join([
            'Gain practical hydroponic farming skills through KARI technical training.',
            'Build and manage a sustainable home-based hydroponic unit.',
            'Connect fresh produce harvests to local buyers including hotels, groceries and supermarkets.',
        ]),
        'outcomes_achieved': '\n'.join([
            'Practical home-based hydroponics unit supported by field officer follow-up.',
            'Direct market access for fresh local produce.',
        ]),
        'location': 'Kisii Agriculture and Research Institute (KARI) & home units, Kisii County',
        'duration': 'Short technical training & field follow-up',
        'placement_rate': '',
        'tuition_status': 'Free',
        'icon_name': 'sprout',
        'badge_color': 'emerald',
        'order': 2,
    },
    {
        'slug': 'peer-mentorship-and-the-digital-collective',
        'title': 'Peer Mentorship and the Digital Collective',
        'track': '',
        'additional_tracks': [],
        'tagline': 'Graduates mentoring the next cohort and winning contracts together.',
        'summary': (
            '<p>Our best graduates return as peer mentors for the next cohort. Others join the '
            'Digital Collective, a youth-owned mini consultancy and cooperative that bids for '
            'digital contracts together, shares the income and reinvests in new learners.</p>'
        ),
        'curriculum_pathways': '\n'.join([
            'Peer leadership pathway for top graduates returning to mentor incoming cohorts.',
            'Optional membership in the youth-owned Digital Collective mini consultancy and cooperative.',
            'Collaborative bidding on digital client contracts, income sharing and reinvestment in new learners.',
        ]),
        'objectives': '\n'.join([
            'Strengthen each new cohort through peer-led guidance and accountability.',
            'Turn digital skills into shared enterprise and real client contracts.',
        ]),
        'outcomes_achieved': '\n'.join([
            'A path to peer leadership and community mentorship.',
            'Shared income opportunities through the Digital Collective.',
        ]),
        'location': 'Kisii County, Kenya',
        'duration': 'Ongoing graduate pathway',
        'placement_rate': '',
        'tuition_status': 'Graduate Pathway',
        'icon_name': 'users',
        'badge_color': 'purple',
        'order': 3,
    },
    {
        'slug': 'after-training-support',
        'title': 'After-Training Support',
        'track': '',
        'additional_tracks': [],
        'tagline': '90-day post-graduation career clinics, mentorship and shared opportunities.',
        'summary': (
            '<p>For the first 90 days after graduation we offer career clinics, mentorship and '
            'shared job and freelance opportunities through a common WhatsApp group. We follow up '
            'on income, clients and employment, and evaluate our results after one year, with '
            'honest feedback on what is working and what is not.</p>'
        ),
        'curriculum_pathways': '\n'.join([
            '90-day post-graduation career clinics and one-to-one mentorship.',
            'Shared job and freelance opportunities via our common graduate WhatsApp group and Alumni Portal.',
            'Follow-up on income, clients and employment, followed by an honest one-year evaluation.',
        ]),
        'objectives': '\n'.join([
            'Support every graduate through the critical first 90 days after training.',
            'Track real work, client and income outcomes transparently and evaluate results after one year.',
        ]),
        'outcomes_achieved': '\n'.join([
            'Structured 90-day alumni support unlocked in the Member Portal.',
            'Honest one-year outcome tracking and community accountability.',
        ]),
        'location': 'Kisii County & Graduate Support Network',
        'duration': '90 Days Post-Graduation + 1-Year Evaluation',
        'placement_rate': '',
        'tuition_status': 'Included for Graduates',
        'icon_name': 'compass',
        'badge_color': 'hope',
        'order': 4,
    },
    {
        'slug': 'wellbeing-and-keep-her-in-school',
        'title': 'Wellbeing and Keep Her in School',
        'track': '',
        'additional_tracks': [],
        'tagline': 'Mental health support, mentorship and dignity for girls to stay in school.',
        'summary': (
            '<p>We believe a young person can only thrive when they are well and in school. '
            'Alongside our skills programmes, we support mental health and wellbeing, and our '
            'Keep Her in School initiative works with partners to support girls through mentorship '
            'and access to sanitary pads.</p>'
        ),
        'curriculum_pathways': '\n'.join([
            'Mental health and wellbeing care integrated alongside our skills programmes.',
            'Keep Her in School: partner-supported mentorship for girls.',
            'Dignified access to sanitary pads so girls stay in school and thrive.',
        ]),
        'objectives': '\n'.join([
            'Care for the mental health and holistic wellbeing of the young people we serve.',
            'Partner with communities and donors to keep girls in school through mentorship and sanitary pads.',
        ]),
        'outcomes_achieved': '\n'.join([
            'Safe, supportive environment for young people across Kisii County.',
            'Consistent mentorship and sanitary pad support for girls through Keep Her in School.',
        ]),
        'location': 'Kisii County, Kenya',
        'duration': 'Ongoing community support',
        'placement_rate': '',
        'tuition_status': 'Community-Supported',
        'icon_name': 'heart-handshake',
        'badge_color': 'brand',
        'order': 5,
    },
]


class Command(BaseCommand):
    help = 'Load the official BoHN Website Content Draft into admin-editable database models (idempotent).'

    def handle(self, *args, **options):
        with transaction.atomic():
            self._update_site_settings()
            self._load_content_pages()
            self._load_our_story()
            self._load_core_values()
            self._ensure_home_sections()
            self._align_program_tracks_via_taxonomy()
            self._load_official_programs()
            self._load_keep_her_in_school_campaign()
            self._load_kari_partner()
            self._clean_demo_data()
            self._seed_alumni_support_content()
            AuditLog.log(
                'BOHN_CONTENT_DRAFT_LOADED',
                details=(
                    'Loaded Beacons of Hope Network Website Content Draft into editable models '
                    '(Vision, Mission, Who We Are, About Us, Our Story, Where We Work, What We Do, '
                    'Our Beneficiaries, 7 Core Values, 5 Programmes, 6 Program Tracks, Keep Her in School '
                    'campaign, KARI partner, and Alumni 90-day support resources).'
                ),
            )
        self.stdout.write(self.style.SUCCESS('BoHN Website Content Draft loaded successfully.'))

    def _update_site_settings(self):
        setting = SiteSetting.get_solo(use_cache=False)
        setting.site_name = 'Beacons of Hope Network'
        setting.tagline = 'A community-rooted network lighting the way for young people.'
        setting.footer_text = (
            'Beacons of Hope Network (BoHN) is a registered charity community-based organisation '
            '(CBO) in Kisii County, Kenya equipping orphans and vulnerable youth aged 17 to 24 '
            'with practical digital and agricultural skills, mentorship and real income opportunities.'
        )
        setting.seo_meta_title = 'Beacons of Hope Network — Youth Digital Skills & Hydroponics in Kisii County'
        setting.seo_meta_description = (
            'Beacons of Hope Network (BoHN) is a registered CBO in Kisii County, Kenya equipping '
            'orphans and vulnerable youth aged 17 to 24 with practical digital skills, low-cost '
            'hydroponic farming, mentorship and lasting livelihoods.'
        )
        # Preserve any already-filled contact/location details; never invent first_cohort_locations
        if (setting.contact_address or '').strip() == 'Hospital Road, Opp. Kisii Central Library, Kisii County, Kenya':
            setting.contact_address = 'Kisii County, Kenya'
        setting.save()
        self.stdout.write('  - Updated SiteSetting branding, tagline, footer and SEO copy.')

    def _load_content_pages(self):
        for spec in CONTENT_PAGES_SPEC:
            ContentPage.objects.update_or_create(
                slug=spec['slug'],
                defaults={
                    'title': spec['title'],
                    'subtitle': spec['subtitle'],
                    'content': sanitize_rich_text(spec['content']),
                    'meta_description': spec['meta_description'],
                    'display_order': spec['display_order'],
                },
            )
        self.stdout.write(f'  - Loaded {len(CONTENT_PAGES_SPEC)} editable ContentPage sections.')

    def _load_our_story(self):
        story_page = OurStoryPage.get_solo()
        story_page.title = 'Our Story'
        story_page.subtitle = 'Born from a desire to give back.'
        story_page.founder_name = 'Evans Mosima'
        story_page.founder_role = 'Founder'
        story_page.story_content = sanitize_rich_text(
            '<p>Beacons of Hope Network began as one educator’s way of giving back. Our founder, '
            'Evans Mosima, is a teacher, school administrator and programme manager who has spent '
            'his career alongside young people, including vulnerable youth in Nairobi’s informal '
            'settlements, orphaned children and persons with disabilities.</p>'
            '<p>Again and again he saw talented young people held back, not by lack of ability but '
            'by lack of opportunity: no training, no equipment, no one to open the first door. '
            'Many in Kisii County were finishing school, or leaving it early, with nowhere to go next.</p>'
            '<p>So he started a network built on a simple idea: if young people are given practical '
            'skills, a mentor and a real chance to earn, they can light the way for others. Today '
            'that idea shapes everything we do, from our free Digital Lab to our hydroponics '
            'partnership with KARI, and our graduates are already designed to become the mentors of tomorrow.</p>'
        )
        story_page.closing_line = 'Every beacon we light helps others find their way.'
        story_page.meta_description = (
            'The story of Beacons of Hope Network and founder Evans Mosima — lighting the way '
            'for vulnerable young people in Kisii County.'
        )
        # Keep founding_year, featured_quote, featured_quote_author, timeline_items untouched if admin already filled them (empty by default!)
        story_page.save()
        self.stdout.write('  - Updated OurStoryPage singleton (founder: Evans Mosima; placeholders left blank).')

    def _load_core_values(self):
        for order, title, desc, icon in CORE_VALUES_SPEC:
            CoreValue.objects.update_or_create(
                title=title,
                defaults={
                    'description': desc,
                    'icon': icon,
                    'order': order,
                    'is_active': True,
                },
            )
        self.stdout.write(f'  - Loaded {len(CORE_VALUES_SPEC)} Core Values.')

    def _ensure_home_sections(self):
        HomeSection.objects.update_or_create(
            section_key='core_values',
            defaults={'name': 'Core Values Grid', 'order': 2, 'is_visible': True},
        )
        # Keep clean ordering while preserving existing visibility flags
        order_map = {
            'about': 1,
            'core_values': 2,
            'programs': 3,
            'stats': 4,
            'gallery': 5,
            'news': 6,
            'testimonials': 7,
            'team': 8,
            'partners': 9,
            'cta': 10,
        }
        for key, ord_val in order_map.items():
            HomeSection.objects.filter(section_key=key).update(order=ord_val)
        HomeSection.invalidate_visibility_cache()
        self.stdout.write('  - Synced HomeSection entries including Core Values Grid.')

    def _align_program_tracks_via_taxonomy(self):
        """
        Rename existing seeded program_track TypedOptions through core.taxonomy tools so all
        linked Program records remain intact and old slug redirects are recorded cleanly.
        """
        rename_map = {
            'Youth Digital Skills & Software Apprenticeship': 'Data & AI Analytics',
            'Climate-Smart Agriculture & Hydroponics Incubator': 'Hydroponics',
            'General and Basic Hands on Skills': 'Creative Media & Design',
        }
        for old_name, new_name in rename_map.items():
            old_opt = TypedOption.objects.filter(
                scope=TypedOption.SCOPE_PROGRAM_TRACK,
                name__iexact=old_name,
                is_deleted=False,
            ).first()
            target_exists = TypedOption.objects.filter(
                scope=TypedOption.SCOPE_PROGRAM_TRACK,
                name__iexact=new_name,
                is_deleted=False,
            ).first()
            if old_opt and not target_exists:
                rename_typed_option(old_opt, new_name, actor=None)
                self.stdout.write(f'  - Renamed track via taxonomy: "{old_name}" -> "{new_name}"')

        for track_name, disp_order in OFFICIAL_TRACKS_ORDER:
            existing = TypedOption.objects.filter(
                scope=TypedOption.SCOPE_PROGRAM_TRACK,
                name__iexact=track_name,
                is_deleted=False,
            ).first()
            if not existing:
                existing, _ = create_typed_option(
                    TypedOption.SCOPE_PROGRAM_TRACK,
                    track_name,
                    actor=None,
                )
                if existing.display_order != disp_order:
                    existing.display_order = disp_order
                    existing.save(update_fields=['display_order', 'updated_at'])
                self.stdout.write(f'  - Created track via taxonomy: "{track_name}"')
            else:
                if existing.display_order != disp_order or not existing.is_active:
                    existing.display_order = disp_order
                    existing.is_active = True
                    existing.save(update_fields=['display_order', 'is_active', 'updated_at'])

        # Merge any leftover seeded non-matching program tracks into Hydroponics (e.g. Agri-Business & Green Micro-Enterprise)
        hydro_opt = TypedOption.objects.filter(
            scope=TypedOption.SCOPE_PROGRAM_TRACK,
            name__iexact='Hydroponics',
            is_deleted=False,
        ).first()
        official_lowers = {name.lower() for name, _ in OFFICIAL_TRACKS_ORDER}
        if hydro_opt:
            for extra_opt in list(
                TypedOption.objects.filter(scope=TypedOption.SCOPE_PROGRAM_TRACK, is_deleted=False)
            ):
                if extra_opt.name.strip().lower() not in official_lowers and extra_opt.pk != hydro_opt.pk:
                    merge_typed_options(extra_opt, hydro_opt, actor=None)
                    self.stdout.write(f'  - Merged legacy track via taxonomy: "{extra_opt.name}" -> "{hydro_opt.name}"')

        invalidate_scope_suggestions_cache(TypedOption.SCOPE_PROGRAM_TRACK)

    def _load_official_programs(self):
        official_slugs = {spec['slug'] for spec in OFFICIAL_PROGRAMS_SPEC}
        # Unpublish legacy seeded/demo programs and clear fake placement rates WITHOUT deleting any rows
        for legacy in Program.objects.exclude(slug__in=official_slugs):
            changed = []
            if legacy.is_active:
                legacy.is_active = False
                changed.append('is_active')
            if legacy.show_on_home:
                legacy.show_on_home = False
                changed.append('show_on_home')
            if legacy.placement_rate:
                legacy.placement_rate = ''
                changed.append('placement_rate')
            if changed:
                legacy.save(update_fields=changed + ['updated_at'])

        for spec in OFFICIAL_PROGRAMS_SPEC:
            Program.objects.update_or_create(
                slug=spec['slug'],
                defaults={
                    'title': spec['title'],
                    'track': spec['track'],
                    'additional_tracks': spec['additional_tracks'],
                    'tagline': spec['tagline'],
                    'summary': sanitize_rich_text(spec['summary']),
                    'curriculum_pathways': spec['curriculum_pathways'],
                    'objectives': spec['objectives'],
                    'outcomes_achieved': spec['outcomes_achieved'],
                    'location': spec['location'],
                    'duration': spec['duration'],
                    'placement_rate': spec['placement_rate'],
                    'tuition_status': spec['tuition_status'],
                    'icon_name': spec['icon_name'],
                    'badge_color': spec['badge_color'],
                    'order': spec['order'],
                    'is_active': True,
                    'show_on_home': True,
                },
            )
        self.stdout.write(f'  - Loaded {len(OFFICIAL_PROGRAMS_SPEC)} official BoHN Programmes.')

    def _load_keep_her_in_school_campaign(self):
        FundraisingCampaign.objects.update_or_create(
            slug='keep-her-in-school',
            defaults={
                'title': 'Keep Her in School',
                'description': (
                    'We believe a young person can only thrive when they are well and in school. '
                    'Our Keep Her in School initiative works with partners to support girls in '
                    'Kisii County through mentorship and access to sanitary pads.'
                ),
                'is_active': True,
                'order': 1,
            },
        )
        self.stdout.write('  - Loaded "Keep Her in School" FundraisingCampaign (title & description only).')

    def _load_kari_partner(self):
        # Ensure Academic & Research Partner typed option is active
        tier_val = 'Academic & Research Partner'
        if not TypedOption.objects.filter(
            scope=TypedOption.SCOPE_PARTNER_TIER,
            name__iexact=tier_val,
            is_deleted=False,
        ).exists():
            create_typed_option(TypedOption.SCOPE_PARTNER_TIER, tier_val, actor=None)

        kari, created = PartnerOrganization.objects.get_or_create(
            name='Kisii Agriculture and Research Institute (KARI)',
            defaults={
                'tier': tier_val,
                'website_url': '',
                'description': (
                    'Institutional partner providing short technical training and live practicals '
                    'in low-cost hydroponic farming for young people in Kisii County.'
                ),
                'order': 1,
                'is_active': True,
            },
        )
        if not created:
            kari.tier = tier_val
            kari.is_active = True
            if not kari.description:
                kari.description = (
                    'Institutional partner providing short technical training and live practicals '
                    'in low-cost hydroponic farming for young people in Kisii County.'
                )
            kari.order = 1
            kari.save(update_fields=['tier', 'is_active', 'description', 'order'])
        # Deactivate obviously fake example.org demo partner without deleting it
        PartnerOrganization.objects.filter(website_url__icontains='example.org').update(is_active=False)
        self.stdout.write('  - Loaded Kisii Agriculture and Research Institute (KARI) partner (no invented logo/URL).')

    def _clean_demo_data(self):
        # Deactivate fake seeded ImpactStats (do not delete historical rows)
        fake_stat_labels = [
            'Youth & Women Graduated',
            'Active Community Workshops',
            'Micro-Enterprises Launched',
            'Community Mentors & Partners',
            'certicified graduates',
            'hands on skill',
        ]
        ImpactStat.objects.filter(label__in=fake_stat_labels).update(is_active=False)

        # Deactivate demo Testimonials referencing unrelated trades
        Testimonial.objects.filter(
            author_name__in=['Faith Kemunto', 'Dennis Omwega']
        ).update(is_active=False)

        # Deactivate demo TeamMembers that contradicted founder Evans Mosima
        TeamMember.objects.filter(
            name__in=['Dr. Beatrice Nyanchama', 'Erick Mogaka']
        ).update(is_active=False)

        # Move unrelated English/US demo stories (e.g. "Forty Meals on Maple Street") to draft
        demo_story_titles = [
            'Forty Meals on Maple Street',
            'Learning to Read at Sixty-Two',
            'The Night Shift Angels',
            'From Setback to Startup',
            'The Garden That Grew Back',
        ]
        Story.objects.filter(title__in=demo_story_titles).update(status=Story.STATUS_DRAFT)

        # Update seeded demo FAQs to reflect BoHN official copy
        faq_updates = {
            'How do I enroll in the vocational cohorts?': (
                'How do I apply for Beacons of Hope Network programmes?',
                '<p>Young people aged 17 to 24 in Kisii County can apply online through our Student / Trainee application form or be referred through churches, schools, the chief’s office, community health promoters or social workers.</p>',
            ),
            'Are programs tuition-free for vulnerable youth?': (
                'Are the Digital Lab and Hydroponics programmes free?',
                '<p>Yes. Our Digital Lab learning stations and Hydroponics Livelihoods training in partnership with KARI are free for eligible young people aged 17 to 24 in Kisii County.</p>',
            ),
            'How can organizations partner with Beacons of Hope?': (
                'How can churches, schools, businesses or institutions partner with BoHN?',
                '<p>We work hand in hand with churches, schools, chiefs, institutions and local businesses. Visit our Partnerships page to submit a collaboration or equipment proposal.</p>',
            ),
        }
        for old_q, (new_q, new_a) in faq_updates.items():
            FAQ.objects.filter(question=old_q).update(question=new_q, answer=sanitize_rich_text(new_a))
        self.stdout.write('  - Deactivated fake seeded stats/testimonials/demo team/demo stories and refreshed FAQs.')

    def _seed_alumni_support_content(self):
        MemberAnnouncement.objects.get_or_create(
            title='Welcome to Your 90-Day After-Training Support',
            audience=MemberAnnouncement.AUDIENCE_ALUMNI,
            defaults={
                'summary': 'Career clinics, mentorship, shared job and freelance opportunities, and one-year follow-up for BoHN graduates.',
                'content': sanitize_rich_text(
                    '<p>Congratulations on graduating from Beacons of Hope Network! For your first '
                    '<strong>90 days after graduation</strong>, you have access to:</p>'
                    '<ul>'
                    '<li><strong>Career clinics and mentorship:</strong> practical coaching on client work, freelancing and employment.</li>'
                    '<li><strong>Shared job and freelance opportunities:</strong> regular leads shared through our common graduate WhatsApp group and this Alumni portal.</li>'
                    '<li><strong>Digital Collective &amp; Peer Mentorship:</strong> opportunities to bid for digital contracts together or return as a peer mentor for the next cohort.</li>'
                    '<li><strong>Follow-up and one-year evaluation:</strong> we check in on your income, clients and employment, and evaluate our results after one year with honest feedback on what is working and what is not.</li>'
                    '</ul>'
                ),
                'category': 'programs',
                'importance': MemberAnnouncement.IMPORTANCE_IMPORTANT,
                'is_pinned': True,
                'is_published': True,
            },
        )
        MemberResource.objects.get_or_create(
            title='90-Day After-Training Support & 60-Day Action Plan Guide',
            audience=MemberAnnouncement.AUDIENCE_ALUMNI,
            defaults={
                'description': 'Checklist for graduates covering your online portfolio, case study, service statement, 60-day action plan, career clinics and peer mentorship.',
                'category': 'guide',
                'body': sanitize_rich_text(
                    '<h3>Your Post-Graduation Checklist</h3>'
                    '<ul>'
                    '<li>Keep your online portfolio, client case study and service statement updated.</li>'
                    '<li>Review your personal 60-day action plan for employment, freelancing or home-based hydroponics income each week.</li>'
                    '<li>Join the scheduled 90-day career clinics and stay active in the graduate WhatsApp group for shared opportunities.</li>'
                    '<li>Interested in guiding the next cohort? Ask your coordinator about becoming a Peer Mentor or joining the Digital Collective.</li>'
                    '</ul>'
                ),
                'is_published': True,
            },
        )
        self.stdout.write('  - Seeded editable Alumni 90-day after-training announcement & resource.')

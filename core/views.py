from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.models import User
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse_lazy
from django.views import View
from django.views.generic import CreateView, DetailView, ListView, TemplateView

from core.models import (
    AuditLog,
    Category,
    ContentPage,
    CoreValue,
    FAQ,
    HeroSlide,
    HomeSection,
    ImpactStat,
    NavigationGroup,
    NewsEvent,
    OurStoryPage,
    PartnerLogo,
    SiteSetting,
    Story,
    StorySubmission,
    TeamMember,
    Testimonial,
)
from gallery.models import Album
from notifications.models import AdminNotification, ContactMessage
from .forms import StorySubmissionForm


class HomeView(TemplateView):
    """Modern homepage integrating admin-controlled slides, sections, and counters."""

    template_name = 'pages/home.html'

    def get_context_data(self, **kwargs):
        from django.db.models import Count, Prefetch, Q
        from django.utils import timezone
        from gallery.models import MediaItem
        from programs.models import Program

        context = super().get_context_data(**kwargs)
        # Hero Slides
        context['hero_slides'] = list(HeroSlide.objects.filter(is_active=True).order_by('order', '-created_at'))

        # Home Sections Configuration (cached outside atomic blocks)
        sections_dict = {k: True for k, _ in HomeSection.SECTION_CHOICES}
        sections_dict.update(HomeSection.get_visibility_map())
        context['sections'] = sections_dict

        # Admin-managed ContentPage sections loaded in a single query
        needed_slugs = ['vision', 'mission', 'who-we-are', 'about', 'where-we-work', 'what-we-do', 'our-beneficiaries']
        pages_by_slug = ContentPage.objects.in_bulk(needed_slugs, field_name='slug')
        context['content_sections'] = {
            'vision': pages_by_slug.get('vision'),
            'mission': pages_by_slug.get('mission'),
            'who_we_are': pages_by_slug.get('who-we-are'),
            'about': pages_by_slug.get('about'),
            'where_we_work': pages_by_slug.get('where-we-work'),
            'what_we_do': pages_by_slug.get('what-we-do'),
            'our_beneficiaries': pages_by_slug.get('our-beneficiaries'),
        }
        context['our_story_page'] = OurStoryPage.get_solo()

        # Managed Core Values Grid
        context['core_values'] = (
            list(CoreValue.objects.filter(is_active=True).order_by('order', 'title'))
            if sections_dict.get('core_values', True)
            else []
        )

        # Active & Published Programs for the Home Page (only when enabled)
        context['home_programs'] = (
            list(Program.objects.filter(is_active=True, show_on_home=True).order_by('order', 'title')[:6])
            if sections_dict.get('programs')
            else []
        )

        # Active Fundraising Campaigns (title & description only — no invented targets)
        from donations.models import FundraisingCampaign
        context['fundraising_campaigns'] = list(
            FundraisingCampaign.objects.filter(is_active=True).order_by('order', 'title')[:3]
        )

        # Real-Data-Only Stats (admin-verified ImpactStat rows OR live DB counts; never fake numbers)
        if sections_dict.get('stats'):
            active_custom_stats = list(ImpactStat.objects.filter(is_active=True).order_by('order'))
            if active_custom_stats:
                context['impact_stats'] = active_custom_stats
                context['live_platform_stats'] = []
            else:
                from core.models import TypedOption
                from partnerships.models import PartnerOrganization
                from admissions.models import TraineeApplication
                live_stats = []
                prog_cnt = Program.objects.filter(is_active=True).count()
                if prog_cnt:
                    live_stats.append({'number': prog_cnt, 'suffix': '', 'label': 'Core Programmes', 'icon': 'compass'})
                track_cnt = TypedOption.objects.filter(
                    scope=TypedOption.SCOPE_PROGRAM_TRACK, is_active=True, is_deleted=False
                ).count()
                if track_cnt:
                    live_stats.append({'number': track_cnt, 'suffix': '', 'label': 'Skills Training Tracks', 'icon': 'laptop'})
                partner_cnt = PartnerOrganization.objects.filter(is_active=True).count()
                if partner_cnt:
                    live_stats.append({'number': partner_cnt, 'suffix': '', 'label': 'Community & Institutional Partners', 'icon': 'handshake'})
                grad_cnt = TraineeApplication.objects.filter(
                    status__in=[TraineeApplication.STATUS_COMPLETED, TraineeApplication.STATUS_ALUMNI],
                    is_deleted=False,
                ).count()
                if grad_cnt:
                    live_stats.append({'number': grad_cnt, 'suffix': '', 'label': 'Graduates & Alumni', 'icon': 'graduation-cap'})
                else:
                    val_cnt = CoreValue.objects.filter(is_active=True).count()
                    if val_cnt:
                        live_stats.append({'number': val_cnt, 'suffix': '', 'label': 'Guiding Core Values', 'icon': 'heart'})
                context['impact_stats'] = []
                context['live_platform_stats'] = live_stats
        else:
            context['impact_stats'] = []
            context['live_platform_stats'] = []

        context['testimonials'] = (
            list(Testimonial.objects.filter(is_active=True).order_by('order'))
            if sections_dict.get('testimonials')
            else []
        )
        context['team_members'] = (
            list(TeamMember.objects.filter(is_active=True).order_by('order'))
            if sections_dict.get('team')
            else []
        )
        context['partner_logos'] = (
            list(PartnerLogo.objects.filter(is_active=True).order_by('order'))
            if sections_dict.get('partners')
            else []
        )
        from partnerships.models import PartnerOrganization
        context['home_partners'] = (
            list(PartnerOrganization.objects.filter(is_active=True).order_by('order', 'name')[:6])
            if sections_dict.get('partners')
            else []
        )
        context['faqs'] = []

        # Gallery highlights (zero N+1 via annotation + filtered Prefetch)
        if sections_dict.get('gallery'):
            visible_photos = MediaItem.objects.filter(
                is_hidden=False, media_type=MediaItem.TYPE_PHOTO
            ).order_by('order', 'id')
            context['gallery_albums'] = list(
                Album.objects.annotate(visible_media_count=Count('items', filter=Q(items__is_hidden=False)))
                .prefetch_related(Prefetch('items', queryset=visible_photos))
                .order_by('order', '-date')[:4]
            )
        else:
            context['gallery_albums'] = []

        # Stories (only published or scheduled stories whose time has arrived)
        if sections_dict.get('news'):
            now = timezone.now()
            stories = Story.objects.select_related('category', 'program').filter(
                Q(status=Story.STATUS_PUBLISHED) | Q(status=Story.STATUS_SCHEDULED, scheduled_at__lte=now)
            )
            featured = list(stories.filter(is_featured=True)[:3])
            if not featured:
                featured = list(stories[:3])
            context['featured_stories'] = featured
            context['latest_stories'] = featured
        else:
            context['featured_stories'] = []
            context['latest_stories'] = []
        return context


class AboutView(TemplateView):
    template_name = 'pages/about.html'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        needed_slugs = ['vision', 'mission', 'who-we-are', 'about', 'where-we-work', 'our-beneficiaries']
        pages_by_slug = ContentPage.objects.in_bulk(needed_slugs, field_name='slug')
        context['content_page'] = pages_by_slug.get('about')
        context['content_sections'] = {
            'vision': pages_by_slug.get('vision'),
            'mission': pages_by_slug.get('mission'),
            'who_we_are': pages_by_slug.get('who-we-are'),
            'about': pages_by_slug.get('about'),
            'where_we_work': pages_by_slug.get('where-we-work'),
            'our_beneficiaries': pages_by_slug.get('our-beneficiaries'),
        }
        context['core_values'] = list(CoreValue.objects.filter(is_active=True).order_by('order', 'title'))
        context['our_story_page'] = OurStoryPage.get_solo()
        context['team_members'] = list(TeamMember.objects.filter(is_active=True).order_by('order'))
        context['impact_stats'] = list(ImpactStat.objects.filter(is_active=True).order_by('order'))
        return context


class OurStoryView(TemplateView):
    """Editable Our Story page featuring founder section, quote block, and timeline."""

    template_name = 'pages/our_story.html'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['story_page'] = OurStoryPage.get_solo()
        context['content_page'] = ContentPage.objects.filter(slug='our-story').first()
        return context


class ProgramsView(TemplateView):
    template_name = 'pages/programs.html'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        page = ContentPage.objects.filter(slug='programs').first()
        context['content_page'] = page
        return context


class GalleryView(View):
    """Redirect to official modular gallery app."""

    def get(self, request):
        return redirect('gallery:index')


class NewsView(ListView):
    model = Story
    template_name = 'pages/news.html'
    context_object_name = 'stories'
    paginate_by = 9

    def get(self, request, *args, **kwargs):
        from core.models import TypedOption
        from core.taxonomy import resolve_redirect_slug_for_scope
        raw_cat = (request.GET.get('category') or '').strip()
        if raw_cat and raw_cat.lower() != 'all':
            new_slug = resolve_redirect_slug_for_scope(TypedOption.SCOPE_STORY_CATEGORY, raw_cat)
            if new_slug and new_slug != raw_cat:
                params = request.GET.copy()
                params['category'] = new_slug
                return redirect(f'{request.path}?{params.urlencode()}')
        return super().get(request, *args, **kwargs)

    def get_queryset(self):
        from django.db.models import Q
        from django.utils import timezone
        from core.models import TypedOption
        from core.taxonomy import resolve_filter_values
        now = timezone.now()
        queryset = Story.objects.select_related('category', 'program').filter(
            Q(status=Story.STATUS_PUBLISHED) | Q(status=Story.STATUS_SCHEDULED, scheduled_at__lte=now)
        )
        category_slug = (self.request.GET.get('category') or '').strip()
        if category_slug and category_slug.lower() != 'all':
            candidates = resolve_filter_values(TypedOption.SCOPE_STORY_CATEGORY, category_slug)
            q_cat = Q(category__slug__iexact=category_slug)
            for cand in candidates:
                q_cat |= Q(category__name__iexact=cand)
            queryset = queryset.filter(q_cat)
        query = self.request.GET.get('q')
        if query:
            queryset = queryset.filter(title__icontains=query)
        return queryset

    def get_context_data(self, **kwargs):
        from core.taxonomy import get_active_story_categories_ordered
        context = super().get_context_data(**kwargs)
        context['categories'] = get_active_story_categories_ordered(only_with_published_stories=True)
        context['active_category'] = self.request.GET.get('category', '')
        context['news_events'] = NewsEvent.objects.filter(status='published').order_by('-published_at')[:5]
        return context


class ContactView(View):
    template_name = 'pages/contact.html'

    def get(self, request):
        return render(request, self.template_name)

    def post(self, request):
        # Honeypot spam trap: bots autofill hidden fields
        if request.POST.get('website_url_hp'):
            messages.success(request, "Thank you! Your message has been received. Our team will get back to you shortly.")
            return redirect('contact')

        name = request.POST.get('name', '').strip()
        email = request.POST.get('email', '').strip()
        phone = request.POST.get('phone', '').strip()
        subject = request.POST.get('subject', '').strip() or 'General Community Inquiry'
        message_text = request.POST.get('message', '').strip()

        if name and email and message_text:
            from accounts.services import route_submission
            result = route_submission(
                {
                    'name': name,
                    'email': email,
                    'phone': phone,
                    'subject': subject,
                    'message': message_text,
                    'ip_address': request.META.get('REMOTE_ADDR'),
                },
                'enquiry',
                request=request,
                async_email=True,
            )
            msg = result['record']
            if result.get('duplicate'):
                messages.info(request, result['message'])
            else:
                messages.success(
                    request,
                    f"Thank you, {name}! Your message regarding '{subject}' has been received (Reference: {msg.reference_no}). Our team will get back to you shortly.",
                )
        else:
            messages.error(request, "Please fill out all required fields before sending.")

        return redirect('contact')


class NewsletterSubscribeView(View):
    """Public newsletter subscription endpoint supporting standard form posts and AJAX."""

    def post(self, request):
        from mailer.models import NewsletterSubscriber

        # Honeypot spam trap
        if request.POST.get('company_hp'):
            if request.headers.get('x-requested-with') == 'XMLHttpRequest':
                return JsonResponse({'status': 'success', 'message': 'Subscribed successfully!'})
            messages.success(request, "Thank you for subscribing to our community newsletter!")
            return redirect(request.META.get('HTTP_REFERER', 'home'))

        email = request.POST.get('email', '').strip().lower()
        name = request.POST.get('name', '').strip()

        if email and '@' in email and '.' in email:
            sub, created = NewsletterSubscriber.objects.get_or_create(
                email=email,
                defaults={'name': name, 'ip_address': request.META.get('REMOTE_ADDR')},
            )
            if not created and not sub.is_active:
                sub.is_active = True
                sub.save(update_fields=['is_active'])

            if request.headers.get('x-requested-with') == 'XMLHttpRequest':
                return JsonResponse({'status': 'success', 'message': 'Welcome to the Beacons of Hope newsletter!'})
            messages.success(request, "Welcome to the Beacons of Hope newsletter! You will receive our monthly community updates.")
        else:
            if request.headers.get('x-requested-with') == 'XMLHttpRequest':
                return JsonResponse({'status': 'error', 'message': 'Please provide a valid email address.'}, status=400)
            messages.error(request, "Please enter a valid email address.")

        return redirect(request.META.get('HTTP_REFERER', 'home'))


class StoryListView(NewsView):
    """Alias for backwards-compatibility."""
    pass


class StoryDetailView(DetailView):
    model = Story
    template_name = 'core/story_detail.html'
    context_object_name = 'story'

    def get_queryset(self):
        qs = Story.objects.select_related('category', 'program')
        user = getattr(self.request, 'user', None)
        if user and user.is_authenticated and (user.is_staff or user.is_superuser):
            return qs
        from django.db.models import Q
        from django.utils import timezone
        now = timezone.now()
        return qs.filter(
            Q(status=Story.STATUS_PUBLISHED) | Q(status=Story.STATUS_SCHEDULED, scheduled_at__lte=now)
        )


class StorySubmitView(CreateView):
    model = StorySubmission
    form_class = StorySubmissionForm
    template_name = 'core/story_submit.html'
    success_url = reverse_lazy('story_submit')

    def form_valid(self, form):
        response = super().form_valid(form)
        messages.success(
            self.request,
            'Thank you for sharing your story! Our team will review it and, once approved, '
            'it will appear on the site.',
        )
        return response


def stop_impersonating_view(request):
    """Restore the original superuser session from an active impersonation."""
    impersonator_id = request.session.pop('impersonator_id', None)
    if impersonator_id:
        try:
            admin_user = User.objects.get(pk=impersonator_id, is_superuser=True)
            login(request, admin_user)
            messages.info(request, "You have exited user impersonation and returned to your Super Admin account.")
        except User.DoesNotExist:
            pass
    return redirect('dashboard:users')


class GroupLandingView(TemplateView):
    """
    Modern section landing page for any active NavigationGroup (e.g. /who-we-are/,
    /what-we-do/, /our-impact/, /get-involved/, /transparency/, or admin-created groups).
    """

    template_name = 'pages/group_landing.html'
    group_slug = ''

    def get(self, request, *args, **kwargs):
        from django.http import Http404
        from core.navigation import get_raw_navigation_tree, is_visible_to_user

        slug = kwargs.get('group_slug') or self.group_slug
        tree = get_raw_navigation_tree()
        matched = next((g for g in tree if g['slug'] == slug), None)
        if not matched or not matched.get('has_landing_page'):
            raise Http404('Section not found.')
        if not is_visible_to_user(matched.get('audience', NavigationGroup.AUDIENCE_PUBLIC), request.user):
            raise Http404('Section not found.')

        self._group_data = {
            **matched,
            'visible_cards': [
                it for it in matched['items']
                if is_visible_to_user(it.get('audience', NavigationGroup.AUDIENCE_PUBLIC), request.user)
            ],
        }
        return super().get(request, *args, **kwargs)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['group'] = self._group_data
        return context


class LeadershipView(TemplateView):
    """
    Dedicated Leadership & Team page grouped into:
    Founder, Board & Governance, Management, Program Staff, and Mentors & Volunteers.
    Uses real TeamMember records + Founder from OurStoryPage; empty sections stay hidden.
    """

    template_name = 'pages/leadership.html'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        members = list(TeamMember.objects.filter(is_active=True).order_by('order', 'name'))
        story_page = OurStoryPage.get_solo()

        grouped: dict[str, list[dict]] = {code: [] for code, _ in TeamMember.SECTION_CHOICES}
        for m in members:
            sec = m.section if m.section in grouped else TeamMember.SECTION_PROGRAM_STAFF
            grouped[sec].append({
                'name': m.name,
                'role': m.role,
                'bio': m.bio,
                'photo_url': m.display_photo_url,
                'focal_point': m.safe_focal_point,
                'focal_class': m.focal_point_class,
                'email': m.email,
                'linkedin_url': m.linkedin_url,
                'twitter_url': m.twitter_url,
                'is_story_founder': False,
            })

        # Surface real Founder from OurStoryPage if no active Founder row was added to TeamMember yet
        if not grouped[TeamMember.SECTION_FOUNDER] and story_page and story_page.founder_name:
            founder_photo_url = ''
            try:
                if story_page.founder_photo and story_page.founder_photo.name:
                    founder_photo_url = story_page.founder_photo.url
            except Exception:
                founder_photo_url = ''
            grouped[TeamMember.SECTION_FOUNDER].append({
                'name': story_page.founder_name,
                'role': story_page.founder_role or 'Founder',
                'bio': story_page.subtitle or '',
                'photo_url': founder_photo_url,
                'focal_point': 'center 20%',
                'focal_class': 'object-[center_20%]',
                'email': '',
                'linkedin_url': '',
                'twitter_url': '',
                'is_story_founder': True,
            })

        section_meta = {
            TeamMember.SECTION_FOUNDER: ('Founder', 'The vision and roots behind Beacons of Hope Network.', 'sparkles'),
            TeamMember.SECTION_BOARD: ('Board & Governance', 'Oversight, stewardship and strategic accountability.', 'shield-check'),
            TeamMember.SECTION_MANAGEMENT: ('Management', 'Day-to-day leadership coordinating programmes and operations.', 'briefcase'),
            TeamMember.SECTION_PROGRAM_STAFF: ('Program Staff', 'Trainers and coordinators equipping young people across Kisii County.', 'users'),
            TeamMember.SECTION_MENTORS_VOLUNTEERS: ('Mentors & Volunteers', 'Practitioners walking alongside trainees with real-world guidance.', 'heart-handshake'),
        }

        sections = []
        for code, label in TeamMember.SECTION_CHOICES:
            people = grouped.get(code) or []
            if not people:
                continue  # Never display empty sections publicly
            title, subtitle, icon = section_meta.get(code, (label, '', 'users'))
            sections.append({
                'code': code,
                'title': title,
                'subtitle': subtitle,
                'icon': icon,
                'members': people,
            })

        context['leadership_sections'] = sections
        context['story_page'] = story_page
        return context


class FAQView(TemplateView):
    """Public Frequently Asked Questions page surfacing active dashboard-managed FAQs."""

    template_name = 'pages/faqs.html'

    def get_context_data(self, **kwargs):
        from collections import OrderedDict
        context = super().get_context_data(**kwargs)
        faqs = list(FAQ.objects.filter(is_active=True).order_by('category', 'order', 'id'))
        by_category: OrderedDict[str, list[FAQ]] = OrderedDict()
        for item in faqs:
            cat = (item.category or 'General').strip() or 'General'
            by_category.setdefault(cat, []).append(item)
        context['faq_groups'] = list(by_category.items())
        context['total_faqs'] = len(faqs)
        return context


class LegalPageView(TemplateView):
    """Public Privacy Policy & Terms of Service view backed by editable ContentPage records."""

    template_name = 'pages/legal_page.html'
    page_slug = 'privacy'
    fallback_title = 'Privacy Policy'
    fallback_description = 'How Beacons of Hope Network handles personal information and community privacy.'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        slug = kwargs.get('page_slug') or self.page_slug
        page = ContentPage.objects.filter(slug=slug).first()
        context['content_page'] = page
        context['page_title'] = page.title if page else self.fallback_title
        context['page_meta_description'] = (
            page.meta_description if (page and page.meta_description) else self.fallback_description
        )
        return context


class SiteSearchView(TemplateView):
    """Lightweight site-wide search across pages, programmes, published stories, and FAQs."""

    template_name = 'pages/search.html'

    def get_context_data(self, **kwargs):
        from django.db.models import Q
        from django.utils import timezone
        from core.navigation import get_raw_navigation_tree, is_visible_to_user
        from programs.models import Program

        context = super().get_context_data(**kwargs)
        q = (self.request.GET.get('q') or '').strip()[:120]
        context['query'] = q

        matched_pages = []
        matched_programs = []
        matched_stories = []
        matched_faqs = []

        if q:
            q_lower = q.lower()
            seen_urls = set()
            for g in get_raw_navigation_tree():
                if not is_visible_to_user(g.get('audience', 'public'), self.request.user):
                    continue
                for it in g.get('items', []):
                    if not is_visible_to_user(it.get('audience', 'public'), self.request.user):
                        continue
                    hay = f"{g['title']} {it['label']} {it['description']}".lower()
                    if q_lower in hay and it['url'] not in seen_urls:
                        seen_urls.add(it['url'])
                        matched_pages.append({
                            'title': it['label'],
                            'group': g['title'],
                            'description': it['description'],
                            'url': it['url'],
                            'icon': it['icon'],
                        })

            matched_programs = list(
                Program.objects.filter(is_active=True)
                .filter(
                    Q(title__icontains=q)
                    | Q(tagline__icontains=q)
                    | Q(summary__icontains=q)
                    | Q(track__icontains=q)
                )
                .order_by('order', 'title')[:12]
            )

            now = timezone.now()
            matched_stories = list(
                Story.objects.select_related('category')
                .filter(Q(status=Story.STATUS_PUBLISHED) | Q(status=Story.STATUS_SCHEDULED, scheduled_at__lte=now))
                .filter(Q(title__icontains=q) | Q(summary__icontains=q) | Q(content__icontains=q))
                .order_by('-published_date')[:12]
            )

            matched_faqs = list(
                FAQ.objects.filter(is_active=True)
                .filter(Q(question__icontains=q) | Q(answer__icontains=q) | Q(category__icontains=q))
                .order_by('order', 'id')[:12]
            )

        context['matched_pages'] = matched_pages
        context['matched_programs'] = matched_programs
        context['matched_stories'] = matched_stories
        context['matched_faqs'] = matched_faqs
        context['total_results'] = (
            len(matched_pages) + len(matched_programs) + len(matched_stories) + len(matched_faqs)
        )
        return context

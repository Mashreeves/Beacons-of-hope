from django.urls import path
from django.views.generic import RedirectView
from donations.views import DonateView, FinancialTransparencyView
from gallery.views import GalleryListView
from partnerships.views import PartnershipShowcaseView
from programs.views import ProgramListView
from . import sitemaps, views

urlpatterns = [
    path('', views.HomeView.as_view(), name='home'),
    path('sitemap.xml', sitemaps.sitemap_xml_view, name='sitemap'),
    path('search/', views.SiteSearchView.as_view(), name='site_search'),

    # Group landing pages (single source of truth in Menu Manager)
    path('who-we-are/', views.GroupLandingView.as_view(group_slug='who-we-are'), name='group_who_we_are'),
    path('what-we-do/', views.GroupLandingView.as_view(group_slug='what-we-do'), name='group_what_we_do'),
    path('our-impact/', views.GroupLandingView.as_view(group_slug='our-impact'), name='group_our_impact'),
    path('get-involved/', views.GroupLandingView.as_view(group_slug='get-involved'), name='group_get_involved'),
    path('transparency/', views.GroupLandingView.as_view(group_slug='transparency'), name='group_transparency'),
    path('section/<slug:group_slug>/', views.GroupLandingView.as_view(), name='group_landing'),

    # Canonical grouped pages
    path('who-we-are/about/', views.AboutView.as_view(), name='about'),
    path('who-we-are/our-story/', views.OurStoryView.as_view(), name='our_story'),
    path('who-we-are/leadership/', views.LeadershipView.as_view(), name='leadership'),
    path('who-we-are/partners/', PartnershipShowcaseView.as_view(), name='partners'),
    path('what-we-do/programmes/', ProgramListView.as_view(), name='programs'),
    path('what-we-do/faqs/', views.FAQView.as_view(), name='faqs'),
    path('our-impact/gallery/', GalleryListView.as_view(), name='gallery'),
    path('our-impact/stories/', views.NewsView.as_view(), name='news'),
    path('our-impact/stories/', views.NewsView.as_view(), name='story_list'),
    path('our-impact/stories/<slug:slug>/', views.StoryDetailView.as_view(), name='story_detail'),
    path('our-impact/share-story/', views.StorySubmitView.as_view(), name='story_submit'),
    path('get-involved/donate/', DonateView.as_view(), name='donate'),
    path('transparency/reports/', FinancialTransparencyView.as_view(), name='transparency'),
    path(
        'transparency/privacy/',
        views.LegalPageView.as_view(
            page_slug='privacy',
            fallback_title='Privacy Policy',
            fallback_description='How Beacons of Hope Network protects your personal data and community privacy.',
        ),
        name='privacy_policy',
    ),
    path(
        'transparency/terms/',
        views.LegalPageView.as_view(
            page_slug='terms',
            fallback_title='Terms of Service',
            fallback_description='Terms governing use of the Beacons of Hope Network website, applications and member portal.',
        ),
        name='terms_of_service',
    ),
    path('contact/', views.ContactView.as_view(), name='contact'),
    path('newsletter/subscribe/', views.NewsletterSubscribeView.as_view(), name='newsletter_subscribe'),
    path('stop-impersonation/', views.stop_impersonating_view, name='stop_impersonating'),

    # Permanent 301 redirects from all legacy flat URLs (preserving query strings)
    path('about/', RedirectView.as_view(pattern_name='about', permanent=True, query_string=True)),
    path('our-story/', RedirectView.as_view(pattern_name='our_story', permanent=True, query_string=True)),
    path('partners/', RedirectView.as_view(pattern_name='partnerships:list', permanent=True, query_string=True)),
    path('news/', RedirectView.as_view(pattern_name='news', permanent=True, query_string=True)),
    path('stories/', RedirectView.as_view(pattern_name='news', permanent=True, query_string=True)),
    path('stories/<slug:slug>/', RedirectView.as_view(pattern_name='story_detail', permanent=True, query_string=True)),
    path('submit/', RedirectView.as_view(pattern_name='story_submit', permanent=True, query_string=True)),
    path('donate/', RedirectView.as_view(pattern_name='donate', permanent=True, query_string=True)),
]

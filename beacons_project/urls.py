"""
URL configuration for beacons_project project.
"""
from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.http import HttpResponse
from django.shortcuts import render
from django.urls import include, path, re_path
from django.views.generic import RedirectView
from django.views.static import serve


def custom_400(request, exception=None):
    return HttpResponse(
        '<!doctype html><html><head><title>Bad Request (400)</title></head>'
        '<body style="font-family:sans-serif;text-align:center;padding:3rem;">'
        '<h1>400 Bad Request</h1><p>The request could not be processed.</p></body></html>',
        status=400,
    )


def custom_403(request, exception=None):
    return HttpResponse(
        '<!doctype html><html><head><title>Access Denied (403)</title></head>'
        '<body style="font-family:sans-serif;text-align:center;padding:3rem;">'
        '<h1>403 Forbidden</h1><p>You do not have permission to access this resource.</p></body></html>',
        status=403,
    )


def custom_404(request, exception=None):
    try:
        return render(request, '404.html', status=404)
    except Exception:
        return HttpResponse(
            '<!doctype html><html><head><title>Page Not Found (404)</title></head>'
            '<body style="font-family:sans-serif;text-align:center;padding:3rem;">'
            '<h1>404 Page Not Found</h1><p>The requested page could not be found.</p></body></html>',
            status=404,
        )


def custom_500(request):
    try:
        return render(request, '500.html', status=500)
    except Exception:
        return HttpResponse(
            '<!doctype html><html><head><title>Server Error (500)</title></head>'
            '<body style="font-family:sans-serif;text-align:center;padding:3rem;">'
            '<h1>500 Server Error</h1><p>An unexpected error occurred. Please try again later.</p></body></html>',
            status=500,
        )


handler400 = custom_400
handler403 = custom_403
handler404 = custom_404
handler500 = custom_500

urlpatterns = [
    path('admin/', admin.site.urls),
    path('accounts/', include('accounts.urls', namespace='accounts')),
    path('dashboard/', include('dashboard.urls', namespace='dashboard')),
    path('notifications/', include('notifications.urls', namespace='notifications')),

    # Canonical grouped app mounts
    path('our-impact/gallery/', include('gallery.urls', namespace='gallery')),
    path('what-we-do/programmes/', include('programs.urls', namespace='programs')),
    path('what-we-do/', include('admissions.urls', namespace='admissions')),
    path('get-involved/volunteer/', include('volunteers.urls', namespace='volunteers')),
    path('who-we-are/partners/', include('partnerships.urls', namespace='partnerships')),
    path('', include('donations.urls', namespace='donations')),

    # Permanent 301 redirects from legacy app paths (preserving query strings)
    path('gallery/', RedirectView.as_view(pattern_name='gallery:index', permanent=True, query_string=True)),
    path('gallery/album/<slug:slug>/', RedirectView.as_view(pattern_name='gallery:album_detail', permanent=True, query_string=True)),
    path('gallery/media/<int:pk>/download/', RedirectView.as_view(pattern_name='gallery:download', permanent=True, query_string=True)),
    path('programs/', RedirectView.as_view(pattern_name='programs:list', permanent=True, query_string=True)),
    path('programs/<slug:slug>/', RedirectView.as_view(pattern_name='programs:detail', permanent=True, query_string=True)),
    path('admissions/apply/', RedirectView.as_view(pattern_name='admissions:apply', permanent=True, query_string=True)),
    path('admissions/apply/success/', RedirectView.as_view(pattern_name='admissions:apply_success', permanent=True, query_string=True)),
    path('admissions/status/', RedirectView.as_view(pattern_name='admissions:check_status', permanent=True, query_string=True)),
    path('volunteers/', RedirectView.as_view(pattern_name='volunteers:list', permanent=True, query_string=True)),
    path('volunteers/apply/', RedirectView.as_view(pattern_name='volunteers:apply', permanent=True, query_string=True)),
    path('volunteers/apply/success/', RedirectView.as_view(pattern_name='volunteers:apply_success', permanent=True, query_string=True)),
    path('volunteers/<slug:slug>/', RedirectView.as_view(pattern_name='volunteers:detail', permanent=True, query_string=True)),
    path('partnerships/', RedirectView.as_view(pattern_name='partnerships:list', permanent=True, query_string=True)),
    path('partnerships/proposal/success/', RedirectView.as_view(pattern_name='partnerships:proposal_success', permanent=True, query_string=True)),

    path('', include('core.urls')),
]

def cached_media_serve(request, path, document_root=None, show_indexes=False):
    """Serve local media with browser caching headers so images aren't re-fetched on every navigation."""
    response = serve(request, path, document_root=document_root, show_indexes=show_indexes)
    if response.status_code in (200, 304) and 'Cache-Control' not in response:
        response['Cache-Control'] = 'public, max-age=86400'
    return response


# Serve user-uploaded media files with local cache headers
if settings.DEBUG:
    urlpatterns += [
        re_path(r'^media/(?P<path>.*)$', cached_media_serve, {'document_root': settings.MEDIA_ROOT}),
    ]
else:
    urlpatterns += [
        re_path(r'^media/(?P<path>.*)$', cached_media_serve, {'document_root': settings.MEDIA_ROOT}),
    ]
    urlpatterns += static(settings.STATIC_URL, document_root=settings.STATICFILES_DIRS[0])

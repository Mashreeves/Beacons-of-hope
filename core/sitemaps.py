"""
Dynamic XML Sitemap generator reflecting the grouped navigation hierarchy
plus live detail pages (Programmes, Published Stories, Gallery Albums, Volunteer Opportunities).
"""

from xml.sax.saxutils import escape

from django.conf import settings
from django.db.models import Q
from django.http import HttpResponse
from django.urls import reverse
from django.utils import timezone

from core.models import NavigationGroup, Story
from core.navigation import get_raw_navigation_tree
from gallery.models import Album
from programs.models import Program
from volunteers.models import VolunteerOpportunity


def _abs_url(request, path: str) -> str:
    site_base = (getattr(settings, 'SITE_URL', '') or '').rstrip('/')
    if site_base and site_base.startswith(('http://', 'https://')) and '127.0.0.1' not in site_base and 'localhost' not in site_base:
        return f'{site_base}{path}'
    return request.build_absolute_uri(path)


def sitemap_xml_view(request):
    """Serve standards-compliant /sitemap.xml reflecting the grouped public site hierarchy."""
    urls: list[dict] = []
    seen: set[str] = set()

    def _add(path: str, priority: str = '0.7', changefreq: str = 'weekly', lastmod=None):
        if not path or not path.startswith('/'):
            return
        clean = path.split('#', 1)[0]
        if clean in seen:
            return
        seen.add(clean)
        urls.append({
            'loc': _abs_url(request, clean),
            'priority': priority,
            'changefreq': changefreq,
            'lastmod': lastmod.strftime('%Y-%m-%d') if lastmod else None,
        })

    # Home page
    _add('/', priority='1.0', changefreq='daily')

    # Grouped structure & public pages from single-source-of-truth navigation tree
    for group in get_raw_navigation_tree():
        if group.get('audience') != NavigationGroup.AUDIENCE_PUBLIC:
            continue
        if group.get('url'):
            _add(group['url'], priority='0.85', changefreq='weekly')
        for item in group.get('items', []):
            if item.get('audience') != NavigationGroup.AUDIENCE_PUBLIC:
                continue
            if item.get('is_external') or item.get('anchor'):
                continue
            if item.get('base_path'):
                _add(item['base_path'], priority='0.8', changefreq='weekly')

    # Active Programmes
    for prog in Program.objects.filter(is_active=True).only('slug', 'updated_at'):
        _add(reverse('programs:detail', kwargs={'slug': prog.slug}), priority='0.8', changefreq='weekly', lastmod=prog.updated_at)

    # Published Stories
    now = timezone.now()
    for st in Story.objects.filter(
        Q(status=Story.STATUS_PUBLISHED) | Q(status=Story.STATUS_SCHEDULED, scheduled_at__lte=now)
    ).only('slug', 'updated_at'):
        _add(reverse('story_detail', kwargs={'slug': st.slug}), priority='0.7', changefreq='monthly', lastmod=st.updated_at)

    # Gallery Albums
    for alb in Album.objects.only('slug', 'date'):
        _add(reverse('gallery:album_detail', kwargs={'slug': alb.slug}), priority='0.65', changefreq='monthly')

    # Active Volunteer Opportunities
    for opp in VolunteerOpportunity.objects.filter(is_active=True).only('slug'):
        _add(reverse('volunteers:detail', kwargs={'slug': opp.slug}), priority='0.7', changefreq='weekly')

    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">',
    ]
    for entry in urls:
        lines.append('  <url>')
        lines.append(f'    <loc>{escape(entry["loc"])}</loc>')
        if entry['lastmod']:
            lines.append(f'    <lastmod>{entry["lastmod"]}</lastmod>')
        lines.append(f'    <changefreq>{entry["changefreq"]}</changefreq>')
        lines.append(f'    <priority>{entry["priority"]}</priority>')
        lines.append('  </url>')
    lines.append('</urlset>')
    return HttpResponse('\n'.join(lines), content_type='application/xml; charset=utf-8')

"""
Helper for identifying open / unfilled content items across the Beacons of Hope Network website
so administrators see an actionable "Content to complete" checklist on the Dashboard home.
Unfilled placeholder items are automatically hidden from public pages until filled in.
"""
from django.urls import reverse

from core.models import OurStoryPage, SiteSetting


def get_open_content_items() -> list[dict]:
    """
    Return a list of open content items that still need details filled in by an administrator.
    Each item includes: key, label, section, description, edit_url, priority.
    """
    items: list[dict] = []
    story_page = OurStoryPage.get_solo()
    site_setting = SiteSetting.get_solo()

    content_url = reverse('dashboard:content')
    site_settings_url = reverse('dashboard:site_settings')
    partnerships_url = reverse('dashboard:partnerships')

    # 1. Founding Year (from Our Story bracketed placeholder)
    if not (story_page.founding_year or '').strip():
        items.append({
            'key': 'founding_year',
            'label': 'Founding Year',
            'section': 'Our Story',
            'description': 'Confirm the year Beacons of Hope Network was founded (hidden publicly until filled).',
            'edit_url': f'{content_url}#our-story-editor',
            'priority': 'required',
        })

    # 2. Short Quote or Young Person's Story (from Our Story bracketed placeholder)
    if not (story_page.featured_quote or '').strip():
        items.append({
            'key': 'featured_quote',
            'label': "Short Quote or Young Person's Story",
            'section': 'Our Story',
            'description': "Add a short quote from the founder or a young person's story for the Our Story quote block (hidden publicly until filled).",
            'edit_url': f'{content_url}#our-story-editor',
            'priority': 'required',
        })

    # 3. First Cohort Sub-Counties, Wards or Towns (from Where We Work bracketed placeholder)
    if not (site_setting.first_cohort_locations or '').strip():
        items.append({
            'key': 'first_cohort_locations',
            'label': 'First Cohort Sub-Counties, Wards or Towns',
            'section': 'Where We Work',
            'description': 'Add the specific sub-counties, wards or towns where the first cohorts will run (hidden publicly until filled).',
            'edit_url': f'{site_settings_url}#where-we-work-locations',
            'priority': 'required',
        })

    # 4. Founder Photo (Our Story)
    if not story_page.founder_photo:
        items.append({
            'key': 'founder_photo',
            'label': f'Founder Photo ({story_page.founder_name or "Evans Mosima"})',
            'section': 'Our Story',
            'description': 'Upload a portrait photo of the founder for the Our Story page.',
            'edit_url': f'{content_url}#our-story-editor',
            'priority': 'recommended',
        })

    # 5. Our Story Timeline Milestones (optional enhancement)
    if not story_page.valid_timeline_items:
        items.append({
            'key': 'story_timeline',
            'label': 'Our Story Timeline Milestones',
            'section': 'Our Story',
            'description': 'Optionally add key milestones to display the timeline on the Our Story page (hidden publicly while empty).',
            'edit_url': f'{content_url}#our-story-editor',
            'priority': 'optional',
        })

    # 6. Partner KARI logo / website (optional; never invented)
    try:
        from partnerships.models import PartnerOrganization
        kari = PartnerOrganization.objects.filter(
            name__icontains='Kisii Agriculture and Research Institute',
            is_active=True,
        ).first()
        if kari and (not kari.logo or not (kari.website_url or '').strip()):
            missing_parts = []
            if not kari.logo:
                missing_parts.append('official logo')
            if not (kari.website_url or '').strip():
                missing_parts.append('verified website URL')
            items.append({
                'key': 'kari_details',
                'label': 'KARI Partner Logo & Website Link',
                'section': 'Partners',
                'description': f'Add verified {" and ".join(missing_parts)} for Kisii Agriculture and Research Institute (KARI) once available.',
                'edit_url': partnerships_url,
                'priority': 'optional',
            })
    except Exception:
        pass

    return items

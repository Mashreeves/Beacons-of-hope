"""
Dashboard Menu & Navigation Manager views (Part 2).
Allows Super Admins and authorized Admins (`can_manage_navigation`) to create,
edit, drag-and-drop reorder, nest, toggle visibility, configure audience rules,
and reset website navigation groups & items — writing to AuditLog and invalidating
the cached navigation tree automatically.
"""

import json

from django.contrib import messages
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.text import slugify
from django.views.decorators.http import require_POST

from accounts.mixins import admin_required
from accounts.models import user_can_manage_navigation
from core.models import AuditLog, NavigationGroup, NavigationItem
from core.navigation import (
    ICON_CHOICES,
    INTERNAL_PAGE_MAP,
    INTERNAL_PAGE_REGISTRY,
    resolve_group_url,
    resolve_item_url,
    sanitize_anchor,
    sanitize_external_url,
    seed_default_navigation,
)
from programs.models import Program


def _require_nav_permission(user):
    if not user_can_manage_navigation(user):
        raise PermissionDenied('You do not have permission to manage website navigation menus.')


def _build_internal_target_choices():
    """Return grouped internal target choices: built-in real pages + active programmes."""
    choices = [(key, label) for key, label, _, _, _ in INTERNAL_PAGE_REGISTRY]
    for prog in Program.objects.filter(is_active=True).order_by('order', 'title').only('slug', 'title'):
        choices.append((f'program:{prog.slug}', f'Programme: {prog.title}'))
    return choices


def _validate_target(target_type: str, internal_target: str, anchor: str, external_url: str):
    valid_types = {c[0] for c in NavigationItem.TARGET_TYPE_CHOICES}
    if target_type not in valid_types:
        target_type = NavigationItem.TARGET_INTERNAL

    clean_anchor = sanitize_anchor(anchor)
    clean_external = ''
    clean_internal = (internal_target or '').strip()

    if target_type == NavigationItem.TARGET_EXTERNAL:
        clean_external = sanitize_external_url(external_url)
        if not clean_external:
            raise ValidationError('External links must start with https:// or http:// and include a valid domain.')
        clean_internal = ''
        clean_anchor = ''
    elif target_type == NavigationItem.TARGET_ANCHOR:
        if not clean_internal:
            raise ValidationError('Select the internal page that contains this section anchor.')
        if not clean_anchor:
            raise ValidationError('Provide a valid anchor ID (letters, numbers, hyphens, e.g. core-values).')
    else:
        if not clean_internal:
            raise ValidationError('Select an internal destination page from the list.')

    return target_type, clean_internal, clean_anchor, clean_external


@admin_required
def navigation_manager_view(request):
    """Main Dashboard Menu Manager (groups + nested items + drag-and-drop reorder + reset)."""
    _require_nav_permission(request.user)

    # Ensure seeded if empty
    if not NavigationGroup.objects.exists():
        seed_default_navigation(reset=False)

    if request.method == 'POST':
        action = (request.POST.get('action') or '').strip()

        if action == 'create_group':
            title = (request.POST.get('title') or '').strip()[:80]
            raw_slug = (request.POST.get('slug') or '').strip()
            description = (request.POST.get('description') or '').strip()[:240]
            icon = (request.POST.get('icon') or 'compass').strip()[:50] or 'compass'
            direct_target = (request.POST.get('direct_target') or '').strip()[:120]
            has_landing = request.POST.get('has_landing_page') == 'on'
            show_header = request.POST.get('show_in_header') == 'on'
            show_footer = request.POST.get('show_in_footer') == 'on'
            is_active = request.POST.get('is_active', 'on') == 'on'
            audience = (request.POST.get('audience') or NavigationGroup.AUDIENCE_PUBLIC).strip()
            if audience not in {c[0] for c in NavigationGroup.AUDIENCE_CHOICES}:
                audience = NavigationGroup.AUDIENCE_PUBLIC

            if not title:
                messages.error(request, 'Group title is required.')
                return redirect('dashboard:navigation_manager')

            base_slug = slugify(raw_slug or title)[:70] or 'section'
            slug = base_slug
            idx = 2
            while NavigationGroup.objects.filter(slug=slug).exists():
                slug = f'{base_slug}-{idx}'
                idx += 1

            next_order = (NavigationGroup.objects.order_by('-order').values_list('order', flat=True).first() or 0) + 10
            hero_image = request.FILES.get('hero_image')

            grp = NavigationGroup.objects.create(
                slug=slug,
                title=title,
                description=description,
                icon=icon,
                hero_image=hero_image,
                has_landing_page=has_landing and not bool(direct_target),
                direct_target=direct_target,
                show_in_header=show_header,
                show_in_footer=show_footer,
                is_active=is_active,
                audience=audience,
                order=next_order,
            )
            AuditLog.log(
                'NAVIGATION_GROUP_CREATED',
                actor=request.user,
                target_model='NavigationGroup',
                target_id=grp.pk,
                details=f'Created menu group "{grp.title}" ({grp.slug})',
                request=request,
            )
            messages.success(request, f'Navigation group "{grp.title}" created.')
            return redirect('dashboard:navigation_manager')

        elif action == 'update_group':
            grp = get_object_or_404(NavigationGroup, pk=request.POST.get('group_id'))
            old_vals = {'title': grp.title, 'is_active': grp.is_active, 'audience': grp.audience}
            title = (request.POST.get('title') or '').strip()[:80]
            if not title:
                messages.error(request, 'Group title cannot be empty.')
                return redirect('dashboard:navigation_manager')

            grp.title = title
            grp.description = (request.POST.get('description') or '').strip()[:240]
            grp.icon = (request.POST.get('icon') or grp.icon or 'compass').strip()[:50]
            grp.direct_target = (request.POST.get('direct_target') or '').strip()[:120]
            grp.has_landing_page = (request.POST.get('has_landing_page') == 'on') and not bool(grp.direct_target)
            grp.show_in_header = request.POST.get('show_in_header') == 'on'
            grp.show_in_footer = request.POST.get('show_in_footer') == 'on'
            grp.is_active = request.POST.get('is_active') == 'on'
            audience = (request.POST.get('audience') or grp.audience).strip()
            if audience in {c[0] for c in NavigationGroup.AUDIENCE_CHOICES}:
                grp.audience = audience
            if request.FILES.get('hero_image'):
                grp.hero_image = request.FILES['hero_image']
            elif request.POST.get('clear_hero_image') == 'on' and grp.hero_image:
                grp.hero_image = None
            grp.save()
            AuditLog.log(
                'NAVIGATION_GROUP_UPDATED',
                actor=request.user,
                target_model='NavigationGroup',
                target_id=grp.pk,
                details=f'Updated menu group "{grp.title}"',
                old_values=old_vals,
                new_values={'title': grp.title, 'is_active': grp.is_active, 'audience': grp.audience},
                request=request,
            )
            messages.success(request, f'Saved navigation group "{grp.title}".')
            return redirect('dashboard:navigation_manager')

        elif action == 'toggle_group':
            grp = get_object_or_404(NavigationGroup, pk=request.POST.get('group_id'))
            grp.is_active = not grp.is_active
            grp.save(update_fields=['is_active', 'updated_at'])
            AuditLog.log(
                'NAVIGATION_GROUP_TOGGLED',
                actor=request.user,
                target_model='NavigationGroup',
                target_id=grp.pk,
                details=f'{"Shown" if grp.is_active else "Hidden"} menu group "{grp.title}"',
                request=request,
            )
            messages.success(request, f'Group "{grp.title}" is now {"visible" if grp.is_active else "hidden"}.')
            return redirect('dashboard:navigation_manager')

        elif action == 'delete_group':
            grp = get_object_or_404(NavigationGroup, pk=request.POST.get('group_id'))
            title = grp.title
            pk = grp.pk
            grp.delete()
            AuditLog.log(
                'NAVIGATION_GROUP_DELETED',
                actor=request.user,
                target_model='NavigationGroup',
                target_id=pk,
                details=f'Deleted menu group "{title}" and its nested links',
                request=request,
            )
            messages.warning(request, f'Deleted navigation group "{title}".')
            return redirect('dashboard:navigation_manager')

        elif action == 'create_item':
            grp = get_object_or_404(NavigationGroup, pk=request.POST.get('group_id'))
            label = (request.POST.get('label') or '').strip()[:80]
            if not label:
                messages.error(request, 'Link label is required.')
                return redirect('dashboard:navigation_manager')
            try:
                t_type, internal_target, anchor, external_url = _validate_target(
                    request.POST.get('target_type', NavigationItem.TARGET_INTERNAL),
                    request.POST.get('internal_target', ''),
                    request.POST.get('anchor', ''),
                    request.POST.get('external_url', ''),
                )
            except ValidationError as exc:
                messages.error(request, ' '.join(exc.messages))
                return redirect('dashboard:navigation_manager')

            audience = (request.POST.get('audience') or NavigationGroup.AUDIENCE_PUBLIC).strip()
            if audience not in {c[0] for c in NavigationGroup.AUDIENCE_CHOICES}:
                audience = NavigationGroup.AUDIENCE_PUBLIC

            default_desc = ''
            if internal_target in INTERNAL_PAGE_MAP:
                default_desc = INTERNAL_PAGE_MAP[internal_target][3]

            description = (request.POST.get('description') or default_desc).strip()[:240]
            icon = (request.POST.get('icon') or 'file-text').strip()[:50] or 'file-text'
            next_order = (grp.items.order_by('-order').values_list('order', flat=True).first() or 0) + 10

            item = NavigationItem.objects.create(
                group=grp,
                label=label,
                description=description,
                icon=icon,
                target_type=t_type,
                internal_target=internal_target,
                anchor=anchor,
                external_url=external_url,
                is_primary_location=(request.POST.get('is_primary_location', 'on') == 'on') and t_type == NavigationItem.TARGET_INTERNAL,
                show_in_header=request.POST.get('show_in_header', 'on') == 'on',
                show_in_footer=request.POST.get('show_in_footer', 'on') == 'on',
                show_in_subnav=request.POST.get('show_in_subnav', 'on') == 'on',
                is_active=request.POST.get('is_active', 'on') == 'on',
                audience=audience,
                order=next_order,
            )
            AuditLog.log(
                'NAVIGATION_ITEM_CREATED',
                actor=request.user,
                target_model='NavigationItem',
                target_id=item.pk,
                details=f'Added menu link "{item.label}" under "{grp.title}"',
                request=request,
            )
            messages.success(request, f'Added "{item.label}" to {grp.title}.')
            return redirect('dashboard:navigation_manager')

        elif action == 'update_item':
            item = get_object_or_404(NavigationItem, pk=request.POST.get('item_id'))
            new_group = get_object_or_404(NavigationGroup, pk=request.POST.get('group_id') or item.group_id)
            label = (request.POST.get('label') or '').strip()[:80]
            if not label:
                messages.error(request, 'Link label cannot be empty.')
                return redirect('dashboard:navigation_manager')
            try:
                t_type, internal_target, anchor, external_url = _validate_target(
                    request.POST.get('target_type', item.target_type),
                    request.POST.get('internal_target', ''),
                    request.POST.get('anchor', ''),
                    request.POST.get('external_url', ''),
                )
            except ValidationError as exc:
                messages.error(request, ' '.join(exc.messages))
                return redirect('dashboard:navigation_manager')

            audience = (request.POST.get('audience') or item.audience).strip()
            if audience not in {c[0] for c in NavigationGroup.AUDIENCE_CHOICES}:
                audience = item.audience

            old_vals = {'label': item.label, 'group': item.group.title, 'is_active': item.is_active}
            item.group = new_group
            item.label = label
            item.description = (request.POST.get('description') or '').strip()[:240]
            item.icon = (request.POST.get('icon') or item.icon or 'file-text').strip()[:50]
            item.target_type = t_type
            item.internal_target = internal_target
            item.anchor = anchor
            item.external_url = external_url
            item.is_primary_location = (request.POST.get('is_primary_location') == 'on') and t_type == NavigationItem.TARGET_INTERNAL
            item.show_in_header = request.POST.get('show_in_header') == 'on'
            item.show_in_footer = request.POST.get('show_in_footer') == 'on'
            item.show_in_subnav = request.POST.get('show_in_subnav') == 'on'
            item.is_active = request.POST.get('is_active') == 'on'
            item.audience = audience
            item.save()

            AuditLog.log(
                'NAVIGATION_ITEM_UPDATED',
                actor=request.user,
                target_model='NavigationItem',
                target_id=item.pk,
                details=f'Updated menu link "{item.label}" in "{new_group.title}"',
                old_values=old_vals,
                new_values={'label': item.label, 'group': new_group.title, 'is_active': item.is_active},
                request=request,
            )
            messages.success(request, f'Saved menu item "{item.label}".')
            return redirect('dashboard:navigation_manager')

        elif action == 'toggle_item':
            item = get_object_or_404(NavigationItem, pk=request.POST.get('item_id'))
            item.is_active = not item.is_active
            item.save(update_fields=['is_active', 'updated_at'])
            AuditLog.log(
                'NAVIGATION_ITEM_TOGGLED',
                actor=request.user,
                target_model='NavigationItem',
                target_id=item.pk,
                details=f'{"Shown" if item.is_active else "Hidden"} menu link "{item.label}"',
                request=request,
            )
            messages.success(request, f'Menu item "{item.label}" is now {"visible" if item.is_active else "hidden"}.')
            return redirect('dashboard:navigation_manager')

        elif action == 'delete_item':
            item = get_object_or_404(NavigationItem, pk=request.POST.get('item_id'))
            label = item.label
            pk = item.pk
            item.delete()
            AuditLog.log(
                'NAVIGATION_ITEM_DELETED',
                actor=request.user,
                target_model='NavigationItem',
                target_id=pk,
                details=f'Deleted menu link "{label}"',
                request=request,
            )
            messages.warning(request, f'Deleted menu link "{label}".')
            return redirect('dashboard:navigation_manager')

        elif action == 'reset_default':
            seed_default_navigation(reset=True)
            AuditLog.log(
                'NAVIGATION_RESET_DEFAULT',
                actor=request.user,
                target_model='NavigationGroup',
                target_id='all',
                details='Reset public site navigation menus to default Beacons of Hope Network structure',
                request=request,
            )
            messages.success(request, 'Navigation menus restored to the default Beacons of Hope Network structure.')
            return redirect('dashboard:navigation_manager')

    groups_qs = list(NavigationGroup.objects.prefetch_related('items').order_by('order', 'id'))
    enriched_groups = []
    for g in groups_qs:
        items_sorted = sorted(g.items.all(), key=lambda x: (x.order, x.id))
        enriched_items = []
        for it in items_sorted:
            href, _, is_ext = resolve_item_url(it)
            enriched_items.append({
                'obj': it,
                'resolved_url': href,
                'is_external': is_ext,
            })
        enriched_groups.append({
            'obj': g,
            'resolved_url': resolve_group_url(g.slug, g.direct_target, g.has_landing_page),
            'items': enriched_items,
        })

    return render(request, 'dashboard/navigation.html', {
        'page_title': 'Menu & Navigation Manager',
        'nav_groups': enriched_groups,
        'all_groups': groups_qs,
        'internal_targets': _build_internal_target_choices(),
        'audience_choices': NavigationGroup.AUDIENCE_CHOICES,
        'target_type_choices': NavigationItem.TARGET_TYPE_CHOICES,
        'icon_choices': ICON_CHOICES,
    })


@admin_required
@require_POST
def navigation_reorder_ajax(request):
    """Persist drag-and-drop group ordering and item ordering/re-nesting atomically."""
    _require_nav_permission(request.user)
    try:
        payload = json.loads(request.body.decode('utf-8'))
    except Exception:
        return JsonResponse({'status': 'error', 'message': 'Invalid JSON payload.'}, status=400)

    group_order = payload.get('group_order')
    items_by_group = payload.get('items_by_group')

    with transaction.atomic():
        if isinstance(group_order, list):
            groups_map = NavigationGroup.objects.in_bulk([int(gid) for gid in group_order if str(gid).isdigit()])
            to_update = []
            for idx, gid in enumerate(group_order):
                if not str(gid).isdigit():
                    continue
                g = groups_map.get(int(gid))
                if g is not None:
                    g.order = (idx + 1) * 10
                    to_update.append(g)
            if to_update:
                NavigationGroup.objects.bulk_update(to_update, ['order'])

        if isinstance(items_by_group, dict):
            valid_groups = set(NavigationGroup.objects.values_list('id', flat=True))
            all_item_ids = []
            for item_ids in items_by_group.values():
                if isinstance(item_ids, list):
                    all_item_ids.extend(int(iid) for iid in item_ids if str(iid).isdigit())
            items_map = NavigationItem.objects.in_bulk(all_item_ids)
            items_to_update = []
            for gid_str, item_ids in items_by_group.items():
                if not str(gid_str).isdigit() or not isinstance(item_ids, list):
                    continue
                gid = int(gid_str)
                if gid not in valid_groups:
                    continue
                for idx, iid in enumerate(item_ids):
                    if not str(iid).isdigit():
                        continue
                    item = items_map.get(int(iid))
                    if item is not None:
                        item.group_id = gid
                        item.order = (idx + 1) * 10
                        items_to_update.append(item)
            if items_to_update:
                NavigationItem.objects.bulk_update(items_to_update, ['group_id', 'order'])

    NavigationGroup.invalidate_cache()
    AuditLog.log(
        'NAVIGATION_REORDERED',
        actor=request.user,
        target_model='NavigationGroup',
        target_id='order',
        details='Reordered navigation groups and/or items via drag-and-drop',
        request=request,
    )
    return JsonResponse({'status': 'success', 'message': 'Navigation order saved.'})

/**
 * Beacons of Hope Network — Accessible Navigation & Reveal Controller
 * Loaded once (deferred) via base.html. Zero external dependencies.
 * Supports:
 * - Desktop mega-menu hover + click + full keyboard (Enter, Space, Arrows, Escape)
 * - Header quick search popover
 * - Slide-in mobile/tablet accordion drawer with scroll lock and Escape handling
 * - Reduced-motion-respecting subtle scroll-in reveals ([data-reveal])
 */
(function () {
    'use strict';

    function initNavigation() {
        var navItems = Array.from(document.querySelectorAll('[data-nav-dropdown]'));
        var triggers = Array.from(document.querySelectorAll('[data-nav-trigger]'));
        var closeTimers = new WeakMap();
        var hoverOpenedAt = new WeakMap();

        function closeAllDropdowns(exceptItem) {
            navItems.forEach(function (item) {
                if (item === exceptItem) return;
                var btn = item.querySelector('[data-nav-trigger]');
                var panel = item.querySelector('[data-nav-panel]');
                if (btn) btn.setAttribute('aria-expanded', 'false');
                if (panel) {
                    panel.classList.add('hidden');
                    panel.setAttribute('data-open', 'false');
                }
            });
        }

        function openDropdown(item) {
            var timer = closeTimers.get(item);
            if (timer) {
                clearTimeout(timer);
                closeTimers.delete(item);
            }
            closeAllDropdowns(item);
            var btn = item.querySelector('[data-nav-trigger]');
            var panel = item.querySelector('[data-nav-panel]');
            if (btn) btn.setAttribute('aria-expanded', 'true');
            if (panel) {
                panel.classList.remove('hidden');
                panel.setAttribute('data-open', 'true');
            }
        }

        function scheduleClose(item) {
            var existing = closeTimers.get(item);
            if (existing) clearTimeout(existing);
            var t = setTimeout(function () {
                var btn = item.querySelector('[data-nav-trigger]');
                var panel = item.querySelector('[data-nav-panel]');
                if (btn) btn.setAttribute('aria-expanded', 'false');
                if (panel) {
                    panel.classList.add('hidden');
                    panel.setAttribute('data-open', 'false');
                }
            }, 150);
            closeTimers.set(item, t);
        }

        navItems.forEach(function (item) {
            var btn = item.querySelector('[data-nav-trigger]');
            var panel = item.querySelector('[data-nav-panel]');
            if (!btn || !panel) return;

            // Hover open/close with smooth grace period
            item.addEventListener('mouseenter', function () {
                var wasOpen = btn.getAttribute('aria-expanded') === 'true';
                openDropdown(item);
                if (!wasOpen) {
                    hoverOpenedAt.set(item, Date.now());
                }
            });
            item.addEventListener('mouseleave', function () {
                scheduleClose(item);
            });

            // Click toggle (ignores immediate click right after hover-open so hover+click never flickers closed)
            btn.addEventListener('click', function (e) {
                e.preventDefault();
                var isOpen = btn.getAttribute('aria-expanded') === 'true';
                var lastHover = hoverOpenedAt.get(item) || 0;
                if (isOpen && (Date.now() - lastHover) > 350) {
                    closeAllDropdowns(null);
                } else {
                    hoverOpenedAt.delete(item);
                    openDropdown(item);
                }
            });

            // Keyboard handling on trigger
            btn.addEventListener('keydown', function (e) {
                var idx = triggers.indexOf(btn);
                if (e.key === 'ArrowDown' || e.key === 'Enter' || e.key === ' ') {
                    e.preventDefault();
                    openDropdown(item);
                    var firstLink = panel.querySelector('a[href]');
                    if (firstLink) firstLink.focus();
                } else if (e.key === 'ArrowRight' && triggers.length > 1) {
                    e.preventDefault();
                    closeAllDropdowns(null);
                    triggers[(idx + 1) % triggers.length].focus();
                } else if (e.key === 'ArrowLeft' && triggers.length > 1) {
                    e.preventDefault();
                    closeAllDropdowns(null);
                    triggers[(idx - 1 + triggers.length) % triggers.length].focus();
                } else if (e.key === 'Escape') {
                    closeAllDropdowns(null);
                }
            });

            // Keyboard navigation inside open mega-menu panel
            panel.addEventListener('keydown', function (e) {
                var links = Array.from(panel.querySelectorAll('a[href]'));
                var activeIdx = links.indexOf(document.activeElement);
                if (e.key === 'Escape') {
                    e.preventDefault();
                    closeAllDropdowns(null);
                    btn.focus();
                } else if (e.key === 'ArrowDown' && links.length) {
                    e.preventDefault();
                    links[(activeIdx + 1) % links.length].focus();
                } else if (e.key === 'ArrowUp' && links.length) {
                    e.preventDefault();
                    links[(activeIdx - 1 + links.length) % links.length].focus();
                } else if (e.key === 'ArrowRight' && triggers.length > 1) {
                    e.preventDefault();
                    var nextTrig = triggers[(triggers.indexOf(btn) + 1) % triggers.length];
                    closeAllDropdowns(null);
                    nextTrig.focus();
                } else if (e.key === 'ArrowLeft' && triggers.length > 1) {
                    e.preventDefault();
                    var prevTrig = triggers[(triggers.indexOf(btn) - 1 + triggers.length) % triggers.length];
                    closeAllDropdowns(null);
                    prevTrig.focus();
                }
            });
        });

        // Close desktop dropdowns & search popover when clicking outside
        var searchBtn = document.getElementById('desktopSearchToggle');
        var searchPanel = document.getElementById('desktopSearchPanel');
        var searchInput = document.getElementById('desktopSearchInput');

        function closeSearch() {
            if (searchPanel) searchPanel.classList.add('hidden');
            if (searchBtn) searchBtn.setAttribute('aria-expanded', 'false');
        }

        if (searchBtn && searchPanel) {
            searchBtn.addEventListener('click', function (e) {
                e.stopPropagation();
                closeAllDropdowns(null);
                var opening = searchPanel.classList.contains('hidden');
                searchPanel.classList.toggle('hidden', !opening);
                searchBtn.setAttribute('aria-expanded', opening ? 'true' : 'false');
                if (opening && searchInput) {
                    setTimeout(function () { searchInput.focus(); }, 30);
                }
            });
        }

        document.addEventListener('click', function (e) {
            if (!e.target.closest('[data-nav-dropdown]')) {
                closeAllDropdowns(null);
            }
            if (searchPanel && !e.target.closest('#desktopSearchWrap')) {
                closeSearch();
            }
        });

        // Slide-in Mobile & Tablet Drawer
        var drawer = document.getElementById('mobileDrawer');
        var backdrop = document.getElementById('mobileDrawerBackdrop');
        var openBtn = document.getElementById('mobileMenuBtn');
        var closeBtn = document.getElementById('mobileDrawerClose');

        function setDrawerOpen(open) {
            if (!drawer || !backdrop) return;
            drawer.classList.toggle('translate-x-full', !open);
            drawer.classList.toggle('pointer-events-none', !open);
            drawer.setAttribute('aria-hidden', open ? 'false' : 'true');
            backdrop.classList.toggle('hidden', !open);
            if (openBtn) openBtn.setAttribute('aria-expanded', open ? 'true' : 'false');
            document.body.classList.toggle('overflow-hidden', open);
            if (open && closeBtn) {
                setTimeout(function () { closeBtn.focus(); }, 50);
            } else if (!open && openBtn) {
                openBtn.focus();
            }
        }

        if (openBtn) {
            openBtn.addEventListener('click', function () {
                var isOpen = openBtn.getAttribute('aria-expanded') === 'true';
                setDrawerOpen(!isOpen);
            });
        }
        if (closeBtn) {
            closeBtn.addEventListener('click', function () { setDrawerOpen(false); });
        }
        if (backdrop) {
            backdrop.addEventListener('click', function () { setDrawerOpen(false); });
        }

        // Mobile accordion triggers
        document.querySelectorAll('[data-accordion-trigger]').forEach(function (accBtn) {
            accBtn.addEventListener('click', function () {
                var targetId = accBtn.getAttribute('aria-controls');
                var content = targetId ? document.getElementById(targetId) : null;
                if (!content) return;
                var expanded = accBtn.getAttribute('aria-expanded') === 'true';
                accBtn.setAttribute('aria-expanded', expanded ? 'false' : 'true');
                content.classList.toggle('hidden', expanded);
                var chev = accBtn.querySelector('[data-accordion-chevron]');
                if (chev) chev.classList.toggle('rotate-180', !expanded);
            });
        });

        // Global Escape closes search & mobile drawer
        document.addEventListener('keydown', function (e) {
            if (e.key === 'Escape') {
                closeAllDropdowns(null);
                closeSearch();
                if (openBtn && openBtn.getAttribute('aria-expanded') === 'true') {
                    setDrawerOpen(false);
                }
            }
        });

        // Subtle scroll-in animations (strictly respecting prefers-reduced-motion)
        var revealNodes = Array.from(document.querySelectorAll('[data-reveal]'));
        if (revealNodes.length) {
            var reduceMotion = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
            if (reduceMotion || typeof IntersectionObserver === 'undefined') {
                revealNodes.forEach(function (n) { n.classList.add('is-revealed'); });
            } else {
                var observer = new IntersectionObserver(function (entries) {
                    entries.forEach(function (entry) {
                        if (entry.isIntersecting) {
                            entry.target.classList.add('is-revealed');
                            observer.unobserve(entry.target);
                        }
                    });
                }, { threshold: 0.08, rootMargin: '0px 0px -24px 0px' });
                revealNodes.forEach(function (n) { observer.observe(n); });
            }
        }
    }

    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', initNavigation);
    } else {
        initNavigation();
    }
})();

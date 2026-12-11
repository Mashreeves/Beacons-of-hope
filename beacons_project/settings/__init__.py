"""
Automatic environment dispatcher for `beacons_project.settings`.
Reads `.env` via django-environ and loads `.prod` or `.dev` based on `DJANGO_ENV`
(defaulting to `.prod` on Vercel/Render managed deployments or when `DEBUG` is False).
"""

import os
from pathlib import Path

import environ

_BASE_DIR = Path(__file__).resolve().parent.parent.parent
_ENV_FILE = _BASE_DIR / '.env'
if _ENV_FILE.exists():
    environ.Env.read_env(str(_ENV_FILE))

_IS_VERCEL = any(os.environ.get(k, '').strip() for k in ('VERCEL', 'VERCEL_ENV', 'VERCEL_URL'))
_IS_RENDER = any(
    os.environ.get(k, '').strip()
    for k in ('RENDER', 'RENDER_SERVICE_ID', 'RENDER_EXTERNAL_HOSTNAME')
)
_env_mode = os.environ.get('DJANGO_ENV', '').strip().lower()
if _IS_VERCEL or _IS_RENDER:
    # Managed production hosts (Vercel, Render) always run production settings so debug pages never leak.
    _env_mode = 'production'
if not _env_mode:
    _raw_debug = os.environ.get('DEBUG', os.environ.get('DJANGO_DEBUG', 'True')).strip().lower()
    _env_mode = 'production' if _raw_debug in ('false', '0', 'no') else 'development'

if _env_mode in ('prod', 'production'):
    from .prod import *  # noqa: F401, F403
else:
    from .dev import *  # noqa: F401, F403



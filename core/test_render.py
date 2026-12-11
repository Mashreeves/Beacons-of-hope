"""
Automated verification tests for Render Docker/PaaS deployment readiness:
- Render env vars (`RENDER`, `RENDER_SERVICE_ID`, `RENDER_EXTERNAL_HOSTNAME`) automatically load prod settings with DEBUG=False
- ALLOWED_HOSTS and CSRF_TRUSTED_ORIGINS auto-include RENDER_EXTERNAL_HOSTNAME and .onrender.com
- SITE_URL automatically falls back to https://<RENDER_EXTERNAL_HOSTNAME> when unset
- Missing SECRET_KEY raises a clear ImproperlyConfigured message pointing to Render Environment settings
- /healthz and /healthz/ return 200 OK even with SECURE_SSL_REDIRECT=True and internal probe Host IPs
- Dockerfile binds 0.0.0.0:${PORT:-8000}, respects WEB_CONCURRENCY, and runs migrate --noinput on start
"""
import json
import os
import subprocess
import sys
from pathlib import Path

from django.conf import settings
from django.test import TestCase, override_settings

from beacons_project.settings.base import (
    build_allowed_hosts,
    build_csrf_trusted_origins,
)


class RenderDeploymentSettingsTests(TestCase):
    def test_allowed_hosts_and_csrf_auto_include_render_hostname_and_wildcard(self):
        env_sim = {
            'RENDER': 'true',
            'RENDER_EXTERNAL_HOSTNAME': 'beacons-of-hope.onrender.com',
            'RENDER_EXTERNAL_URL': 'https://beacons-of-hope.onrender.com',
            'CUSTOM_DOMAIN': 'beaconsofhope.org',
        }
        hosts = build_allowed_hosts(environ_override=env_sim)
        origins = build_csrf_trusted_origins(environ_override=env_sim)

        self.assertIn('beacons-of-hope.onrender.com', hosts)
        self.assertIn('.onrender.com', hosts)
        self.assertIn('beaconsofhope.org', hosts)

        self.assertIn('https://beacons-of-hope.onrender.com', origins)
        self.assertIn('https://*.onrender.com', origins)
        self.assertIn('https://beaconsofhope.org', origins)

    def test_render_subprocess_auto_loads_prod_debug_false_and_console_logging(self):
        probe_code = (
            "import json, django; django.setup(); "
            "from django.conf import settings; "
            "print(json.dumps({"
            "'debug': settings.DEBUG, "
            "'env': settings.DJANGO_ENV, "
            "'is_render': settings.IS_RENDER, "
            "'site_url': settings.SITE_URL, "
            "'hosts': settings.ALLOWED_HOSTS, "
            "'csrf': settings.CSRF_TRUSTED_ORIGINS, "
            "'db_engine': settings.DATABASES['default']['ENGINE'], "
            "'db_ssl': settings.DATABASES['default'].get('OPTIONS', {}).get('sslmode'), "
            "'static_storage': settings.STORAGES['staticfiles']['BACKEND'], "
            "'log_handlers': list(settings.LOGGING['handlers'].keys()), "
            "}))"
        )
        env = os.environ.copy()
        # Blank out local .env overrides so django-environ does not pull local dev values
        for k in (
            'DJANGO_ENV', 'DEBUG', 'DJANGO_DEBUG', 'ALLOWED_HOSTS', 'DJANGO_ALLOWED_HOSTS',
            'CSRF_TRUSTED_ORIGINS', 'SITE_URL', 'CUSTOM_DOMAIN', 'CUSTOM_DOMAINS',
            'DB_CONN_MAX_AGE', 'DB_SSL_REQUIRE', 'VERCEL', 'VERCEL_ENV', 'VERCEL_URL',
            'USE_S3_MEDIA', 'AWS_STORAGE_BUCKET_NAME', 'AWS_ACCESS_KEY_ID', 'AWS_SECRET_ACCESS_KEY',
        ):
            env[k] = ''
        env.update({
            'DJANGO_SETTINGS_MODULE': 'beacons_project.settings',
            'RENDER': 'true',
            'RENDER_SERVICE_ID': 'srv-dcdv6556e07s73ag07t0',
            'RENDER_EXTERNAL_HOSTNAME': 'beacons-of-hope.onrender.com',
            'SECRET_KEY': 'r' * 64,
            'FIELD_ENCRYPTION_KEY': 'B' * 43 + '=',
            'DATABASE_URL': 'postgres://bohn:secretpass@dpg-12345-a.oregon-postgres.render.com:5432/bohn_db',
            # Even if DEBUG=True were accidentally set on Render, prod.py must enforce False
            'DEBUG': 'True',
        })
        proc = subprocess.run(
            [sys.executable, '-c', probe_code],
            cwd=str(settings.BASE_DIR),
            env=env,
            capture_output=True,
            text=True,
            check=True,
        )
        data = json.loads(proc.stdout.strip().splitlines()[-1])
        self.assertFalse(data['debug'])
        self.assertEqual(data['env'], 'production')
        self.assertTrue(data['is_render'])
        self.assertEqual(data['site_url'], 'https://beacons-of-hope.onrender.com')
        self.assertIn('beacons-of-hope.onrender.com', data['hosts'])
        self.assertIn('.onrender.com', data['hosts'])
        self.assertIn('https://beacons-of-hope.onrender.com', data['csrf'])
        self.assertIn('https://*.onrender.com', data['csrf'])
        self.assertEqual(data['db_engine'], 'django.db.backends.postgresql')
        self.assertEqual(data['db_ssl'], 'require')
        self.assertEqual(data['static_storage'], 'whitenoise.storage.CompressedManifestStaticFilesStorage')
        self.assertEqual(data['log_handlers'], ['console'])

    def test_render_runtime_missing_secret_key_loads_prod_and_raises_clear_error(self):
        env = os.environ.copy()
        for k in ('SECRET_KEY', 'DJANGO_SECRET_KEY', 'DJANGO_ENV', 'DEBUG', 'VERCEL', 'VERCEL_ENV', 'VERCEL_URL'):
            env[k] = ''
        env.update({
            'DJANGO_SETTINGS_MODULE': 'beacons_project.settings',
            'RENDER': 'true',
            'RENDER_EXTERNAL_HOSTNAME': 'beacons-of-hope.onrender.com',
        })
        proc = subprocess.run(
            [sys.executable, '-c', "import django; django.setup()"],
            cwd=str(settings.BASE_DIR),
            env=env,
            capture_output=True,
            text=True,
        )
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn('ImproperlyConfigured', proc.stderr)
        # Must fail inside prod.py (not dev.py!) and clearly reference Render Environment variables
        self.assertIn('prod.py', proc.stderr)
        self.assertIn('Render -> Service -> Environment', proc.stderr)

    def test_healthz_endpoint_bypasses_ssl_redirect_and_internal_host_check(self):
        with override_settings(
            DEBUG=False,
            SECURE_SSL_REDIRECT=True,
            ALLOWED_HOSTS=['beacons-of-hope.onrender.com'],
        ):
            for path in ('/healthz', '/healthz/'):
                res = self.client.get(path, HTTP_HOST='10.200.0.15:10000')
                self.assertEqual(res.status_code, 200)
                self.assertEqual(res.content, b'ok')

            # Normal endpoints must still strictly enforce ALLOWED_HOSTS
            bad = self.client.get('/', HTTP_HOST='evil-attacker.invalid')
            self.assertEqual(bad.status_code, 400)

    def test_dockerfile_and_dockerignore_ready_for_render(self):
        base = Path(settings.BASE_DIR)
        dockerfile = (base / 'Dockerfile').read_text(encoding='utf-8')
        self.assertIn('python -m venv /opt/venv', dockerfile)
        self.assertIn('PIP_ROOT_USER_ACTION=ignore', dockerfile)
        self.assertIn('0.0.0.0:${PORT:-8000}', dockerfile)
        self.assertIn('WEB_CONCURRENCY', dockerfile)
        self.assertIn('migrate --noinput', dockerfile)
        self.assertIn('exec gunicorn', dockerfile)

        dockerignore = (base / '.dockerignore').read_text(encoding='utf-8')
        self.assertIn('.env', dockerignore)
        self.assertIn('db.sqlite3', dockerignore)

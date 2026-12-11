web: gunicorn beacons_project.wsgi:application --bind 0.0.0.0:${PORT:-8000} --workers ${WEB_CONCURRENCY:-${GUNICORN_WORKERS:-2}} --threads ${GUNICORN_THREADS:-2} --timeout ${GUNICORN_TIMEOUT:-120}
worker: celery -A beacons_project worker --loglevel=info --concurrency=2
beat: celery -A beacons_project beat --loglevel=info
release: python manage.py migrate --noinput && python manage.py collectstatic --noinput


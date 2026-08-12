#!/bin/sh
set -e
if [ "$1" = "gunicorn" ]; then
  echo "Waiting is handled by docker-compose healthchecks; running migrations..."
  python manage.py migrate --noinput
  python manage.py collectstatic --noinput
  python manage.py compilemessages || true
fi

exec "$@"

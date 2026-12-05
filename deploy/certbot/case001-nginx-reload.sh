#!/bin/sh
set -eu

if [ "${RENEWED_LINEAGE:-}" != "/etc/letsencrypt/live/case001-staging-ip" ]; then
    exit 0
fi

/usr/sbin/nginx -t
/usr/bin/systemctl reload nginx

/usr/bin/logger -t case001-cert-renewal \
    "CASE-001 certificate deployment hook completed"

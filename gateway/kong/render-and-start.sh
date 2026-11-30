#!/bin/sh
# Kong's declarative config cannot read environment variables, and the JWT secret must not live in git:
# render kong.template.yml with the secret from the environment, then start Kong normally.
# Fails closed: Kong never starts with the placeholder (anyone could then forge tokens) or a weak secret.
set -eu
: "${JWT_SECRET:?JWT_SECRET must be set (see .env.example)}"
if [ "${#JWT_SECRET}" -lt 16 ] || [ "$JWT_SECRET" = "__JWT_SECRET__" ]; then
  echo "refusing to start: JWT_SECRET must be at least 16 characters" >&2
  exit 1
fi
# YAML single-quoted string: double the quotes; then escape the sed replacement characters.
escaped=$(printf '%s' "$JWT_SECRET" | sed "s/'/''/g; s/[\\/&|]/\\\\&/g")
sed "s|__JWT_SECRET__|$escaped|" /kong/kong.template.yml > /tmp/kong.yml
if grep -q "__JWT_SECRET__" /tmp/kong.yml; then
  echo "refusing to start: JWT secret placeholder was not substituted" >&2
  exit 1
fi
export KONG_DECLARATIVE_CONFIG=/tmp/kong.yml
exec /docker-entrypoint.sh kong docker-start

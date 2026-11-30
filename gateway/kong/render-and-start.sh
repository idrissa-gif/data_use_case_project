#!/bin/sh
# Kong's declarative config cannot read environment variables, and the JWT secret must not live in git:
# render kong.yml with the secret from the environment, then start Kong normally.
set -eu
: "${JWT_SECRET:?JWT_SECRET must be set (see .env.example)}"
# YAML single-quoted string: double the quotes; then escape the sed replacement characters.
escaped=$(printf '%s' "$JWT_SECRET" | sed "s/'/''/g; s/[\\/&|]/\\\\&/g")
sed "s|__JWT_SECRET__|$escaped|" /kong/kong.yml > /tmp/kong.yml
export KONG_DECLARATIVE_CONFIG=/tmp/kong.yml
exec /docker-entrypoint.sh kong docker-start

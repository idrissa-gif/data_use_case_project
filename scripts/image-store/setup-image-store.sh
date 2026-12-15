#!/usr/bin/env bash
# Run ON THE PC THAT STORES THE PRODUCT PICTURES (needs Docker). The platform never runs this itself.
#
# A tiny nginx file store: anyone who can reach it may READ pictures, only the catalog service (user/password
# below) may add or delete them. It listens on 127.0.0.1:9000 only: nothing is exposed on the network, the other
# PC reaches it through an SSH tunnel (`ssh -N market-gpu` forwards localhost:9000).
#
#   DATA_DIR=/path/with/space ./setup-image-store.sh       (default: ~/market-images)
set -euo pipefail

DATA_DIR="${DATA_DIR:-$HOME/market-images}"
CONF_DIR="${CONF_DIR:-$HOME/.market-images-conf}"
NAME="market-images"
IMAGE="nginxinc/nginx-unprivileged:1.27-alpine"     # runs as your own user, so the pictures belong to you
APP_USER="catalog-images"
APP_PASS="$(openssl rand -hex 16)"

if docker ps -a --format '{{.Names}}' | grep -qx "$NAME"; then
  echo "A container named $NAME already exists: docker rm -f $NAME to recreate it." >&2
  exit 1
fi
mkdir -p "$DATA_DIR" "$CONF_DIR"
chmod 700 "$CONF_DIR"

printf '%s:%s\n' "$APP_USER" "$(openssl passwd -apr1 "$APP_PASS")" > "$CONF_DIR/htpasswd"
chmod 600 "$CONF_DIR/htpasswd"

cat > "$CONF_DIR/default.conf" <<'CONF'
server {
    listen 8080;
    root /data;
    client_max_body_size 1m;
    autoindex off;
    server_tokens off;
    dav_methods PUT DELETE;
    create_full_put_path on;
    dav_access user:rw group:r all:r;

    # Names are <product>-<hash>.<jpg|png|webp>: nothing else is stored.
    location ~ "^/P[0-9]{3}-[0-9a-f]{10}\.(jpg|png|webp)$" {
        limit_except GET HEAD {
            auth_basic "images";
            auth_basic_user_file /etc/nginx/htpasswd;
        }
    }
    location / { return 404; }
}
CONF

docker run -d --name "$NAME" --restart unless-stopped --user "$(id -u):$(id -g)" \
  -p 127.0.0.1:9000:8080 \
  -v "$DATA_DIR:/data" \
  -v "$CONF_DIR/default.conf:/etc/nginx/conf.d/default.conf:ro" \
  -v "$CONF_DIR/htpasswd:/etc/nginx/htpasswd:ro" \
  "$IMAGE" >/dev/null

sleep 2
curl -s -o /dev/null -w "store answers (404 expected for an unknown file): %{http_code}\n" http://127.0.0.1:9000/P000-0000000000.png

cat <<OUT

Image store running on 127.0.0.1:9000, pictures are saved in: $DATA_DIR

Send these two lines to your teammate privately (not in the repo, not in an archived chat); they go in .env:
  IMAGES_STORE_USER=$APP_USER
  IMAGES_STORE_PASSWORD=$APP_PASS
OUT

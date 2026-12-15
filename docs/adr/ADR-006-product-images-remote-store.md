# ADR-006 – Product pictures on a remote file store

- Status: accepted
- Scope: Volet 1 (catalog data), Volet 3 (catalog service, gateway, frontend)

## Context

Products need pictures. They must not live in MongoDB (large binary blobs in the document store hurt the working
set and backups) and the laptop running the platform has little free disk, while a teammate's PC has hundreds of
GB. The two machines are reachable only through SSH, and no extra port may be exposed on a shared network.

## Decision

- The catalog document only stores `image_key` (file name); GraphQL exposes it as `Product.imageUrl`
  (`/media/<key>`). Pictures are not part of the data model of the other services.
- Storage is a small **nginx WebDAV store** on the teammate's PC (`scripts/image-store/setup-image-store.sh`), bound
  to `127.0.0.1` and reached through the SSH tunnel (`LocalForward 9000`). Reads are public, `PUT`/`DELETE` need a
  dedicated user that exists only for the catalog service, and only names of the form `P012-<hash>.<jpg|png|webp>`
  are served, so the store cannot be used to host arbitrary files.
- Upload goes through the catalog service (`POST /v1/products/{id}/image`, roles `catalog_manager` and `admin`),
  never straight to the store. The service limits the size (900 KB, under the gateway's 1 MB), checks the file's
  **magic bytes** (JPEG, PNG, WebP; SVG is refused because served from our origin it could run scripts) and names the
  file with a content hash, so a new picture has a new URL and cached copies never go stale. A replaced picture's old
  file is deleted.
- Browsers load pictures from the frontend's own `/media/` path (nginx proxy, GET only, long cache,
  `Content-Security-Policy: sandbox`), so the CSP stays `img-src 'self'` and the store is never visible to clients.
- The chatbot passes the picture URL to the UI (never to the language model), so answers can show product cards.
- If the store or the tunnel is down, listing and ordering keep working; the UI shows a placeholder and an upload
  fails with a clear 503.

## Consequences

- Pictures are not backed up with the databases; the store's folder must be backed up on the teammate's PC.
- Two machines have to be up for pictures to show; the tunnel is a manual `ssh -N` (autossh can supervise it).
- MinIO was considered first (S3 API, already used by the lakehouse) but its container images are no longer
  available from Docker Hub or Quay, so a store built on it could not be set up on a fresh machine.

## Alternatives considered

- *MinIO / S3*: image unavailable, see above.
- *Pictures in MongoDB (GridFS or base64)*: bloats the working set and backups.
- *Pictures on the platform laptop*: not enough disk, and lost with `make reset`.
- *Direct browser upload to the store*: would expose the store's write credentials or require signed URLs.

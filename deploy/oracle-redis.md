# Railway AI with private Oracle Redis

The AI API and RQ worker remain together on Railway. Redis runs on the CoBudget
Oracle host, reached through a supervised SSH local forward. PostgreSQL and
MongoDB are not dependencies of this service.

Python and all runtime dependencies are pinned to the versions recorded before
the migration in `.python-version` and `requirements-production.lock`. Keep the
lock and model compatibility checks together when updating dependencies.

Production settings are private Railway variables:

- `AUTH_SERVER_URL=https://auth.cobudget.app`
- `REDIS_URL` uses the dedicated `ai_training` Redis user, localhost port 16379,
  and database 1. Never copy a production URL into source control.
- `AI_REDIS_SSH_ENABLED=true`
- `AI_REDIS_SSH_HOST=150.136.11.57`
- `AI_REDIS_SSH_USER=cobudget-ai-tunnel`
- `AI_REDIS_SSH_KNOWN_HOSTS` contains the pinned Oracle Ed25519 host key.
- `AI_REDIS_SSH_KEY_B64` contains a dedicated forwarding-only OpenSSH identity.
- `RAILPACK_DEPLOY_APT_PACKAGES=... openssh-client`

The SSH identity can only forward to 127.0.0.1:6379 on Oracle. It cannot open a
shell or other forwarding destinations. Redis ACLs limit the AI identity to
`rq:*`, `training:*` and RQ Pub/Sub channels, without administrative/destructive
commands. Redis has no new public listener or OCI ingress rule.

`start-railway.sh` starts and verifies the tunnel before launching API/worker.
If a supervised child exits, the other children stop and Railway can restart
the service. Temporary identity files use private permissions and are removed
on shutdown. Production credentials are never written into the persistent
data volume.

## Persistent storage

Attach an actual Railway volume at `/app/storage`, not just a directory:

- `AI_FEATURE_STORE_DIR=/app/storage/user_data`
- `AI_MODEL_DIR=/app/storage/models`

Keep a single service replica for this volume. The previous runtime had no
mounted volume; its 17 files were encrypted before deployment so they could
be recovered into the new persistent mount. The Oracle migration tooling
checks file hashes during restoration and refuses to overwrite conflicting
new production files.

Do not delete this AI volume when retiring the Railway database volumes.
Verify the internal health endpoint, a complete RQ job, and preservation of
the stored files after any deployment. All new training producers and workers
must use the same dedicated Oracle Redis connection.

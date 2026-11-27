# Security and Privacy Policy — Local OCR Service

## 1. Security objective

Local OCR Service processes potentially sensitive documents. Its default design must minimize network exposure, filesystem access, data retention and information leakage.

This policy applies to the service, its dependencies, OCR engines, model artifacts, deployment configuration, logs and generated outputs.

## 2. Privacy boundary

The intended runtime boundary is the user's local machine or explicitly controlled private host.

Default behavior:
- Bind the API to `127.0.0.1`.
- Process documents using local libraries and model artifacts.
- Store files and metadata only in configured local directories.
- Make no external OCR, LLM, embedding or analytics calls.
- Do not automatically upload diagnostics.
- Do not silently fall back to cloud services.

Local processing does not guarantee that the host itself is secure. OS access, malware, backups, endpoint security, other local applications and user configuration remain relevant risks.

## 3. Network policy

### Default
- Host: `127.0.0.1`
- No public listener.
- No automatic tunnel.
- No remote administration endpoint.
- No telemetry or analytics.
- No runtime model downloads.

### Optional LAN access
If LAN access is ever enabled, it must require explicit configuration and documentation. The implementation must consider authentication, authorization, TLS or trusted network termination, request limits and threat exposure before enabling it.

Do not treat CORS as an authentication or security mechanism.

The built-in dashboard is served from the same origin as the API. CORS
middleware is intentionally not configured; other browser origins cannot read
API responses by default. This is a browser cross-origin boundary, not
authentication. State-changing requests carrying an `Origin` header are also
restricted to the same loopback origin. Non-browser local clients without an
`Origin` header can still call the loopback API.

### Outbound traffic
Normal OCR inference must not require outbound internet access. Setup-time downloads are separate, user-initiated operations.

Do not add hidden network requests in health checks, error handling, model initialization or telemetry.

## 4. File upload controls

Treat all uploaded documents as untrusted input.

Required protections:
- Maximum request size.
- Maximum file size.
- Maximum page count.
- Maximum image dimensions and pixel count.
- Extension and MIME checks.
- File signature/content validation.
- Safe server-generated filenames.
- Path traversal prevention.
- Processing timeout.
- Safe handling of malformed or encrypted PDFs.
- Protection against oversized/decompression-bomb images where supported.
- Cleanup of partial uploads and failed processing artifacts.

Never concatenate an untrusted filename into a storage path. Never accept arbitrary filesystem paths from an API client.

## 5. Filesystem permissions

- Use dedicated input, temporary, result, model and backup directories.
- Do not recursively scan the user's home directory.
- Do not provide arbitrary file read/write endpoints.
- Use least privilege.
- In Docker, run as a non-root user.
- Mount only required directories.
- Keep runtime data out of the repository.

## 6. Data retention and deletion

Document the retention period for job metadata and outputs.

Required behavior:
- Temporary rendered pages are deleted after processing unless explicitly required for a documented feature.
- Output retention is configurable.
- Expired files are cleaned safely.
- Explicit job deletion removes associated input/output data and metadata according to the documented policy.
- Deletion is idempotent.
- Cleanup must not follow symlinks or escape configured storage roots.

Be precise about deletion guarantees. SSD wear-leveling, filesystem snapshots and external backups can prevent guaranteed physical erasure. Do not claim secure physical erasure unless a verified mechanism exists.

## 7. Logging and error handling

Allowed operational metadata:
- Job ID.
- Status.
- Engine identifier/version.
- Processing duration.
- Safe error code.
- Resource-limit event.

Never log:
- Extracted text.
- Full document content.
- Passwords or secrets.
- Authentication tokens.
- Sensitive absolute paths in client-facing responses.

Sanitize filenames and exception messages. Client responses must not contain stack traces. Local diagnostic logs must also avoid document content.

## 8. Model and dependency supply chain

For each model:
- Record repository/source.
- Record exact revision or version.
- Record file checksums when available.
- Record license and redistribution terms.
- Record expected runtime and artifact format.
- Verify model compatibility before enabling it.

For dependencies:
- Pin tested versions.
- Review licenses.
- Avoid unnecessary packages.
- Update dependencies deliberately.
- Run tests after upgrades.
- Do not execute installation scripts from untrusted model repositories without review.

Do not bundle model weights in source control or container images.

## 9. API abuse and resource exhaustion

Even a localhost service can be called by other local processes or malicious web pages under some browser/network configurations.

Implement:
- Request body limits.
- Upload limits.
- Page and pixel limits.
- Bounded queue capacity.
- Bounded worker count.
- Job timeouts.
- Per-job resource cleanup.
- Safe handling of repeated submissions.
- Clear overload responses.

Do not allow an unlimited queue or unlimited simultaneous model instances.

## 10. Secrets and configuration

- Commit `.env.example`, never a populated `.env`.
- Ignore `.env` and other local `.env.*` files (except the committed example).
- Do not store secrets in source code.
- Do not expose environment variables through health endpoints.
- Do not include secrets in logs or exception messages.
- Use safe defaults and validate configuration at startup.

The initial local-only service may not need API authentication while bound to loopback, but any non-local exposure requires a separate security design.

## 11. Security verification checklist

Before V1:
- [ ] Default bind address is loopback.
- [ ] No cloud OCR or AI provider integration exists.
- [ ] No telemetry or analytics exists.
- [ ] Runtime inference works without internet after setup.
- [ ] Upload limits are enforced.
- [ ] File signatures and actual formats are checked.
- [ ] Path traversal attempts are rejected.
- [ ] Malformed PDFs/images fail safely.
- [ ] Temporary files are cleaned.
- [ ] Retention and deletion are tested.
- [ ] Logs contain no extracted document content.
- [ ] Client errors do not expose stack traces or sensitive paths.
- [ ] Worker and queue limits are enforced.
- [x] RapidOCR inference runs in a reusable spawned process that the parent
  terminates on deadline or cancellation; job and worker shutdown cleanup are
  covered by regression tests.
- [ ] Docker runs as non-root where supported.
- [ ] Model sources and licenses are documented.
- [ ] No model weights, documents, databases or secrets are committed.
- [x] RapidOCR model artifacts are hash-verified; the adapter accepts only the
  verified read-only external model override.
- [ ] Docker image build and final model-artifact exclusion verified (Docker
  daemon unavailable in this environment).
- [ ] Outbound network behavior has been checked during runtime.

## 12. Vulnerability handling

Report security issues privately to the repository maintainer rather than publishing exploit details in an issue. The maintainer should reproduce, assess impact, fix, test and document the issue before public disclosure.

This project is intended for local use. Do not describe it as production-secure for multi-user or public exposure until authentication, authorization, transport security, isolation and operational controls have been designed and independently reviewed.

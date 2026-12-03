# Evidence Image Integrity and Replacement

## 1. Problem

- Missing private evidence image files.
- Frontend attempted to load unavailable images.
- Missing files resulted in HTTP 404 responses.
- No explicit private image availability metadata.

## 2. Backend Changes

- Introduced shared evidence image resolution service.
- Added hasPrivatePhoto to evidence detail responses.
- Preserved session ownership and acquisition guards.
- Restricted protected evidence image access.
- Added path containment validation.
- Preserved private/no-store response handling.
- Supported PNG, JPG, JPEG and WebP.
- Supported thumbnail lookup with original image fallback.

## 3. Frontend Changes

- Added hasPrivatePhoto to API contracts.
- Removed speculative private image requests.
- Preserved public evidence image mappings.
- Improved evidence detail and comparison image rendering.

## 4. Image Inventory

| Category | Count |
|---|---:|
| Public evidence images | 9 |
| Existing private evidence images | 4 |
| Temporary private evidence images | 14 |
| Policy-excluded evidence | 3 |
| Total evidence | 30 |

## 5. AWS Deployment

- Region: ap-southeast-2
- Private storage: /var/lib/case001/evidence-photos/
- New image files: 28
- Preserved existing image files: 5
- Total private image files: 33
- SHA-256 verification: PASS
- Service account read access: PASS
- FastAPI and Django service status: active
- Service restarts during asset installation: 0
- Game database changes: 0

Existing deployment backup:
 /var/lib/case001/evidence-photo-backup-ctg4fqrd

## 6. Security

- Preserved existing IAM policies.
- Removed temporary IAM permission.
- Preserved S3 public access block.
- Used existing private deployment permissions.
- Stored evidence images outside public frontend assets.
- Applied root:case001 ownership and 0640 permissions.
- Removed current temporary S3 objects using delete markers.
- Temporary S3 data versions and delete markers permanently removed.

## 7. Regression Results

| Test | Result |
|---|---|
| Selected image regression | 187 passed, 1 skipped |
| Full backend regression | 5620 passed, 27 skipped |
| Backend failures | 0 |
| Backend duration | 185.86 seconds |
| Frontend spoiler check | PASS |
| Frontend production build | PASS |
| Vite transformed modules | 2056 |
| Frontend build duration | 3.17 seconds |

## 8. Image Replacement Contract

- Use the evidence ID as the image filename.
- Original: {evidence_id}.webp
- Thumbnail: {evidence_id}_thumb.webp
- Validate image decoding and SHA-256 before deployment.
- Back up existing images before replacement.
- Remove conflicting legacy extensions after backup.
- Preserve protected evidence restrictions.
- Do not commit private images to Git.
- Do not publish private images to public S3 or frontend assets.

## 9. Remaining Validation

- Replace temporary illustrations with approved team assets.
- Verify narrative consistency of all temporary images.
- Temporary S3 object version cleanup: PASS.
- Deploy updated backend and frontend code.
- Verify authorized image access in staging.
- Verify cross-session and uncollected evidence access denial.

Temporary illustrations are not approved canonical evidence.
The initial AWS installer supports additions only.
A replacement deployment requires explicit backup and rollback handling.


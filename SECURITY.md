# Security and Privacy

## Supported version

Security and privacy fixes are applied to the latest version on the `main` branch.

## Reporting a problem

Do not open a public issue containing private photos, face images, original files with EXIF/GPS metadata, access tokens, local filesystem paths, or copyrighted source material.

If GitHub private vulnerability reporting is available for this repository, use it for security-sensitive reports. Otherwise, open a minimal public issue that describes the software behavior without attaching private material, so a private follow-up channel can be arranged.

## Data handling

- The repository contains skill instructions, configuration, color data, local helper scripts, and explicitly authorized web-sized showcase images under `examples/`.
- Source photos are read from paths supplied during a task and are not intentionally committed to this repository.
- Local scripts do not require an account or remote database.
- Image-generation or editing services may have their own data policies. Review the policy of the selected service before sending sensitive images.
- Generated files should be saved separately; the skill does not intentionally overwrite source images.

## Public examples

The images currently published under `examples/` were explicitly authorized by the repository owner, converted to web-sized derivatives, stripped of original EXIF/GPS metadata, and reviewed as showcase material. They are not covered by the project's MIT License.

Any additional public example must receive the same authorization and review for privacy, likeness, copyright, trademarks, and visible personal information. Raw source files should remain outside the repository.

## Third-party material

The included MARD palette is a practical color-matching reference. Brand names and third-party image rights remain with their respective owners. A color match does not imply endorsement or official brand affiliation.

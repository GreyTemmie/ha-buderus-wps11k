# Contributing

Start from a branch based on the current default branch. Keep changes focused and explain their impact on existing Home Assistant installations. Preserve upstream attribution in [NOTICE.md](NOTICE.md).

## Local checks

Use a virtual environment with Python 3.12 or 3.13 and install Node.js 22 for the dashboard checks. Run these commands from the repository root.

```sh
python -m pip install PyYAML pyserial
python -m compileall -q custom_components
python tests/validate.py
python tests/smoke.py
node --check dashboard/wps11k-card.js
node tests/card.cjs
```

The smoke test supplies Home Assistant stubs and a simulated USBtin serial port. No physical device is required. State separately which tests used real hardware. Do not post private configuration files, device serial numbers or unredacted logs.

## Review checklist

- Include a test for changed behavior and describe failure handling.
- Keep entity identifiers stable. Document migrations and rollback steps.
- Explain any new CAN request, affected firmware and validation evidence. Preserve the single-write and readback safeguards.
- Update the changelog and relevant documentation.

## Packaging

Keep one integration under `custom_components/`. Match the manifest version to the release tag without its leading `v`. Test a clean checkout before publishing a release. Review the source archive for local settings and private captures.

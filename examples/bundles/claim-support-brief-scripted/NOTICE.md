# What this bundle proves

- Completeness holds for brokered inputs only. A model's parametric knowledge is an undeclared read and cannot be tracked (docs/01 §8).
- The checkpoint is signed. The signature covers bundle.json, which lists every file with its digest. It means only that someone holding the private key signed it. Nothing here protects, rotates or revokes keys.
- Final state of the run: COMPLETED.

## Withheld files

These files are listed in bundle.json but their bytes are not included. Their digests stay visible in the event log and the ledger, so a short secret stored as an artifact could be guessed from its digest.

- `artifacts/63316d96a67bc32e6761e9e3a6ef84028f338943c8b68d90cafd86d62a0638bd` (private_reference)
- `artifacts/a2aa549c9f2fdbb3d5fc3b9c9cda31030fe0078d46053023e9998d9f11cce781` (private_reference)

Withholding a source's bytes does not stop the report and the model replies in this bundle from quoting it. Only a source marked never_export is kept out of every file.

# E42-33 diagram inputs

Open the [offline review](../ADLC_Docs/diagrams/architecture/index.html) to see four cases. Each includes an overview, a network engineering sheet, editable Draw.io, and source diagnostics. The Firewall Premium and VPN Gateway modules each have three source errors. Their packages retain the diagnostic-draft designation. Human visual acceptance remains open.

The [case definitions](cases.json) pin the two source repositories and the logical render timestamp. The [icon map](azure-icon-map.json) binds six visible Terraform resource types to service SVG paths and exact SHA-256 digests in Microsoft's V24 ZIP. The long-label case has a [local one-resource input](inputs/long-label/main.tf).

## Reproduce the review

Use Python 3.11 or newer with the versions in the toolkit’s `requirements/azure-iac.txt`. Supply an extracted V24 icon directory and local Git checkouts containing the two commits in `cases.json`. From the icon archive repository, run:

```powershell
python scripts/build_diagrams.py --toolkit "$toolkit" --corpus "$corpus" --icons "$icons" --check
```

The command reads Git objects at the recorded revisions, builds the four packages in memory and compares the results byte for byte with the checked-in files. Without `--check`, it creates the review if its output directory is absent and verifies an existing review. The full input modules stay in their original repositories. The upstream source links in published HTML open the exact file and line on GitHub. All diagrams, service images, Draw.io files and detail tables open offline.

The build runs the toolkit’s independent coverage checks on the three architecture cases and verifies the 36-character identifier on the label case. For every visible resource it checks the icon manifest, packaged bytes, embedded SVG image and editable Draw.io icon against the type-specific Microsoft original. During the December 7, 2026 review, local Chromium rendered all 26 icon instances in color and all 118 text bounds fit across the eight sheets.

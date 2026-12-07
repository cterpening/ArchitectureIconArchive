# Architecture Icon Archive

[Open the E42-33 diagram review](ADLC_Docs/diagrams/architecture/index.html) in a browser. The four cases include eight SVG diagrams and four editable two-sheet Draw.io files. Firewall Premium shows the Azure Firewall, firewall policy, public IP, subnet and virtual network symbols. The route-association case adds the route-table symbol.

The archive CLI fetches a publisher ZIP, checks its SHA-256, and records each selected SVG and PNG with its original filename and digest. It supports Python 3.11 or later and uses the standard library. The diagrams and their six selected Azure symbols are in Git. Full vendor ZIPs and inventories live in the local `archive/` directory.

## Available sources

| Source ID | Pinned release | SVG and PNG files | Publisher |
| --- | --- | ---: | --- |
| `azure` | V24, used for the diagrams | 714 | [Microsoft Azure](https://learn.microsoft.com/en-us/azure/architecture/icons/) |
| `aws` | July 31, 2026 | 4,035 | [AWS Architecture](https://aws.amazon.com/architecture/icons/) |
| `gcp` | Core products, snapshot `6531a10f58bc` | 38 | [Google Cloud](https://cloud.google.com/icons) |
| `gcp-categories` | Product categories, snapshot `e5bc3abd3527` | 52 | [Google Cloud](https://cloud.google.com/icons) |
| `kubernetes` | Community commit `a620d46` | 242 | [Kubernetes](https://github.com/kubernetes/community/tree/a620d469b204a55912856084eae1f92a299b4852/icons) |

The counts include size, color, format and labeling variants. The [source catalog](catalog/sources.json) records the exact ZIP URLs, full digests, selected directories and publisher usage terms.

## Get icons for a diagram

Run these commands from this repository. `fetch` downloads the selected pack on first use. Subsequent runs verify the retained copy and work offline.

```powershell
python scripts/icons.py list
python scripts/icons.py fetch aws
python scripts/icons.py search aws "Amazon-Simple-Storage-Service" --limit 12
python scripts/icons.py extract aws --match "Amazon-Simple-Storage-Service .svg" --dest .cache/aws-s3
```

Search and extraction match all supplied terms against the original archive path. Extraction preserves the directory structure, so files with the same name at different sizes or in different services stay distinct. Choose a new output directory each time. For Kubernetes, try `python scripts/icons.py search kubernetes "pod.svg"` after fetching the pack.

To reproduce the Azure review, materialize the pinned pack and follow the [diagram rebuild instructions](diagrams/README.md).

```powershell
python scripts/icons.py fetch azure
python scripts/icons.py extract azure --dest .cache/azure-v24
```

## Add a vendor or an internal symbol set

1. Obtain the publisher's ZIP or package your own SVGs and PNGs together. Record the release, source, usage terms and the folders containing the artwork.
2. Compute the ZIP hash with `Get-FileHash -Algorithm SHA256 -LiteralPath ./symbols.zip` on Windows or `sha256sum symbols.zip` on Linux. Compare it with a publisher checksum when one is supplied. The catalog pins the bytes selected for this archive.
3. Add an entry to `sources` in [catalog/sources.json](catalog/sources.json). The required fields are `name`, `release`, `page`, `terms`, `licenseNote`, `url` and `sha256`. Use the existing entries as examples. For internal artwork, `page` and `terms` can name local documents relative to the catalog file. Set `url` to `null` for a manually supplied ZIP. Optional `includePrefixes` entries are case-sensitive ZIP directory paths ending in a slash.
4. Import the local file with `python scripts/icons.py fetch my-symbols --file ./symbols.zip`, or use `python scripts/icons.py fetch my-symbols` for a pinned HTTPS download. Verify, search and extract it using the same commands as the included packs.
5. Give changed bytes or a changed directory selection a new release name. Commit the catalog change so the previous pin stays in Git history.

The inventory lives at `archive/<source-id>/<release>/manifest.json` beside the original `source.zip`. Keep both together for backup or offline handoff, subject to the publisher's terms. Use the global `--archive` option before the command to choose a different storage directory. Older stored releases remain available by name, for example `python scripts/icons.py verify azure --release v24`. Verification rechecks the archive digest and the image inventory. The original ZIP also retains the publisher's accompanying files.

## Verify the process

```powershell
python -m unittest discover -s tests
python scripts/icons.py verify azure
```

The archive tests run on synthetic ZIPs without network access. The [diagram checks](diagrams/README.md) separately compare the actual embedded service images, editable drawings and source evidence against the pinned inputs.

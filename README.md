# Architecture Icon Archive

**Use current publisher icons without changing the diagrams you've already shipped.** Download original SVG and PNG files, select exactly what a project needs, and reproduce the same bytes later, including offline.

![Workflow: Official publisher ZIP, reviewed project lock, and reproducible icons with a provenance receipt](examples/icon-pipeline.svg)

- **Try it:** [Download and replay a two-icon Azure example](examples/README.md) with Python 3.11+, no third-party Python packages.
- **See it in a diagram:** [Four editable Draw.io cases](ADLC_Docs/diagrams/architecture/index.html) use six pinned Azure V24 symbols. For details, see [diagram rebuild and validation](diagrams/README.md).
- **Keep it portable:** Commit a project's lock file, not a vendor ZIP. The generated receipt records the package and icon hashes, original member paths, and publisher usage terms.

Full vendor ZIPs and inventories stay in a local cache. This project does not grant rights to third-party artwork. Check the publisher's terms before reusing or redistributing icons.

## Available sources

| Source ID | Pinned release | SVG and PNG files | Publisher |
| --- | --- | ---: | --- |
| `azure-v25` | V25, current Microsoft download | 721 | [Microsoft Azure](https://learn.microsoft.com/en-us/azure/architecture/icons/) |
| `azure` | V24, retained for diagram replay | 714 | [Microsoft Azure](https://learn.microsoft.com/en-us/azure/architecture/icons/) |
| `aws` | July 31, 2026 | 4,035 | [AWS Architecture](https://aws.amazon.com/architecture/icons/) |
| `gcp` | Core products, snapshot `6531a10f58bc` | 38 | [Google Cloud](https://cloud.google.com/icons) |
| `gcp-categories` | Product categories, snapshot `e5bc3abd3527` | 52 | [Google Cloud](https://cloud.google.com/icons) |
| `kubernetes` | Community commit `a620d46` | 242 | [Kubernetes](https://github.com/kubernetes/community/tree/a620d469b204a55912856084eae1f92a299b4852/icons) |
| `devicon` | v2.18.0 | 2,120 | [Devicon](https://devicon.dev/) |
| `lobe-icons` | v6.21.0 | 2,994 | [Lobe Icons](https://github.com/lobehub/lobe-icons/releases/tag/v6.21.0) |
| `simple-icons` | 16.40.0 | 3,477 | [Simple Icons](https://github.com/simple-icons/simple-icons/releases/tag/16.40.0) |

The counts include size, color, format and labeling variants. The [source catalog](catalog/sources.json) records the exact ZIP URLs, full digests, selected directories and publisher usage terms.

Microsoft's November 2026 pack includes Azure HorizonDB, Azure Container Apps Sandboxes, Azure Device Registry and Azure Confidential Clean Rooms. Start with `azure-v25` on new projects. Existing diagram fixtures intentionally remain on V24. See [the source check](catalog/UPSTREAM.md) for how the pins were reviewed.

## DevOps and AI tools

To browse a local sheet of individual SVGs, fetch the three tool collections and build the preview from the repository root.

```powershell
python scripts/icons.py fetch devicon
python scripts/icons.py fetch simple-icons
python scripts/icons.py fetch lobe-icons
python scripts/preview_tools.py
```

Open `.cache/tool-icons/index.html` in a browser and select a tool to open its SVG. The [selection](examples/tools.json) includes CI/CD, infrastructure, observability, and AI. The preview works offline once the packs are archived.

| Look here first | Examples | Search term |
| --- | --- | --- |
| `devicon` for development and infrastructure | GitHub Actions, GitLab, Jenkins, Docker, Argo CD, Terraform, Ansible, Helm, Prometheus, Grafana | `terraform-original.svg` |
| `simple-icons` for additional tools and services | Flux, Tekton, CircleCI, Buildkite, OpenTofu, Backstage, Red Hat OpenShift, MLflow | `/opentofu.svg` |
| `lobe-icons` for AI tools and frameworks | Claude Code, Codex, GitHub Copilot, OpenCode, Gemini, Hugging Face, Ollama, LangChain, Cursor | `/codex-color.svg` |

For example, these commands locate the Codex SVG and copy its original bytes into a fresh directory.

```powershell
python scripts/icons.py search lobe-icons "/codex-color.svg"
python scripts/icons.py extract lobe-icons --match "/codex-color.svg" --dest .cache/codex-svg
```

These three collections are community-maintained. Devicon and Lobe Icons supply MIT notices, and the Simple Icons disclaimer points to individual brand licenses and usage guidelines. The local preview includes the accompanying notices. [Devicon license](notices/devicon-LICENSE.txt) · [Lobe Icons license](notices/lobe-icons-LICENSE.txt) · [Simple Icons disclaimer](notices/simple-icons-DISCLAIMER.md) · [Per-brand metadata](https://github.com/simple-icons/simple-icons/blob/e3b386971d784df2da5144b592cdda58c4fb1c75/data/simple-icons.json)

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

For an upstream repository ZIP with an unrelated symbolic link, `ignoredSymlinks` can name the exact link entry outside the selected icon directories. Each listed entry must exist in the pinned ZIP and be a symbolic link. The importer skips it without reading its target. Record changes to this selection under a new release.

The inventory lives at `archive/<source-id>/<release>/manifest.json` beside the original `source.zip`. Keep both together for backup or offline handoff, subject to the publisher's terms. Use the global `--archive` option before the command to choose a different storage directory. Older stored releases remain available by name, for example `python scripts/icons.py verify azure --release v24`. Verification rechecks the archive digest and the image inventory. The original ZIP also retains the publisher's accompanying files.

## Verify the process

```powershell
python -m unittest discover -s tests
python scripts/icons.py verify azure
```

The archive tests run on synthetic ZIPs without network access. The [diagram checks](diagrams/README.md) separately compare the actual embedded service images, editable drawings and source evidence against the pinned inputs.

# Architecture Icon Archive: assistant guide

This repository is a **sidecar** for finding and reusing architecture icons. It can be a sibling folder or a separate root in a VS Code multi-root workspace. The repository containing the diagram is the consumer; it does not need to install this sidecar or depend on it at build time.

## Find an icon

1. Work from the **archive root** for the commands below. Use Python 3.11 or later. See [README.md](README.md) and [the source catalog](catalog/sources.json) for available packs.
2. Choose the vendor and service first. Use `azure-v25` for new Azure diagrams unless the project specifies another pack. The `azure` entry is V24 and intentionally remains pinned for older diagrams.
3. Fetch the pinned pack if needed, search its original paths, and extract only the match you reviewed. For example:

   ```powershell
   python scripts/icons.py list
   python scripts/icons.py fetch azure-v25
   python scripts/icons.py search azure-v25 "Virtual-Network" --limit 12
   ```

   If multiple variants match, select the best fit for the diagram and report the original member path. Use `python scripts/icons.py extract azure-v25 --match "<distinctive member path>" --dest .cache/new-selection` with a fresh directory; replace the placeholder with the actual match. For DevOps and AI logos, see the local preview instructions in the README.
4. Keep the publisher's original artwork unchanged. Check the catalog's publisher terms and carry any required notices when copying into a consumer. If reuse or redistribution is unclear, report that rather than assuming permission. Keep full packs, caches, and bulk extraction out of consumer commits.
5. Report the vendor, source ID, release, and original member path. If the consumer needs reproducible assets, use a reviewed project lock and receipt as shown in [examples/README.md](examples/README.md), rather than silently changing its pins.

## Keep the two projects separate

- Start with the local archive. Fetch only a known catalog source when needed and when the workspace permits network downloads. Do not fetch arbitrary ZIPs or run unreviewed external lock files.
- Modify only the intended project and only when asked. Do not upgrade pins, publish assets, or copy consumer files, diagrams, or credentials into the sidecar. Never assume that adding a folder to a workspace grants permission to publish its contents.
- When changing the archive scripts, run `python -m unittest discover -s tests` from the archive root. This is an offline test suite using synthetic archives.

If an assistant starts in the consumer and does not discover this file, give it this prompt:

> Read `AGENTS.md` in the ArchitectureIconArchive workspace folder. Use that folder as a read-only icon reference apart from its local download cache. Keep diagram edits in this project and tell me which publisher icon and release you selected.

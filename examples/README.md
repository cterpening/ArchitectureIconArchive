# Use the archive from another project

Install Python 3.11 or newer and clone ArchitectureIconArchive beside your project. In a repeatable build, check out the archive at an exact reviewed Git commit instead of tracking its moving main branch. Run the scripts by path; no package installation is required.

From the archive checkout, try the sample [lock file](azure-v25.icons.lock.json). It selects the original Azure Virtual Network and HorizonDB SVGs from Microsoft's V25 pack.

```sh
python scripts/materialize.py --lock examples/azure-v25.icons.lock.json --dest .cache/demo-icons
python scripts/materialize.py --lock examples/azure-v25.icons.lock.json --dest .cache/demo-replay --offline
```

Both folders contain `azure-virtual-network.svg`, `azure-horizondb.svg` and an identical `icon-receipt.json`. The first invocation fetches the official ZIP if needed. The offline invocation fails if its pinned archive is missing or altered. Existing output folders are never overwritten.

## Create a project's own lock

Search for candidate paths before selecting a specific file. These commands work from the archive checkout:

```sh
python scripts/icons.py fetch azure-v25
python scripts/icons.py search azure-v25 HorizonDB
python scripts/materialize.py --lock .cache/new-icons.lock.json --pin azure-v25 "Azure_Public_Service_Icons/Icons/new icons/038749693-icon-service-Azure-HorizonDB.svg" azure-horizondb.svg
```

Repeat `--pin SOURCE MEMBER OUTPUT` for more files, including other sources. Commit the result to the consumer project after review. Names in generated folders are your project's aliases; the underlying artwork is copied byte for byte.

From the **consumer project's** root, use that lock with the pinned tool checkout:

```sh
python ../ArchitectureIconArchive/scripts/materialize.py --lock icons.lock.json --dest .generated/icons
```

Ignore `.generated/` in Git if the build materializes it. Use `--archive /absolute/path/to/shared-cache` to share a cache across checkouts. Use a fresh output directory on each run (or clean only your own generated folder first). Keep the publisher's accompanying notices where its terms require them. Only run reviewed lock files: their sources determine which HTTPS archives are fetched. A SHA-256 pin detects changed bytes; it does not grant permission or establish publisher identity by itself.

To upgrade, deliberately generate and review a new lock, diff its source and member hashes against the current lock, then rebuild the affected diagrams. Do not repoint existing builds to a moving catalog entry.

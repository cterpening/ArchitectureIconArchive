# Publisher refresh log

## December 9, 2026

| Source | Evidence | Decision |
| --- | --- | --- |
| [Azure](https://learn.microsoft.com/en-us/azure/architecture/icons/) | Microsoft's download links to V25. The official ZIP passed inventory and contained 721 selected SVGs, including HorizonDB and Container Apps Sandboxes. | Add `azure-v25`; keep `azure` on V24 for existing diagram replay. |
| [AWS](https://aws.amazon.com/architecture/icons/) | The publisher says it releases in January, April and July, not Q4. The pinned July 31 ZIP matched its recorded digest. | Retain July 31. |
| [Google Cloud](https://cloud.google.com/icons) | Both official ZIPs matched the pinned digests. | Retain core and category snapshots. |
| [Kubernetes](https://github.com/kubernetes/community/commits/master/icons/) | Latest commit affecting the icons directory matched the existing pin. | Retain `a620d46`. |
| [Devicon](https://github.com/devicons/devicon/releases/latest) | Publisher's latest release was `v2.18.0`. | Retain. |
| [Lobe Icons](https://github.com/lobehub/lobe-icons/tags) | Newest `v6` root-suite tag was `v6.21.0`. GitHub's repo-wide Latest release can refer to a different package. | Retain the matched static asset snapshot. |
| [Simple Icons](https://github.com/simple-icons/simple-icons/releases/latest) | Publisher's latest release was `16.40.0`. | Retain. |

The V24-to-V25 inventory has eight added paths and one omitted path (the V24 Microsoft Discovery SVG). The 713 shared paths have identical bytes. All six diagram fixture pins still match V24.

## How to review a candidate

1. Start with the official publisher page or matching release series. Resolve tags to immutable commits for GitHub ZIPs.
2. Download the candidate to temporary storage. Record the SHA-256 and publisher URL; compare the publisher checksum if published. For rolling URLs, changed bytes are a new snapshot, even when the URL stays the same.
3. Inspect directory prefixes, terms and inventory before adding a catalog pin. Compare names and hashes with the prior inventory. Run an exact-member materialization before promoting a candidate.
4. Review removals and changed files before updating any consumer lock. A failed fetch is **unchecked**, not **unchanged**. Never add a full publisher ZIP to this Git repository.

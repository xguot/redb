# Frontend reuse and attribution

This starter adapts the React frontend from Xiyuan Guo's `rare-earth` project
for REDB issue #11. It was copied from the local working tree, including
uncommitted UI improvements, rather than importing that repository's Git history.
Its upstream `NOTICE.md` supplies the following attribution for the reused code:

- `src/lib/crystal.js` adapts element colors, sizes, covalent radii, heuristic
  bonding rules, and the fractional-to-Cartesian matrix from
  `rareearthdb_cpanel/frontend/src/components/ThreeViewer.jsx`.
- `src/components/CpanelScene.jsx` adapts the cpanel `AtomGroup`, `BondLines`,
  and `HighlightedBonds` rendering components. `src/lib/crystal-model.js`
  adapts its fractional centering and spatial-hash bonding;
  `src/lib/elements.js` adapts its periodic-table layout.
- Interface colors map the Modus Operandi and Modus Vivendi palettes by
  Protesilaos Stavrou. The palettes are published under CC0 at
  <https://protesilaos.com/emacs/modus-themes-colors>.
  Upstream: <https://github.com/protesilaos/modus-themes>.
  Emacs theme code is not included.
- React, React DOM, Three.js, React Three Fiber, Drei, Lucide, Vite, and
  other dependencies retain their respective upstream licenses. The lockfile
  records dependency versions and license metadata; installed packages contain
  their upstream notices.
- Materials Project, NEMAD, and UNC Charlotte MMI were design/reference
  inspirations. This implementation is not affiliated with those services.

Changes for this handoff add synthetic-data labeling, remove the workflow panel
and original-file download controls, and present reference identifiers as plain
fictional IDs. Original datasets, generated real-data snapshots, licensed
examples, deployment bundles, credentials, and source Git history are excluded.
This notice grants no dataset redistribution rights and does not assign a new
license to the reused application code.

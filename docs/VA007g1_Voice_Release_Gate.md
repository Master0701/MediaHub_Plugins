# VA-007g.1 - Voice DEV release gate (historical)

Historical development record: superseded by the regular Voice Assistant v0.1.0 source and the current release workflow. The current gate checks actual manifest status and excludes private variants; the regular nulltest version is selected automatically. License integrity checks remain separate from redistribution rights.

The existing release assistant and GitHub release workflow reject the Voice Assistant as a publishable plugin, including inherited assets. The DEV manifest remains unchanged. The public source archive excludes the DEV directory. The existing clean-worktree policy remains in effect; pending DEV changes must not be staged by the release assistant. Use a clean, independent release worktree when appropriate. No release is performed by this patch.

Local license audit: `python voice_release_gate.py --phase audit --tools-root <MediaHub-Tools>` checks the 67 pinned files from VA-007g Fix 1. This is an integrity audit, not a rights clearance. CI does not need the separate Tools repository for unrelated plugin releases. The voice gate stays blocked even with all hashes correct.

Still open: exact corresponding source/build evidence, model rights, runtime and model Tool Manager integration and Tools/AI-Node distribution gates. No license requests sent. No changes to the Raspberry Pi installer. No general Tools release workflow is added.

Before a future approved release, update the existing pending release notes through the existing release assistant. Do not remove the voice gate until the outstanding review and packaging tests have been completed.

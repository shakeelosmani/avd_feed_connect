# Flathub submission — AVD Feed + Connect (Flathub edition)

This folder is a **staging area** for the Flathub manifest. It does not affect
the app's own repo build or the self-hosted (GitHub Pages / `.flatpakref`) build.

- Manifest: [`io.github.shakeelosmani.avd_feed_connect.yml`](./io.github.shakeelosmani.avd_feed_connect.yml)
- Patches it needs: [`patches/`](./patches) (copied from the repo's `patches/`)

## How Flathub maintenance works (where this lives long-term)

This staging copy is **not** what Flathub consumes. The flow is:

1. **Prep/staging (here).** Keep and lint the Flathub manifest on a branch of
   this repo (`flathub-edition`), so it's version-controlled and reviewable.
   This is the *only* role of this folder.
2. **Submit.** Copy the manifest + `patches/` into a **fork of
   `flathub/flathub`**, on a branch named *exactly* the app id, and open a PR
   against the **`new-pr`** branch (not `master` — that's what auto-closed the
   Sept 2026 attempts, flathub#10069/#10070).
3. **After merge, Flathub creates a dedicated repo**
   `flathub/io.github.shakeelosmani.avd_feed_connect`. **That becomes the
   canonical home of the Flathub manifest** — you get commit access and maintain
   it there (push updates, add committers). The manifest no longer lives in this
   repo; this staging copy is just for reference/diffing.
4. **Updates after that** are either a push to that repo, or — because the app
   module has `x-checker-data` — the **Flatpak External Data Checker bot** opens
   a PR when you tag a new `vX.Y.Z` release, which you review and merge.

So: a branch here is the right place to *draft* it; the *maintained* manifest
ends up in the Flathub-owned repo, kept in sync by the update bot on each tag.

## How this differs from the app-repo manifest (only what Flathub requires)

1. **No Teams call-optimization add-in.** That plugin fetches crates and a
   ~150 MB prebuilt libwebrtc at build time; Flathub builds are offline and
   from-source, so it can't be built there. The app degrades gracefully — the
   "Optimize Teams calls" toggle goes inert when the plugin is absent. Teams
   optimization stays exclusive to the self-hosted build.
2. **One graphics socket** — `--socket=x11` only (Flathub forbids x11+wayland).
3. **No `--socket=session-bus`** — theme-follow uses the Settings portal; tray,
   notifications, keyring and the workspace extension use specific `--talk-name`.
4. **No `--filesystem=home`** — see the tradeoff below.
5. **App module pinned to the released tag** `v0.14.1` (+ commit) with
   `x-checker-data`, instead of a floating commit.

## Linter status

- `flatpak-builder-lint manifest …` → **clean** (no errors/warnings/info).
- `flatpak-builder-lint appstream …metainfo.xml` → **validation successful**.

(Run locally with the installed `org.flatpak.Builder`:
`flatpak run --command=flatpak-builder-lint org.flatpak.Builder manifest io.github.shakeelosmani.avd_feed_connect.yml`)

## Permissions a reviewer will ask about

- **`--device=all`** — needed for webcam (camera redirection, rdpecam/V4L). FreeRDP's
  V4L HAL opens `/dev/video*` directly and can't use the camera portal. We can drop
  camera redirection from the Flathub build if direct device access isn't acceptable.
- **`--share=network`** — feed discovery, Entra sign-in, RDP gateway (core function).
- **`--socket=pulseaudio`** — RDP audio + mic. **`--socket=pcsc`** — smartcard (PIV/CAC).
- **`--talk-name=org.freedesktop.secrets`** — stores only the OAuth refresh token in
  the login keyring.

## Known tradeoff: the "Home folder" shared-folder option

Dropping `--filesystem=home` means the **"Home folder"** choice in Shared-folder
redirection won't work in the Flathub build (the FreeRDP child can't see `$HOME`).
Opening a downloaded `.rdp` still works via the portal file chooser. If we want the
Home-folder share back, add `--filesystem=home` and request a home-access exception
during review (it's then flagged, not clean). Decide before submitting.

## Submission steps

1. Fork https://github.com/flathub/flathub.
2. In your fork, create a branch **named exactly** `io.github.shakeelosmani.avd_feed_connect`.
3. Copy this folder's contents to the repo root:
   ```bash
   cp io.github.shakeelosmani.avd_feed_connect.yml <flathub-fork>/
   cp -r patches <flathub-fork>/
   ```
4. Commit, push, open a PR **to `flathub/flathub` base branch `new-pr`**.
5. Complete the submission checklist in the PR template (incomplete checklist
   auto-closed the last attempt). `flathubbot` builds it; a reviewer follows up.
6. On merge, maintain it in the new `flathub/io.github.shakeelosmani.avd_feed_connect` repo.

Docs: https://docs.flathub.org/docs/for-app-authors/submission

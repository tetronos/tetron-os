# HOWTO: roll your own TetronOS ISO

Each step is a short explanation followed by the command. Run everything from the `tetron-os` checkout unless a step says otherwise. Three ISOs can be rolled:

- `server`: small, ssh, tetron, wifi firmware (a laptop with only wifi can get online).
- `server-fw`: the server with all hardware firmware (graphics, network cards, sound).
- `desktop`: tetron-wm desktop, browser, app store, sound, all firmware.

## 1. What you need

A Linux machine with about 40 GB free disk, 8 GB spare RAM and KVM. The ISO is built inside a throwaway Debian 13 VM, so your own system stays untouched. Install the tools:

    sudo apt install git make python3 qemu-system-x86 qemu-utils xorriso rsync openssh-client curl cpu-checker

Check that KVM works (the command must print `KVM acceleration can be used`):

    kvm-ok

Your user must be in the `kvm` group (log out and in again after this):

    sudo usermod -aG kvm $USER

Install Docker too (`sudo apt install docker.io`, then `sudo usermod -aG docker $USER` and log in again). It builds kmscon, our console program, from its Debian source in step 6, and it runs the optional `make test-debs`.

## 2. Get the repository

The ISO is assembled from the released `.deb` files of the components (tetron, tetron-tui, tetron-wm and so on), which are downloaded during the build. You only need this one repository.

    git clone https://github.com/tetronos/tetron-os
    cd tetron-os

Already cloned? Update it:

    git pull --ff-only

## 3. Check the repository is clean and in sync

A clean repository has nothing uncommitted. In sync means no commits ahead of or behind origin. Both numbers of the second command must be `0`.

    git status -sb
    git fetch && git rev-list --left-right --count HEAD...@{u}

Work on a branch, never directly on `main`:

    git switch -c packaging/bump-components-$(date +%Y%m%d)

`packaging/extra/` holds hand-built test debs (version suffix `~dev`). A build with `TAG=` (step 8) puts everything in it into the image, so it must be empty for a release:

    ls packaging/extra

## About the manifest

`packaging/manifest.toml` is the single list of every `.deb` the ISO is made from. Nothing else decides which version of a component goes in. Each package is one `[[package]]` block with a `kind` that says where it comes from.

- `kind = "deb"`: a component built and published by its own repository (tetron, tetron-tui, tetron-wm, tetron-browser, tetron-appstore, tetron-stt). The block gives the release `url` and a `sha256_url`. The build downloads the file, checks the checksum and uses it unchanged.
- `kind = "meta"`: a metapackage made here from the block alone, no download. It only carries `depends` and a description, for example `tetronos-server`, `tetronos-firmware` and `tetronos-desktop`.
- `kind = "local"`: a package made here from the files under `packaging/files/<name>/`, for example `tetronos-branding` and `tetronos-live-config`.
- `kind = "source"`: a package built here from a Debian source package inside a throwaway `debian:trixie` container, for example `kmscon` (built without OpenGL, so the console needs no graphics libraries). The first build takes a few minutes, the result is kept in `packaging/cache/source/`.

The fields you will touch most:

- `version` and `revision`: the deb is `name_version-revision`. For a release deb the version is the release tag without the `v`, and the revision is almost always `1`.
- `url` and `sha256_url`: both contain the tag and the file name, so a version bump changes the `version` line and both URLs. Step 5 does this for you.
- `depends`: relations between packages built here. Write `"name (>= FLOOR)"` and `"name (<< NEXT_MINOR)"`, never `=`. The floor is the lowest revision that has what the dependent needs, the ceiling keeps one minor release of the packages built here together.
- `smoke`: a command run after install to prove the binary works, for example `tetron --version`.

Rules to remember:

- A package built here (kind `meta` or `local`) gets a new `revision` with every change, because the apt repository holds one `.deb` per version.
- An add-on's minor version is never above the tetron core's. An add-on may stay on an older minor when it has nothing to ship, so a tetron 0.16.x core with add-ons on 0.15.x is normal.
- Read the comment at the top of the manifest for the full rules, including `breaks` and `replaces` when a file moves between packages.

See what the manifest currently builds, without building:

    python3 packaging/build.py --list-debs

## 4. Check the pinned versions against the latest releases

The ISO takes the newest published release of each component, tagged `vMAJOR.MINOR.PATCH` (tags with a `-` suffix are pre-releases and skipped). This lists, for each component repository, the version the manifest pins and the latest release. It reads the public tags with git, no login needed. A line starting `DIFF` means the pin is old.

    python3 scripts/pins.py check

## 5. Update the pins

This rewrites the version and both URLs of every component that is behind. The `tetron-wm` family (`tetron-wm`, `-desktop`, `-essentials`, `-recommended`, `-extras`) moves together because they share one release.

    python3 scripts/pins.py update

Review what changed, then commit on your branch:

    git diff
    git commit -am "packaging: the ISO takes the latest component releases"

If a new release needs a package the manifest does not have, the build fails later with `has no installation candidate`. Add a `[[package]]` block for it by copying a neighbouring `kind = "deb"` block, then commit again.

For an ISO you only use yourself, build from this branch. For an ISO other people will use, land the pin commit on `main` first (a pull request, merged with rebase) and build from the merged `main`: a rebase merge gives the commit a new id, so an ISO built from the branch does not match what is on `main`.

    git switch main && git pull --ff-only
    git log --oneline -1        # must be the pins commit

## 6. Check the packaging

This downloads every pinned `.deb`, verifies its checksum, builds the TetronOS metapackages and builds kmscon from its source in a container into `packaging/out/`. The kmscon build takes a few minutes the first time. A `HTTP Error 504` retry line is normal, GitHub is sometimes slow.

    python3 packaging/build.py

Run the unit tests of the packaging code:

    python3 packaging/tests/test_build.py

Check the project rules (no GUI stack in the server image, package relations, parity tables):

    python3 reconcile.py > /dev/null && echo rules ok

Optional and slow, needs Docker: install the debs in a clean container and upgrade from the previous release. Run it before a public release.

    make test-debs

## 7. Create the build VM (once)

The VM is a Debian 13 image under QEMU, about 40 GB of disk. This step takes a few minutes and is only needed the first time.

    make vm-create

Check it starts and stop it again if you wish (`make iso` starts it by itself):

    make vm-start
    make vm-stop

## 8. Build the ISOs

The server ISO, about 500 MB. The finished file lands in `out/` and the full log in `out/logs/`.

    make iso EDITION=server

The server edition with all firmware, for real hardware (graphics, network cards, sound), about 900 MB. The name carries `-fw`, `tetronos-server-fw-YYYYMMDD-amd64.iso`. The plain server already has the wifi firmware and the wifi stack (`tetronos-firmware-wifi`); `FIRMWARE=all` adds the rest (`tetronos-firmware`).

    make iso EDITION=server FIRMWARE=all

The desktop ISO, about 1.5 GB. It always has all firmware, so its name has no `-fw`: `tetronos-desktop-YYYYMMDD-amd64.iso`.

    make iso EDITION=desktop

Same-name ISOs are never overwritten, the older one is moved to `out/archive/`.

The date in the file name is the build machine's date in UTC, so it can differ from your local date around midnight. The commands below use `*` for it.

To name a release, add `TAG`. The file is then `tetronos-server-v0.16.0-YYYYMMDD-amd64.iso`, and every `.deb` in `packaging/extra/` goes into the image (it must be empty, step 3):

    make iso EDITION=server TAG=v0.16.0
    make iso EDITION=desktop TAG=v0.16.0

## 9. Check the result

List the newest files. The name carries the edition and the date (and the tag, if you gave one), for example `tetronos-server-YYYYMMDD-amd64.iso`. The `.packages` file lists every package inside.

    ls -lht out/*.iso out/*.packages | head

Confirm the new versions are inside the ISO, and that no test deb got in (the count must be 0):

    grep -E '^tetron' out/tetronos-server-*-amd64.packages
    grep -c '~dev' out/tetronos-server-*-amd64.packages

The start of the build log names where each package came from. For a release every component line ends with `(release deb)`, and there is no `extra deb:` line:

    grep -E 'release deb|extra deb' out/logs/$(ls -t out/logs | head -1)

Write down a checksum to share with the ISO. Run it in the directory of the file, so the checksum file names the file without a path:

    cd out && sha256sum tetronos-server-*-amd64.iso | tee tetronos-server.iso.sha256 && cd ..

## 10. Boot it

Try it in a VM first. Never test a new ISO on real hardware before it works in a VM.

    qemu-system-x86_64 -enable-kvm -m 4G -cdrom out/tetronos-server-*-amd64.iso -boot d

The repository can also boot an ISO unattended, in BIOS and in UEFI mode, and wait for the login prompt (`PASS` and exit code 0 mean it booted; the last number is the timeout in seconds). It needs `ovmf` and writes its logs and screenshots to `out/boot-*`:

    tests/boot-live.sh out/tetronos-server-*-amd64.iso bios 300
    tests/boot-live.sh out/tetronos-server-*-amd64.iso uefi 300

To write it to a USB stick (replace `/dev/sdX` with the stick, check with `lsblk`, everything on it is lost):

    lsblk
    sudo dd if=out/tetronos-server-*-amd64.iso of=/dev/sdX bs=4M status=progress conv=fsync

## 11. All of it in one script

`scripts/roll-iso.sh` runs steps 3 to 8 and stops at the first problem. It checks the repository is clean and in sync, checks every pin against the latest release tag, builds the debs, runs the tests and the rules check, then builds the ISOs. It never changes a pin for you: when a pin is old it tells you to run step 5 and run it again.

    scripts/roll-iso.sh                 # server, server-fw and desktop
    scripts/roll-iso.sh server          # one ISO
    scripts/roll-iso.sh server-fw desktop

## Upgrade a running system to the next tier

The tiers are cumulative metapackages from the tetronos apt repository, so one command moves a system up. Server to server with firmware:

    sudo apt install tetronos-firmware

Server or server with firmware to desktop (adds the desktop, the browser, the app store, speech to text, polkit, sound and the desktop defaults):

    sudo apt install tetronos-desktop

apt follows Recommends, and some Debian packages recommend X11 tools that do nothing on a console system: an X terminal (zutty, through xdg-utils), the X client tools (x11-utils) and the GTK window decoration plugin (through mpv and ffmpeg, which pulls GTK 3). Nothing depends on them; remove them after the upgrade (the Desktop ISO never has them):

    sudo apt purge zutty x11-utils libdecor-0-plugin-1-gtk
    sudo apt autoremove

TetronOS installs no GUI on its own; installing one yourself (xfce4, for example) works as usual. A later update can bring one back in the rare case a package newly recommends it; the same lines remove it again.

A running ssh server stays enabled during the upgrade, so a remote machine stays reachable.

## Troubleshooting

A build that fails prints the last lines of the log. Find the first real error in the full log:

    grep -nE '^E:' out/logs/$(ls -t out/logs | head -1)

- `Package X has no installation candidate`: a component now needs a package the manifest does not carry. See step 5.
- `HTTP Error 504` that ends the build: run it again, downloads are retried but GitHub can stay down for a while.
- `rm: cannot remove 'chroot/dev/pts/...': Operation not permitted` on the next build: the failed build left mounts in the VM. Unmount them and clear that edition's work folder (replace `desktop` as needed):

      scripts/vm.sh ssh 'mount | grep /var/tmp/build/desktop | awk "{print \$3}" | sort -r | while read m; do sudo umount -l "$m"; done'
      make clean EDITION=desktop

- `VM does not start`: check `kvm-ok`, that you are in the `kvm` group, and that port 2222 is free, or set `VM_PORT=2223`.
- Disk full: `scripts/out-report.sh out` shows sizes. Old ISOs in `out/archive/` can be removed by hand, nothing is deleted for you.

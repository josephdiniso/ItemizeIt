# Tests and downloads

GitHub Actions runs the unit tests on Python 3.10 and 3.12 and checks JavaScript
syntax for pushes to `main`, `v*` tags, and pull requests. Pushes and manual
**Run workflow** requests also build both native downloads after tests pass.

## Release downloads

Use [GitHub Releases](https://github.com/josephdiniso/ItemizeIt/releases/latest)
for public downloads, with no GitHub account required:

| Download | Package | Target |
| --- | --- | --- |
| [Linux](https://github.com/josephdiniso/ItemizeIt/releases/latest/download/ItemizeIt-linux-x86_64.tar.gz) | `ItemizeIt-linux-x86_64.tar.gz` | Linux x86_64 with glibc 2.35+ |
| [Intel Mac](https://github.com/josephdiniso/ItemizeIt/releases/latest/download/ItemizeIt-macos-x86_64.zip) | `ItemizeIt-macos-x86_64.zip` | Intel Mac, macOS 15 or newer |

The Linux build is expected to work on modern glibc-based distributions, including
Ubuntu 22.04+ and Debian 12+. Ubuntu 22.04 is the build and test platform, not an
Ubuntu-only restriction; other distributions have not yet been verified.
ARM, musl-based systems such as Alpine, and older glibc versions are not supported
by this package.

Extract the download. On Linux, keep the entire `ItemizeIt` directory together
and run `./ItemizeIt/ItemizeIt`. On macOS, open `ItemizeIt.app`. The macOS app is
not notarized; macOS may require approval in Privacy & Security before opening.
Python and static web assets are bundled. A browser is still required.

With no arguments, the app starts the local web UI. CLI arguments also work, for
example `./ItemizeIt/ItemizeIt --db /path/to/itemizeit.db serve`.
Database and export defaults are unchanged; no user data is included in downloads.
Each build is smoke-tested from its extracted archive: bundled assets, import,
categorization, export, and shutdown. Release downloads do not have the 14-day
expiration of temporary Actions artifacts.

## Publish a release

Push a version tag pointing to the desired commit:

```sh
git tag v0.1.0
git push origin v0.1.0
```

Use a new version for each release. After tests and both native builds pass,
the workflow uploads both packages to a draft release, then publishes it as
the latest release. README download links automatically point to that version.
Failed builds do not publish a release. A failed upload can be retried by rerunning
the workflow; existing draft assets are replaced.

For development builds, use **Actions > Tests and builds > a run > Artifacts**.
These downloads are wrapped in an extra ZIP and expire after 14 days.

## Build locally

Use an x86_64 machine running the target OS; these are native builds, not cross-compiles.
CI uses Ubuntu 22.04 and `macos-15-intel`, with Python 3.12 for packaging.
The app itself remains standard-library-only; PyInstaller is a build dependency.

```sh
python3 -m venv .venv-build
.venv-build/bin/python -m pip install -r requirements-build.txt
.venv-build/bin/python scripts/build.py
```

On Linux, verify the result with:

```sh
.venv-build/bin/python scripts/smoke_build.py dist/ItemizeIt-linux-x86_64.tar.gz
```

On macOS, pass `dist/ItemizeIt-macos-x86_64.zip` instead.

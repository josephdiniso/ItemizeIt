# Tests and downloads

GitHub Actions runs the unit tests on Python 3.10 and 3.12 and checks JavaScript
syntax for pushes to `main`, `v*` tags, and pull requests. Pushes and manual
**Run workflow** requests also build both native downloads after tests pass.

Under **Actions > Tests and builds > a successful run > Artifacts**, download:

| Artifact | Contents | Target |
| --- | --- | --- |
| `ItemizeIt-ubuntu-22.04-x86_64` | `ItemizeIt-linux-x86_64.tar.gz` | Linux x86_64 with glibc 2.35+ |
| `ItemizeIt-macos-intel` | `ItemizeIt-macos-x86_64.zip` | Intel Mac, macOS 15 or newer |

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
categorization, export, and shutdown. Artifacts expire after 14 days.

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

# Code signing policy

Status: **application to SignPath Foundation not yet submitted — current builds are not signed.**

Once accepted: Free code signing provided by [SignPath.io](https://about.signpath.io/), certificate by
[SignPath Foundation](https://signpath.org/).

## Team roles

| Role | Member |
|---|---|
| Authors (committers) | [LL82Kals](https://github.com/LL82Kals) |
| Reviewers (every change from a non-committer) | [LL82Kals](https://github.com/LL82Kals) |
| Approvers (manual approval of every signing request) | [LL82Kals](https://github.com/LL82Kals) |

Multi-factor authentication is required for every team member, on GitHub and on SignPath.

## How binaries are built

* Binaries are built only by GitHub Actions ([.github/workflows/stp-build.yml](.github/workflows/stp-build.yml))
  from the source in this repository, with pinned Python packages
  ([packaging/requirements-build.txt](packaging/requirements-build.txt)) and third party binaries checked by SHA-256.
* Only files built by this project are submitted for signing: `STPDashboard.exe` and the installer
  `STP-Dashboard-<version>-Setup.exe`. Third party binaries are never signed with this project's certificate.
* Product name is always `STP Dashboard`; the product version is the release version.
* Every release needs a manual approval of the signing request. A release is published by hand.

## Privacy

STP Dashboard collects no personal data. Its only network connection is the update check against GitHub Releases,
which can be turned off in the settings window. Full text, in French: [PRIVACY.txt](PRIVACY.txt).

## Third party components

All components are open source; licenses are listed in [THIRD-PARTY.txt](THIRD-PARTY.txt) and [licenses](licenses).

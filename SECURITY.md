# Security policy

## Supported versions

Only the latest release and the `main` branch receive fixes.
A station updates with *System › Status › Update*, or `~/BirdSuite/scripts/update_birdnet.sh`.

## Reporting a vulnerability

Please report a vulnerability privately, never in a public issue:
open the repository's **Security** tab and choose **Report a vulnerability**.
Describe what is affected, how to reproduce it and what an attacker could do; leave out passwords, tokens and the coordinates of your station.

You get an answer within a week.
A confirmed problem is fixed in a release, and the release notes credit the reporter unless they prefer otherwise.

## Scope

A BirdSuite station is meant for a home or field network, not for the open internet.
Do not forward its web port from your router; reach it from outside through a VPN.

## Accepted risks

- **The web server shares the station user's group.** The web server (`caddy`) is a member of the station user's group, and the settings folder `config/` and the database are group-writable, so code running as the web server could write them directly.
The pages themselves run as the station user, every SQL value they send is bound (no injection path was found in the security runs), and the web server only serves files and passes requests to them.
Moving every write behind a narrow helper would be a large change for a low risk, so this is accepted and documented (issue #171, 2026-12-17).

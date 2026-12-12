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

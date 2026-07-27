# Changelog

## 0.5.0 - 2026-07-27

- Renamed the project and application from Quick RDP to RDPShift.
- Adopted clean `rdp-shift` launcher, desktop, wallet, and data identifiers.

## 0.4.0 - 2026-07-27

- Replaced the simple destination prompt with an MSTSC-style connection dialog.
- Added a collapsed Advanced options section for resolution, full-screen mode,
  text clipboard sharing, and clipboard file transfer.
- Kept all options session-only; no profiles or recent-host records are saved.

## 0.3.0 - 2026-07-27

- Switched the session window from experimental SDL FreeRDP to XFreeRDP.
- Restored KWin's normal close action; closing the window disconnects without
  logging out the remote Windows session.
- Assigned a stable `rdp-shift` window class for Plasma task matching.

## 0.2.0 - 2026-07-27

- Replaced the SDL credential prompt with a native Qt 6 dialog ordered
  Username, Password, Domain.
- Added visible status during certificate checking and Windows session startup.
- Explicitly disabled relative mouse input and mouse grabbing to prevent
  pointer drift in windowed sessions.
- Continued passing both destinations and credentials through an anonymous
  descriptor rather than process arguments or files.

## 0.1.0 - 2026-07-27

- Initial privacy-focused KDE launcher for SDL FreeRDP 3.
- Added certificate fingerprint pinning with explicit first-use and change
  approval.
- Added HMAC-obscured host lookup and AES-256-GCM-encrypted fingerprints.
- Isolated FreeRDP state in the per-user runtime tmpfs.
- Added portable user-level installation and automated tests.

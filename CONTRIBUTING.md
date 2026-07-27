# Contributing

Bug reports, compatibility results, documentation improvements, and focused
security reviews are welcome.

Before submitting a change:

1. Run `python3 -m unittest discover -s tests -v`.
2. Run `python3 -m py_compile rdp-shift`.
3. Confirm that no hostname, certificate, plaintext fingerprint, credential,
   or test key has entered the repository.
4. Keep the launcher profile-free and avoid enabling device, drive, printer,
   microphone, or file-clipboard redirection by default.

Please report security issues according to `SECURITY.md`, not in a public
issue.

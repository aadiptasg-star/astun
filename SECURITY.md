# Security and privacy

ASTUN is a personal-use assistant intended for a trusted local environment. It can interact with the operator's files, microphone, camera, Android devices and televisions. Do not expose it as a public service or operate it with administrator privileges.

## Safe defaults

- Keep `ASTUN_ENABLE_UNSANDBOXED_PYTHON=0`. The current subprocess-based execution feature is not a sandbox; if enabled, Python runs with the permissions of your OS account.
- Restrict `ASTUN_ALLOWED_ROOTS` to dedicated, non-sensitive folders. Do not approve entire drives or system directories.
- Review approval requests and proposed code before confirming. File backups and undo cover tracked writes, not arbitrary side effects or all device actions.
- Bind the mobile API to `127.0.0.1`, use a strong private bearer token, and use encrypted, authenticated private access for any remote connection. Never port-forward this API directly to the public internet.
- Only authorize ADB connections to devices you own or have permission to manage; disconnect debugging when it is not needed.
- Do not enter secrets into AI prompts or index sensitive documents unless you understand and accept the data sent to cloud services.

## Protecting private information

Keep `.env`, credentials, device addresses, local databases, ChromaDB collections, private knowledge documents, screenshots, audio recordings, backups and action logs out of Git.

If a key or token is committed accidentally, rotate or revoke it immediately. Removing the file from the latest commit does not remove it from Git history.

## Limitations

The confirmation layer, file path checks and mobile tool allowlist reduce risk but are not a security boundary against all attacks. ASTUN does not currently provide OS-level sandboxing, per-user isolation, a remote approval workflow or a complete audit of every action. It is not suitable for untrusted users or production deployments.

## Reporting an issue

Do not post sensitive data, credentials, live device addresses or exploit details in a public issue. Use the repository's private vulnerability reporting process if available, or contact the maintainer privately. Provide a sanitized reproduction, expected behavior and observed behavior.

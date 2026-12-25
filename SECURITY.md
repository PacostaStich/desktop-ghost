# Security Policy

## Supported Versions

Only the latest released version of **Desktop Ghost** receives security fixes.

| Version | Supported          |
| ------- | ------------------ |
| 1.0.x   | :white_check_mark: |
| < 1.0   | :x:                |

## Reporting a Vulnerability

Please **do not** report security vulnerabilities through public GitHub issues.

Instead, report them privately using GitHub's built-in security advisory flow:

1. Go to the **Security** tab of this repository:  
   https://github.com/PacostaStich/desktop-ghost/security/advisories/new
2. Fill in the advisory form with:
   - A clear description of the issue and its potential impact.
   - Steps to reproduce it (including Windows version, Python version, and the target app if relevant).
   - Any proof of concept or suggested fix, if you have one.

If private vulnerability reporting is not available, open a minimal issue asking the maintainer for a private contact channel—without sharing exploit details or sensitive information publicly.

## What to Expect

- **Acknowledgement**: I aim to reply within a few days (typically within 72 hours).
- **Assessment**: I will confirm whether the issue can be reproduced and evaluate its severity.
- **Fix & Disclosure**: Once a fix is ready, it will be released and credited if you would like. Please allow time for a fix before disclosing details publicly.

## Scope & Considerations

Desktop Ghost runs locally on Windows to inspect windows, take temporary screenshots, and send targeted background input without stealing focus. Security reports are especially welcome for issues such as:

- Temporary screenshot files not being cleaned up or being written outside the intended temporary location.
- Unintended input or actions sent to the wrong window or process.
- Unexpected command execution or unsafe handling of window titles, text inputs, or file paths.
- Bypassing expected local boundaries when running the server.

Note that Desktop Ghost operates under the same Windows user permissions as the process running your AI agent (such as Antigravity, Claude, Cursor, or another MCP client). It does not elevate privileges, and limitations caused by Windows security boundaries (such as UIPI blocking input to elevated/administrator windows) are expected behavior rather than vulnerabilities.

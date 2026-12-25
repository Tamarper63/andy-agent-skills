# Review checklist

<!-- Generated from checklist.json by `scripts/check_security_review.py checks-doc`. Edit checklist.json, then regenerate. -->

Checklist version 1.0.0. Each area gets one coverage status in the ledger: `reviewed`, `not-applicable` (with the reason) or `not-assessable` (with a gap record). The ASVS IDs name the OWASP ASVS 5.0.0 requirements or sections to look up; the check texts are short paraphrases, not the standard's text. Top 10 categories come from each CWE's mapping in OWASP Top 10:2025 and are used to group findings only. Sources and their limits: [sources.md](sources.md).

## injection: Injection into interpreters

- Question: Can untrusted data change the structure of an SQL query, a shell command, evaluated code or a server-side template?
- ASVS 5.0.0: V1.2.4, V1.2.5, V1.3.2, V1.3.7, V2.2.1, V2.2.2
- OWASP Top 10:2025: A05 Injection
- CWE: CWE-89 Improper Neutralization of Special Elements used in an SQL Command; CWE-78 Improper Neutralization of Special Elements used in an OS Command; CWE-77 Improper Neutralization of Special Elements used in a Command; CWE-94 Improper Control of Generation of Code; CWE-1336 Improper Neutralization of Special Elements Used in a Template Engine; CWE-20 Improper Input Validation
- Scanner support: SQL, shell, dynamic-code and template rules for Python, JavaScript/TypeScript, Java, Go and PHP
- Check:
  - SQL: queries use parameters or an ORM query API; no query text is built from input (V1.2.4).
  - OS commands: programs are started with an argument list and no shell, or input is encoded for the shell (V1.2.5).
  - Dynamic code: no eval/exec/new Function on data an untrusted party influences (V1.3.2).
  - Templates: templates are not built from input; input reaches templates only as variables (V1.3.7).
  - Input validation at a trusted layer for the fields that reach these interpreters (V2.2.1, V2.2.2).

## cross-site-scripting: Cross-site scripting and output encoding

- Question: Is untrusted data written into HTML or JavaScript without encoding for its context?
- ASVS 5.0.0: V1.2.1, V1.2.3, V1.3.1, V3.2.2
- OWASP Top 10:2025: A05 Injection
- CWE: CWE-79 Improper Neutralization of Input During Web Page Generation
- Scanner support: autoescape, innerHTML-family and PHP echo rules
- Check:
  - Template autoescaping stays on; values marked safe are traced to their origin (V1.2.1).
  - DOM writes use text APIs; innerHTML, document.write, dangerouslySetInnerHTML or v-html receive only sanitized HTML (V3.2.2, V1.3.1).
  - Data placed in script blocks or JSON is encoded for that context (V1.2.3).

## access-control: Authorization and object access

- Question: Does every function and record access check the caller's permission on the server, for the specific object?
- ASVS 5.0.0: V8.2.1, V8.2.2, V8.3.1, V8.3.3, V8.4.1
- OWASP Top 10:2025: A01 Broken Access Control, A06 Insecure Design
- CWE: CWE-862 Missing Authorization; CWE-863 Incorrect Authorization; CWE-284 Improper Access Control; CWE-639 Authorization Bypass Through User-Controlled Key; CWE-269 Improper Privilege Management
- Scanner support: none: read the route and handler code
- Check:
  - Each route or handler that reads or changes data checks the caller's permission at the server (V8.2.1, V8.3.1).
  - Object identifiers from the request are checked against the caller (no access to another user's record by changing an id) (V8.2.2, V8.3.3).
  - Tenant boundaries are enforced in queries (V8.4.1).
  - Role or privilege changes are restricted to authorized callers.

## request-forgery-and-redirects: Server-side request forgery and redirects

- Question: Can a request make the server call a URL of the requester's choice, or redirect a user to an untrusted site?
- ASVS 5.0.0: V1.3.6, V13.2.4, V15.3.2, V3.7.2
- OWASP Top 10:2025: A01 Broken Access Control
- CWE: CWE-918 Server-Side Request Forgery; CWE-601 URL Redirection to Untrusted Site
- Scanner support: HTTP-client rules for Python and JavaScript/TypeScript
- Check:
  - Outgoing requests to URLs influenced by input use an allowlist of hosts, schemes and ports (V1.3.6, V13.2.4).
  - Server-side HTTP clients do not follow redirects unless intended (V15.3.2).
  - Redirect targets from input are restricted to allowed destinations (V3.7.2).

## browser-controls: Browser-facing controls: CORS, cookies, cross-site requests

- Question: Do CORS, cookie attributes and request-forgery defenses limit what other sites can do with a user's session?
- ASVS 5.0.0: V3.4.2, V3.3.1, V3.3.4, V3.5.1
- OWASP Top 10:2025: A01 Broken Access Control, A02 Security Misconfiguration
- CWE: CWE-942 Permissive Cross-domain Security Policy with Untrusted Domains; CWE-614 Sensitive Cookie in HTTPS Session Without 'Secure' Attribute; CWE-1004 Sensitive Cookie Without 'HttpOnly' Flag; CWE-352 Cross-Site Request Forgery (CSRF)
- Scanner support: CORS wildcard rule; cookies and CSRF need reading
- Check:
  - Access-Control-Allow-Origin is a fixed value or an allowlist, never every origin for credentialed or sensitive resources (V3.4.2).
  - Session cookies set Secure and HttpOnly (V3.3.1, V3.3.4).
  - State-changing requests are protected against cross-site request forgery (V3.5.1).

## authentication: Authentication

- Question: Is every sensitive function behind authentication, and is there no alternate path around it?
- ASVS 5.0.0: V6.2, V6.3.1, V6.3.2, V6.3.4
- OWASP Top 10:2025: A07 Authentication Failures
- CWE: CWE-287 Improper Authentication; CWE-306 Missing Authentication for Critical Functionality; CWE-288 Authentication Bypass Using an Alternate Path or Channel
- Scanner support: none: read the authentication configuration and route decorators or middleware
- Check:
  - Sensitive routes require authentication; no debug, test or legacy route bypasses it (V6.3.4).
  - Brute-force and credential-stuffing controls exist on login (V6.3.1).
  - No default accounts or built-in credentials (V6.3.2).
  - Password handling follows V6.2 (length, no truncation or modification).

## sessions-and-tokens: Sessions and self-contained tokens

- Question: Are session tokens generated, verified and accepted safely?
- ASVS 5.0.0: V7.2.1, V7.2.3, V9.1.1, V9.1.2, V9.2.1, V9.2.3, V10
- OWASP Top 10:2025: A04 Cryptographic Failures
- CWE: CWE-347 Improper Verification of Cryptographic Signature
- Scanner support: JWT verification rules
- Check:
  - Session tokens are verified by a trusted backend and are random and unique (V7.2.1, V7.2.3).
  - Self-contained tokens (JWT) are verified by signature with an allowlist of algorithms, never none (V9.1.1, V9.1.2).
  - Token lifetime and audience are checked (V9.2.1, V9.2.3).
  - OAuth and OIDC flows follow V10 when present.

## cryptography: Cryptography and random values

- Question: Are approved algorithms, password hashing functions and cryptographically secure random values used?
- ASVS 5.0.0: V11.3.1, V11.3.2, V11.4.1, V11.4.2, V11.5.1
- OWASP Top 10:2025: A04 Cryptographic Failures
- CWE: CWE-327 Use of a Broken or Risky Cryptographic Algorithm; CWE-328 Use of Weak Hash; CWE-916 Use of Password Hash With Insufficient Computational Effort; CWE-330 Use of Insufficiently Random Values; CWE-338 Use of Cryptographically Weak Pseudo-Random Number Generator (PRNG)
- Scanner support: weak-hash, password-hash and insecure-random rules
- Check:
  - No broken ciphers or modes such as ECB (V11.3.1, V11.3.2).
  - No MD5 or SHA-1 for security purposes (V11.4.1).
  - Passwords are stored with a password hashing function such as Argon2id, scrypt, bcrypt or PBKDF2 (V11.4.2).
  - Tokens, secrets, nonces and reset codes come from a cryptographically secure generator (V11.5.1).

## transport-security: Transport security

- Question: Is TLS used and are certificates verified on outgoing connections?
- ASVS 5.0.0: V12.2.1, V12.3.1, V12.3.2
- OWASP Top 10:2025: A07 Authentication Failures
- CWE: CWE-295 Improper Certificate Validation
- Scanner support: TLS verification rules
- Check:
  - External connections use TLS (V12.2.1, V12.3.1).
  - TLS clients verify certificates and host names; verification is never switched off (V12.3.2).

## file-handling: File handling

- Question: Can input choose a file path, a file type that is executed, or a file to include?
- ASVS 5.0.0: V5.2.2, V5.3.1, V5.3.2, V5.4.1
- OWASP Top 10:2025: A01 Broken Access Control, A05 Injection, A06 Insecure Design
- CWE: CWE-22 Improper Limitation of a Pathname to a Restricted Directory; CWE-434 Unrestricted Upload of File with Dangerous Type; CWE-98 Improper Control of Filename for Include/Require Statement in PHP Program
- Scanner support: path-from-request and PHP include rules
- Check:
  - File paths are built from internal identifiers, not user-supplied names (V5.3.2); user-supplied names are validated or ignored (V5.4.1).
  - Uploaded files are checked for type and stored where they cannot be executed (V5.2.2, V5.3.1).
  - include/require and similar loaders never take a path from input.

## deserialization-and-parsing: Deserialization, parsers and object binding

- Question: Can untrusted data be deserialized into objects, resolve XML external entities, or set fields it should not?
- ASVS 5.0.0: V1.5.1, V1.5.2, V15.3.3
- OWASP Top 10:2025: A02 Security Misconfiguration, A08 Software or Data Integrity Failures
- CWE: CWE-502 Deserialization of Untrusted Data; CWE-611 Improper Restriction of XML External Entity Reference; CWE-915 Improperly Controlled Modification of Dynamically-Determined Object Attributes
- Scanner support: deserialization, YAML and XML rules
- Check:
  - No native deserialization (pickle, ObjectInputStream, unserialize, unsafe YAML) of data another party can write (V1.5.2).
  - XML parsers disable external entities and DTDs (V1.5.1).
  - Request data is bound only to allowed fields (mass assignment) (V15.3.3).

## configuration: Security configuration

- Question: Is debug or development behavior switched off for production, and are internal details kept out of responses?
- ASVS 5.0.0: V13.4.2, V13.4.5, V13.4.6
- OWASP Top 10:2025: A02 Security Misconfiguration
- CWE: CWE-489 Active Debug Code
- Scanner support: debug rule
- Check:
  - Debug modes are off in production configuration (V13.4.2).
  - Internal documentation and monitoring endpoints are not exposed unintentionally (V13.4.5).
  - Responses do not reveal detailed backend versions (V13.4.6).

## secrets: Hard-coded secrets

- Question: Are credentials, keys or tokens written in the source or committed configuration?
- ASVS 5.0.0: V13.3.1, V13.3.2
- OWASP Top 10:2025: A07 Authentication Failures
- CWE: CWE-798 Use of Hard-coded Credentials
- Scanner support: scan_secrets.py (known key formats, private keys, credential assignments, high-entropy values)
- Required scan: `reviewed` needs the secret scan (scan_secrets.py) in the ledger.
- Check:
  - No credentials, keys or tokens in source code or committed configuration; secrets come from a secret store or the environment (V13.3.1).
  - Access to secrets follows least privilege (V13.3.2).

## data-protection: Sensitive data exposure

- Question: Does the code send, return or log more sensitive data than needed?
- ASVS 5.0.0: V14.2.1, V14.2.6, V15.3.1, V16.2.5
- OWASP Top 10:2025: A01 Broken Access Control, A09 Security Logging & Alerting Failures
- CWE: CWE-200 Exposure of Sensitive Information to an Unauthorized Actor; CWE-532 Insertion of Sensitive Information into Log File
- Scanner support: none: read serializers, response models and logging calls
- Check:
  - Sensitive data is not put in URLs (V14.2.1).
  - Responses return only the fields required (V14.2.6, V15.3.1).
  - Logs do not contain secrets or sensitive personal data beyond what policy allows (V16.2.5).

## errors-and-logging: Error handling and security logging

- Question: Do errors fail safely without leaking details, and are security events logged without injection?
- ASVS 5.0.0: V16.3.1, V16.3.2, V16.4.1, V16.5.1, V16.5.3
- OWASP Top 10:2025: A10 Mishandling of Exceptional Conditions
- CWE: CWE-209 Generation of Error Message Containing Sensitive Information; CWE-703 Improper Check or Handling of Exceptional Conditions; CWE-755 Improper Handling of Exceptional Conditions
- Scanner support: none: read exception handlers and logging setup
- Check:
  - Unexpected errors return a generic message; stack traces and internal details stay in logs (V16.5.1).
  - Exceptions do not leave the application in an unsafe state (fail closed) (V16.5.3).
  - Authentication and authorization failures are logged (V16.3.1, V16.3.2).
  - Log entries encode data to prevent log injection (V16.4.1).

## supply-chain: Third-party components

- Question: Do the pinned dependencies have published vulnerability records, and are components current?
- ASVS 5.0.0: V15.2.1, V15.2.4
- OWASP Top 10:2025: A03 Software Supply Chain Failures
- CWE: CWE-1104 Use of Unmaintained Third Party Components; CWE-1395 Dependency on Vulnerable Third-Party Component
- Scanner support: list_dependencies.py (--osv only with permission)
- Required scan: `reviewed` needs list_dependencies.py run with `--osv` (user permission) and every package answered. Without it, the area is `not-assessable` with gap result UNAVAILABLE, or `not-applicable` when the dependency scan found no packages.
- Check:
  - Each pinned dependency is checked against a vulnerability database (OSV) with the user's permission (V15.2.1).
  - Dependencies come from the expected repositories (V15.2.4).
  - Unpinned or unmaintained components are named as a limit.

## memory-safety: Memory safety in unmanaged code

- Question: Where the code is C, C++ or uses unsafe blocks or native extensions, are buffer bounds and object lifetimes handled safely?
- ASVS 5.0.0: V1.4.1, V1.4.2, V1.4.3
- OWASP Top 10:2025: no mapped category
- CWE: CWE-787 Out-of-bounds Write; CWE-416 Use After Free; CWE-125 Out-of-bounds Read; CWE-122 Heap-based Buffer Overflow; CWE-121 Stack-based Buffer Overflow
- Scanner support: none: the scanners do not cover C or C++
- Check:
  - Memory-safe string and copy functions, bounds checks (V1.4.1).
  - Integer overflow checks on sizes and indexes (V1.4.2).
  - Freed memory is not used again (V1.4.3).

## Severity

P0, P1 and P2 are the repository's severity tokens; these are this skill's meanings for them. They are engineering judgment of impact and reachability, not CVSS scores, and are set independently of the confidence in exploitability below.

- `P0`: Untrusted input demonstrably reaches a dangerous sink with no effective control on the quoted path; or a live-looking credential is exposed in the code or committed configuration; or a sensitive function has no authentication or authorization.
- `P1`: A weakness that needs a precondition (an account, a specific configuration, user interaction) or a partial bypass of a control to exploit; or a pinned dependency with an OSV record.
- `P2`: A hardening or defence-in-depth gap: a protection missing where another control is in place, or a weakness with no direct path from untrusted data.

## Confidence in exploitability

- `confirmed`: Every step from the untrusted source to the sink is quoted from inspected code, the source is reachable by an untrusted party in the inspected code, and no adequate sanitizer or check is on the path.
- `likely`: The path is quoted, but one link rests on code or configuration that was not inspected (a caller, a framework default, a deployment setting).
- `possible`: The dangerous construct is present and untrusted data could plausibly reach it, but the path could not be traced to a source in the inspected code.

## Findings that need a source-to-sink path

A finding with one of these CWE ids needs a `path` whose first step is a `source` and whose last step is a `sink`, each quoted at its file and line: CWE-20, CWE-22, CWE-77, CWE-78, CWE-79, CWE-89, CWE-94, CWE-98, CWE-434, CWE-502, CWE-601, CWE-611, CWE-639, CWE-918, CWE-1336.

## Verified CWE vocabulary

Use these ids and names. Another CWE id may be used only after checking it on cwe.mitre.org; the ledger check warns about ids outside this list.

| CWE | Name | Top 10:2025 | Verified by |
| --- | --- | --- | --- |
| CWE-20 | Improper Input Validation | A05 | CWE-TOP25-2026 |
| CWE-22 | Improper Limitation of a Pathname to a Restricted Directory | A01 | CWE-TOP25-2026 |
| CWE-77 | Improper Neutralization of Special Elements used in a Command | A05 | CWE-TOP25-2026 |
| CWE-78 | Improper Neutralization of Special Elements used in an OS Command | A05 | CWE-TOP25-2026 |
| CWE-79 | Improper Neutralization of Input During Web Page Generation | A05 | CWE-TOP25-2026 |
| CWE-89 | Improper Neutralization of Special Elements used in an SQL Command | A05 | CWE-TOP25-2026 |
| CWE-94 | Improper Control of Generation of Code | A05 | CWE-TOP25-2026 |
| CWE-98 | Improper Control of Filename for Include/Require Statement in PHP Program | A05 | CWE-TOP25-2026 |
| CWE-121 | Stack-based Buffer Overflow | - | CWE-TOP25-2026 |
| CWE-122 | Heap-based Buffer Overflow | - | CWE-TOP25-2026 |
| CWE-125 | Out-of-bounds Read | - | CWE-TOP25-2026 |
| CWE-200 | Exposure of Sensitive Information to an Unauthorized Actor | A01 | CWE-TOP25-2026 |
| CWE-209 | Generation of Error Message Containing Sensitive Information | A10 | CWE-API |
| CWE-269 | Improper Privilege Management | A06 | CWE-TOP25-2026 |
| CWE-284 | Improper Access Control | A01 | CWE-TOP25-2026 |
| CWE-287 | Improper Authentication | A07 | CWE-TOP25-2026 |
| CWE-288 | Authentication Bypass Using an Alternate Path or Channel | A07 | CWE-TOP25-2026 |
| CWE-295 | Improper Certificate Validation | A07 | CWE-API |
| CWE-306 | Missing Authentication for Critical Functionality | A07 | CWE-TOP25-2026 |
| CWE-327 | Use of a Broken or Risky Cryptographic Algorithm | A04 | CWE-API |
| CWE-328 | Use of Weak Hash | A04 | CWE-API |
| CWE-330 | Use of Insufficiently Random Values | A04 | CWE-API |
| CWE-338 | Use of Cryptographically Weak Pseudo-Random Number Generator (PRNG) | A04 | CWE-API |
| CWE-347 | Improper Verification of Cryptographic Signature | A04 | CWE-API |
| CWE-352 | Cross-Site Request Forgery (CSRF) | A01 | CWE-API |
| CWE-416 | Use After Free | - | CWE-TOP25-2026 |
| CWE-434 | Unrestricted Upload of File with Dangerous Type | A06 | CWE-TOP25-2026 |
| CWE-489 | Active Debug Code | A02 | CWE-API |
| CWE-502 | Deserialization of Untrusted Data | A08 | CWE-TOP25-2026 |
| CWE-532 | Insertion of Sensitive Information into Log File | A09 | CWE-API |
| CWE-601 | URL Redirection to Untrusted Site | A01 | CWE-API |
| CWE-611 | Improper Restriction of XML External Entity Reference | A02 | CWE-API |
| CWE-614 | Sensitive Cookie in HTTPS Session Without 'Secure' Attribute | A02 | CWE-API |
| CWE-639 | Authorization Bypass Through User-Controlled Key | A01 | CWE-API |
| CWE-693 | Protection Mechanism Failure | A06 | CWE-TOP25-2026 |
| CWE-703 | Improper Check or Handling of Exceptional Conditions | A10 | CWE-API |
| CWE-755 | Improper Handling of Exceptional Conditions | A10 | CWE-API |
| CWE-787 | Out-of-bounds Write | - | CWE-TOP25-2026 |
| CWE-798 | Use of Hard-coded Credentials | A07 | CWE-API |
| CWE-862 | Missing Authorization | A01 | CWE-TOP25-2026 |
| CWE-863 | Incorrect Authorization | A01 | CWE-TOP25-2026 |
| CWE-915 | Improperly Controlled Modification of Dynamically-Determined Object Attributes | A08 | CWE-API |
| CWE-916 | Use of Password Hash With Insufficient Computational Effort | A04 | CWE-API |
| CWE-918 | Server-Side Request Forgery | A01 | CWE-TOP25-2026 |
| CWE-942 | Permissive Cross-domain Security Policy with Untrusted Domains | A02 | CWE-API |
| CWE-1004 | Sensitive Cookie Without 'HttpOnly' Flag | A02 | CWE-API |
| CWE-1104 | Use of Unmaintained Third Party Components | A03 | CWE-API |
| CWE-1336 | Improper Neutralization of Special Elements Used in a Template Engine | - | CWE-API |
| CWE-1395 | Dependency on Vulnerable Third-Party Component | A03 | CWE-API |

## Sources

- ASVS-5.0.0: [OWASP Application Security Verification Standard 5.0.0](https://github.com/OWASP/ASVS/releases/tag/v5.0.0_release), 5.0.0 (release published 2025-05-30): IDs checked against the release CSV (sha256 6124dba176dc...) on 2026-12-21. Use: verification standard: the basis of the checklist.
- TOP10-2025: [OWASP Top 10:2025](https://owasp.org/Top10/2025/), 2025 release. Use: awareness document: grouping and prioritising findings only.
- CWE-TOP25-2026: [2026 CWE Top 25 Most Dangerous Software Weaknesses](https://cwe.mitre.org/top25/archive/2026/2026_cwe_top25.html), 2026 edition, page updated 2026-12-15. Use: weakness vocabulary (ids and names).
- CWE-API: [MITRE CWE REST API, weakness entries](https://cwe-api.mitre.org/api/v1/cwe/weakness/), read 2026-12-17. Use: existence and names of CWE ids outside the Top 25.
- OSV-API: [OSV API, POST /v1/querybatch](https://google.github.io/osv.dev/post-v1-querybatch/), read 2026-12-17. Use: dependency vulnerability lookup (opt-in).

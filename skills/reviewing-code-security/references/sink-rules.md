# Sink and source rules

<!-- Generated from sink-rules.json by `scripts/find_security_sinks.py rules-doc`. Edit sink-rules.json, then regenerate. -->

Rules version 1.0.0. A hit is a line to inspect, not a vulnerability: trace the path from an untrusted source to the sink, then record a finding or dismiss the candidate with its reason. `sink` rules produce candidates that the ledger must account for; `source` rules mark untrusted input as starting points for tracing. Precision is a judgment of how often a hit is a real candidate: high (few constant or safe matches), medium, low (many matches to dismiss).

| Rule | Kind | Languages | CWE | ASVS | Precision | Matches | Known misses and false matches |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `py-sql-fstring` | sink | python | CWE-89 | V1.2.4 | high | SQL text built with an f-string passed to execute() or text() | Same line only: a query built in a variable first is matched by py-sql-built-string instead. |
| `py-sql-concat` | sink | python | CWE-89 | V1.2.4 | medium | SQL text joined with + or % or .format() inside execute() | Same line only; a constant joined with + is also matched and must be dismissed with its reason. |
| `py-sql-built-string` | sink | python | CWE-89 | V1.2.4 | medium | SQL statement built in a string with interpolation or concatenation | Finds the string, not its use: trace where the string is executed. Lines that call execute() are left to the other SQL rules. Multi-line strings are matched only on their first line. A string over 500 characters, or a SELECT clause over 200 characters before FROM, is not matched. |
| `py-shell-command` | sink | python | CWE-78 | V1.2.5 | high | Command run through a shell: os.system, os.popen, or subprocess with shell=True | shell=True on a later line of a multi-line call is not matched. A constant command is also matched and must be dismissed. |
| `py-dynamic-code` | sink | python | CWE-94 | V1.3.2 | high | Dynamic code execution: eval(), exec() | Method calls such as model.eval() are excluded; literal_eval is not matched. |
| `py-unsafe-deserialization` | sink | python | CWE-502 | V1.5.2 | high | Deserialization that can run code: pickle, marshal, shelve, dill, jsonpickle | Matches every use; loading a file the application wrote itself is a dismissal reason only when no other party can write it. |
| `py-yaml-unsafe-load` | sink | python | CWE-502 | V1.5.2 | high | YAML loaded with a loader that can construct objects | A loader passed through a variable is not resolved. |
| `py-path-from-request` | sink | python | CWE-22 | V5.3.2 | high | File path built from request data on the same line | Same line only: a path taken from request data into a variable first is not matched; trace file access from the request sources. |
| `py-http-request-input` | sink | python | CWE-918 | V1.3.6 | high | Outgoing HTTP request to a URL taken from request data on the same line | Same line only; see py-http-dynamic-url for URLs held in variables. |
| `py-http-dynamic-url` | sink | python | CWE-918 | V1.3.6 | low | Outgoing HTTP request whose URL is a variable or an f-string | A candidate only: most variable URLs come from configuration. Dismiss when the URL is not influenced by an untrusted party. |
| `py-template-from-string` | sink | python | CWE-1336 | V1.3.7 | medium | Template rendered from a string (server-side template injection if the string carries input) | A constant template string is also matched by render_template_string and must be dismissed. |
| `py-autoescape-off` | sink | python, template | CWE-79 | V1.2.1 | medium | HTML autoescaping switched off or bypassed | Marking constant HTML as safe is also matched. The template variable's origin must be traced in the view code. |
| `py-weak-hash` | sink | python | CWE-328 | V11.4.1 | medium | MD5 or SHA-1 used (weak for signatures, integrity and passwords) | Non-security uses (cache keys, file names, checksums against accidental change) are also matched and are dismissal candidates; usedforsecurity=False is a reason, not proof. |
| `py-password-fast-hash` | sink | python | CWE-916 | V11.4.2 | medium | Password hashed with a fast general-purpose hash instead of a password KDF | Needs the word password on the same line; a hash assigned to another name first is missed. |
| `py-insecure-random` | sink | python | CWE-338 | V11.5.1 | medium | Non-cryptographic random generator used for a token, secret, password or nonce | Needs a secret-like word on the same line; random values used for secrets elsewhere are missed. |
| `py-tls-verification-off` | sink | python | CWE-295 | V12.3.2 | high | TLS certificate or host name verification switched off | verify=False in a non-HTTP API with the same keyword is also matched. |
| `py-debug-enabled` | sink | python, config | CWE-489 | V13.4.2 | medium | Debug mode switched on in code or configuration | A development-only settings file is also matched; dismiss with evidence that it is not used in production. |
| `py-jwt-verification-off` | sink | python | CWE-347 | V9.1.1 | high | JWT decoded without signature verification or with the none algorithm | Options passed through a variable are not resolved. |
| `py-xml-external-entities` | sink | python | CWE-611 | V1.5.1 | high | XML parser configured to resolve external entities | Default parser settings are not flagged; the default of the installed parser version must be checked separately. |
| `any-cors-wildcard` | sink | python, javascript, java, go, php, config | CWE-942 | V3.4.2 | medium | CORS that allows every origin | A wildcard on a public, unauthenticated, read-only resource can be intended; dismiss with that evidence. |
| `any-jwt-none-algorithm` | sink | javascript, java, go, php | CWE-347 | V9.1.2 | high | JWT accepted with the none algorithm | Same line only. |
| `js-sql-template` | sink | javascript | CWE-89 | V1.2.4 | high | SQL text built with a template literal or + inside query() | Tagged templates such as sql`...` are parameterized by their library and are not matched; a query built in a variable first is missed. |
| `js-shell-command` | sink | javascript | CWE-78 | V1.2.5 | high | Command run through a shell: exec/execSync with a dynamic string, or spawn with shell: true | A local function named exec is also matched; RegExp .exec() is excluded. |
| `js-dynamic-code` | sink | javascript | CWE-94 | V1.3.2 | high | Dynamic code execution: eval(), new Function(), setTimeout/setInterval with a string | A string assembled elsewhere and passed by name to setTimeout is missed. |
| `js-html-injection` | sink | javascript, template | CWE-79 | V1.2.1 | high | HTML written without encoding: innerHTML, outerHTML, insertAdjacentHTML, document.write, dangerouslySetInnerHTML, v-html | Constant HTML is also matched and must be dismissed; sanitizer use (for example DOMPurify) must be checked in the path. |
| `js-path-from-request` | sink | javascript | CWE-22 | V5.3.2 | high | File path built from request data on the same line | Same line only. |
| `js-http-request-input` | sink | javascript | CWE-918 | V1.3.6 | high | Server-side HTTP request to a URL taken from request data on the same line | Same line only; browser-side fetch is not SSRF and is not matched by this rule. |
| `js-tls-verification-off` | sink | javascript | CWE-295 | V12.3.2 | high | TLS certificate verification switched off | A value set through configuration files outside the code is missed. |
| `js-weak-hash` | sink | javascript | CWE-328 | V11.4.1 | medium | MD5 or SHA-1 used through crypto.createHash | Non-security uses are also matched and are dismissal candidates. |
| `js-insecure-random` | sink | javascript | CWE-338 | V11.5.1 | medium | Math.random() used for a token, secret, password or nonce | Needs a secret-like word on the same line. |
| `js-jwt-decode-unverified` | sink | javascript | CWE-347 | V9.1.1 | medium | JWT read with jwt.decode (no signature check) or verified with ignoreExpiration | jwt.decode is safe when the token was verified before; check the path. |
| `js-unsafe-deserialization` | sink | javascript | CWE-502 | V1.5.2 | medium | Deserialization that can run code (node-serialize, funcster, serialize-to-js) | Library names outside this list are missed. |
| `java-sql-concat` | sink | java | CWE-89 | V1.2.4 | medium | SQL text joined with + inside a JDBC or JPA query call | Same line only; queries built with StringBuilder are missed. |
| `java-runtime-exec` | sink | java | CWE-78 | V1.2.5 | medium | OS command started with Runtime.exec | ProcessBuilder is not matched; an array argument without a shell is a dismissal candidate. |
| `java-unsafe-deserialization` | sink | java | CWE-502 | V1.5.2 | medium | Java native deserialization (ObjectInputStream.readObject) | An ObjectInputFilter set elsewhere must be checked in the path. |
| `java-weak-hash` | sink | java | CWE-328 | V11.4.1 | medium | MD5 or SHA-1 requested from MessageDigest | Non-security uses are also matched. |
| `java-insecure-random` | sink | java | CWE-338 | V11.5.1 | medium | java.util.Random used for a token, secret, password or nonce | Needs a secret-like word on the same line. |
| `go-sql-sprintf` | sink | go | CWE-89 | V1.2.4 | high | SQL text built with fmt.Sprintf or + inside Query/Exec | Same line only. |
| `go-shell-command` | sink | go | CWE-78 | V1.2.5 | high | Command run through a shell with exec.Command("sh", "-c", ...) | exec.Command with a program and separate arguments is not matched. |
| `go-tls-verification-off` | sink | go | CWE-295 | V12.3.2 | high | TLS certificate verification switched off (InsecureSkipVerify) | Same line only. |
| `go-weak-hash` | sink | go | CWE-328 | V11.4.1 | medium | MD5 or SHA-1 used | Non-security uses are also matched. |
| `php-sql-input` | sink | php | CWE-89 | V1.2.4 | medium | SQL text with a PHP variable or request superglobal inside a query call | A variable that holds a constant is also matched; a prepared statement with ? placeholders is not. |
| `php-shell-command` | sink | php | CWE-78 | V1.2.5 | high | OS command with a variable: system, exec, shell_exec, passthru, popen, proc_open | escapeshellarg() in the same call is a sanitizer to check, not a reason to skip the candidate. |
| `php-dynamic-code` | sink | php | CWE-94 | V1.3.2 | high | Dynamic code execution: eval(), assert() with a string, create_function() | Same line only. |
| `php-include-input` | sink | php | CWE-98 | V5.3.2 | high | include/require with a path from request data | A path from request data held in a variable first is missed. |
| `php-unsafe-deserialization` | sink | php | CWE-502 | V1.5.2 | medium | unserialize() of data | allowed_classes => false is a mitigation to check in the path. |
| `php-echo-input` | sink | php | CWE-79 | V1.2.1 | high | Request data written to the page without encoding | htmlspecialchars() around the value is a sanitizer to check in the path. |
| `py-source-request` | source | python | - | V2.2.1 | high | Request data in Flask, Django, Starlette or FastAPI request objects | Function parameters bound by a framework (FastAPI, Django URL parameters) are not matched; read the route definitions. |
| `py-source-process-input` | source | python | - | V2.2.1 | high | Command-line arguments and standard input | Whether a command-line user is untrusted depends on how the program is run. |
| `js-source-request` | source | javascript | - | V2.2.1 | high | Request data in Express-style handlers | Frameworks that use other names (ctx.request in Koa, event in serverless handlers) are not matched. |
| `js-source-browser` | source | javascript, template | - | V3.5.5 | medium | Browser-controlled data: URL parts, cookies, referrer, window.name, postMessage data | Values read through framework routers are not matched. |
| `java-source-request` | source | java | - | V2.2.1 | high | Servlet request data | Other frameworks are not matched. |
| `go-source-request` | source | go | - | V2.2.1 | medium | net/http request data | Assumes the request variable is named r (net/http) or c (gin); other names are missed. |
| `php-source-request` | source | php | - | V2.2.1 | high | PHP request superglobals | Framework request objects are not matched. |

## File types

| Language | Extensions |
| --- | --- |
| python | .py, .pyw |
| javascript | .js, .jsx, .mjs, .cjs, .ts, .tsx, .mts, .cts, .vue, .svelte |
| java | .java |
| go | .go |
| php | .php, .phtml |
| template | .html, .htm, .jinja, .jinja2, .j2, .djhtml, .hbs, .ejs, .vue, .svelte |
| config | .conf, .cfg, .ini, .yaml, .yml, .toml, .properties, .env |

## Limits of every rule

- Pattern rules read one line at a time: a call split over several lines, a value passed through variables, aliases, wrappers and framework conventions not named in a rule are missed.
- A hit is a candidate. Constant arguments, sanitized values and unreachable code also match and must be dismissed with a reason.
- Comment detection is per line (whole-line comments only); code inside strings or block comments can match.
- Languages covered: Python, JavaScript/TypeScript (including Vue and Svelte files), Java, Go, PHP, HTML-like templates and configuration files. Other languages (for example C, C++, C#, Ruby, Rust, Kotlin) are not scanned.
- Authorization, authentication, business-logic and design weaknesses have no reliable line pattern and are not found by this scan.

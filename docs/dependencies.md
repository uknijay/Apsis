# Dependency inventory

This snapshot records packages referenced by the source checkout and the optional tools. See [third-party notices](../THIRD_PARTY_NOTICES) for bundled components inside packages. License labels come from installed package metadata and license files. Some upstream packages report only a license family.

## Web, build tools and browser tests

The two npm lockfiles include optional builds for other operating systems. Rows group the esbuild and Rollup native variants at each version under their platform family. The MIT labels for those families were checked on macOS ARM64 only. See the [web lock](../apps/web/package-lock.json) and [test lock](../tests/e2e/package-lock.json) for every platform and integrity hash.

| Package | Version | License | Scope |
| --- | --- | --- | --- |
| `@fontsource-variable/inter` | 5.3.2 | OFL-1.1 | Web and build |
| `@fontsource-variable/space-grotesk` | 5.3.1 | OFL-1.1 | Web and build |
| `@novnc/novnc` | 1.7.0 | MPL-2.0 | Web and build |
| `@types/estree` | 1.0.11 | MIT | Web and build |
| `@types/novnc` | 0.0.27 | MIT | Web and build |
| `@types/react` | 19.3.4 | MIT | Web and build |
| `@types/react-dom` | 19.3.0 | MIT | Web and build |
| `csstype` | 3.2.4 | MIT | Web and build |
| `esbuild` | 0.25.12 | MIT | Web and build |
| `fdir` | 6.5.0 | MIT | Web and build |
| `fsevents` | 2.3.3 | MIT | Web and build |
| `lucide-react` | 1.95.0 | ISC and MIT | Web and build |
| `nanoid` | 3.3.20 | MIT | Web and build |
| `picocolors` | 1.1.1 | ISC | Web and build |
| `picomatch` | 4.0.7 | MIT | Web and build |
| `postcss` | 8.5.35 | MIT | Web and build |
| `react` | 19.3.1 | MIT | Web and build |
| `react-dom` | 19.3.1 | MIT | Web and build |
| `rollup` | 4.71.1 | MIT | Web and build |
| `scheduler` | 0.28.0 | MIT | Web and build |
| `source-map-js` | 1.3.0 | BSD-3-Clause | Web and build |
| `tinyglobby` | 0.2.17 | MIT | Web and build |
| `typescript` | 5.9.3 | Apache-2.0 | Web and build |
| `vite` | 6.4.6 | MIT | Web and build |
| `@esbuild/*` (26 variants) | 0.25.12 | MIT | Web and build |
| `@rollup/*` (26 variants) | 4.71.1 | MIT | Web and build |
| `fsevents` | 2.3.2 | MIT | Tests |
| `playwright` | 1.56.1 | Apache-2.0 | Tests |
| `playwright-core` | 1.56.1 | Apache-2.0 | Tests |

## Python

Host, Drive and MCP entries follow the pinned [host](../requirements.txt), [Drive](../requirements-drive.txt) and [terminal](../requirements-mcp.txt) requirements. CLI entries trace installed dependencies from the [optional CLI](../requirements-cli.txt) on macOS ARM64 with Python 3.12, including enabled extras. The CLI source commit is pinned but its transitive versions can vary by platform or install date. Binary wheels can include additional native libraries.

| Distribution | Version | License | Used by |
| --- | --- | --- | --- |
| `annotated-doc` | 0.0.7 | MIT | CLI, Host |
| `annotated-types` | 0.8.0 | MIT | CLI, Host, MCP |
| `anyio` | 4.16.0 | MIT | Host, MCP |
| `asttokens` | 3.0.2 | Apache-2.0 | CLI |
| `attrs` | 26.1.0 | MIT | CLI, MCP |
| `certifi` | 2026.11.20 | MPL-2.0 | CLI, Drive, Host, MCP |
| `cffi` | 2.1.1 | MIT-0 | CLI, Drive, Host, MCP |
| `charset-normalizer` | 3.5.3 | MIT | CLI, Drive, Host |
| `click` | 8.5.1 | BSD-3-Clause | CLI, Host, MCP |
| `cryptography` | 51.0.1 | Apache-2.0 OR BSD-3-Clause | CLI, Drive, Host, MCP |
| `executing` | 2.3.0 | MIT | CLI |
| `fastapi` | 0.168.4 | MIT | Host |
| `fastjsonschema` | 2.22.3 | BSD-3-Clause | CLI |
| `filelock` | 4.7.0 | MIT | CLI |
| `google-api-core` | 2.46.2 | Apache-2.0 | Drive, Host |
| `google-api-python-client` | 2.204.1 | Apache-2.0 | Drive, Host |
| `google-auth` | 2.63.7 | Apache-2.0 | CLI, Drive, Host |
| `google-auth-httplib2` | 0.4.4 | Apache-2.0 | Drive, Host |
| `google-auth-oauthlib` | 1.6.0 | Apache-2.0 | CLI, Drive, Host |
| `google-colab-cli` | 0.8.2.dev10+g8ba63ff17 | Apache-2.0 | CLI |
| `googleapis-common-protos` | 1.76.0 | Apache-2.0 | Drive, Host |
| `h11` | 0.16.0 | MIT | Host, MCP |
| `html2text` | 2025.4.15 | GPL-3.0-or-later | CLI |
| `httpcore` | 1.0.9 | BSD-3-Clause | MCP |
| `httplib2` | 0.32.1 | MIT | Drive, Host |
| `httptools` | 0.9.0 | MIT | Host |
| `httpx` | 0.29.0 | BSD-3-Clause | MCP |
| `httpx-sse` | 0.4.3 | MIT | MCP |
| `idna` | 3.22 | BSD-3-Clause | CLI, Drive, Host, MCP |
| `ipython` | 9.19.1 | BSD-3-Clause | CLI |
| `ipython-pygments-lexers` | 1.2.0 | BSD-3-Clause | CLI |
| `jaraco-classes` | 3.4.0 | MIT | CLI |
| `jaraco-context` | 6.1.2 | MIT | CLI |
| `jaraco-functools` | 4.6.0 | MIT | CLI |
| `jedi` | 0.20.2 | MIT | CLI |
| `jsonschema` | 4.26.0 | MIT | CLI, MCP |
| `jsonschema-specifications` | 2025.9.1 | MIT | CLI, MCP |
| `jupyter-client` | 8.10.0 | BSD-3-Clause | CLI |
| `jupyter-core` | 5.9.1 | BSD-3-Clause | CLI |
| `jupyter-kernel-client` | 0.9.0 | BSD-3-Clause | CLI |
| `jupyter-mimetypes` | 0.3.0 | BSD-3-Clause | CLI |
| `keyring` | 25.7.0 | MIT | CLI |
| `markdown-it-py` | 4.4.0 | MIT | CLI |
| `matplotlib-inline` | 0.2.2 | BSD-3-Clause | CLI |
| `mcp` | 1.30.0 | MIT | MCP |
| `mdurl` | 0.1.2 | MIT | CLI |
| `more-itertools` | 11.2.1 | MIT | CLI |
| `nbformat` | 5.11.1 | BSD-3-Clause | CLI |
| `oauthlib` | 4.0.1 | BSD-3-Clause | CLI, Drive, Host |
| `opentelemetry-api` | 1.46.2 | Apache-2.0 | Drive, Host |
| `packaging` | 26.4 | Apache-2.0 OR BSD-2-Clause | CLI |
| `parso` | 0.8.8 | MIT | CLI |
| `pexpect` | 4.9.0 | ISC | CLI |
| `platformdirs` | 4.16.0 | MIT | CLI |
| `prompt-toolkit` | 3.0.53 | BSD License | CLI |
| `proto-plus` | 1.29.0 | Apache-2.0 | Drive, Host |
| `protobuf` | 7.37.1 | BSD-3-Clause | Drive, Host |
| `psutil` | 7.2.2 | BSD-3-Clause | CLI |
| `psycopg` | 3.3.10 | LGPL-3.0-only | Host |
| `psycopg` | 3.3.11 | LGPL-3.0-only | MCP |
| `psycopg-binary` | 3.3.10 | LGPL-3.0-only | Host |
| `psycopg-binary` | 3.3.11 | LGPL-3.0-only | MCP |
| `ptyprocess` | 0.7.0 | ISC | CLI |
| `pure-eval` | 0.2.4 | MIT | CLI |
| `pyasn1` | 0.6.5 | BSD-2-Clause | CLI, Drive, Host |
| `pyasn1-modules` | 0.4.2 | BSD | CLI, Drive, Host |
| `pycparser` | 3.12 | BSD-3-Clause | CLI, Drive, Host, MCP |
| `pydantic` | 2.14.4 | MIT | CLI, Host, MCP |
| `pydantic-core` | 2.50.5 | MIT | CLI, Host, MCP |
| `pydantic-settings` | 2.16.4 | MIT | MCP |
| `pygments` | 2.21.1 | BSD-2-Clause | CLI |
| `pyjwt` | 2.15.1 | MIT | MCP |
| `pyparsing` | 3.3.4 | MIT | Drive, Host |
| `pysocks` | 1.7.1 | BSD | CLI |
| `python-dateutil` | 4.0.0 | BSD-3-Clause | CLI |
| `python-dotenv` | 1.2.4 | BSD-3-Clause | Host, MCP |
| `python-multipart` | 0.0.37 | Apache-2.0 | MCP |
| `pyyaml` | 6.0.5 | MIT | Host |
| `pyzmq` | 27.3.0 | BSD-3-Clause | CLI |
| `referencing` | 0.37.0 | MIT | CLI, MCP |
| `requests` | 2.34.2 | Apache-2.0 | CLI, Drive, Host |
| `requests-oauthlib` | 2.0.0 | ISC | CLI, Drive, Host |
| `rich` | 15.0.0 | MIT | CLI |
| `rpds-py` | 2026.12.2 | MIT | MCP |
| `rpds-py` | 2026.9.1 | MIT | CLI |
| `shellingham` | 1.5.4 | ISC | CLI |
| `sse-starlette` | 4.0.2 | BSD-3-Clause | MCP |
| `stack-data` | 0.6.3 | MIT | CLI |
| `starlette` | 1.11.2 | BSD-3-Clause | Host, MCP |
| `tornado` | 6.6.2 | Apache-2.0 | CLI, Host |
| `traitlets` | 5.16.1 | BSD-3-Clause | CLI |
| `typer` | 0.29.5 | MIT | CLI |
| `typing-extensions` | 4.16.0 | PSF-2.0 | CLI, Drive, Host, MCP |
| `typing-inspection` | 0.4.5 | MIT | CLI, Host, MCP |
| `tzdata` | 2026.6 | Apache-2.0 | CLI |
| `uritemplate` | 4.2.0 | BSD 3-Clause OR Apache-2.0 | Drive, Host |
| `urllib3` | 2.8.1 | MIT | CLI, Drive, Host |
| `uvicorn` | 0.58.0 | BSD-3-Clause | Host, MCP |
| `uvloop` | 0.24.0 | MIT | Host |
| `watchfiles` | 1.3.0 | MIT | Host |
| `wcwidth` | 0.9.6 | MIT | CLI |
| `websocket-client` | 1.9.2 | Apache-2.0 | CLI |
| `websockets` | 17.4 | BSD-3-Clause | Host |

## Host and runtime software

The host provides Git, uv, Python, Node.js with npm, PostgreSQL server tools, OpenSSL and OpenSSH. Playwright may download a separate Chromium browser for tests. These tools and the provider's base image vary by installation.

The [remote bootstrap](../providers/colab/desktop.py) requests these packages from the runtime's apt repositories. This list covers explicit requests. Dependencies and preinstalled packages depend on the runtime image.

- **Desktop and development tools** — `tigervnc-standalone-server`, `dbus-x11`, `xfce4-session`, `xfce4-panel`, `xfdesktop4`, `xfwm4`, `xfce4-settings`, `xfce4-terminal`, `xfce4-appfinder`, `thunar`, `mousepad`, `x11-utils`, `xauth`, `fonts-dejavu-core`, `python3`, `python3-venv`, `python3-pip`, `pipx`, `git`, `build-essential`, `pkg-config`, `ca-certificates`, `xdg-utils`, `sensible-utils`, `curl`, `wget`, `nano`.
- **Optional Debian browser** — `firefox-esr`.
- **Mozilla binary fallback dependencies** — `curl`, `xz-utils`, `libgtk-3-0t64`, `libdbus-glib-1-2`, `libasound2t64`.

If no compatible browser is installed and Firefox ESR is unavailable, the bootstrap downloads Firefox from Mozilla. See Firefox's `about:license` for component notices.

For a particular runtime, capture the resolved packages in the desktop terminal before stopping it. This includes already-installed dependencies such as those used by TigerVNC, XFCE and Thunar.

```sh
dpkg-query -W -f='${binary:Package}\t${Version}\n' | sort
```

Read the matching license and copyright files under `/usr/share/doc/<package>/copyright`. For an artifact release, record the exact build, include native dependencies and review those notices alongside the npm package licenses and Python distribution licenses.

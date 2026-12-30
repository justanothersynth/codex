# Local plugin catalog

This branch tracks stable Codex releases. It accepts messages up to 512 MiB on Unix sockets, including decoded compressed messages. TCP WebSockets keep the upstream 128 MiB limit. The change addresses [openai/codex#69145](https://github.com/openai/codex/issues/69145). Large responses can still use substantial memory in the terminal client.

## Check upstream first

From the repository root, point the check at an official release. Use a signed-in profile with the affected catalog. Set the minimum to a realistic lower bound for that profile so an empty or partial listing fails.

```sh
codex --version
python3 scripts/check_plugin_browser.py --client codex --minimum 20000
```

The check starts the selected executable as both client and app server on a private Unix socket. It opens the browser twice and requires a working `/status` after each close. It creates a temporary terminal session, sends no model prompts and installs nothing. A timeout can also indicate a network or login problem.

If the official release passes, verify search and account handoff in the managed terminal before retiring the local patch. A fixed upstream release might use pagination without changing the message limit.

## Update the branch

Use the exact stable release tag you tested. Keep the upstream default branch untouched.

```sh
git switch justanothersynth/local-plugin-catalog
git fetch upstream tag rust-v0.180.0
git merge rust-v0.180.0
```

On macOS, the manual build helper builds committed source from HEAD. It uses the pinned toolchain, runs the transport tests and builds an optimized release client in the ignored cache. It checks out the pinned V8 crate without fetching Chromium submodules. Review the helper if release packaging changes.

```sh
rustup toolchain install "$(sed -n 's/^channel = "\(.*\)"/\1/p' codex-rs/rust-toolchain.toml)" --profile minimal
scripts/build_local_client.sh
python3 scripts/check_plugin_browser.py --client .cache/local/target/release/codex --server codex --minimum 20000
```

Use the matching official app server for the final check. Install the tested client only for local socket sessions. The build helper never replaces a global executable.

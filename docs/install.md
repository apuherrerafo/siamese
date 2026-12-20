# Local installation and removal

Use a trusted copy of this distribution. No GitHub or npm publication is necessary. Python 3.11+, Git and your client's native plugin CLI must be available on PATH. The npx entry point additionally requires Node 18+ and npm. You can inspect the installer in [install.py](../install.py).

The launcher does not install language runtimes or request API keys. The local demo runs in temporary directories. The install command registers a marketplace and enables the plugin in your user profile.

[Download the source ZIP](https://github.com/apuherrerafo/siamese/archive/refs/tags/v1.0.2.zip). From the extracted ZIP, run `python3 -B install.py` (Windows: `py -3 -B install.py`). Append `codex` or `claude` to select a client explicitly.

## Native alternative

Keep the extracted directory in a permanent location and run the matching pair of commands there. Use this as an alternative to the installer. Each client records the catalog's path.

```sh
codex plugin marketplace add .
codex plugin add siamese@siamese-local
```

```sh
claude plugin marketplace add .
claude plugin install siamese@siamese-local
```

A temporary Claude session can also load the plugin with `claude --plugin-dir ./plugins/siamese`. See [Claude Code plugin development](https://code.claude.com/docs/en/plugins) and [local marketplace testing](https://code.claude.com/docs/en/plugins/create-marketplace). See [npm's npx reference](https://docs.npmjs.com/cli/v11/commands/npx/) for the optional launcher.

## Recover or remove

The installer refuses to overwrite an existing version. If registration failed, inspect the source folder printed by the installer. Use `codex plugin marketplace list` or `claude plugin marketplace list`. If the source and manifest match, run only the missing native command from the permanent folder. If the same marketplace name belongs to another source, resolve the conflict before proceeding.

To remove the plugin, use the commands for your client. Remove the catalog only if it is the local Siamese catalog you installed and no other plugin uses it.

```sh
codex plugin remove siamese@siamese-local
codex plugin marketplace remove siamese-local
```

```sh
claude plugin uninstall siamese@siamese-local
claude plugin marketplace remove siamese-local
```

Once unregistered, the copied folder under `~/.siamese/<client>/1.0.2` can be archived. Keep your external case files if you need an audit trail.

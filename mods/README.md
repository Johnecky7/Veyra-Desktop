# Veyra Forge mod catalog

Veyra Forge currently ships with **28 first-party mod definitions** plus one example manifest. The catalog is deliberately curated rather than padded with placeholder switches.

Veyra Forge loads declarative JSON mods from:

- built-in: `~/.local/share/veyra-shell/mods/`
- user-installed: `~/.config/veyra-shell/mods/`

A mod manifest has `schema`, `id`, `name`, `category`, `description`, `enable` and `disable` fields. Actions are deliberately limited to (legacy pointer-overlay settings are rejected):

- `setting`: an allow-listed Veyra preference in `~/.config/macdock-glass/settings.json`, with strict value/range validation;
- `xfconf`: an allow-listed per-user XFCE property and a checked value type;
- `cursor`: Veyra Obsidian, Veyra Pearl or the system cursor theme.

Mods cannot execute shell commands, run Python code, request root, or alter arbitrary files. This is intentional: it gives Veyra Forge a safe extension model rather than turning a downloaded theme into arbitrary code execution.

To add a user mod, copy a reviewed JSON manifest into `~/.config/veyra-shell/mods/` and reopen Veyra Forge. Start with `example-mod.json`. The catalog is reloaded when the app starts.

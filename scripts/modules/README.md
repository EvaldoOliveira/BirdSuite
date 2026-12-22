# scripts/modules/

Modules are parts installed apart from the program, one folder each (`scripts/modules/<id>/`), never in this
repository (git ignores this folder; the updater leaves it in place).

A module folder holds:

- `module.json`: `id`, `name`, `version` and `views`, the pages it adds to the menu
  (`{"<view key>": {"page": "page.php", "group": "str_station_menu", "label": "str_...", "level": "expert", "open": "admin", "after": "Model"}}`).
- `lang/<code>.json`: its texts, merged into the interface catalogue (`scripts/lib/ui.php`).
- `hooks.php` (optional): `add_module_hook()` calls answering what the pages ask (`scripts/lib/modules.php`).
- `hooks.py` (optional): functions answering what the analysis asks (`scripts/utils/modules.py`).
- `backup.sh` (optional): `export <folder>` and `import <folder>`, its data in a backup (`scripts/backup_data.sh`).

Without the folder the program runs as it is and the menu has no entry for it.

<?php
################################################################################
# scripts/lib/modules.php - MODULES: THE PARTS INSTALLED APART FROM THE PROGRAM
#
# PURPOSE:
#   A module is a folder scripts/modules/<id>/ installed apart from the program (its own package, never in this
#   repository; the updater leaves it in place). Its module.json names it and its pages (view key, menu group, label,
#   level, who opens it, the view it follows); its lang/<code>.json holds its texts; its hooks.php adds to what the
#   program asks through module_hook(). Without the folder the program runs as it is and the menu has no entry for it.
#   Hooks the program asks: 'models' (the extra model names Station › Model offers), 'is_v3_model' (a model that
#   works as BirdNET+ V3), 'model_short_name' (how a model is named on the pages).
#
# DEPENDENCIES:
#   - scripts/core.php (BS_SCRIPTS)
#
# USAGE:
#   Loaded by common.php on every page; never requested on its own (404 without BS_PROG).
################################################################################

if (!defined('BS_PROG')) { http_response_code(404); exit; }

// the modules installed (each with a readable module.json), by id; their hooks.php loaded once
function installed_modules() {
	static $mods = null;
	if ($mods !== null) return $mods;
	$mods = array();
	foreach (glob(BS_SCRIPTS . '/modules/*/module.json') ?: array() as $f) {
		$id = basename(dirname($f));
		$m = json_decode((string)@file_get_contents($f), true);
		// create_model is part of the program since 2026-12-21 (lib/custom_model.php): a copy left by the old module is skipped
		if (!preg_match('/^[a-z0-9_]{1,40}$/', $id) || $id === 'create_model' || !is_array($m)) continue;
		$mods[$id] = $m;
		if (is_file(dirname($f) . '/hooks.php')) include_once dirname($f) . '/hooks.php';
	}
	return $mods;
}

// a module's hooks.php: add_module_hook('models', function ($value, ...) { return $value; })
function add_module_hook($name, callable $fn) {
	$GLOBALS['BS_MODULE_HOOKS'][$name][] = $fn;
}

// the value passed through every hook of that name (none installed: the value as it came)
function module_hook($name, $value, ...$args) {
	installed_modules();
	foreach ($GLOBALS['BS_MODULE_HOOKS'][$name] ?? array() as $fn) $value = $fn($value, ...$args);
	return $value;
}

// the extra models of the installed modules (Station › Model, the settings' validation)
function module_models() {
	return array_values(array_unique((array)module_hook('models', array())));
}

// BirdNET+ V3 (the final release, the preview) or a model a module builds on it
function is_v3_model($m) {
	$m = (string)$m;
	return strpos($m, 'BirdNET-Plus') === 0 || (bool)module_hook('is_v3_model', false, $m);
}

// a species name followed by its sound type: "Sabiá-laranjeira · canto" (a module's model gives the type)
function with_sound_type($name, $type) {
	$type = trim((string)$type);
	return $type === '' ? (string)$name : $name . ' · ' . $type;
}

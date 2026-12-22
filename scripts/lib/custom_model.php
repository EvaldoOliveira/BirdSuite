<?php
################################################################################
# scripts/lib/custom_model.php - CREATE MODEL: THE CUSTOM MODELS IN THE PAGES (US-165)
#
# PURPOSE:
#   The Custom models in the program's model hooks (scripts/lib/modules.php, the same points a module uses): the Custom models
#   installed are models Station › Model offers, they work as BirdNET+ V3, and they are named "BirdNET+ V3 + <name>".
#
# DEPENDENCIES:
#   - scripts/lib/modules.php (add_module_hook), scripts/core.php (BS_MODEL)
#
# USAGE:
#   Included by scripts/common.php after scripts/lib/modules.php
################################################################################

if (!defined('BS_PROG')) { http_response_code(404); exit; }

// the Custom models installed (the current version of each): model/Custom_<name>/Custom_<name>.onnx
function custom_models() {
	$out = array();
	foreach (glob(BS_MODEL . '/Custom_*', GLOB_ONLYDIR) ?: array() as $d) {
		$n = basename($d);
		if (preg_match('/^Custom_[A-Za-z0-9_-]{1,40}$/', $n) && is_file("$d/$n.onnx")) $out[] = $n;
	}
	sort($out);
	return $out;
}

add_module_hook('models', function ($models) { return array_merge($models, custom_models()); });
add_module_hook('is_v3_model', function ($v3, $m) { return $v3 || strpos((string)$m, 'Custom_') === 0; });
add_module_hook('model_short_name', function ($name, $m) { return strpos((string)$m, 'Custom_') === 0 ? 'BirdNET+ V3 + ' . $m : $name; });

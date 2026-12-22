<?php
################################################################################
# scripts/create_model_page.php - STATION › CREATE MODEL (US-165)
#
# PURPOSE:
#   The page of Station › Create model: the guidance, the training folder, the classes found (counts, status and the
#   parameters of each class), Create with its progress and Cancel, the sound-type triage of a species (suggested
#   groups, assign a type, remove from training), the models (versions, report, download, restore, delete) and the
#   noise log. Everything is filled and changed by homepage/static/create-model.js through scripts/create_model_api.php.
#
# DEPENDENCIES:
#   - scripts/common.php
#   - scripts/create_model_api.php
#   - homepage/static/create-model.js, homepage/static/species-modal.js, std-table.js, name-mode.js; its styles in homepage/style.css
#
# USAGE:
#   views.php?view=Create model (included by homepage/views.php)
################################################################################

require_once __DIR__ . '/common.php';
ensure_authenticated();
$config = get_config();
// the page's own settings: config/custom_model.json "@settings" (root = the folder of the training sounds, conf = the
// Min. confidence a new class starts with)
$cm_set = (json_decode((string)@file_get_contents(BS_CONFIG . '/custom_model.json'), true) ?: array())['@settings'] ?? array();
$cm_root = trim((string)($cm_set['root'] ?? ''));
$cm_shown = $cm_root !== '' ? $cm_root : get_home() . '/Custom';
$h = function ($s) { return htmlspecialchars((string)$s, ENT_QUOTES); };
$v = function ($f) { return @filemtime(BS_HOMEPAGE . '/static/' . $f); };
?>
<?php // the Station pages' own container (.settings): its section titles, text, buttons and box width (owner 2026-12-21) ?>
<div class="settings cmpage">
	<table class="settingstable"><tr><td>
		<h2><?php echo $h(t('str_how_it_works')); ?></h2>
		<ul class="cmguide">
			<li><?php echo $h(t('str_there_are_two_ways_to_create_a_help')); ?></li>
			<li><?php echo $h(t('str_start_with_this_station_sort_help')); ?></li>
			<li><?php echo $h(t('str_when_this_station_s_sounds_are_help')); ?></li>
			<li><?php echo $h(t('str_what_goes_up_is_the_sounds_help')); ?></li>
		</ul>
		<p class="cmnote"><?php echo $h(t('str_a_custom_model_is_birdnet_v3_help')); ?></p>
	</td></tr></table>
	<br>

	<table class="settingstable"><tr><td>
		<h2><?php echo $h(t('str_training_sounds')); ?></h2>
		<p class="cmnote"><?php echo $h(t('str_one_folder_per_class_in_help', array('root' => $cm_shown . '/BirdSongs'))); ?></p>
		<p class="cmnote"><?php echo $h(t('str_a_species_birdnet_v3_does_not_help')); ?></p>
		<?php // the shared folder field (lib/ui.php bk_folder_row + static/folder-picker.js): typed or chosen, saved with Save ?>
		<?php bk_folder_row('', 'cmroot', $cm_shown, get_home() . '/Custom', t('str_training_folder')); ?>
		<div class="cmline">
			<label><?php echo $h(t('str_default_min_confidence')); ?> <input id="cmconf" type="number" min="0.05" max="0.99" step="0.01" style="width:5em" value="<?php echo $h($cm_set['conf'] ?? '0.7'); ?>"></label>
			<button type="button" class="testbtn" onclick="cmSaveSettings()"><?php echo $h(t('str_save')); ?></button>
		</div>
		<?php // one species column whose header is the shared name picklist (Common / Scientific / English), name-mode.js ?>
		<?php // Sort (Count, Taxonomy, A-Z) and Filter of the species tables, on the right (static/species-sort.js) ?>
		<div class="toolbar sortbar">
			<span class="right"><?php echo filter_toggle() . sort_toggle(); ?><span class="hmsort" data-table="cmclasstable" data-store="createmodel"><small><?php echo $h(t('str_sort_colon')); ?></small><button type="button" data-sort="n"><?php echo $h(t('str_count')); ?></button><button type="button" data-sort="tax" title="<?php echo $h(t('str_field_guide_order_ebird_help')); ?>"><?php echo $h(t('str_taxonomy')); ?></button><button type="button" data-sort="az" title="<?php echo $h(t('str_alphabetical_by_the_names_shown')); ?>">A-Z</button></span>
				<input type="search" class="spfilter" data-table="cmclasstable" placeholder="<?php echo $h(t('str_filter_species')); ?>" title="<?php echo $h(t('str_common_scientific_or_english_help')); ?>"></span>
		</div>
		<div id="cmclasses" data-namesel="<?php echo $h('<select class="namemode" title="' . $h(t('str_names_shown')) . '"><option value="com">' . $h(t('str_common_name')) . '</option><option value="sci">' . $h(t('str_scientific_name')) . '</option><option value="en">' . $h(t('str_english_model')) . '</option></select>'); ?>"><?php echo $h(t('str_loading')); ?></div>
		<div id="cmbad" class="cmnote"></div>
		<div class="cmline"><button type="button" class="testbtn" id="cmsaveparams" onclick="cmSaveParams()"><?php echo $h(t('str_save_parameters')); ?></button> <span id="cmparamsmsg"></span></div>
	</td></tr></table>
	<br>

	<table class="settingstable"><tr><td>
		<h2><?php echo $h(t('str_create')); ?></h2>
		<div class="cmline">
			<label><?php echo $h(t('str_model_name')); ?> <span class="cmprefix">Custom_</span><input id="cmname" type="text" size="16" maxlength="40" pattern="[A-Za-z0-9_-]+"></label>
			<button type="button" class="testbtn" id="cmcreate" onclick="cmCreate()"><?php echo $h(t('str_create')); ?></button>
			<button type="button" class="testbtn" id="cmcancel" onclick="cmCancel()" hidden><?php echo $h(t('str_cancel')); ?></button>
		</div>
		<div id="cmprogress" class="cmnote"></div>
	</td></tr></table>
	<br>

	<table class="settingstable"><tr><td>
		<h2><?php echo $h(t('str_sound_type_triage')); ?></h2>
		<p class="cmnote"><?php echo $h(t('str_pick_a_species_its_clips_are_help')); ?></p>
		<div class="cmline">
			<label><?php echo $h(t('str_species')); ?> <select id="cmspecies"></select></label>
			<label><?php echo $h(t('str_groups')); ?> <select id="cmk"><option value="0"><?php echo $h(t('str_auto')); ?></option><?php for ($i = 2; $i <= 8; $i++) echo "<option>$i</option>"; ?></select></label>
			<button type="button" class="testbtn" onclick="cmGroups()"><?php echo $h(t('str_suggest_groups')); ?></button>
		</div>
		<div id="cmtriage"></div>
		<div class="cmline" id="cmtriageact" hidden>
			<input id="cmtype" type="text" size="14" maxlength="40" list="cmtypes" placeholder="<?php echo $h(t('str_type_e_g_canto')); ?>"><datalist id="cmtypes"></datalist>
			<button type="button" class="testbtn" onclick="cmAssign()"><?php echo $h(t('str_assign_type')); ?></button>
			<button type="button" class="testbtn" onclick="cmRemove()"><?php echo $h(t('str_remove_from_training')); ?></button>
			<span id="cmtriagemsg"></span>
		</div>
	</td></tr></table>
	<br>

	<table class="settingstable"><tr><td>
		<h2><?php echo $h(t('str_models')); ?></h2>
		<div id="cmmodels"><?php echo $h(t('str_loading')); ?></div>
	</td></tr></table>
	<br>

	<table class="settingstable"><tr><td>
		<h2><?php echo $h(t('str_noise_log')); ?></h2>
		<div id="cmnoise"><?php echo $h(t('str_loading')); ?></div>
	</td></tr></table>
</div>
<script src="static/species-modal.js?v=<?php echo $v('species-modal.js'); ?>"></script>
<script src="static/name-mode.js?v=<?php echo $v('name-mode.js'); ?>"></script>
<script src="static/std-table.js?v=<?php echo $v('std-table.js'); ?>"></script>
<script src="static/species-sort.js?v=<?php echo $v('species-sort.js'); ?>"></script>
<script src="static/folder-picker.js?v=<?php echo $v('folder-picker.js'); ?>"></script>
<script src="static/create-model.js?v=<?php echo $v('create-model.js'); ?>"></script>

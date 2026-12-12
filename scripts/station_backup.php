<?php
################################################################################
# scripts/station_backup.php - DATA › BACKUP/IMPORT, THE SETTINGS AND THE DANGER ZONE
#
# PURPOSE:
#   Data › Backup/Import, the settings and the danger zone (owner 2026-10-24). Settings (owner 2026-11-08: a
#   folder of its own, BACKUP_SETTINGS_DIR, the folder tree only on Choose): Backup settings writes config/
#   without the database into that folder (scripts/backup.php?save=1), Download sends it to the browser as
#   before (?mode=settings), the archives of the folder are listed to restore or download (the restore on the
#   command screen, static/run-screen.js), Restore from this device uploads one (scripts/restore.php,
#   restore.log shown after; an older archive with the database or the audio is taken as well), and the
#   settings kept by Factory settings are offered for download. Danger zone:
#   Clear ALL data (the sounds and the database; the settings stay), Delete a location's detections (to the
#   Removed folder, restorable) and Factory settings (a settings backup kept first). Included by
#   location_data.php; the commands go through views.php?submit= and its allow list, as before.
#
# DEPENDENCIES:
#   - scripts/clear_all_data.sh
#   - scripts/factory_settings.sh
#   - scripts/backup.php, scripts/restore.php, scripts/danger_run.php
#   - static/run-screen.js (bsRunScreen), static/folder-picker.js (folderField: the folder of the section)
#
# USAGE:
#   Referenced by scripts/backup_import_page.php, scripts/data_page.php
################################################################################

$sb_home = get_home();
$sb_restore = "cat " . BS_RECS . "/restore.log";
$sb_max_upload = floor(disk_free_space(BS_PROG . "/") / 1.001);
$sb_dir = backup_dir('BACKUP_SETTINGS_DIR');
// the settings kept by Factory settings (~/BirdSuite-Backup/config), when that is not already the folder of the section
$sb_saved = $sb_dir === BS_BACKUPS_CONFIG ? array() : array_values(array_filter(settings_archives(BS_BACKUPS_CONFIG), function ($f) { return strpos($f, 'backup-') !== 0; }));
$sb_h = function ($s) { return htmlspecialchars((string)$s, ENT_QUOTES); };
?>
<?php if ($ld_mode === 'backup') { ?>
	<style>.sbway { margin: 12px 0 4px; padding-top: 8px; border-top: 1px solid rgba(0,0,0,.12); } .sbway > b { display: block; margin-bottom: 4px; font-weight: bold; }</style>
	<table class="settingstable"><tr><td>
	<h2><?php echo t('str_settings_birdsuite'); ?></h2>
		<?php // one line each, in a plain block (.row is a flex line: it cut the text and the link into pieces); owner 2026-10-27:
					// the station list has its own sync, station by station ?>
		<div class="small" style="margin:6px 0">
			<div><?php echo t('str_settings_species_lists_help'); ?></div>
			<div><?php echo t('str_the_list_of_stations_can_also_help'); ?></div>
			<div><a href="views.php?view=Stations"><?php echo menu_path('Stations') . ' (' . t('str_sync_with_a_station') . ')'; ?></a></div>
		</div>
		<?php // two parts, Backup and Restore, each from the station's folder or this computer, each with what it does (owner
		// 2026-11-10: the three ways side by side repeated themselves) ?>
		<div class="sbway"><b><?php echo t('str_sb_backup'); ?></b>
			<?php // the folder of the section (owner 2026-11-08): the backup is written there, no download for the browser to lose ?>
			<?php bk_folder_row('BACKUP_SETTINGS_DIR', 'sbdir', $sb_dir); ?>
			<div class="row"><button type="button" class="ldbtn main" id="sbsave" onclick="sbSave()"><?php echo t('str_sb_back_up_now'); ?></button>
				<?php // a link styled as the buttons, no button inside a link (2026-10-23 run 3: the nested button hid the link's target) ?>
				<a href="scripts/backup.php?mode=settings" download class="ldbtn" role="button"><?php echo t('str_sb_download_to_this_computer'); ?></a>
				<b id="sbmsg"></b></div>
			<div class="small"><?php echo t('str_sb_back_up_now_help'); ?><br><?php echo t('str_sb_download_to_this_computer_help'); ?></div></div>
		<?php // the archives of the folder, newest first: restored on the command screen, or downloaded; or a file of this computer ?>
		<div class="sbway"><b><?php echo t('str_restore'); ?></b>
			<div class="row" id="sbarch"><label for="sbsel" style="font-weight:normal"><?php echo t('str_backups_in_this_folder'); ?></label>
				<select id="sbsel"></select>
				<button type="button" class="ldbtn" id="sbrestore" onclick="sbRestore()" disabled><?php echo t('str_restore'); ?></button>
				<a class="ldbtn" id="sbdown" href="#" download role="button"><?php echo t('str_download'); ?></a></div>
			<div class="row" id="sbcontainer"><button type="button" class="ldbtn" id="pickfile"><?php echo t('str_sb_restore_from_a_file'); ?></button></div>
			<div class="small"><?php echo t('str_sb_from_the_folder_help'); ?><br><?php echo t('str_sb_download_that_help'); ?><br><?php echo t('str_sb_restore_from_a_file_help'); ?></div></div>
		<?php if ($sb_saved) { ?>
			<div class="row small"><?php echo t('str_kept_on_the_station_saved_help'); ?>
				<?php foreach (array_slice($sb_saved, 0, 5) as $f) echo '<a href="scripts/backup.php?saved=' . rawurlencode($f) . '" download>' . $sb_h($f) . '</a> '; ?></div>
		<?php } ?>
		<pre id="console" style="margin:0"></pre>
	</td></tr></table><br>
<?php } else { ?>
	<table class="settingstable"><tr><td>
	<h2 style="color:#c62828"><?php echo t('str_danger_zone'); ?></h2>
		<?php // Factory settings first, Clear ALL data under it (owner 2026-11-08) ?>
		<form action="views.php" method="GET" class="row" style="margin:0">
			<button type="button" class="ldbtn del" data-cmd="factory_settings.sh" data-what="<?php echo $sb_h(t('str_factory_settings')); ?>" onclick="bsAsk(<?php echo $sb_h(json_encode(t('str_back_to_the_factory_settings_help'))); ?>, true).then(function (ok) { if (ok) bsRunScreen(this.dataset.what, {cmd: this.dataset.cmd}); }.bind(this))"><?php echo t('str_factory_settings'); ?></button>
			<span class="small"><?php echo t('str_saves_the_settings_then_sets_help'); ?></span>
		</form>
		<form action="views.php" method="GET" class="row" style="margin:0">
			<button type="button" class="ldbtn del" data-cmd="clear_all_data.sh" data-what="<?php echo $sb_h(t('str_clear_all_data')); ?>" data-folder="<?php echo $sb_h(backup_dir('BACKUP_EXPORT_DIR')); ?>" onclick="dzClearAll(this)"><?php echo t('str_clear_all_data'); ?></button>
			<span class="small"><?php echo t('str_deletes_every_recording_and_the_help'); ?></span>
		</form>
	</td></tr></table><br>
	<script>
	// Clear ALL data asks first whether to make a backup (owner 2026-11-08): Yes starts Export / Backup of every location
	// into the Export folder and clears only once it is done; No clears at once; both after the usual question
	function dzClearAll(btn) {
		bsAsk(<?php echo json_encode(t('str_clear_all_data_every_recording_help')); ?>, true).then(function (ok) {
			if (!ok) return;
			askModal(<?php echo json_encode(t('str_clear_all_data')); ?>, t('str_make_a_backup_first_help', {folder: btn.dataset.folder}), t('str_yes_backup_first'), false, t('str_no_clear_now'))
				.then(function (bk) {
					if (!bk) { bsRunScreen(btn.dataset.what, {cmd: btn.dataset.cmd}); return; }
					var x = new XMLHttpRequest();
					x.onload = function () {
						var r = this.status === 401 ? t('str_log_in_first') : this.responseText.trim();
						if (r !== 'OK') { bsNotice(r); return; }
						btn.disabled = true;
						btn.textContent = t('str_backup_running_then_clear');
						// the job box at the top shows the backup; the clearing starts when it is done, never after a failure
						var wait = function () {
							ldGetJ('scripts/location_data.php?job=1', function (j) {
								if (j && j.status === 'done') { bsRunScreen(btn.dataset.what, {cmd: btn.dataset.cmd}); return; }
								if (j && ['cancelled', 'error'].indexOf(j.status) >= 0) { btn.disabled = false; btn.textContent = btn.dataset.what; bsNotice(t('str_the_backup_did_not_finish_nothing_cleared')); return; }
								setTimeout(wait, 3000);
							});
						};
						if (typeof ldPoll === 'function') setTimeout(ldPoll, 1000);
						setTimeout(wait, 3000);
					};
					x.open('POST', 'scripts/location_data.php?run=1', true); x.setRequestHeader('Content-Type', 'application/json');
					x.send(JSON.stringify({action: 'backup', loc: 0, folder: btn.dataset.folder}));
				});
		});
	}
	</script>
	<?php // the command on a screen of its own, as the update (owner 2026-10-26): static/run-screen.js ?>
	<script src="static/run-screen.js?v=<?php echo @filemtime(__DIR__ . '/../homepage/static/run-screen.js'); ?>"></script>
<?php } ?>
<?php if ($ld_mode === 'backup') { ?>
<script src="static/run-screen.js?v=<?php echo @filemtime(__DIR__ . '/../homepage/static/run-screen.js'); ?>"></script>
<?php // the upload widget only where it is used (2026-11-18 run 22: views.php loaded its 125 KB, parser-blocking, on every page) ?>
<script src="static/plupload.full.min.js?v=<?php echo @filemtime(__DIR__ . '/../homepage/static/plupload.full.min.js'); ?>"></script>
<script>
// the settings archives of the folder of the section, newest first (Backup settings, Factory settings)
function sbList() {
	var dir = document.getElementById('sbdir').value, sel = document.getElementById('sbsel');
	ldGetJ('scripts/location_data.php?archives=' + encodeURIComponent(dir), function (r) {
		var files = (r && r.files) || [];
		sel.innerHTML = files.length ? files.map(function (f) { return '<option value="' + esc(r.path + '/' + f) + '">' + esc(f) + '</option>'; }).join('')
			: '<option value="">' + esc(t('str_none')) + '</option>';
		sbPick();
	});
}
function sbPick() {
	var v = document.getElementById('sbsel').value, d = document.getElementById('sbdown');
	document.getElementById('sbrestore').disabled = !v;
	d.style.display = v ? '' : 'none';
	d.href = 'scripts/backup.php?saved=' + encodeURIComponent(v);
}
document.getElementById('sbsel').addEventListener('change', sbPick);
function sbSave() {
	var b = document.getElementById('sbsave'), m = document.getElementById('sbmsg');
	b.disabled = true; m.textContent = t('str_loading_please_wait');
	var x = new XMLHttpRequest();
	x.onload = function () {
		var r; try { r = JSON.parse(this.responseText); } catch (e) { r = {error: this.status === 401 ? t('str_log_in_first') : this.responseText}; }
		b.disabled = false;
		m.textContent = r.ok ? t('str_saved_in', {file: r.file}) : (r.error || t('str_the_backup_failed'));
		if (r.ok) sbList();
	};
	x.onerror = function () { b.disabled = false; m.textContent = t('str_the_backup_failed'); };
	x.open('POST', 'scripts/backup.php?save=1', true); x.send();
}
function sbRestore() {
	var f = document.getElementById('sbsel').value;
	if (!f) return;
	bsAsk(t('str_restore_the_settings_from_the_help', {file: f.slice(f.lastIndexOf('/') + 1)}), true).then(function (ok) {
		if (ok) bsRunScreen(t('str_restore_settings'), {cmd: 'restore_settings', file: f});
	});
}
// static/folder-picker.js is loaded after this section (scripts/backup_import_page.php): the field starts once the page is read
document.addEventListener('DOMContentLoaded', function () { folderField('sbdir', sbList); });
(function () {
	var seconds = 0;
	var uploader = new plupload.Uploader({
		runtimes: 'html5', browse_button: 'pickfile', container: document.getElementById('sbcontainer'),
		url: 'scripts/restore.php', chunk_size: '2mb', multi_selection: false,
		filters: {max_file_size: '<?php echo $sb_max_upload; ?>', mime_types: [{title: t('str_tar_files'), extensions: 'xz,tar'}]},
		init: {
			// the chosen archive replaces the current settings: asked first (owner 2026-11-01), No drops the file
			FilesAdded: function (up, files) {
				bsAsk(t('str_restore_the_settings_from_the_help', {file: files[0].name}), true).then(function (ok) {
					if (ok) uploader.start(); else uploader.splice();
				});
			},
			UploadProgress: function (up, file) {
				if (file.percent !== 100) document.getElementById('pickfile').textContent = t('str_uploading') + ' ' + String(file.percent).padStart(2, '0') + '%';
				else setInterval(function () { seconds += 1; document.getElementById('pickfile').textContent = t('str_restoring') + ' ' + new Date(seconds * 1000).toISOString().substring(14, 19); }, 1000);
			},
			FileUploaded: function () {
				var x = new XMLHttpRequest();
				x.onload = function () { if (this.responseText.length > 0) document.body.innerHTML = this.responseText; };
				// by POST (2026-11-06 deep review S1: views.php refuses a command by GET)
				x.open('POST', 'views.php');
				x.setRequestHeader('Content-Type', 'application/x-www-form-urlencoded');
				x.send('submit=' + encodeURIComponent(<?php echo json_encode($sb_restore); ?>));
			},
			Error: function (up, err) {
				document.getElementById('console').appendChild(document.createTextNode('\n' + t('str_error_code_message', {code: err.code, message: err.message})));
			}
		}
	});
	uploader.init();
})();
</script>
<?php } ?>
